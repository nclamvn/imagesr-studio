"""Small adapter for the public Kandinsky Lab Space."""
from io import BytesIO
import json
import os
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from PIL import Image

SPACE = "https://kandinskylab-kandinsky-imagesr-2-0-demo.hf.space"
API = SPACE + "/gradio_api"
LIMIT = 32 * 1024 * 1024
MAX_EVENT_LINE = 256 * 1024
MAX_OUTPUT = 4096


class SpaceError(RuntimeError):
    pass


class SpaceQuotaExceeded(SpaceError):
    pass


def request(route, *, data=None, content_type=None, timeout=30):
    headers = {"Content-Type": content_type} if content_type else {}
    outgoing = Request(API + route, data=data, headers=headers)
    token = os.getenv("IMAGESR_HF_TOKEN", "").strip()
    if token:
        outgoing.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        return urlopen(outgoing, timeout=timeout)
    except HTTPError as error:
        error.close()
        if error.code == 429:
            raise SpaceQuotaExceeded("Space đang giới hạn lượt chạy. Hãy thử lại sau.") from error
        raise SpaceError(f"Hugging Face trả về HTTP {error.code}.") from error


def checked_png(content, expected):
    with Image.open(BytesIO(content), formats=["PNG"]) as image:
        if image.size != expected:
            raise SpaceError(f"Space trả về kích thước {image.width} × {image.height} px ngoài dự kiến.")
        image.verify()
    return content


def read_png(file_data, expected):
    path = file_data.get("path", "")
    if not path.startswith("/tmp/gradio/") or ".." in path.split("/"):
        raise SpaceError("Space trả về đường dẫn ảnh ngoài dự kiến.")
    with request("/file=" + quote(path, safe="/")) as response:
        if urlsplit(response.url).netloc != urlsplit(SPACE).netloc:
            raise SpaceError("Space trả ảnh từ máy chủ ngoài dự kiến.")
        content = response.read(LIMIT + 1)
    if len(content) > LIMIT:
        raise SpaceError("Ảnh PNG trả về quá lớn.")
    return checked_png(content, expected)


def wait_for_output(event_id):
    deadline = time.monotonic() + 130
    with request("/call/enhance/" + quote(event_id, safe=""), timeout=30) as response:
        event = ""
        while True:
            if time.monotonic() > deadline:
                raise SpaceError("Hugging Face xử lý lâu hơn 130 giây. Hãy thử lại sau.")
            line = response.readline(MAX_EVENT_LINE + 1)
            if not line:
                break
            if len(line) > MAX_EVENT_LINE:
                raise SpaceError("Space trả về sự kiện quá lớn.")
            if line.startswith(b"event:"):
                event = line[6:].strip().decode()
            elif line.startswith(b"data:") and event in ("complete", "error"):
                data = json.loads(line[5:])
                if event == "complete":
                    return data
                problem = data.get("error") if isinstance(data, dict) else data
                message = str(problem or "")
                if "quota" in message.lower() or "runs limit" in message.lower():
                    raise SpaceQuotaExceeded("Space đã hết lượt ZeroGPU. Hãy thử lại khi lượt được cấp lại hoặc chạy Studio với token Hugging Face.")
                raise SpaceError(message[:450] or "Space báo lỗi GPU. Hãy thử lại sau.")
            elif not line.strip():
                event = ""
    raise SpaceError("Kết nối kết thúc trước khi Space trả ảnh.")


def enhance(png, size, scale, creativity):
    start = time.perf_counter()
    boundary = uuid4().hex
    header = f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="input.png"\r\nContent-Type: image/png\r\n\r\n'
    body = header.encode() + png + f"\r\n--{boundary}--\r\n".encode()
    with request("/upload", data=body, content_type=f"multipart/form-data; boundary={boundary}") as response:
        path, = json.load(response)
    payload = {"data": [{"path": path, "meta": {"_type": "gradio.FileData"}}, scale, creativity]}
    with request("/call/enhance", data=json.dumps(payload).encode(), content_type="application/json") as response:
        event_id = json.load(response)["event_id"]
    files, summary = wait_for_output(event_id)
    expected = tuple(side * scale for side in size)
    baseline, result = (read_png(file_data, expected) for file_data in files)
    return baseline, result, {"seconds": round(time.perf_counter() - start, 2), "summary": summary}
