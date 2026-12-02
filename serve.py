"""Serve the studio and route ImageSR requests to the selected engine."""
import argparse
from http.client import HTTPException
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import re
from threading import BoundedSemaphore
from time import monotonic
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageCms, ImageOps

import apple_imagesr
import fidelity
import document_mode
import document_detection
import portrait_restore
import swinir_edges
from image_ops import png_bytes
from imagesr import MAX_OUTPUT, SpaceError, SpaceQuotaExceeded, enhance as enhance_space

WEB = Path(__file__).resolve().parent / "web"
MAX_UPLOAD = 10 * 1024 * 1024
UPLOAD_TIMEOUT = 15
LOCAL_LIMIT = {"side": 5120, "pixels": 20_000_000}
LIMITS = {
    **dict.fromkeys(("fidelity", "paper", "bicubic", "local", "swinir", "restore"), LOCAL_LIMIT),
    "space": {"side": MAX_OUTPUT, "pixels": 8_388_608},
}
FIXED_SCALE = {
    "swinir": (swinir_edges.SCALE, "SwinIR chi tiết biên"),
    "paper": (document_mode.SCALE, "Chế độ Giấy tờ"),
    "restore": (portrait_restore.SCALE, "Khử rung và tăng nét"),
}


class ClientError(ValueError):
    pass


def prepare(body, scale, limits):
    try:
        with Image.open(BytesIO(body), formats=["PNG", "JPEG", "WEBP"]) as opened:
            if max(opened.size) * scale > limits["side"] or opened.width * opened.height * scale ** 2 > limits["pixels"]:
                side = f'{limits["side"]:,}'.replace(",", ".")
                megapixels = round(limits["pixels"] / 1_000_000, 1)
                raise ClientError(f"Kết quả vượt {side} px mỗi cạnh hoặc {megapixels:g} MP. Hãy giảm kích thước ảnh hoặc hệ số.")
            if getattr(opened, "is_animated", False):
                raise ClientError("Hãy chọn một ảnh tĩnh PNG, JPG hoặc WebP.")
            oriented = ImageOps.exif_transpose(opened)
            normalized = normalize_colors(oriented)
    except ClientError:
        raise
    except (OSError, Image.DecompressionBombError, SyntaxError, ValueError) as exc:
        raise ClientError("Hãy chọn ảnh tĩnh PNG, JPG hoặc WebP hợp lệ.") from exc
    return png_bytes(normalized), normalized.size


def normalize_colors(image):
    alpha = None
    if "A" in image.getbands() or "transparency" in image.info:
        alpha = image.convert("RGBA").getchannel("A")
    profile = image.info.get("icc_profile")
    if profile:
        colors = image.convert("RGB") if image.mode in ("P", "PA", "RGBA") else image
        if image.mode == "LA":
            colors = image.getchannel("L")
        try:
            image = ImageCms.profileToProfile(
                colors, BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB",
            )
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass
    rgb = image.convert("RGB")
    if alpha is not None:
        composite = Image.new("RGB", rgb.size, "white")
        composite.paste(rgb, mask=alpha)
        return composite
    rgb.info.clear()
    return rgb


class StudioServer(ThreadingHTTPServer):
    def __init__(self, address, *, offline, directory=WEB):
        self.offline = offline
        self.directory = directory
        self.job_slot = BoundedSemaphore(1)
        self.active_job = None
        super().__init__(address, Handler)


