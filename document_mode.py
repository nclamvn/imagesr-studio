"""Document enlargement with exact Bicubic pixels inside user-marked regions."""
from io import BytesIO
import json
from time import perf_counter

import numpy as np
from PIL import Image, ImageChops

from fidelity import upscale
from image_ops import png_bytes

SCALE = 4
MAX_REGIONS = 12
FEATHER_SOURCE_PX = 8


class InvalidRegions(ValueError):
    pass


def protected_regions(header, size):
    if header is None:
        return []
    if len(header) > 1024:
        raise InvalidRegions("Thông tin vùng bảo vệ quá dài.")
    try:
        data = json.loads(header)
    except ValueError as error:
        raise InvalidRegions("Thông tin vùng bảo vệ không hợp lệ.") from error
    tagged_size = data.get("size") if isinstance(data, dict) else None
    if tagged_size != list(size) or any(type(value) is not int for value in tagged_size):
        raise InvalidRegions("Kích thước đánh dấu không khớp ảnh. Hãy chọn lại ảnh.")
    boxes = data.get("boxes")
    if not isinstance(boxes, list) or len(boxes) > MAX_REGIONS:
        raise InvalidRegions(f"Hãy chọn tối đa {MAX_REGIONS} vùng bảo vệ.")
    width, height = size
    for box in boxes:
        if not isinstance(box, list) or len(box) != 4 or any(type(value) is not int for value in box):
            raise InvalidRegions("Vùng bảo vệ cần bốn tọa độ pixel nguyên.")
        left, top, right, bottom = box
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise InvalidRegions("Hãy đánh dấu vùng bảo vệ nằm trong ảnh.")
    return boxes


def sharpening_mask(size, boxes):
    """Zero inside each marked box, with a smooth transition strictly outside it."""
    width, height = size
    feather = FEATHER_SOURCE_PX * SCALE
    mask = Image.new("L", size, 255)
    for box in boxes:
        x0, y0, x1, y1 = (value * SCALE for value in box)
        section = (max(0, x0 - feather), max(0, y0 - feather),
                   min(width, x1 + feather), min(height, y1 + feather))
        left, top, right, bottom = section
        x, y = np.arange(left, right), np.arange(top, bottom)
        dx = np.maximum(x0 - x, x - x1 + 1)
        dy = np.maximum(y0 - y, y - y1 + 1)
        d = np.clip(np.maximum(dx[None, :], dy[:, None]) / feather, 0, 1)
        smooth = d * d * (3 - 2 * d)
        patch = Image.fromarray(np.rint(255 * smooth).astype(np.uint8))
        mask.paste(ImageChops.darker(mask.crop(section), patch), section)
    return mask


def enhance(png, size, boxes):
    start = perf_counter()
    output_size = tuple(side * SCALE for side in size)
    with Image.open(BytesIO(png)) as source:
        baseline = source.resize(output_size, Image.Resampling.BICUBIC)
        result = baseline
        if boxes:
            mask = sharpening_mask(output_size, boxes)
            if mask.getbbox() is not None:
                result = Image.composite(upscale(source, SCALE), baseline, mask)
        algorithm_seconds = perf_counter() - start
        bicubic_png = png_bytes(baseline)
        result_png = bicubic_png if result is baseline else png_bytes(result)
    return bicubic_png, result_png, {
        "method": "region-protected-document",
        "protectedRegions": len(boxes),
        "seconds": round(perf_counter() - start, 2),
        "algorithmSeconds": round(algorithm_seconds, 2),
    }
