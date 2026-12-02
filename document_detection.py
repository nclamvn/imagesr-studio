"""Offline document content suggestions from OCR, visible ink and both barcode axes."""
from csv import DictReader, QUOTE_NONE
from io import BytesIO, StringIO
from math import ceil, floor
import os
from shutil import which
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from document_mode import MAX_REGIONS

OCR_SCALE = 2
BAR_WIDTH = 48
BAR_HEIGHT = 12


def padded(box, size, x_margin, y_margin=None):
    left, top, right, bottom = box
    width, height = size
    ym = x_margin if y_margin is None else y_margin
    return (max(0, left - x_margin), max(0, top - ym),
            min(width, right + x_margin), min(height, bottom + ym))


def layout(gray, binary, *, max_height_divider=9):
    """Extract text-line bounds without retaining candidate transcriptions."""
    preview = ImageOps.autocontrast(gray, cutoff=.6)
    preview = preview.resize((gray.width * OCR_SCALE, gray.height * OCR_SCALE), Image.Resampling.BICUBIC)
    with BytesIO() as buffer:
        preview.save(buffer, "PNG")
        run = subprocess.run(
            [binary, "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
            input=buffer.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=5, check=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    words_by_line = {}
    for row in DictReader(StringIO(run.stdout.decode("utf-8")), delimiter="\t", quoting=QUOTE_NONE):
        if row["level"] != "5" or not row["text"].strip():
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
        words_by_line.setdefault(key, []).append((x, y, x + w, y + h, float(row["conf"])))
    lines = []
    for words in words_by_line.values():
        left = floor(min(w[0] for w in words) / OCR_SCALE)
        top = floor(min(w[1] for w in words) / OCR_SCALE)
        right = ceil(max(w[2] for w in words) / OCR_SCALE)
        bottom = ceil(max(w[3] for w in words) / OCR_SCALE)
        h = bottom - top
        if 4 <= h <= max(18, min(gray.size) // max_height_divider) and max(w[4] for w in words) >= 28:
            lines.append((left, top, right, bottom))
    return lines


def barcode_boxes(gray, quiet_padding=30, height_padding=27, *, relaxed=False):
    """Find repeated horizontal transitions that stay coherent down a strip."""
    window_width, window_height = (36, 7) if relaxed else (BAR_WIDTH, BAR_HEIGHT)
    if gray.width < window_width or gray.height < window_height:
        return []
    minimum_strength, coherence, orthogonal = (4, .57, .66) if relaxed else (13, .85, .30)
    step_x = 8 if relaxed else 12
    minimum_width = 2 * step_x if relaxed else 3 * step_x
    peak_minimum, changes_minimum = (2.5, 6) if relaxed else (5, 8)
    pixels = np.asarray(gray, dtype=np.float32)
    dx = np.diff(pixels, axis=1)
    abs_x = np.abs(dx)
    dy = np.abs(np.diff(pixels, axis=0))
    boxes = []
    columns = range(0, gray.width - window_width + 1, step_x)
    for top in range(0, gray.height - window_height + 1, 4):
        end = top + window_height
        signed_x = dx[top:end].mean(axis=0)
        raw_x = abs_x[top:end].mean(axis=0)
        raw_y = dy[top:end - 1].mean(axis=0)
        hit_start = None
        for left in columns:
            edge = slice(left, left + window_width - 1)
            profile = signed_x[edge]
            strength = np.abs(profile).mean()
            hit = False
            if (strength >= minimum_strength and strength >= coherence * raw_x[edge].mean()
                    and raw_y[edge].mean() <= orthogonal * strength):
                directions = np.sign(profile[np.abs(profile) >= peak_minimum])
                hit = np.count_nonzero(np.diff(directions)) >= changes_minimum
            if hit:
                if hit_start is None:
                    hit_start = left
            elif hit_start is not None:
                if left - hit_start >= minimum_width + step_x:
                    boxes.append(padded((hit_start, top, left + window_width - step_x, end), gray.size, quiet_padding, height_padding))
                hit_start = None
        if hit_start is not None and columns[-1] - hit_start >= minimum_width:
            boxes.append(padded(
                (hit_start, top, columns[-1] + window_width, end), gray.size, quiet_padding, height_padding,
            ))
    return boxes


def area(box):
    left, top, right, bottom = box
    return (right - left) * (bottom - top)


def enclosing(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def intersection(a, b):
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, width) * max(0, height)


def merge_boxes(boxes, *, ratio=1.35):
    boxes = set(boxes)
    if len(boxes) > 256:
        # Coalesce dense proposals spatially while retaining every covered pixel.
        spacing = max(1, ceil(max(max(box[2:]) for box in boxes) / 10))
        tiles = {}
        for box in boxes:
            cell = (box[0] // spacing, box[1] // spacing)
            tiles[cell] = enclosing(tiles.get(cell, box), box)
        boxes = set(tiles.values())
    merged = []
    for box in sorted(boxes, key=lambda box: (box[1], box[0])):
        index = 0
        while index < len(merged):
            other = merged[index]
            both = enclosing(box, other)
            overlap = intersection(box, other)
            united = area(box) + area(other) - overlap
            if overlap and area(both) <= ratio * united:
                box = both
                merged.pop(index)
                index = 0
            else:
                index += 1
        merged.append(box)
    while len(merged) > MAX_REGIONS:
        pairs = ((i, j) for i in range(len(merged)) for j in range(i + 1, len(merged)))

        def added_area(pair):
            a, b = merged[pair[0]], merged[pair[1]]
            return area(enclosing(a, b)) - area(a) - area(b)

        left, right = min(pairs, key=added_area)
        merged[left] = enclosing(merged[left], merged[right])
        del merged[right]
    return [list(box) for box in sorted(merged, key=lambda box: (box[1], box[0]))]


def merge_spans(spans, size):
    width, height = size
    boxes = []
    for top, bottom in sorted((max(0, top), min(height, bottom)) for top, bottom in spans):
        if boxes and top <= boxes[-1][3] + 4:
            boxes[-1][3] = max(boxes[-1][3], bottom)
        elif top < bottom:
            boxes.append([0, top, width, bottom])
    return merge_boxes(tuple(box) for box in boxes)


def rotate_back(box, size, angle):
    left, top, right, bottom = box
    width, height = size
    if angle == 90:
        return (width - bottom, left, width - top, right)
    return (top, height - right, bottom, height - left)


def largest_isolated_sheet(image):
    """Find a light, low-chroma sheet separated from the image border."""
    width, height = image.size
    small = image.resize((max(1, width // 4), max(1, height // 4)), Image.Resampling.BOX)
    pixels = np.asarray(small, dtype=np.int16)
    neutral = (pixels.max(axis=2) - pixels.min(axis=2) <= 31) & (pixels.mean(axis=2) >= 59)
    mask = Image.fromarray(neutral.astype(np.uint8) * 255)
    closed = mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    w, h = closed.size
    for y in range(h):
        for x in (0, w - 1):
            if closed.getpixel((x, y)) == 255:
                ImageDraw.floodfill(closed, (x, y), 64)
    for x in range(w):
        for y in (0, h - 1):
            if closed.getpixel((x, y)) == 255:
                ImageDraw.floodfill(closed, (x, y), 64)
    points = np.argwhere(np.asarray(closed) == 255)
    best_count, second_count, best = 0, 0, None
    for y, x in points:
        point = int(x), int(y)
        if closed.getpixel(point) != 255:
            continue
        ImageDraw.floodfill(closed, point, 128)
        array = np.array(closed)
        added = array == 128
        count = int(added.sum())
        if count > best_count:
            second_count = best_count
            best_count, best = count, Image.fromarray(added.astype(np.uint8) * 255)
        else:
            second_count = max(second_count, count)
        array[added] = 64
        closed = Image.fromarray(array).copy()
    if best is None or not .016 <= best_count / (w * h) <= .87 or second_count > .3 * best_count:
        return None
    return best.resize((width, height), Image.Resampling.NEAREST)


def isolated_text(image, gray):
    sheet = largest_isolated_sheet(image)
    if sheet is None:
        return None
    bounds = sheet.getbbox()
    if area(bounds) < gray.width * gray.height * .19:
        # Small blurred receipts keep the whole sheet, including faint lines.
        return padded(bounds, gray.size, 7)
    domain = np.asarray(sheet.filter(ImageFilter.MinFilter(13))) != 0
    smooth = np.asarray(gray.filter(ImageFilter.GaussianBlur(4)), dtype=np.int16)
    ink = smooth - np.asarray(gray, dtype=np.int16)
    mask = Image.fromarray(((ink >= 5) & domain).astype(np.uint8) * 255)
    box = mask.filter(ImageFilter.BoxBlur(4)).point(lambda value: 255 if value >= 8 else 0).getbbox()
    return padded(box, gray.size, 16) if box else None


def visible_ink_boxes(gray):
    """Retain individual visible marks, including faint or clipped lettering."""
    pixels = np.asarray(gray, dtype=np.int16)
    smooth = np.asarray(gray.filter(ImageFilter.GaussianBlur(3)), dtype=np.int16)
    ink = smooth - pixels >= 6
    step = 16
    rows = np.arange(0, gray.height, step)
    columns = np.arange(0, gray.width, step)
    counts = np.add.reduceat(np.add.reduceat(ink, rows, axis=0), columns, axis=1)
    boxes = []
    for index, x in enumerate(columns):
        active = np.r_[False, counts[:, index] > 0, False]
        edges = np.flatnonzero(np.diff(active))
        for start, stop in zip(edges[::2], edges[1::2], strict=True):
            top, bottom = int(rows[start]), min(gray.height, int(stop) * step)
            v, u = np.where(ink[top:bottom, x:x + step])
            box = (int(x + u.min()), int(top + v.min()), int(x + u.max() + 1), int(top + v.max() + 1))
            compact = box[3] - box[1] <= gray.height * .75
            boxes.append(padded(box, gray.size, 5 if compact else 2, 11 if compact else 2))
    return boxes


def weak_vertical_barcode(turned):
    # Consecutive aligned windows indicate a possible blurred or tilted code.
    boxes = barcode_boxes(turned, 0, 0, relaxed=True)
    for index, (left, top, right, _) in enumerate(boxes):
        aligned_rows = set()
        for later in range(index + 1, len(boxes)):
            other_left, other_top, other_right, _ = boxes[later]
            if other_top > top + 36:
                break
            overlap = min(right, other_right) - max(left, other_left)
            if other_top > top and overlap >= .75 * min(right - left, other_right - other_left):
                aligned_rows.add(other_top)
                if len(aligned_rows) >= 5:
                    return True
    return False


def suggest(png):
    with Image.open(BytesIO(png)) as source:
        image = source.convert("RGB")
    gray = image.convert("L")
    binary = which("tesseract")
    empty = {"boxes": [], "size": list(gray.size)}
    if not binary:
        return {**empty, "status": "unavailable"}
    rotated = gray.transpose(Image.Transpose.ROTATE_90)
    horizontal = barcode_boxes(gray)
    vertical = [rotate_back(box, gray.size, 90) for box in barcode_boxes(rotated, 18, 18)]
    if not vertical and weak_vertical_barcode(rotated):
        return {**empty, "status": "uncertain"}
    try:
        text = layout(gray, binary)
        if vertical:
            for angle, turned in ((90, rotated), (270, gray.transpose(Image.Transpose.ROTATE_270))):
                lines = layout(turned, binary, max_height_divider=4)
                text.extend(rotate_back(box, gray.size, angle) for box in lines)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, AttributeError):
        return {**empty, "status": "unavailable"}
    sheet_text = isolated_text(image, gray)
    if sheet_text:
        text_boxes = [sheet_text]
        text_boxes.extend(padded(box, gray.size, 12) for box in text
                          if intersection(box, sheet_text) >= area(box) * .5)
    elif vertical:
        text_boxes = visible_ink_boxes(gray)
        text_boxes.extend(padded(box, gray.size, 9) for box in text
                          if box[3] - box[1] < gray.height * .76 and box[2] - box[0] < gray.width * .33)
    else:
        # Keep the previous safe row-bands on backgrounds with no distinct sheet.
        stripes = []
        for _, top, _, bottom in text:
            margin = min(54, max(18, ceil((bottom - top) * 2.25)))
            stripes.append((top - margin, bottom + margin))
        text_boxes = merge_spans(stripes, gray.size)
    proposals = [*map(tuple, text_boxes), *horizontal, *vertical]
    boxes = merge_boxes(proposals, ratio=1.03 if vertical else 1.35)
    return {
        "boxes": boxes, "size": list(gray.size), "status": "suggested" if boxes else "empty",
        "detectedTextLines": len(text), "barcodeStripes": len(horizontal) + len(vertical),
        "verticalBarcodeStripes": len(vertical), "isolatedTextBox": sheet_text,
    }
