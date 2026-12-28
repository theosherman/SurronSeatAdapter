"""Validate the printable exports and package them with orthographic PNGs."""
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image
from build123d import GeomType, import_step

from scripts.print_orientation import orient_for_print
from scripts.support_3mf import (
    FRONT_LIP_START_Y, latch_support, split_support_strip, support_regions,
    validate_dovetail, write_3mf, write_split_3mf,
)
from scripts.validate_mesh import inspect_stl

PARTS = (
    'adapter-body', 'adapter-body-split-front', 'adapter-body-split-rear',
    'butterfly-key-top', 'butterfly-key-cavity', 'latch',
)
ADAPTER_BEDS = {
    'adapter-body': 420,
    'adapter-body-split-front': 256,
    'adapter-body-split-rear': 256,
}
VIEWS = (
    ('front-oblique', (1, -1, .85)),
    ('rear-oblique', (-.8, 1, .9)),
    ('underside', (1, -.45, -1.2)),
)
STL_TRIANGLE = np.dtype([
    ('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)), ('attribute', '<u2'),
])


def render(mesh, direction):
    """Rasterize visible triangles with an orthographic camera and depth buffer."""
    width, height = 1000, 650
    eye = np.array(direction, dtype=float)
    eye /= np.linalg.norm(eye)
    right = np.cross((0, 0, 1), eye)
    right /= np.linalg.norm(right)
    up = np.cross(eye, right)
    projected = mesh @ np.column_stack((right, up, eye))
    low = projected[:, :, :2].min(axis=(0, 1))
    high = projected[:, :, :2].max(axis=(0, 1))
    scale = min((width - 85) / (high[0] - low[0]), (height - 85) / (high[1] - low[1]))
    xy = (projected[:, :, :2] - (low + high) / 2) * (scale, -scale) + (width / 2, height / 2)

    normals = np.cross(mesh[:, 1] - mesh[:, 0], mesh[:, 2] - mesh[:, 0])
    visible = normals @ eye > 0
    normals = normals[visible]
    xy = xy[visible]
    z = projected[visible, :, 2]
    light = eye + .8 * up - .45 * right
    light /= np.linalg.norm(light)
    shade = .4 + .6 * np.maximum(0, (normals @ light) / np.linalg.norm(normals, axis=1))
    colors = (shade[:, None] * (66, 158, 166)).astype(np.uint8)

    rgb = np.full((height, width, 3), (246, 249, 252), dtype=np.uint8)
    depth = np.full((height, width), -np.inf)
    bounds_min = np.ceil(xy.min(axis=1) - .5).astype(int)
    bounds_max = np.floor(xy.max(axis=1) - .5).astype(int)
    drawable = np.flatnonzero(np.all(bounds_min <= bounds_max, axis=1))
    for i in drawable:
        xmin, ymin = bounds_min[i]
        xmax, ymax = bounds_max[i]
        region = np.s_[ymin:ymax + 1, xmin:xmax + 1]
        (ax, ay), (bx, by), (cx, cy) = xy[i]
        denominator = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        yy, xx = np.ogrid[ymin:ymax + 1, xmin:xmax + 1]
        x, y = xx + .5 - cx, yy + .5 - cy
        a = ((by - cy) * x + (cx - bx) * y) / denominator
        b = ((cy - ay) * x + (ax - cx) * y) / denominator
        c = 1 - a - b
        distance = a * z[i, 0] + b * z[i, 1] + c * z[i, 2]
        covered = (a >= 0) & (b >= 0) & (c >= 0) & (distance > depth[region])
        depth[region][covered] = distance[covered]
        rgb[region][covered] = colors[i]
    png = BytesIO()
    Image.fromarray(rgb).save(png, format='PNG')
    return png.getvalue()


def oriented_stl(stl, solid, triangles, bed_size):
    # The historical Bambu project prints on the right-hand rear plane.
    # On the split front, the largest coplanar patch is the screen side.
    face = max(
        (face for face in solid.faces()
         if face.geom_type == GeomType.PLANE
         and (normal := face.normal_at()).X > .85
         and abs(normal.Y) < 1e-8 and .4 < normal.Z < .5),
        key=lambda face: face.area,
    )
    normal = face.normal_at()
    rotation, translation = orient_for_print(
        triangles['vertices'].reshape(-1, 3), tuple(normal),
        face.center().dot(normal), bed_size,
    )
    triangles['vertices'] = triangles['vertices'] @ rotation + translation
    triangles['normal'] = triangles['normal'] @ rotation
    width, depth, height = np.ptp(triangles['vertices'], axis=(0, 1))
    print(f'{stl.name}: {width:.2f} × {depth:.2f} mm on a {bed_size} mm bed, '
          f'{height:.2f} mm tall', flush=True)
    with stl.open('rb') as source:
        return source.read(84) + triangles.tobytes(), rotation, translation


def latch_on_side(solid, mesh):
    """Rest the broad tapered right side on the bed, leaving the hook in profile."""
    side = max((face for face in solid.faces()
                if face.geom_type == GeomType.PLANE and face.normal_at().X > .9),
               key=lambda face: face.area)
    up = -np.array(tuple(side.normal_at()))
    across = np.cross((0, 0, 1), up)
    across /= np.linalg.norm(across)
    placed = mesh @ np.column_stack((across, np.cross(up, across), up))
    low, high = placed.min(axis=(0, 1)), placed.max(axis=(0, 1))
    if abs(low[2] + side.center().dot(side.normal_at())) > .001:
        raise ValueError('Latch side is not on the print plane')
    return placed - np.r_[(low[:2] + high[:2]) / 2, low[2]]


def main():
    exports = Path(__file__).resolve().parents[2] / 'exports'
    output = exports / 'SurronSeatAdapter.zip'
    staging = output.with_suffix('.zip.tmp')
    meshes, paints = {}, {}
    try:
        with ZipFile(staging, 'w', ZIP_DEFLATED) as release:
            for part in PARTS:
                stl = exports / f'{part}.stl'
                step = exports / f'{part}.step'
                mesh_check = inspect_stl(stl)
                if not mesh_check['valid'] or mesh_check['solids'] != 1:
                    raise ValueError(f'{stl} must be one closed solid: {mesh_check}')
                solid = import_step(step)
                if not solid.is_valid or len(solid.solids()) != 1:
                    raise ValueError(f'{step} must be one valid solid')
                triangles = np.fromfile(stl, offset=84, dtype=STL_TRIANGLE)
                mesh = triangles['vertices'].astype(float)
                if part in ADAPTER_BEDS:
                    bed_size = ADAPTER_BEDS[part]
                    data, rotation, translation = oriented_stl(stl, solid, triangles, bed_size)
                    release.writestr(stl.name, data)
                    if part == 'adapter-body-split-front':
                        mesh = split_support_strip(mesh, mesh[:, :, 1], FRONT_LIP_START_Y)
                    else:
                        mesh = split_support_strip(mesh, triangles['vertices'][:, :, 2].astype(float))
                    regions = support_regions(mesh, part)
                    if 'dovetail' in regions:
                        validate_dovetail(mesh, regions['dovetail'])
                    area = np.linalg.norm(np.cross(mesh[:, 1] - mesh[:, 0],
                                                   mesh[:, 2] - mesh[:, 0]), axis=1) / 2
                    for region, selected in regions.items():
                        painted_area = area[selected].sum()
                        if painted_area < 1:
                            raise ValueError(f'{part} lost its {region} support paint')
                        print(f'{part} {region}: {painted_area:.1f} mm² painted', flush=True)
                    painted = np.logical_or.reduce(tuple(regions.values()))
                    oriented = mesh @ rotation + translation
                    if part == 'adapter-body':
                        full = write_3mf(part, oriented, painted, bed_size)
                        release.writestr('3mf/adapter-body.3mf', full)
                    else:
                        meshes[part] = oriented
                        paints[part] = painted
                else:
                    release.write(stl, stl.name)
                    if part == 'latch':
                        latch, paints[part] = latch_support(mesh)
                        meshes[part] = latch_on_side(solid, latch)
                        release.writestr('3mf/latch.3mf', write_3mf(
                            part, meshes[part], paints[part], 256,
                        ))
                    else:
                        # Weld the flat keys' sub-micron seams as in inspect_stl.
                        meshes[part] = mesh.round(6)
                release.write(step, f'step/{step.name}')
                for name, direction in VIEWS:
                    release.writestr(f'previews/{part}/{name}.png', render(mesh, direction))
                print(f'Packaged {part}', flush=True)
            split = write_split_3mf(meshes, paints)
            release.writestr('3mf/adapter-body-split.3mf', split)
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)
    print(output)


if __name__ == '__main__':
    main()
