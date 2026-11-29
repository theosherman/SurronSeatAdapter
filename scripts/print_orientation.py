"""Place a mesh on its print plane with the smallest square XY envelope."""
import numpy as np
from scipy.spatial import ConvexHull


def square_bed_rotation(points):
    hull = points[ConvexHull(points).vertices]
    edges = np.roll(hull, -1, axis=0) - hull
    quarter_turn = np.pi / 2
    angles = np.unique(np.r_[0, np.arctan2(edges[:, 1], edges[:, 0]) % quarter_turn,
                             quarter_turn])

    def axes(angle):
        cos, sin = np.cos(angle), np.sin(angle)
        return np.array([[cos, -sin], [sin, cos]])

    candidates = list(angles)
    # Between edge alignments each span has fixed support vertices and is
    # concave in the rotation angle. The larger span can attain a minimum
    # only at an interval endpoint or where the two spans cross.
    for start, end in zip(angles[:-1], angles[1:]):
        projected = hull @ axes((start + end) / 2)
        spans = hull[projected.argmax(axis=0)] - hull[projected.argmin(axis=0)]
        (dx, dy), (ex, ey) = spans
        crossing = np.arctan2(ey - dx, dy + ex) % np.pi
        if start < crossing < end:
            candidates.append(crossing)

    best = min(candidates, key=lambda angle: np.ptp(hull @ axes(angle), axis=0).max())
    return axes(best)


def orient_for_print(vertices, outward_normal, plane_offset, bed_size):
    down = np.asarray(outward_normal)
    up = -down / np.linalg.norm(down)
    length = np.array([0., 1., 0.])
    across = np.cross(length, up)
    rotation = np.column_stack((across, length, up))
    aligned = vertices @ rotation
    if abs(aligned[:, 2].min() + plane_offset) > .001:
        raise ValueError('Mesh does not rest on the intended print plane')
    yaw = square_bed_rotation(aligned[:, :2])
    rotation[:, :2] = rotation[:, :2] @ yaw
    xy = aligned[:, :2] @ yaw
    low, high = xy.min(axis=0), xy.max(axis=0)
    if (high - low).max() > bed_size:
        raise ValueError(f'Footprint {high - low} mm exceeds the {bed_size} mm square bed')
    return rotation, np.r_[-(low + high) / 2, -aligned[:, 2].min()]
