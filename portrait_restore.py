"""Offline motion restoration followed by bounded, source-aligned sharpening."""

from functools import lru_cache
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageFilter

from image_ops import add_luma, png_bytes, render_tiles, tile_grid
from model_assets import has_size, verify
import swinir_edges

SCALE = 4
WORKING_SCALE = .67
MAX_DELTA = 14
MODEL_DIR = Path(__file__).resolve().parent / "models" / "PortraitRestore"
ASSETS = {
    "fftformer.py": (
        "https://raw.githubusercontent.com/kkkls/FFTformer/01306b5d4072146a011c8c6e9d4927cf4607f1d5/basicsr/models/archs/fftformer_arch.py",
        10690, "dc0e1775eed3c3358f637084e9e345ec0246b66084487dc4220aad0a5cb66ddf",
    ),
    "fftformer.pth": (
        "https://drive.usercontent.google.com/download?id=1ujZzfTHwaikEgp3lrSFWAtdj-7Hcl2xl&export=download&confirm=t",
        66446644, "c687ba8a26e7af7a5fa4ed30c66c7af35eacf7469584a8f6b105227130b30c3a",
    ),
    "realesrgan.pth": (
        "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
        67040989, "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1",
    ),
}


class Unavailable(RuntimeError):
    pass


def available():
    donor_name, donor_size, _, _ = swinir_edges.CHECKPOINTS["m"]
    return (
        find_spec("torch") is not None
        and find_spec("einops") is not None
        and all(has_size(MODEL_DIR / name, size) for name, (_, size, _) in ASSETS.items())
        and has_size(swinir_edges.MODEL_DIR / donor_name, donor_size)
    )


@lru_cache(maxsize=1)
def load_models():
    import torch
    from vendor.portrait.rrdbnet import RRDBNet

    if not all(
        verify(MODEL_DIR / name, size, digest)
        for name, (_, size, digest) in ASSETS.items()
    ):
        raise Unavailable("Bộ mô hình khử rung chưa có hoặc sai mã kiểm tra. Hãy chạy setup-portrait-restore.command.")
    spec = spec_from_file_location("studio_fftformer", MODEL_DIR / "fftformer.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    fftformer = module.fftformer(num_blocks=[6, 6, 12])
    fftformer.load_state_dict(
        torch.load(MODEL_DIR / "fftformer.pth", map_location="cpu", weights_only=True), strict=True
    )
    realesrgan = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=4)
    realesrgan.load_state_dict(
        torch.load(MODEL_DIR / "realesrgan.pth", map_location="cpu", weights_only=True)["params_ema"], strict=True
    )
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    return fftformer.eval().to(device), realesrgan.eval().to(device), swinir_edges.load("m"), device


def predict(model, source, device, scale, alignment, reflect=False):
    import torch
    from torch.nn import functional as F

    width, height = source.size
    padding = (-width % alignment, -height % alignment)
    data = np.asarray(source)
    if not reflect and any(padding):
        data = np.pad(data, ((0, padding[1]), (0, padding[0]), (0, 0)), mode="symmetric")
    tensor = torch.from_numpy(data.copy()).permute(2, 0, 1).unsqueeze(0).contiguous()
    tensor = tensor.to(device, torch.float32).div_(255)
    if reflect and any(padding):
        mode = "reflect" if width > padding[0] and height > padding[1] else "replicate"
        tensor = F.pad(tensor, (0, padding[0], 0, padding[1]), mode=mode)
    pixels = model(tensor)[0, :, :height * scale, :width * scale]
    pixels = pixels.clamp(0, 1).mul(255).round().to(torch.uint8).permute(1, 2, 0).cpu().numpy()
    return Image.fromarray(pixels)


def luma(image):
    return np.asarray(image.convert("L"), dtype=np.float32)


def blurred_luma(signal, radius):
    gray = Image.fromarray(np.rint(signal).clip(0, 255).astype(np.uint8))
    return np.asarray(gray.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32)


def finish(base, real, swin):
    """Use detail agreed on by both guides only when it aligns with an existing edge."""
    y = luma(base)
    fine = blurred_luma(y, 1.55)
    broad = blurred_luma(y, 4.2)
    bands = (y - fine) * .65 + (fine - broad) * .95
    local = bands * np.clip((np.abs(fine - broad) - .6) / 3.5, 0, 1)
    anchor = y - blurred_luma(y, 4.6)
    direction = np.sign(anchor)

    def excess(image):
        guide = luma(image)
        detail = guide - blurred_luma(guide, 4.6)
        return np.maximum(direction * detail - np.abs(anchor), 0)

    common = direction * np.minimum(excess(real), excess(swin))
    common *= np.clip((np.abs(anchor) - 1.1) / 4, 0, 1)
    return add_luma(base, np.clip(2.05 * local + .60 * common, -MAX_DELTA, MAX_DELTA))


def enhance(png, size, progress=None):
    if not available():
        raise Unavailable("Hãy chạy setup-portrait-restore.command để cài bộ khử rung.")
    import torch

    started = perf_counter()
    threads = torch.get_num_threads()
    torch.set_num_threads(4)
    try:
        def report(stage, complete=0, total=None):
            if progress:
                progress(stage, complete, total)

        report("loading")
        fftformer, real, swin, device = load_models()
        load_seconds = perf_counter() - started
        report("deblur")
        start_inference = perf_counter()
        with Image.open(BytesIO(png)) as source, torch.inference_mode():
            source = source.convert("RGB")
            working = source.resize(tuple(max(1, round(axis * WORKING_SCALE)) for axis in size), Image.Resampling.LANCZOS)
            def deblur(image):
                return predict(fftformer, image, device, 1, 32, reflect=True)
            result = deblur(working) if max(working.size) <= 352 else render_tiles(working, deblur, 1, 248, 48)
            difference = Image.fromarray(luma(result) - luma(working)).resize(size, Image.Resampling.BICUBIC)
            restored = add_luma(source, np.asarray(difference))
            output_size = tuple(axis * SCALE for axis in size)
            reference = source.resize(output_size, Image.Resampling.BICUBIC)
            base = restored.resize(output_size, Image.Resampling.BICUBIC)

            report("details")
            def real_detail(image):
                return predict(real, image, device, SCALE, 1)
            real_output = real_detail(restored) if size[0] * size[1] <= 200_000 else render_tiles(restored, real_detail, SCALE, 208, 56)

            columns, rows = tile_grid(size, 208)
            report("tiles", 0, columns * rows)
            swin_output = render_tiles(
                restored, lambda image: predict(swin, image, "cpu", SCALE, swinir_edges.WINDOW),
                SCALE, 208, 56, lambda complete, count: report("tiles", complete, count),
            )
            result = finish(base, real_output, swin_output)
            inference_seconds = perf_counter() - start_inference
            report("encoding")
            base_png, result_png = png_bytes(reference), png_bytes(result)
    finally:
        torch.set_num_threads(threads)
    return base_png, result_png, {
        "device": "Apple MPS + CPU" if device == "mps" else "CPU",
        "seconds": round(perf_counter() - started, 2),
        "loadSeconds": round(load_seconds, 2),
        "inferenceSeconds": round(inference_seconds, 2),
    }
