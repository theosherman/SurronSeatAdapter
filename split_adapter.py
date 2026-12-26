"""Export the two-piece printing child from the completed master STEP."""
from argparse import ArgumentParser
from math import hypot
from pathlib import Path

from build123d import Axis, Face, GeomType, Keep, Plane, Solid, Vector, Wire, export_step, import_step

from adapter_profiles import SKETCHES
from coordinates import ADAPTER_TRANSLATION_MM
from export_mesh import export_stl_mm
from measure import volume


SPLIT_Y_MM = 37.0
TOOTH_DEPTH_MM = 2.50
TOOTH_CLEARANCE_MM = 0.10
TOP_POCKET_DEPTH_MM = 12.8
CAVITY_POCKET_DEPTH_MM = 6.8
RECESS_RIM_RADIUS_MM = 1.0


def recess_tool(mouth, direction, rim_radius):
    tool = Solid.extrude(mouth, direction)
    if not rim_radius:
        return tool

    # Create the rim on a flat reference surface so the round can run out
    # naturally where the real cavity wall bends next to the recess.
    direction = Vector(direction)
    normal = mouth.normal_at()
    inward = normal if normal.dot(direction) > 0 else -normal
    frame = Plane(mouth.center(), z_dir=inward)
    local = frame.to_local_coords(tool)
    # Match the key's side corners, including the concave fillets at the waist.
    local = local.fillet(rim_radius, local.edges().filter_by(Axis.Z))
    bounds = local.bounding_box()
    margin = 2 * rim_radius
    stock = Solid.make_box(bounds.size.X + 2 * margin, bounds.size.Y + 2 * margin,
                           bounds.max.Z + margin,
                           Plane((bounds.min.X - margin, bounds.min.Y - margin, 0)))
    pocket = stock.cut(local)
    opening = next(face for face in pocket.faces()
                   if abs(face.center().Z) < 1e-7 and face.inner_wires())
    relieved = pocket.fillet(rim_radius, opening.inner_wires()[0].edges())
    return frame.from_local_coords(stock.cut(relieved))


def butterfly_outline(waist, tip, length):
    """Symmetric outline from half-widths and half-length."""
    return [(-tip, -length), (tip, -length), (waist, 0),
            (tip, length), (-tip, length), (-waist, 0)]


def split_plane():
    return Plane((0, SPLIT_Y_MM, 0), z_dir=(0, 1, 0))


def connector_tools(plane, rim_radius=0):
    seam_y = plane.origin.Y
    sketch = SKETCHES['SeatHangerSketch']
    origin = Vector(sketch['originMm']) + Vector(ADAPTER_TRANSLATION_MM)
    normal = Vector(sketch['normal'])

    def top_z(y):
        return origin.Z - normal.Y / normal.Z * (y - origin.Y)

    top = Face(Wire.make_polygon([
        (x, seam_y+y, top_z(seam_y+y))
        for x, y in butterfly_outline(11.5, 21.5, 20.75)
    ], close=True))
    tools = [('top', recess_tool(top, -TOP_POCKET_DEPTH_MM * normal, rim_radius))]
    for side, name in ((-1, 'cavity-negative-x'), (1, 'cavity-positive-x')):
        # The long central cavity has parallel walls at X = +/-12 mm.
        mouth = Face(Wire.make_polygon([
            (side*12, seam_y+y, 25+z)
            for z, y in butterfly_outline(2.75, 5.5, 15)
        ], close=True))
        tools.append((name, recess_tool(mouth, (side*CAVITY_POCKET_DEPTH_MM, 0, 0), rim_radius)))
    return tools


def shoulder_tooth(edge, clearance=0):
    """Loft a slim tooth, or its matching groove, along the right shoulder."""
    origin = edge.center()
    direction = edge.tangent_at()
    rise = direction.Z / direction.X
    base_width, crest_width = 6.55, 1.64
    base_x, crest_x = 16, 19.2
    taper = (base_width - crest_width) / (2 * TOOTH_DEPTH_MM)
    end_slope = (crest_x - base_x) / TOOTH_DEPTH_MM

    def section(depth):
        # Offset the inclined planes by clearance along their own normals.
        half = base_width / 2 - depth * taper + clearance * hypot(1, taper)
        start = base_x + depth * end_slope - clearance * hypot(1, end_slope)
        # Measure the 5.5 mm center offset and width perpendicular to the edge.
        return Wire.make_polygon([
            (x, SPLIT_Y_MM - depth,
             origin.Z + (x - origin.X) * rise + (5.5 + offset) * hypot(1, rise))
            for x, offset in ((start, -half), (51, -half), (51, half), (start, half))
        ])

    return Solid.make_loft([section(0), section(TOOTH_DEPTH_MM + clearance)], ruled=True)


def split_shoulders(master):
    """Partition at the nominal tooth surfaces before relieving the front grooves."""
    edge, = (e for e in master.intersect(split_plane()).edges()
             if e.geom_type == GeomType.LINE and e.bounding_box().min.X > 0
             and e.bounding_box().size.X > 20)
    tooth = shoulder_tooth(edge)
    stock = Solid.make_box(300, 330, 300, Plane((-150, SPLIT_Y_MM, -150)))
    tool = stock.fuse(tooth, tooth.mirror(Plane.YZ))
    halves = sorted(master.split(tool.shell(), keep=Keep.ALL).solids(),
                    key=lambda solid: solid.center().Y)
    master_volume = volume(master)
    partition_error = abs(sum(volume(half) for half in halves) - master_volume)
    # Splitting the saved, faceted wheel imprint can change the measured
    # volume slightly. Use the same 2 ppm limit as the STEP round-trip check.
    if (len(halves) != 2 or not all(half.is_valid for half in halves)
            or partition_error > max(0.1, master_volume * 2e-6)):
        raise ValueError('Split did not partition the master into two solids')
    front, rear = halves
    groove = shoulder_tooth(edge, TOOTH_CLEARANCE_MM)
    return front.cut(groove, groove.mirror(Plane.YZ)), rear


def build_split(master):
    halves = split_shoulders(master)
    tools = connector_tools(split_plane(), rim_radius=RECESS_RIM_RADIUS_MM)
    for name, half in zip(('front', 'rear'), halves):
        for connector_name, tool in tools:
            cut = half.cut(tool)
            if not cut.is_valid or len(cut.solids()) != 1 or half.volume - cut.volume < 0.01:
                raise ValueError(f"{name}: invalid or missing {connector_name} connector recess")
            half = cut
        yield name, half.clean()


def export_split(output, master, *, stl=False):
    for name, half in list(build_split(master)):
        step = output / f'adapter-body-split-{name}.step'
        if not export_step(half, step):
            raise ValueError(f'STEP export failed: {step}')
        exported = import_step(step)
        if not exported.is_valid or len(exported.solids()) != 1:
            raise ValueError(f'Invalid exported solid: {step}')
        if stl:
            export_stl_mm(half, step.with_suffix('.stl'))
        print(f'{name}: {exported.bounding_box().size}', flush=True)
        yield step, exported


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--stl', action='store_true', help='Also export the printable STLs')
    args = parser.parse_args()
    export_dir = Path(__file__).resolve().parent / 'exports'
    list(export_split(export_dir, import_step(export_dir / 'adapter-body.step'), stl=args.stl))


if __name__ == '__main__':
    main()
