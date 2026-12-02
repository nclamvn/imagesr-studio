"""Pinned Kandinsky files and checks shared by local model loaders."""
from hashlib import file_digest
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent / "models" / "Kandinsky-ImageSR-2.0"
REVISION = "7b97cf49816622f60b1b5282dab0e1d24b553171"
WEIGHTS = {
    "transformer/diffusion_pytorch_model.safetensors": (
        7_929_931_224, "ec04f8d456b197bb0281d0ea7bb263f096d4ba3899233fa5c2ff8aceea8796af",
    ),
    "vae/diffusion_pytorch_model.safetensors": (
        167_666_902, "f5b59a26851551b67ae1fe58d32e76486e1e812def4696a4bea97f16604d40a3",
    ),
}
CONFIGS = ("SOURCE.json", "model_index.json", "transformer/config.json", "vae/config.json")


def has_size(path, size):
    try:
        return path.is_file() and path.stat().st_size == size
    except FileNotFoundError:
        return False


def verify(path, size, digest):
    if not has_size(path, size):
        return False
    try:
        with path.open("rb") as handle:
            return file_digest(handle, "sha256").hexdigest() == digest
    except FileNotFoundError:
        return False
