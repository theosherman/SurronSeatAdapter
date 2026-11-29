"""Check the square-bed rotation and the print-plane transform."""
import unittest

import numpy as np

from scripts.print_orientation import orient_for_print, square_bed_rotation


class PrintOrientationTests(unittest.TestCase):
    def test_long_rectangle_fits_smallest_square_diagonally(self):
        corners = np.array([[x, y] for x in (-5, 5) for y in (-50, 50)])
        rotated = corners @ square_bed_rotation(corners)
        np.testing.assert_allclose(np.ptp(rotated, axis=0), 110 / np.sqrt(2))

    def test_square_keeps_smallest_axis_aligned_footprint(self):
        corners = np.array([[x, y] for x in (-5, 5) for y in (-5, 5)])
        rotated = corners @ square_bed_rotation(corners)
        np.testing.assert_allclose(np.ptp(rotated, axis=0), [10, 10])

    def test_contact_face_lies_on_bed_after_proper_rotation(self):
        vertices = np.array([[0., 0., 0.], [0., 30., 0.], [0., 0., 10.], [-5., 0., 0.]])
        rotation, translation = orient_for_print(vertices, (1, 0, 0), 0, 40)
        placed = vertices @ rotation + translation
        np.testing.assert_allclose(placed[:, 2], [0, 0, 0, 5])
        self.assertAlmostEqual(np.linalg.det(rotation), 1)
        with self.assertRaisesRegex(ValueError, 'bed'):
            orient_for_print(vertices, (1, 0, 0), 0, 10)
