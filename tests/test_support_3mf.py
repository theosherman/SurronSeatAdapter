import unittest
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from scripts.support_3mf import support_regions, write_3mf


class Support3mfTests(unittest.TestCase):
    def test_high_screen_wall_is_painted_and_airtag_is_unpainted(self):
        wall = [[-43, -140, 45], [-43, -139, 45], [-43, -140, 46]]
        tag = [[-5, 105, 57], [5, 105, 57], [-5, 110, 57]]
        triangles = np.array([wall, tag])
        np.testing.assert_array_equal(support_regions(triangles, 'adapter-body')['screen'],
                                      [True, False])
        self.assertFalse(any(mask[1] for mask in support_regions(triangles, 'adapter-body').values()))

    def test_archive_keeps_orientation_and_only_paints_selected_triangles(self):
        mesh = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                         [[0, 0, 0], [0, 0, 1], [1, 0, 0]]], dtype=np.float32)
        data = write_3mf('adapter-body', mesh, np.array([False, True]), 256)
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(set(archive.namelist()),
                             {'[Content_Types].xml', '_rels/.rels', '3D/3dmodel.model'})
            model = ET.fromstring(archive.read('3D/3dmodel.model'))
        self.assertEqual(model.attrib['unit'], 'millimeter')
        self.assertEqual([t.get('paint_supports') for t in model.findall('.//{*}triangle')],
                         [None, '4'])
        vertices = model.findall('.//{*}vertex')
        self.assertEqual(len(vertices), 4)
        self.assertEqual(min(float(v.get('z')) for v in vertices), 0)
        self.assertEqual(model.find('.//{*}build/{*}item').get('transform').split()[-3:],
                         ['128', '128', '0'])
