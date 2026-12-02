from io import BytesIO
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFilter

from document_detection import barcode_boxes, merge_spans, rotate_back, suggest
from document_mode import MAX_REGIONS


class DocumentDetectionTest(unittest.TestCase):
    def test_barcode_shape_can_be_found_away_from_footer(self):
        image = Image.new("L", (480, 380), 203)
        draw = ImageDraw.Draw(image)
        x = 133
        for i in range(25):
            width = (i * 3 % 4) + 2
            draw.rectangle((x, 107, x + width - 1, 131), fill=67)
            x += width + (i % 4) + 2
        draw.line((20, 220, 450, 220), fill=53, width=2)
        draw.line((61, 35, 61, 210), fill=53, width=2)
        boxes = barcode_boxes(image.filter(ImageFilter.GaussianBlur(.5)))
        self.assertTrue(boxes)
        self.assertTrue(any(t <= 107 and b >= 131 for _, t, _, b in boxes))
        self.assertTrue(all(72 <= t < b <= 165 for _, t, _, b in boxes))

    def test_vertical_code_in_small_image_is_suggested(self):
        normal = Image.new("L", (240, 180), 230)
        ink = ImageDraw.Draw(normal)
        for left in range(40, 195, 6):
            ink.rectangle((left, 64, left + 2, 115), fill=44)
        photo = normal.transpose(Image.Transpose.ROTATE_270)
        stream = BytesIO()
        photo.save(stream, "PNG")
        with patch("document_detection.which", return_value="tesseract"), patch("document_detection.layout", return_value=[]):
            result = suggest(stream.getvalue())
        self.assertGreater(result["verticalBarcodeStripes"], 0)
        self.assertTrue(any(l <= 64 and t <= 40 and r >= 116 and b >= 192
                            for l, t, r, b in result["boxes"]))
        self.assertEqual(rotate_back((40, 64, 194, 116), photo.size, 90), (64, 40, 116, 194))

    def test_region_limit_merges_instead_of_dropping_lines(self):
        spans = [(10 + i * 20, 16 + i * 20) for i in range(17)]
        regions = merge_spans(spans, (500, 500))
        self.assertLessEqual(len(regions), MAX_REGIONS)
        for lo, hi in spans:
            self.assertTrue(any(l == 0 and r == 500 and t <= lo < hi <= b for l, t, r, b in regions))

    def test_missing_ocr_degrades_to_empty_guards(self):
        image = BytesIO()
        Image.new("L", (64, 80), 245).save(image, "PNG")
        with patch("document_detection.which", return_value=None):
            self.assertEqual(suggest(image.getvalue()),
                             {"boxes": [], "size": [64, 80], "status": "unavailable"})
