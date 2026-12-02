"""Deterministic upsampling with a local envelope on every RGB channel."""
from io import BytesIO
from time import perf_counter

import numpy as np
from PIL import Image, ImageFilter

from image_ops import png_bytes

SHARPENING = 0.55
EDGE_THRESHOLD = 1
MAX_DELTA = 16
STRIPE_HEIGHT = 96


def source_neighbors(length, scale):
    # Map output pixel centers to the two adjacent source pixel centers.
    left = (2 * np.arange(length * scale) + 1 - scale) // (2 * scale)
    return left.clip(0, length - 1), (left + 1).clip(0, length - 1)


def local_bounds(source, rows, columns):
    y0, y1 = rows
    x0, x1 = columns
    low = source[y0[:, None], x0].copy()
    high = low.copy()
    for y, x in ((y0, x1), (y1, x0), (y1, x1)):
        neighbor = source[y[:, None], x]
        np.minimum(low, neighbor, out=low)
        np.maximum(high, neighbor, out=high)
    return low, high


def upscale(image, scale):
    source = np.asarray(image.convert("RGB"))
    width, height = image.width * scale, image.height * scale
    base = image.resize((width, height), Image.Resampling.LANCZOS).convert("RGB")
    luminance = base.convert("L")
    smoothed = luminance.filter(ImageFilter.GaussianBlur(scale * 0.5))
    x_neighbors = source_neighbors(image.width, scale)
    y0, y1 = source_neighbors(image.height, scale)
    pixels = np.empty((height, width, 3), dtype=np.uint8)

    for top in range(0, height, STRIPE_HEIGHT):
        bottom = min(top + STRIPE_HEIGHT, height)
        box = (0, top, width, bottom)
        detail = np.asarray(luminance.crop(box), dtype=np.int16)
        detail -= np.asarray(smoothed.crop(box), dtype=np.int16)
        signal = np.sign(detail) * np.maximum(np.abs(detail) - EDGE_THRESHOLD, 0)
        delta = np.clip(np.rint(SHARPENING * signal), -MAX_DELTA, MAX_DELTA).astype(np.int16)
        sharpened = np.asarray(base.crop(box), dtype=np.int16) + delta[..., None]
        low, high = local_bounds(source, (y0[top:bottom], y1[top:bottom]), x_neighbors)
        pixels[top:bottom] = np.clip(sharpened, low, high)
    return Image.fromarray(pixels)


def enhance(png, size, scale, *, bicubic_only=False):
    started = perf_counter()
    with Image.open(BytesIO(png)) as source:
        baseline = source.resize(tuple(side * scale for side in size), Image.Resampling.BICUBIC)
        enhanced = baseline if bicubic_only else upscale(source, scale)
        algorithm_seconds = round(perf_counter() - started, 2)
        baseline_png = png_bytes(baseline)
        result_png = baseline_png if bicubic_only else png_bytes(enhanced)
    return baseline_png, result_png, {
        "method": "bicubic" if bicubic_only else "bounded-lanczos",
        "seconds": round(perf_counter() - started, 2),
        "algorithmSeconds": algorithm_seconds,
    }
