"""Transfer only same-sign, source-supported edge detail into a SwinIR-S image."""
import numpy as np
from PIL import Image, ImageFilter

from image_ops import add_luma

SCALE = 4
DETAIL_RADIUS = 2.2
GAIN = 0.85
MAX_DELTA = 12


def detail(image):
    gray = image.convert("L")
    smooth = gray.filter(ImageFilter.GaussianBlur(DETAIL_RADIUS))
    return np.asarray(gray, dtype=np.float32) - np.asarray(smooth, dtype=np.float32)


def source_support(image, size):
    guide = image.convert("L").resize(size, Image.Resampling.BICUBIC)
    padded = np.pad(np.asarray(guide, dtype=np.float32), 1, mode="edge")
    dx = (padded[1:-1, 2:] - padded[1:-1, :-2]) * 0.5
    dy = (padded[2:, 1:-1] - padded[:-2, 1:-1]) * 0.5
    weights = np.clip((np.hypot(dx, dy) - 2.0) / 7.0, 0, 1)
    mask = Image.fromarray(np.rint(weights * 255).astype(np.uint8))
    return np.asarray(mask.filter(ImageFilter.MaxFilter(5)), dtype=np.float32) / 255


def combine(source, base, donor=None):
    if base.size != (source.width * SCALE, source.height * SCALE):
        raise ValueError("Expected a 4× SwinIR-S base")
    if donor is not None and donor.size != base.size:
        raise ValueError("Expected aligned SwinIR outputs")
    base = base.convert("RGB")
    base_detail = detail(base)
    if donor is None:
        residual = base_detail
    else:
        donor_detail = detail(donor)
        direction = np.sign(base_detail)
        residual = direction * np.maximum(direction * donor_detail - np.abs(base_detail), 0)
    delta = residual * source_support(source, base.size) * GAIN
    return add_luma(base, np.clip(delta, -MAX_DELTA, MAX_DELTA))
