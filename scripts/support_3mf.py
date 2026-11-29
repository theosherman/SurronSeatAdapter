"""Write oriented adapter meshes with OrcaSlicer and Bambu Studio support paint."""
from io import BytesIO, StringIO
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

PART_BRIM_MM = 20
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


def support_regions(triangles, part):
    """Select facets by the placed CAD datums, independent of STL yaw and indexing."""
    centers = triangles.mean(axis=1)
    x, y, z = centers.T
    normals = np.cross(triangles[:, 1] - triangles[:, 0],
                       triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(normals, axis=1)

    regions = {}
    # In the print position this placed-model direction points toward the bed.
    down = np.array([.891851, 0., .452329])
    if part != 'adapter-body-split-rear':
        holes = [('front', 23., -76.422, 42.231, (0., -.263, .965))]
    else:
        holes = []
    if part != 'adapter-body-split-front':
        holes.append(('rear', 14.5, 179.494, 78.620, (0., -.199368, .979925)))
        # The AirTag floor faces down in the print position.
        regions['AirTag'] = (
            (abs(x) < 15.3) & (90 < y) & (y < 139)
            & (abs(z - (58.23 + .20345 * (y - 109.39))) < .02)
            & (normals @ (0., -.199368, .979925) > .999 * lengths)
        )
        # The rounded lip at the entrance to the two rear seat notches.
        regions['rear notch lip'] = (
            (abs(x) > 14.45) & (abs(x) < 42) & (224.25 < y) & (y < 225.51)
            & (93.5 < z) & (z < 95.1) & (normals @ down > .28 * lengths)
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
        SubElement(obj, 'part', id='1', subtype='normal_part')
        archive.writestr('Metadata/model_settings.config', tostring(config, encoding='utf-8'))
    return output.getvalue()
