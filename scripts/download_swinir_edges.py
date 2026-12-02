"""Install only the SHA-verified weights for Studio's SwinIR edge option."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._downloads import install_verified
from swinir_edges import CHECKPOINTS, MODEL_DIR, RELEASE


def main():
    for name, size, sha, _ in CHECKPOINTS.values():
        install_verified(MODEL_DIR / name, f"{RELEASE}/{name}", size, sha)


if __name__ == "__main__":
    main()
