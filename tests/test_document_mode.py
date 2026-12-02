from io import BytesIO
import json
import unittest

import numpy as np
from PIL import Image

from document_mode import InvalidRegions, enhance, protected_regions, sharpening_mask


class DocumentModeTest(unittest.TestCase):
    def test_transform_keeps_protected_pixels_and_sharpens_outside(self):
        y, x = np.indices((47, 63))
        stripes = np.where(((x // 4) ^ (y // 7)) & 1, 47, 202).astype(np.uint8)
        with BytesIO() as image_file:
            Image.fromarray(stripes).convert("RGB").save(image_file, "PNG")
            source = image_file.getvalue()
        boxes = [[0, 7, 24, 21], [17, 15, 30, 29]]
        baseline, modified, _ = enhance(source, (63, 47), boxes)
        with Image.open(BytesIO(baseline)) as a, Image.open(BytesIO(modified)) as b:
            for box in boxes:
                enlarged = tuple(coordinate * 4 for coordinate in box)
                self.assertEqual(a.crop(enlarged).tobytes(), b.crop(enlarged).tobytes())
            self.assertNotEqual(a.crop((175, 0, 240, 125)).tobytes(), b.crop((175, 0, 240, 125)).tobytes())
        for safe in ([], [[0, 0, 63, 47]]):
            baseline, same, _ = enhance(source, (63, 47), safe)
            self.assertEqual(baseline, same)

    def test_feather_is_outside_protected_pixels(self):
        mask = sharpening_mask((200, 120), [[13, 7, 23, 21]])
        self.assertIsNone(mask.crop((52, 28, 92, 84)).getbbox())
        self.assertLess(mask.getpixel((97, 55)), mask.getpixel((112, 55)))
        self.assertEqual(mask.getpixel((125, 55)), 255)

    def test_coordinates_follow_the_oriented_image(self):
        self.assertEqual(protected_regions(None, (96, 128)), [])
        self.assertEqual(protected_regions('{"size":[96,128],"boxes":[[2,2,3,3]]}', (96,128)), [[2,2,3,3]])
        for invalid in ({"size":[128,96],"boxes":[]}, {"size":[96.0,128],"boxes":[]},
                        {"size":[96,128],"boxes":[[False,2,3,3]]},
                        {"size":[96,128],"boxes":[[0,0,97,127]]}):
            with self.assertRaises(InvalidRegions):
                protected_regions(json.dumps(invalid), (96, 128))
