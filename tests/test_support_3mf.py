import json
import unittest
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from scripts.support_3mf import (plate_offset, support_regions, validate_dovetail, write_3mf,
                                 write_split_3mf)


class Support3mfTests(unittest.TestCase):
    def test_cavity_lip_follows_the_key_waist_on_both_halves(self):
        for half, y in [('front', 30), ('rear', 44)]:
            z = 25 - 2.75 - abs(y - 37) * 2.75 / 15 - .5
            lip = np.array([[-12.5, y, z], [-12.5, y + .1, z], [-12.6, y, z + .1]])
            regions = support_regions(np.array([lip, lip - [0, 0, 2]]),
                                      f'adapter-body-split-{half}')
            np.testing.assert_array_equal(regions['cavity key lower lip'], [True, False])

    def test_split_project(self):
        names = ['adapter-body-split-front', 'adapter-body-split-rear',
                 'butterfly-key-top', 'butterfly-key-cavity', 'latch']
        mesh = np.array([[[-3., 0, 0], [3, 0, 0], [0, 4, 1]]])
        meshes = dict.fromkeys(names, mesh)
        paints = dict.fromkeys([*names[:2], 'latch'], np.array([True]))
        data = write_split_3mf(meshes, paints)
        with ZipFile(BytesIO(data)) as archive:
            config = ET.fromstring(archive.read('Metadata/model_settings.config'))
            project = json.loads(archive.read('Metadata/project_settings.config'))
            model = ET.fromstring(archive.read('3D/3dmodel.model'))
        self.assertEqual(project['filament_type'], ['PLA', 'TPU'])
        self.assertEqual(project['filament_settings_id'], ['', ''])
        self.assertEqual(project['filament_start_gcode'], ['', ''])
        self.assertFalse({'filament_vendor', 'nozzle_temperature',
                          'filament_ids', 'filament_max_volumetric_speed'} & project.keys())
        plates = config.findall('plate')
        self.assertEqual([len(p.findall('model_instance')) for p in plates], [1, 1, 3, 1])
        self.assertEqual(len(model.findall('.//{*}triangle[@paint_supports="4"]')), 3)
        for i, obj in enumerate(config.findall('object')):
            options = {m.get('key'): m.get('value') for m in obj.findall('metadata')}
            self.assertEqual(options['name'], names[i])
            self.assertEqual(options['extruder'], '2' if i == 4 else '1')
            self.assertEqual(options['wall_loops'], '3' if i == 1 else '4')
            self.assertEqual(options['sparse_infill_density'], '10%' if i == 1 else '20%')
            self.assertEqual(options['sparse_infill_pattern'], 'gyroid')
            self.assertEqual('support_type' in options, i < 2)
            self.assertEqual(options['enable_support'], '0' if i in (2, 3) else '1')
        items = model.findall('.//{*}build/{*}item')
        self.assertEqual(items[3].get('objectid'), items[4].get('objectid'))
        self.assertNotEqual(items[3].get('transform'), items[4].get('transform'))
        for item, scale in zip(items, [1, 1, .99, .995, .995, 1], strict=True):
            matrix = np.fromstring(item.get('transform'), sep=' ')
            np.testing.assert_allclose(matrix[:9].reshape(3, 3), np.eye(3) * scale)
        with self.assertRaisesRegex(ValueError, "latch is off plate"):
            write_split_3mf({**meshes, "latch": mesh + [0, 0, 5]}, paints)
        for size, reason in [(15, 'overlaps'), (60, 'off plate')]:
            with self.assertRaisesRegex(ValueError, reason):
                write_split_3mf({**meshes, names[2]: mesh * size}, paints)

    def test_standalone_latch_uses_20_percent_gyroid_without_filament_preset(self):
        mesh = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], dtype=float)
        data = write_3mf('latch', mesh, np.array([True]), 256)
        with ZipFile(BytesIO(data)) as archive:
            self.assertNotIn('Metadata/project_settings.config', archive.namelist())
            config = ET.fromstring(archive.read('Metadata/model_settings.config'))
        options = {m.get('key'): m.get('value') for m in config.findall('object/metadata')}
        self.assertEqual(options['sparse_infill_density'], '20%')
        self.assertEqual(options['sparse_infill_pattern'], 'gyroid')

    def test_dovetail_coverage(self):
        # Three bed-facing patches, including the screw opening and rounded end.
        def patch(x, start, end):
            def point(y, depth):
                return [x, y, 31.702 + .593913 * (y - 147.526) - depth]
            return [point(start, 4), point(end, 4), point(start, 3)]

        mesh = np.array([patch(12, 147.526, 178), patch(6, 178, 193),
                         patch(12, 193, 259.76), patch(11, 259.76, 261),
                         patch(20, 200, 220), patch(12, 193, 259)[::-1]])
        for part in ('adapter-body', 'adapter-body-split-rear'):
            mask = support_regions(mesh, part)['dovetail']
            np.testing.assert_array_equal(mask, [1, 1, 1, 1, 0, 0])
            validate_dovetail(mesh, mask)
            for missing in range(4):
                damaged = mask.copy()
                damaged[missing] = False
                with self.assertRaises(ValueError):
                    validate_dovetail(mesh, damaged)

    def test_bore_wall_beyond_rail_does_not_cover_a_gap(self):
        def point(y, depth):
            return [7, y, 31.702 + .593913 * (y - 147.526) - depth]

        mesh = np.array([
            [point(147.526, 4), point(182, 4), point(182, 3)],
            [point(185, 4), point(261, 4), point(185, 3)],
            # The bore facet reaches Y=190 but leaves the rail before Y=182.
            [point(178, 2), point(190, -10), point(178, 1)],
        ])
        with self.assertRaisesRegex(ValueError, 'gap at Y=182'):
            validate_dovetail(mesh, np.ones(3, dtype=bool))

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
