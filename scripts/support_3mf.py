"""Write oriented adapter meshes with OrcaSlicer and Bambu Studio support paint."""
from io import BytesIO, StringIO
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

PART_BRIM_MM = 10
FRONT_LIP_START_Y = 26.0
TREE_BRIM_MM = 6
OBJECT_SETTINGS = {
    'enable_support': '1',
    'support_type': 'tree(auto)',
    'support_style': 'tree_hybrid',
    'brim_type': 'outer_only',
    'brim_width': str(PART_BRIM_MM),
    'tree_support_auto_brim': '0',
    'tree_support_brim_width': str(TREE_BRIM_MM),
}

CONTENT_TYPES = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '<Default Extension="config" ContentType="application/xml"/>'
    '</Types>'
)
RELATIONSHIPS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    '</Relationships>'
)


def split_support_strip(triangles, height, boundary=1.5):
    """Cut the mesh at one layer boundary, sharing cuts across adjacent facets."""
    below = height < boundary
    crossing = below.any(axis=1) & ~below.all(axis=1)
    pieces = [triangles[~crossing]]
    # Rotate each crossing triangle so A is alone on its side of the cut.
    for triangle, levels, low in zip(triangles[crossing], height[crossing], below[crossing]):
        first = np.flatnonzero(low == (low.sum() == 1))[0]
        a, b, c = np.roll(triangle, -first, axis=0)
        ha, hb, hc = np.roll(levels, -first)

        def cut(point, level):
            # Always interpolate from the low end for identical shared vertices.
            if ha < level:
                return a + (point - a) * ((boundary - ha) / (level - ha))
            return point + (a - point) * ((boundary - level) / (ha - level))

        ab, ac = cut(b, hb), cut(c, hc)
        pieces.append([[a, ab, ac], [ab, b, c], [ab, c, ac]])
    return np.concatenate(pieces)


def latch_3mf(triangles, bed_size):
    """Print on the right cheek and enforce the high dovetail entrance."""
    from scripts.print_orientation import orient_for_print

    rotation, translation = orient_for_print(
        triangles.reshape(-1, 3), (1, 0, 0), 55, bed_size,
    )
    # The 9 mm sloping wall runs from X=-10.115 to -14.619.
    # Its outer 3 mm spans 1.5 mm along X.
    mesh = split_support_strip(triangles, -triangles[:, :, 0], boundary=11.615)
    x = mesh[:, :, 0].mean(axis=1)
    normals = np.cross(mesh[:, 1] - mesh[:, 0], mesh[:, 2] - mesh[:, 0])
    painted = (
        (-11.615 < x) & (x < -10.1)
        & (normals @ np.array([.866, .255, -.430]) > .999 * np.linalg.norm(normals, axis=1))
    )
    if not painted.any():
        raise ValueError('Latch lost its dovetail entrance support paint')
    return write_3mf('latch', mesh @ rotation + translation, painted, bed_size)


