"""Apple Silicon inference using the official, unmodified ImageSR weights."""
from io import BytesIO
from importlib.util import find_spec
from pathlib import Path
from time import perf_counter
from typing import Any

from PIL import Image

from image_ops import png_bytes
from model_assets import CONFIGS, MODEL_DIR, REVISION, WEIGHTS, has_size

PIPELINE = None


class LocalEngineError(RuntimeError):
    pass


def available():
    return (
        all(find_spec(package) is not None for package in ("torch", "diffusers", "kandinsky_image_sr"))
        and all((MODEL_DIR / name).is_file() for name in CONFIGS if name != "SOURCE.json")
        and all(has_size(MODEL_DIR / name, size) for name, (size, _) in WEIGHTS.items())
    )


def load_pipeline(model_dir: Path = MODEL_DIR):
    import torch
    from diffusers.models.modeling_outputs import Transformer2DModelOutput
    from diffusers.models.transformers.transformer_kandinsky import fractal_flatten, fractal_unflatten
    from kandinsky_image_sr import KandinskyImageSRBakedTransformer3DModel, KandinskyImageSRPipeline

    if not torch.backends.mps.is_available():
        raise LocalEngineError("PyTorch cần GPU Apple Silicon với MPS khả dụng.")

    class AppleTransformer(KandinskyImageSRBakedTransformer3DModel):
        # Based on Kandinsky Lab's MIT-licensed baked_transformer.py at 968896e.
        # The baked weights are device-independent. Run the same visual computation under MPS BF16 autocast.
        def forward(
            self, hidden_states, encoder_hidden_states, timestep, pooled_projections,
            visual_rope_pos, text_rope_pos, scale_factor=(1.0, 1.0, 1.0),
            sparse_params=None, return_dict=True, baked_timestep_indices=None,
        ):
            if hidden_states.shape[:1] != (1,) or hidden_states.shape[2:4] != (self.baked_latent_size,) * 2:
                raise ValueError("ImageSR MPS expects one tile at the checkpoint's native size")
            if sparse_params is not None:
                raise ValueError("ImageSR MPS uses regular attention")
            indices = baked_timestep_indices
            if indices is None:
                indices = self._timestep_indices(timestep)
            time_embed = self.time_embed_table.index_select(0, indices)
            visual_embed = self.visual_embeddings(hidden_states)
            visual_shape = visual_embed.shape[:-1]
            visual_rope = self.visual_rope_embeddings(visual_shape, visual_rope_pos, scale_factor)
            visual_embed, visual_rope = fractal_flatten(visual_embed, visual_rope, visual_shape)
            for block in self.visual_transformer_blocks:
                visual_embed = block(visual_embed, time_embed, visual_rope, None, indices)
            visual_embed = fractal_unflatten(visual_embed, visual_shape)
            output = self.out_layer(visual_embed, None, time_embed)
            return Transformer2DModelOutput(sample=output) if return_dict else output

    class ApplePipeline(KandinskyImageSRPipeline):
        _studio_progress = None

        def _autocast(self, device, dtype) -> Any:
            return torch.autocast("mps", dtype=dtype)

        def _tile_predictions(self, chunks, prepare, timestep, device, timestep_index, secondary_pipeline):
            complete = 0
            for chunk, predictions in super()._tile_predictions(
                chunks, prepare, timestep, device, timestep_index, secondary_pipeline
            ):
                yield chunk, predictions
                # Let Metal finish this tile and its blend before queuing the next.
                torch.mps.synchronize()
                complete += len(chunk)
                if self._studio_progress:
                    self._studio_progress("tiles", complete)

    transformer = AppleTransformer.from_pretrained(
        model_dir, subfolder="transformer", local_files_only=True, dtype=torch.bfloat16
    )
    if not transformer.config.baked_visual_modulation:
        raise LocalEngineError("Bộ trọng số local cần đúng phiên bản ImageSR đã cài.")
    pipeline = ApplePipeline.from_pretrained(
        model_dir, transformer=transformer, local_files_only=True, dtype=torch.bfloat16
    ).to("mps")
    pipeline.transformer.eval()
    pipeline.vae.eval()
    torch.mps.synchronize()
    if {pipeline.transformer.device.type, pipeline.vae.device.type} != {"mps"}:
        raise LocalEngineError("Transformer và VAE phải nằm trên GPU MPS.")
    return pipeline


def tile_grid(size, scale, tile_size=1024, overlap=0.25):
    from kandinsky_image_sr.tiling import tile_positions

    tile = tile_size // scale
    stride = max(1, int(tile * (1 - overlap)))
    return [len(tile_positions(side, tile, stride)) for side in size]


def enhance(png, size, scale, creativity, progress=None):
    global PIPELINE
    start = perf_counter()
    cold = PIPELINE is None
    if cold:
        if progress:
            progress("loading", 0)
        if not available():
            raise LocalEngineError("Chưa có trọng số offline. Hãy chạy ./setup-offline.command một lần.")
        try:
            PIPELINE = load_pipeline()
        except (ImportError, OSError) as error:
            raise LocalEngineError("Thiếu runtime hoặc trọng số local. Hãy chạy lại ./setup-offline.command.") from error
    import torch

    loaded = perf_counter()
    columns, rows = tile_grid(size, scale, PIPELINE.config.tile_size, PIPELINE.config.overlap)

    def report(stage, complete):
        if progress:
            progress(stage, complete, columns * rows)

    with Image.open(BytesIO(png)) as image, torch.inference_mode():
        inference_start = perf_counter()
        report("tiles", 0)
        PIPELINE._studio_progress = report
        try:
            result = PIPELINE(image, upscale_factor=scale, creativity=creativity, tile_batch_size=1).images[0]
            torch.mps.synchronize()
        finally:
            PIPELINE._studio_progress = None
        inference = perf_counter() - inference_start
        report("encoding", columns * rows)
        expected = tuple(side * scale for side in size)
        if result.size != expected:
            raise LocalEngineError("Mô hình local trả ảnh sai kích thước.")
        baseline = png_bytes(image.resize(expected, Image.Resampling.BICUBIC))
    result_png = png_bytes(result)
    return baseline, result_png, {
        "engine": "local", "device": "Apple MPS", "dtype": "bfloat16", "revision": REVISION,
        "seconds": round(perf_counter() - start, 2), "loadSeconds": round(loaded - start, 2) if cold else 0,
        "inferenceSeconds": round(inference, 2), "tileGrid": [columns, rows],
        "tileSize": int(PIPELINE.config.tile_size), "tileOverlap": float(PIPELINE.config.overlap),
    }
