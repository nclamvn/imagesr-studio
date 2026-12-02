"""Offline ×4 edge transfer using the official SwinIR-S and SwinIR-M PSNR weights."""
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from edge_transfer import SCALE, combine
from image_ops import png_bytes, render_tiles, tile_grid as context_tile_grid
from model_assets import has_size, verify

MODEL_DIR = Path(__file__).resolve().parent / "models" / "SwinIR"
RELEASE = "https://github.com/JingyunLiang/SwinIR/releases/download/v0.0"
CHECKPOINTS = {
    "s": ("002_lightweightSR_DIV2K_s64w8_SwinIR-S_x4.pth", 17_225_941,
          "09fad24e32ae62722e1a055efde9921328f4137981bab0a42a4a3a806306c58e", "params"),
    "m": ("003_realSR_BSRGAN_DFO_s64w8_SwinIR-M_x4_PSNR.pth", 67_129_849,
          "1fd8fed99684bd271db55563e4906d36459cf535446820053f7a1081d4781dc5", "params_ema"),
}
MODEL_SHAPES = {
    "s": (60, 4, "pixelshuffledirect"),
    "m": (180, 6, "nearest+conv"),
}
WINDOW = 8
CORE = 256
CONTEXT = 64
MODELS = None


class Unavailable(RuntimeError):
    pass


def available():
    return find_spec("torch") is not None and all(
        has_size(MODEL_DIR / name, size)
        for name, size, _, _ in CHECKPOINTS.values()
    )


def load(variant, path=None):
    import torch
    from vendor.swinir.network_swinir import SwinIR

    name, size, digest, key = CHECKPOINTS[variant]
    path = MODEL_DIR / name if path is None else path
    if not verify(path, size, digest):
        raise Unavailable("Trọng số SwinIR chưa có hoặc sai mã SHA-256. Hãy chạy lại setup-swinir-edges.command.")
    features, blocks, upsampler = MODEL_SHAPES[variant]
    net = SwinIR(
        upscale=SCALE, in_chans=3, img_size=64, window_size=WINDOW, img_range=1.0,
        depths=[6] * blocks, embed_dim=features, num_heads=[6] * blocks, mlp_ratio=2,
        upsampler=upsampler, resi_connection="1conv", drop_path_rate=0,
    )
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    net.load_state_dict(checkpoint[key], strict=True)
    return net.eval()


def project(source, models):
    import torch

    width, height = source.size
    rgb = np.asarray(source)
    padded = np.pad(rgb, ((0, WINDOW - height % WINDOW),
                          (0, WINDOW - width % WINDOW), (0, 0)), mode="symmetric")
    signal = torch.from_numpy(padded).permute(2, 0, 1).unsqueeze(0).contiguous().float().div_(255)
    outputs = []
    for model in models:
        result = model(signal)[0, :, :height * SCALE, :width * SCALE]
        pixels = result.permute(1, 2, 0).clamp_(0, 1).mul_(255).round_().byte().numpy()
        outputs.append(Image.fromarray(pixels))
    return combine(source, *outputs)


def tile_grid(size):
    return context_tile_grid(size, CORE)


def render(source, models, callback=None):
    progress = (lambda complete, _total: callback(complete)) if callback else None
    return render_tiles(source, lambda region: project(region, models), SCALE, CORE, CONTEXT, progress)


def enhance(png, size, progress=None):
    global MODELS
    if not available():
        raise Unavailable("Hãy chạy setup-swinir-edges.command để cài trọng số SwinIR.")
    import torch

    started = perf_counter()
    columns, rows = tile_grid(size)
    count = columns * rows

    def report(stage, complete=0):
        if progress:
            progress(stage, complete, count)

    threads = torch.get_num_threads()
    torch.set_num_threads(4)
    try:
        load_seconds = 0
        if MODELS is None:
            report("loading")
            load_started = perf_counter()
            MODELS = tuple(load(variant) for variant in CHECKPOINTS)
            load_seconds = perf_counter() - load_started
        report("tiles")
        rendering = perf_counter()
        with Image.open(BytesIO(png)) as opened, torch.inference_mode():
            source = opened.convert("RGB")
            result = render(source, MODELS, lambda complete: report("tiles", complete))
            inference_seconds = perf_counter() - rendering
            report("encoding", count)
            baseline = png_bytes(source.resize(result.size, Image.Resampling.BICUBIC))
            output = png_bytes(result)
    finally:
        torch.set_num_threads(threads)
    return baseline, output, {
        "device": "CPU Apple Silicon", "dtype": "float32", "seconds": round(perf_counter() - started, 2),
        "loadSeconds": round(load_seconds, 2), "inferenceSeconds": round(inference_seconds, 2),
        "tileGrid": [columns, rows], "tileSize": CORE * SCALE,
    }
