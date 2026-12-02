"""Install small verified artifacts atomically, including concurrent retries."""
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

from model_assets import verify


def install_verified(target, url, size, digest):
    if verify(target, size, digest):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.", suffix=".part", delete=False) as handle:
        part = Path(handle.name)
    try:
        subprocess.run(
            ["curl", "--fail", "--location", "--retry", "2", "--max-time", "180",
             "--silent", "--show-error", "--output", str(part), url],
            check=True,
        )
        if not verify(part, size, digest):
            raise ValueError(f"Sai SHA-256 hoặc kích thước của {target.name}")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    print(f"Đã lưu {target.name}", flush=True)
