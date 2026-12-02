"""Install only the files needed by the pinned Kandinsky inference bundle."""
from concurrent.futures import ThreadPoolExecutor
from fcntl import LOCK_EX, flock
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model_assets import CONFIGS, MODEL_DIR, REVISION, WEIGHTS, has_size, verify

RESOLVER = f"https://huggingface.co/kandinskylab/Kandinsky-ImageSR-2.0/resolve/{REVISION}"


def valid_config(path):
    try:
        with path.open(encoding="utf-8") as handle:
            return isinstance(json.load(handle), dict)
    except (FileNotFoundError, ValueError):
        return False


def download(name, size=None, digest=None):
    target = MODEL_DIR / name
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    if size is not None and part.exists() and part.stat().st_size > size:
        part.unlink()
    if size is None or not has_size(part, size):
        command = [
            "curl", "--fail", "--location", "--retry", "3", "--retry-delay", "2",
            "--connect-timeout", "15", "--speed-limit", "65536", "--speed-time", "45",
            "--silent", "--show-error", "--output", str(part), f"{RESOLVER}/{name}?download=true",
        ]
        if size is not None and part.exists():
            try:
                subprocess.run([*command, "--continue-at", "-"], check=True)
            except subprocess.CalledProcessError as error:
                if error.returncode not in (33, 36):
                    raise
                part.unlink(missing_ok=True)
                if shutil.disk_usage(ROOT).free - size < 10 * 1024 ** 3:
                    raise RuntimeError(f"Thiếu dung lượng để tải lại {name}.") from error
                subprocess.run(command, check=True)
        else:
            subprocess.run(command, check=True)
    if not (valid_config(part) if size is None else verify(part, size, digest)):
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Tệp tải về sai định dạng, kích thước hoặc SHA-256: {name}")
    part.replace(target)
    print(f"Đã lưu {name}", flush=True)


def install():
    jobs = [(name,) for name in CONFIGS if not valid_config(MODEL_DIR / name)]
    remaining = 0
    for name, (size, digest) in WEIGHTS.items():
        final = MODEL_DIR / name
        if not verify(final, size, digest):
            part = final.with_suffix(final.suffix + ".part")
            partial_size = part.stat().st_size if part.exists() else 0
            remaining += size - (partial_size if partial_size <= size else 0)
            jobs.append((name, size, digest))
    if remaining and shutil.disk_usage(ROOT).free - remaining < 10 * 1024 ** 3:
        raise SystemExit("Cần thêm dung lượng để tải mô hình và chừa 10 GiB trống.")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for future in [pool.submit(download, *job) for job in jobs]:
            future.result()


def main():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    directory = os.open(MODEL_DIR, os.O_RDONLY)
    try:
        # Keep resumable files stable across two setup invocations.
        flock(directory, LOCK_EX)
        install()
    finally:
        os.close(directory)


if __name__ == "__main__":
    main()