class Handler(SimpleHTTPRequestHandler):
    timeout = UPLOAD_TIMEOUT

    def __init__(self, request, client_address, server):
        super().__init__(request, client_address, server, directory=server.directory)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/config":
            config = {
                "localAvailable": apple_imagesr.available(), "swinirAvailable": swinir_edges.available(),
                "restoreAvailable": portrait_restore.available(),
                "offline": self.server.offline, "limits": LIMITS,
            }
            self.reply_json(200, config)
        elif url.path == "/api/progress":
            job = self.server.active_job
            if job and parse_qs(url.query).get("id") == [job["id"]]:
                self.reply_json(200, job)
            else:
                self.error_json(404, "Chưa có tiến độ cho lượt này.")
        else:
            super().do_GET()

    def list_directory(self, path):
        self.send_error(404)

    def reply_chunks(self, status, chunks, content_type):
        try:
            self.connection.settimeout(60)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(sum(map(len, chunks))))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            for chunk in chunks:
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def reply_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.reply_chunks(status, (body,), "application/json; charset=utf-8")

    def error_json(self, status, message):
        self.reply_json(status, {"error": message})

    def receive_image(self, length):
        deadline = monotonic() + UPLOAD_TIMEOUT
        raw = bytearray()
        while len(raw) < length:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError
            self.connection.settimeout(remaining)
            block = self.rfile.read1(min(length - len(raw), 65536))
            if not block:
                raise ClientError("Tệp ảnh tải lên chưa đầy đủ.")
            raw.extend(block)
        return raw

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/api/enhance", "/api/paper-regions"):
            self.send_error(404)
            return
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}") or self.headers.get("Origin") not in (None, f"http://{host}"):
            self.error_json(403, "Yêu cầu khác nguồn.")
            return
        if self.headers.get_content_type() != "application/octet-stream":
            self.error_json(415, "Định dạng gửi ảnh ngoài dự kiến.")
            return
        lengths = self.headers.get_all("Content-Length", [])
        try:
            if self.headers.get("Transfer-Encoding") is not None or len(lengths) > 1:
                raise ValueError
            length = int(lengths[0]) if lengths else 0
        except ValueError:
            self.error_json(400, "Dung lượng ảnh ngoài dự kiến.")
            return
        if not 0 < length <= MAX_UPLOAD:
            self.error_json(413, "Hãy chọn ảnh có dung lượng tối đa 10 MiB.")
            return
        if path == "/api/paper-regions":
            self.process_image(length, "paper", document_mode.SCALE, 0, "", suggest=True)
            return
        try:
            scale = int(self.headers.get("X-Scale", "0"))
            creativity = int(self.headers.get("X-Creativity", "-1"))
        except ValueError:
            self.error_json(400, "Thông số ảnh ngoài dự kiến.")
            return
        if scale not in (2, 4) or not 0 <= creativity <= 8:
            self.error_json(400, "Chọn hệ số ×2 hoặc ×4 và mức sáng tạo từ 0 đến 8.")
            return
        engine = self.headers.get("X-Engine", "local")
        if engine not in LIMITS:
            self.error_json(400, "Hãy chọn một phương pháp phóng ảnh.")
            return
        required = FIXED_SCALE.get(engine)
        if required and scale != required[0]:
            self.error_json(400, f"{required[1]} dùng hệ số ×{required[0]}.")
            return
        if engine == "space" and self.server.offline:
            self.error_json(403, "Studio đang chạy offline. Hãy chọn một phương pháp trên máy.")
            return
        job_id = self.headers.get("X-Job-Id", "")
        if job_id and not re.fullmatch(r"[0-9a-f-]{36}", job_id):
            self.error_json(400, "Mã theo dõi ngoài định dạng.")
            return
        self.process_image(length, engine, scale, creativity, job_id)

    def process_image(self, length, engine, scale, creativity, job_id, *, suggest=False):
        if not self.server.job_slot.acquire(blocking=False):
            self.error_json(429, "Studio đang chạy một ảnh. Hãy thử lại khi ảnh đó hoàn tất.")
            return
        try:
            png, size = prepare(self.receive_image(length), scale, LIMITS[engine])
            if suggest:
                self.reply_json(200, document_detection.suggest(png))
                return
            baseline, result, meta = self.enhance(png, size, engine, scale, creativity, job_id)
            meta.update(
                engine=engine, input=list(size), output=[value * scale for value in size], scale=scale,
                creativity=creativity if engine in ("local", "space") else None,
            )
            self.reply_images(meta, baseline, result)
        except (ClientError, document_mode.InvalidRegions) as exc:
            self.error_json(400, str(exc))
        except (apple_imagesr.LocalEngineError, swinir_edges.Unavailable, portrait_restore.Unavailable) as exc:
            self.error_json(503, str(exc))
        except SpaceQuotaExceeded as exc:
            self.error_json(429, str(exc))
        except SpaceError as exc:
            self.error_json(502, str(exc))
        except TimeoutError:
            self.error_json(504, "Đọc ảnh quá thời gian. Hãy thử lại." if suggest
                            else "Kết nối quá thời gian. Hãy thử lại sau.")
        except (URLError, HTTPException) as exc:
            self.log_error("%s: %s", type(exc).__name__, exc)
            self.error_json(502, "Kết nối đến Space bị gián đoạn. Hãy thử lại sau.")
        except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
            self.log_error("%s: %s", type(exc).__name__, exc)
            if suggest:
                self.error_json(500, "Chưa dò được vùng ảnh trên máy. Bạn có thể vẽ vùng thủ công.")
            elif engine != "space":
                self.error_json(500, "Xử lý ảnh trên máy gặp lỗi. Kiểm tra log Studio để biết chi tiết.")
            else:
                self.error_json(502, "Không đọc được ảnh hoặc phản hồi từ Hugging Face.")
        finally:
            self.server.active_job = None
            self.server.job_slot.release()

    def enhance(self, png, size, engine, scale, creativity, job_id):
        def progress(stage, complete, total=None):
            self.server.active_job = {"id": job_id, "stage": stage, "complete": complete, "total": total}

        if engine == "local":
            return apple_imagesr.enhance(png, size, scale, creativity, progress=progress)
        if engine == "swinir":
            return swinir_edges.enhance(png, size, progress=progress)
        if engine == "restore":
            return portrait_restore.enhance(png, size, progress=progress)
        if engine == "paper":
            boxes = document_mode.protected_regions(self.headers.get("X-Protected-Regions"), size)
            return document_mode.enhance(png, size, boxes)
        if engine in ("fidelity", "bicubic"):
            return fidelity.enhance(png, size, scale, bicubic_only=engine == "bicubic")
        return enhance_space(png, size, scale, creativity)

    def reply_images(self, meta, baseline, result):
        boundary = "imagesr-studio"
        parts = (
            ("application/json", json.dumps(meta, ensure_ascii=False).encode()),
            ("image/png", baseline),
            ("image/png", result),
        )
        chunks = []
        for mime, content in parts:
            chunks.extend((
                f"--{boundary}\r\nContent-Type: {mime}\r\nContent-Length: {len(content)}\r\n\r\n".encode(),
                content, b"\r\n",
            ))
        chunks.append(f"--{boundary}--\r\n".encode())
        self.reply_chunks(200, chunks, f"multipart/mixed; boundary={boundary}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8876)
    parser.add_argument("--offline", action="store_true", help="Disable Hugging Face")
    options = parser.parse_args()
    with StudioServer(("127.0.0.1", options.port), offline=options.offline) as server:
        print(f"ImageSR Studio • http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
