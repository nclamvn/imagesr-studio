"""Shared PNG encoding and context-aware tiling for local engines."""
from io import BytesIO

import numpy as np
from PIL import Image


def png_bytes(image):
    with BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def add_luma(image, delta):
    """Apply one rounded change to RGB without clipping channels independently."""
    rgb = np.asarray(image, dtype=np.int16)
    change = np.rint(delta).astype(np.int16)
    np.clip(change, -rgb.min(axis=2), 255 - rgb.max(axis=2), out=change)
    return Image.fromarray((rgb + change[..., None]).astype(np.uint8))


def tile_grid(size, core):
    return [(axis + core - 1) // core for axis in size]


def render_tiles(source, infer, scale, core, margin, progress=None):
    width, height = source.size
    output = Image.new("RGB", (width * scale, height * scale))
    columns, rows = tile_grid(source.size, core)
    total = columns * rows
    complete = 0
    for top in range(0, height, core):
        for left in range(0, width, core):
            right, bottom = min(left + core, width), min(top + core, height)
            x, y = max(0, left - margin), max(0, top - margin)
            region = source.crop((x, y, min(right + margin, width), min(bottom + margin, height)))
            crop = tuple(value * scale for value in (left - x, top - y, right - x, bottom - y))
            output.paste(infer(region).crop(crop), (left * scale, top * scale))
            complete += 1
            if progress:
                progress(complete, total)
    return output
