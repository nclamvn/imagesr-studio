"""Install the pinned local assets for Studio's portrait restoration option."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from portrait_restore import ASSETS, MODEL_DIR
from scripts._downloads import install_verified


def main():
    for name, (url, size, digest) in ASSETS.items():
        install_verified(MODEL_DIR / name, url, size, digest)


if __name__ == "__main__":
    main()
