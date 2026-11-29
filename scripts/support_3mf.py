"""Write oriented adapter meshes with OrcaSlicer and Bambu Studio support paint."""
from io import BytesIO, StringIO
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

CONTENT_TYPES = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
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
    x, y, z = triangles.mean(axis=1).T
    normals = np.cross(triangles[:, 1] - triangles[:, 0],
                       triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(normals, axis=1)

    def facing(direction):
        return normals @ (direction / np.linalg.norm(direction)) > .999 * lengths

    regions = {}
    if part != 'adapter-body-split-rear':
        # The negative-X aperture wall is the high side when the right print
        # face is on the bed. The inner wall faces +X.
        regions['screen'] = (
            (abs(x + 43) < .01) & (y > -189) & (y < -101) & facing((1, 0, 0))
        )
    # Drafted underside and rear return of the positive-X seat shoulder.
    regions['shoulder'] = (
        (x > 22.4) & (x < 51.1) & (y > -12) & (y < 69)
        & (z > 25) & (z < 58)
        & (facing((.500, .173, -.849)) | facing((.528, .832, .169)))
    )
    if part != 'adapter-body-split-front':
        # Broad paint on both stretches of the bed-facing dovetail flank.
        regions['dovetail'] = (
            (x > 9.9) & (x < 15) & (y > 147) & (z < 100)
            & facing((.866, -.255, .430))
        )
    return regions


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
    center = bed_size / 2
    model.write('</triangles></mesh></object>'
                f'<object id="2" type="model" name={quoteattr(name)}>'
                '<components><component objectid="1"/></components></object></resources>'
                f'<build><item objectid="2" transform="1 0 0 0 1 0 0 0 1 {center:g} {center:g} 0"/>'
                '</build></model>')

    output = BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', CONTENT_TYPES)
        archive.writestr('_rels/.rels', RELATIONSHIPS)
        archive.writestr('3D/3dmodel.model', model.getvalue())
    return output.getvalue()
