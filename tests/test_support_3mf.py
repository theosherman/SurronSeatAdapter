import unittest
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from scripts.support_3mf import plate_offset, support_regions, write_3mf


class Support3mfTests(unittest.TestCase):
    def test_airtag_paint_targets_overhanging_opening_walls(self):
        floor = [[-15, 104, 57.13], [-14, 104, 57.13], [-14, 105, 57.34]]
        round_lip = [[-16, 104, 65], [-16, 105, 65], [-16, 104, 66]]
        rectangle_lip = [[-5, 130, 70], [-5, 131, 70], [-5, 130, 71]]
        opposite_lip = [[5, 130, 70], [5, 130, 71], [5, 131, 70]]
        regions = support_regions(
            np.array([floor, round_lip, rectangle_lip, opposite_lip]), 'adapter-body',
        )
        np.testing.assert_array_equal(regions['AirTag arc lip'], [False, True, False, False])
        np.testing.assert_array_equal(regions['AirTag rectangle lip'], [False, False, True, False])

    def test_placement_makes_room_for_part_brim(self):
        mesh = np.array([[[-197, 0, 10], [197, 0, 0], [0, 5, 0]]])
        np.testing.assert_allclose(plate_offset(mesh, 420), [210, 210])

    def test_archive_keeps_orientation_and_only_paints_selected_triangles(self):
        mesh = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                         [[0, 0, 0], [0, 0, 1], [1, 0, 0]]], dtype=np.float32)
        data = write_3mf('adapter-body', mesh, np.array([False, True]), 256)
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(set(archive.namelist()),
                             {'[Content_Types].xml', '_rels/.rels', '3D/3dmodel.model',
                              'Metadata/model_settings.config'})
            config = ET.fromstring(archive.read('Metadata/model_settings.config'))
            options = {m.get('key'): m.get('value') for m in config.findall('object/metadata')}
            self.assertEqual(options, {
                'enable_support': '1', 'support_type': 'tree(auto)', 'support_style': 'tree_hybrid',
                'support_on_build_plate_only': '0',
                'brim_type': 'outer_only', 'brim_width': '10',
                'tree_support_auto_brim': '0', 'tree_support_brim_width': '6',
            })
            model = ET.fromstring(archive.read('3D/3dmodel.model'))
        self.assertEqual(model.attrib['unit'], 'millimeter')
        self.assertEqual([t.get('paint_supports') for t in model.findall('.//{*}triangle')],
                         [None, '4'])
        vertices = model.findall('.//{*}vertex')
        self.assertEqual(len(vertices), 4)
        self.assertEqual(min(float(v.get('z')) for v in vertices), 0)
        self.assertEqual(model.find('.//{*}build/{*}item').get('transform').split()[-3:],
                         ['128', '128', '0'])
