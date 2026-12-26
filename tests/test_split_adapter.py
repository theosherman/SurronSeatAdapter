"""Regression checks for the shoulder joint and butterfly recesses."""
import unittest
from pathlib import Path

from build123d import GeomType, Vector, import_step

from split_adapter import build_split, connector_tools, split_plane, split_shoulders


class SplitAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.master = import_step(Path(__file__).resolve().parents[1] / 'exports/adapter-body.step')
        cls.halves = dict(build_split(cls.master))

    def test_long_teeth_and_normal_groove_clearance(self):
        def joint_faces(half, side):
            return [f for f in half.faces() if side * f.center().X > 15
                    and 34.39 < f.center().Y < 36.999 and abs(f.normal_at().Y) > .5]

        for side in (-1, 1):
            teeth = joint_faces(self.halves['rear'], side)
            grooves = joint_faces(self.halves['front'], side)
            self.assertEqual(len(teeth), 4)
            self.assertEqual(len(grooves), 4)
            crest = min(teeth, key=lambda f: f.center().Y)
            self.assertAlmostEqual(crest.center().Y, 37 - 2.50)
            self.assertAlmostEqual(min(f.center().Y for f in grooves), 37 - 2.60)
            edges = sorted(crest.edges(), key=lambda e: e.length)[-2:]
            self.assertAlmostEqual(sum(e.length for e in edges) / 2, 25.3, delta=.1)
            self.assertAlmostEqual(edges[0].distance_to(edges[1]), 1.64, delta=.005)
            direction = edges[0].tangent_at()
            self.assertAlmostEqual(side * direction.Z / direction.X, .58918, places=4)
            self.assertAlmostEqual(min(side * v.X for v in crest.vertices()), 19.2)
            for tooth in teeth:
                normal = tooth.normal_at()
                groove, = [g for g in grooves if normal.dot(g.normal_at()) < -.999999]
                self.assertAlmostEqual((groove.center() - tooth.center()).dot(normal),
                                       .10, places=6)

    def test_seated_flats_and_two_axis_alignment(self):
        front, rear = self.halves['front'], self.halves['rear']
        for half in (front, rear):
            self.assertTrue(half.is_valid)
            self.assertEqual(len(half.solids()), 1)
            self.assertTrue(any(f.area > 100 and abs(f.center().Y - 37) < 1e-6
                                and abs(f.normal_at().Y) > .999999 for f in half.faces()))
        self.assertFalse(front.intersect(rear))
        for shift in ((.25, 0, 0), (-.25, 0, 0), (0, 0, .25), (0, 0, -.25)):
            with self.subTest(shift=shift):
                self.assertTrue(front.intersect(rear.translate(shift)))

    def test_top_recess_is_perpendicular_to_its_opening(self):
        seam = split_plane()
        tool = dict(connector_tools(seam))['top']
        floor, mouth = sorted(
            (face for face in tool.faces() if len(face.edges()) == 6),
            key=lambda face: face.center().Z,
        )
        sweep = floor.center() - mouth.center()
        self.assertAlmostEqual(sweep.length, 12.8, places=6)
        self.assertAlmostEqual(sweep.cross(mouth.normal_at()).length, 0.0, places=6)

    def test_each_half_has_only_the_top_and_two_equal_cavity_recesses(self):
        master = self.master
        seam = split_plane()
        self.assertAlmostEqual(seam.origin.Y, 37.0)
        self.assertAlmostEqual(abs(seam.z_dir.Y), 1.0)
        uncut = split_shoulders(master)
        tools = dict(connector_tools(seam))
        for name, tool in tools.items():
            if name.startswith('cavity-'):
                engaged_volume = sum(s.volume for s in master.intersect(tool).solids())
                self.assertAlmostEqual(engaged_volume, tool.volume, delta=0.01, msg=name)

        for bare, (name, finished) in zip(uncut, self.halves.items(), strict=True):
            with self.subTest(half=name):
                rounded = dict(connector_tools(seam, rim_radius=1.0))
                nominal_volume = sum(sum(s.volume for s in bare.intersect(tool).solids())
                                     for tool in tools.values())
                rounded_volume = sum(sum(s.volume for s in bare.intersect(tool).solids())
                                     for tool in rounded.values())
                self.assertGreater(rounded_volume, nominal_volume)
                self.assertAlmostEqual(bare.volume - finished.volume, rounded_volume, delta=0.05)
                removed = bare.cut(finished)
                self.assertEqual(len(removed if isinstance(removed, list) else removed.solids()), 3)

    def test_recess_rounds_match_side_corners_and_leave_sharp_floors(self):
        plane = split_plane()
        nominal = dict(connector_tools(plane))
        rounded = dict(connector_tools(plane, rim_radius=1.0))
        outward = {'top': Vector(0, 0, 1), 'cavity-negative-x': Vector(1, 0, 0),
                   'cavity-positive-x': Vector(-1, 0, 0)}
        for name, original in nominal.items():
            with self.subTest(recess=name):
                tool = rounded[name]
                mouth = max(original.faces(), key=lambda face: face.normal_at().dot(outward[name]))
                normal = mouth.normal_at()
                caps = [face for face in tool.faces()
                        if face.geom_type == GeomType.PLANE and abs(face.normal_at().dot(normal)) > 0.999]
                opening, floor = sorted(caps, key=lambda face: face.center().dot(normal), reverse=True)
                self.assertAlmostEqual((opening.center() - floor.center()).dot(normal),
                                       12.8 if name == "top" else 6.8, places=5)
                self.assertGreater(opening.area, floor.area)
                blends = [face for face in tool.faces() if face.geom_type == GeomType.CYLINDER]
                # Six side corners and six mouth edges. The floor remains sharp.
                self.assertEqual(len(blends), 12)
                for blend in blends:
                    self.assertAlmostEqual(blend.radius, 1.0, places=5)
