from unittest import TestCase

import numpy as np
from PIL import Image

from portrait_restore import MAX_DELTA, finish, render_tiles


class PortraitRestoreTest(TestCase):
    def test_finish_bounds_luma_change_and_preserves_color_differences(self):
        source = np.tile(np.r_[np.full(16, 51), np.full(16, 170)], (24, 1))
        pixels = np.stack((source - 10, source, source + 17), axis=2).astype(np.uint8)
        guide = np.where(pixels < 100, pixels - 15, pixels + 15)
        output = finish(Image.fromarray(pixels), Image.fromarray(guide), Image.fromarray(guide))
        delta = np.asarray(output, dtype=np.int16) - pixels
        self.assertTrue(np.any(delta))
        self.assertLessEqual(np.abs(delta).max(), MAX_DELTA)
        self.assertTrue(np.all(delta == delta[..., :1]))

    def test_tiles_preserve_the_output_grid_at_partial_edges(self):
        pixels = np.arange(7 * 5 * 3, dtype=np.uint8).reshape(5, 7, 3)
        source = Image.fromarray(pixels)
        def resize(image):
            return image.resize((image.width * 4, image.height * 4), Image.Resampling.NEAREST)
        output = render_tiles(source, resize, 4, 3, 2)
        self.assertEqual(output.tobytes(), resize(source).tobytes())