def support_regions(triangles, part):
    """Select facets by the placed CAD datums, independent of STL yaw and indexing."""
    centers = triangles.mean(axis=1)
    x, y, z = centers.T
    normals = np.cross(triangles[:, 1] - triangles[:, 0],
                       triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(normals, axis=1)

    def facing(direction):
        return normals @ (direction / np.linalg.norm(direction)) > .999 * lengths

    # In the print position this placed-model direction points toward the bed.
    down = np.array([.891851, 0., .452329])
    regions = {}
    if part != 'adapter-body-split-rear':
        # The negative-X aperture wall is the high side when the right print
        # face is on the bed. The inner wall faces +X.
        regions['screen'] = (
            (abs(x + 43) < .01) & (y > -189) & (y < -101) & facing((1, 0, 0))
        )
    # Wrap the low outer edge of the shoulder. The heel starts about 8.5 mm
    # above the bed, so paint only the first 5 mm of its buildup.
    print_height = 78.696 - centers @ down
    regions['shoulder'] = (
        (45.5 < x) & (x < 51.1) & (-12 < y) & (y < 69)
        & (38 < z) & (z < 58) & (print_height < 13.5)
    )
    if part != 'adapter-body-split-front':
        # The outer side turns inward at Y=126. Follow both side faces
        # from the bed up to the 1.5 mm mesh cut, including the rounded bend.
        regions['rear side lip'] = (
            (x > 54.9) & (109.75 < y) & (y < 140) & (print_height < 1.5)
            & (normals[:, 0] > .5 * lengths) & (abs(normals[:, 2]) < .001 * lengths)
        )
    if part in ('adapter-body-split-front', 'adapter-body-split-rear'):
        # Follow the high cavity key's 1 mm lower round as the slot
        # widens away from the seam. Stop short of the front inside turn.
        slope = 2.75 / 15
        lip_z = 20.25 - slope * abs(y - 37) - np.hypot(1, slope)
        start, end = (FRONT_LIP_START_Y, 37) if part == 'adapter-body-split-front' else (37, 52)
        regions['cavity key lower lip'] = (
            (-13 < x) & (x < -12) & (start < y) & (y < end)
            & (abs(z - lip_z) < 1.1) & (normals[:, 0] > 0) & (normals[:, 2] > 0)
        )
    if part != 'adapter-body-split-front':
        # Broad paint on both stretches of the bed-facing dovetail flank.
        regions['dovetail'] = (
            (x > 9.9) & (x < 15) & (y > 147) & (z < 100)
            & facing((.866, -.255, .430))
        )

    if part != 'adapter-body-split-rear':
        holes = [('front', 23., -76.422, 42.231, (0., -.263, .965))]
    else:
        holes = []
    if part != 'adapter-body-split-front':
        holes.append(('rear', 14.5, 179.494, 78.620, (0., -.199368, .979925)))
        # At the opening, the negative-X walls of the round pocket and
        # rectangle face down into the recess. Paint their lips only.
        floor_z = 58.23 + .20345 * (y - 109.39)
        depth = (z - floor_z) * .979925
        lip = (
            (6.5 < depth) & (depth < 9.5)
            & (normals[:, 0] > .18 * lengths) & (normals @ down > .35 * lengths)
        )
        regions['AirTag arc lip'] = lip & (-17.3 < x) & (x < -4) & (86.4 < y) & (y < 119.5)
        regions['AirTag rectangle lip'] = (
            lip & (-6.1 < x) & (x < -4.4) & (119.5 < y) & (y < 139.4)
        )
        # Wrap 5 mm to either side of the leading notch lip and around
        # its adjacent surfaces.
        notch_z = 93.73 + .286 * (y - 224.75)
        regions['rear notch lip'] = (
            (13.45 < abs(x)) & (abs(x) < 42) & (abs(y - 224.75) < 5)
            & (abs(z - notch_z) < 5) & (normals @ down > .05 * lengths)
        )

    for end, offset, center_y, center_z, axis in holes:
        axis = np.asarray(axis)
        axis /= np.linalg.norm(axis)
        # Paint the crown of each 7 mm through bore in the print frame.
        # The larger screwdriver access recess stays on automatic supports.
        for side in (-1, 1):
            delta = centers - (side * offset, center_y, center_z)
            axial = delta @ axis
            radius = np.linalg.norm(delta - axial[:, None] * axis, axis=1)
            regions[f'{end} screw {side:+d} crown'] = (
                (radius > 3.46) & (radius < 3.54) & (axial > -.8) & (axial < 3.4)
                & (normals @ down > .87 * lengths)
            )
    return regions


def plate_offset(triangles, bed_size):
    """Shift the centered mesh only as far as its part brim needs."""
    points = triangles.reshape(-1, 3)
    low, high = points[:, :2].min(axis=0), points[:, :2].max(axis=0)
    # First layer at the saved adapter profile's 0.28 mm height.
    bottom = points[points[:, 2] <= .28, :2]
    low = np.minimum(low, bottom.min(axis=0) - PART_BRIM_MM)
    high = np.maximum(high, bottom.max(axis=0) + PART_BRIM_MM)
    # Reserve 1 mm for the brim gap and first-layer tolerances.
    if np.any(high - low + 2 > bed_size):
        raise ValueError(f'Adapter and part brim exceed the {bed_size} mm bed')
    return np.clip(bed_size / 2, 1 - low, bed_size - high - 1)


def write_3mf(name, triangles, painted, bed_size):
    """Package indexed geometry and whole-facet enforcers without slicer presets."""
    vertices, indices = np.unique(triangles.reshape(-1, 3), axis=0, return_inverse=True)
    faces = indices.reshape(-1, 3)
    valid = ((faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2])
             & (faces[:, 2] != faces[:, 0]))
    model = StringIO()
    model.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                '<resources><object id="1" type="model"><mesh><vertices>\n')
    for x, y, z in vertices:
        model.write(f'<vertex x="{x:.9g}" y="{y:.9g}" z="{z:.9g}"/>\n')
    model.write('</vertices><triangles>\n')
    for (a, b, c), enforce in zip(faces[valid], painted[valid], strict=True):
        # 4 encodes an unsplit triangle with enforcer state 1.
        paint = ' paint_supports="4"' if enforce else ''
        model.write(f'<triangle v1="{a}" v2="{b}" v3="{c}"{paint}/>\n')
    bed_x, bed_y = plate_offset(triangles, bed_size)
    model.write('</triangles></mesh></object>'
                f'<object id="2" type="model" name={quoteattr(name)}>'
                '<components><component objectid="1"/></components></object></resources>'
                f'<build><item objectid="2" transform="1 0 0 0 1 0 0 0 1 {bed_x:.9g} {bed_y:.9g} 0"/>'
                '</build></model>')

    output = BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', CONTENT_TYPES)
        archive.writestr('_rels/.rels', RELATIONSHIPS)
        archive.writestr('3D/3dmodel.model', model.getvalue())
        config = Element('config')
        obj = SubElement(config, 'object', id='2')
        for key, value in OBJECT_SETTINGS.items():
            SubElement(obj, 'metadata', key=key, value=value)
        if name != 'adapter-body-split-front':
            # The adapter itself sits below most of the painted dovetail.
            # Allow those supports to start on the model.
            SubElement(obj, 'metadata', key='support_on_build_plate_only', value='0')
        SubElement(obj, 'part', id='1', subtype='normal_part')
        archive.writestr('Metadata/model_settings.config', tostring(config, encoding='utf-8'))
    return output.getvalue()
