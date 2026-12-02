from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from io import BytesIO
import json
from threading import Event, Thread
import unittest
from unittest.mock import patch

from PIL import Image, ImageCms

from image_ops import png_bytes
from imagesr import MAX_EVENT_LINE, SpaceError, SpaceQuotaExceeded, wait_for_output
from serve import LIMITS, StudioServer, prepare


HEADERS = {
    "Content-Type": "application/octet-stream",
    "X-Scale": "4",
    "X-Creativity": "4",
    "X-Engine": "bicubic",
}


class StudioAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch("serve.Handler.log_message"))
        cls.server = StudioServer(("127.0.0.1", 0), offline=True)
        cls.worker = Thread(target=cls.server.serve_forever, kwargs={"poll_interval": .01})
        cls.worker.start()
        cls.addClassCleanup(cls.worker.join)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, data=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("GET" if data is None else "POST", path, body=data, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_truncated_png_is_a_client_error_for_both_endpoints(self):
        png = png_bytes(Image.new("RGB", (32, 18), "blue"))
        corrupt = png[:45]
        self.assertEqual(self.request("/api/enhance", corrupt, HEADERS)[0], 400)
        self.assertEqual(self.request("/api/paper-regions", corrupt, HEADERS)[0], 400)
        self.assertEqual(self.request("/api/enhance", png, HEADERS)[0], 200)

    def test_offline_and_fixed_scale_validation(self):
        png = png_bytes(Image.new("RGB", (16, 12)))
        self.assertTrue(json.loads(self.request("/api/config")[1])["offline"])
        self.assertEqual(self.request("/api/enhance", png, HEADERS | {"X-Engine": "space"})[0], 403)
        self.assertEqual(self.request("/api/enhance", png, HEADERS | {"X-Engine": "restore", "X-Scale": "2"})[0], 400)

    def test_progress_and_job_slot_reset_after_model_failure(self):
        png = png_bytes(Image.new("RGB", (12, 12)))
        started, ready = Event(), Event()
        job_id = "17aa1021-fcb1-4a73-91b4-ce263d0e82be"
        progress_url = f"/api/progress?id={job_id}"

        def broken_model(data, size, progress):
            progress("tiles", 1, 2)
            started.set()
            ready.wait(5)
            raise RuntimeError("model crashed")

        with patch("serve.portrait_restore.enhance", side_effect=broken_model), ThreadPoolExecutor(1) as pool:
            task = pool.submit(self.request, "/api/enhance", png, HEADERS | {
                "X-Engine": "restore", "X-Job-Id": job_id,
            })
            try:
                self.assertTrue(started.wait(3))
                status, body = self.request(progress_url)
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["complete"], 1)
                self.assertEqual(self.request("/api/paper-regions", png, HEADERS)[0], 429)
            finally:
                ready.set()
            self.assertEqual(task.result()[0], 500)
        self.assertEqual(self.request(progress_url)[0], 404)
        self.assertEqual(self.request("/api/enhance", png, HEADERS)[0], 200)

    def test_prepare_keeps_alpha_and_orientation_but_strips_metadata(self):
        source = Image.new("RGBA", (2, 1))
        source.putdata([(0, 0, 0, 0), (255, 0, 0, 255)])
        source.getexif()[274] = 6
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        with BytesIO() as encoded:
            source.save(encoded, "PNG", exif=source.getexif(), icc_profile=icc)
            normalized, size = prepare(encoded.getvalue(), 4, LIMITS["bicubic"])
        with Image.open(BytesIO(normalized)) as result:
            self.assertEqual(size, (1, 2))
            self.assertEqual(result.mode, "RGB")
            self.assertEqual(result.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(result.getpixel((0, 1)), (255, 0, 0))
            self.assertEqual(result.info, {})


class SpaceEventsTest(unittest.TestCase):
    def test_ignores_nonfinal_event_and_reads_completion(self):
        data = b'event: heartbeat\ndata: ignored\n\nevent: complete\ndata: ["output", "summary"]\n\n'
        with patch("imagesr.request", return_value=BytesIO(data)):
            self.assertEqual(wait_for_output("job"), ["output", "summary"])

    def test_handles_quota_and_bounds_line_length(self):
        data = b'event: error\ndata: {"error":"quota exceeded"}\n'
        with patch("imagesr.request", return_value=BytesIO(data)):
            with self.assertRaises(SpaceQuotaExceeded):
                wait_for_output("job")
        with patch("imagesr.request", return_value=BytesIO(b":" * (MAX_EVENT_LINE + 1))):
            with self.assertRaisesRegex(SpaceError, "sự kiện quá lớn"):
                wait_for_output("job")
