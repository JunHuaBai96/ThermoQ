"""Display-only smoothing for TriST figures.

The arrays returned here are for drawing. They are not the trapping criterion.
Intersection arcs, the below-tangent fraction, and boundary_audit stay on the
unsmoothed fields.
"""

from __future__ import annotations

import numpy as np

# Sigma is in units of the original grid spacing. Both alloy sets use these
# values; SMOOTH_NOTES records them. Mask sigma is lighter than the color sigma
# so the window edge rounds without painting the blank exterior.
DISPLAY_FACTOR = 4
DISPLAY_SIGMA_CELLS = 1.0
DISPLAY_MASK_SIGMA_CELLS = 0.8
DOME_FACTOR = 2
DOME_T_FACTOR = 2
DOME_SIGMA_CELLS = 1.0
DOME_SIGMA_T_SLICES = 0.65
RADIAL_FACTOR = 4
RADIAL_SIGMA_T_SAMPLES = 0.45
RADIAL_SIGMA_S_SAMPLES = 1.2
POLYLINE_MAX_DEV_CELLS = 0.35


def cell_size(x_lin, y_lin):
    x_lin = np.asarray(x_lin, dtype=np.float64)
    y_lin = np.asarray(y_lin, dtype=np.float64)
    dx = float(np.median(np.diff(x_lin))) if len(x_lin) > 1 else 1.0
    dy = float(np.median(np.diff(y_lin))) if len(y_lin) > 1 else 1.0
    return 0.5 * (abs(dx) + abs(dy))


def _fine_axis(values, factor):
    values = np.asarray(values, dtype=np.float64)
    n = (len(values) - 1) * int(factor) + 1
    return np.linspace(float(values[0]), float(values[-1]), n)


def _nan_gaussian(values, sigma):
    """Normalize the kernel on finite samples. Low-support cells stay NaN."""
    from scipy.ndimage import gaussian_filter

    values = np.asarray(values, dtype=np.float64)
    mask = np.isfinite(values).astype(np.float64)
    filled = np.where(mask > 0.0, values, 0.0)
    num = gaussian_filter(filled, sigma=sigma, mode='constant', cval=0.0)
    den = gaussian_filter(mask, sigma=sigma, mode='constant', cval=0.0)
    out = np.full(values.shape, np.nan, dtype=np.float64)
    ok = den > 0.05
    out[ok] = num[ok] / den[ok]
    return out


def _sample_grid(x_lin, y_lin, z, xf, yf):
    """Bilinear sample. z is shape (ny, nx). Invalid samples are not extrapolated."""
    from scipy.ndimage import map_coordinates

    z = np.asarray(z, dtype=np.float64)
    ny, nx = z.shape
    yy = np.linspace(0.0, ny - 1, len(yf))
    xx = np.linspace(0.0, nx - 1, len(xf))
    YY, XX = np.meshgrid(yy, xx, indexing='ij')
    coords = np.vstack([YY.ravel(), XX.ravel()])
    return map_coordinates(z, coords, order=1, mode='nearest').reshape(YY.shape)


def hull_mask(x_src, y_src, valid, x_dst, y_dst):
    """True where (x_dst, y_dst) lies inside the convex hull of valid nodes."""
    from matplotlib.path import Path
    from scipy.spatial import ConvexHull, QhullError

    valid = np.asarray(valid, dtype=bool)
    yy, xx = np.where(valid)
    shape = (len(y_dst), len(x_dst))
    if len(xx) < 3:
        return np.zeros(shape, dtype=bool)
    pts = np.column_stack([
        np.asarray(x_src, dtype=np.float64)[xx],
        np.asarray(y_src, dtype=np.float64)[yy],
    ])
    try:
        hull = ConvexHull(pts)
    except QhullError:
        return np.ones(shape, dtype=bool)
    # Matplotlib Path(..., closed=True) drops the last vertex as a CLOSEPOLY
    # marker. That cuts a diagonal through the hull and blanks valid cells.
    # Keep every vertex and close the ring by repeating the first point.
    ring = pts[hull.vertices]
    path = Path(np.vstack([ring, ring[0]]), closed=False)
    gx, gy = np.meshgrid(
        np.asarray(x_dst, dtype=np.float64),
        np.asarray(y_dst, dtype=np.float64),
        indexing='xy',
    )
    inside = path.contains_points(np.column_stack([gx.ravel(), gy.ravel()]))
    return inside.reshape(gx.shape)


def smooth_scalar_display(
    x_lin, y_lin, z, valid, hull_valid=None,
    factor=DISPLAY_FACTOR, sigma_cells=DISPLAY_SIGMA_CELLS,
    mask_sigma_cells=DISPLAY_MASK_SIGMA_CELLS,
):
    """Upsample, NaN-aware Gaussian, then keep the rounded mask edge.

    `valid` is the support of this panel (already restricted to the C0 side
    when the panel is). `hull_valid` is the measured window. Color may round
    stair pixels by at most one original cell, and stays blank beyond that.
    """
    from scipy.ndimage import binary_dilation, gaussian_filter

    valid = np.asarray(valid, dtype=bool)
    if hull_valid is None:
        hull_valid = valid
    hull_valid = np.asarray(hull_valid, dtype=bool)
    z = np.where(valid, np.asarray(z, dtype=np.float64), np.nan)
    xf = _fine_axis(x_lin, factor)
    yf = _fine_axis(y_lin, factor)
    filled = np.where(np.isfinite(z), z, 0.0)
    mask = np.isfinite(z).astype(np.float64)
    up_v = _sample_grid(x_lin, y_lin, filled, xf, yf)
    up_m = _sample_grid(x_lin, y_lin, mask, xf, yf)
    up = np.full(up_v.shape, np.nan, dtype=np.float64)
    known = up_m >= 0.5
    up[known] = up_v[known] / np.maximum(up_m[known], 1e-6)
    smooth = _nan_gaussian(up, float(sigma_cells) * factor)
    blurred = gaussian_filter(
        known.astype(np.float64), sigma=float(mask_sigma_cells) * factor,
        mode='constant', cval=0.0,
    )
    # The 0.5 contour rounds stair pixels. A one-cell dilation of the data hull
    # is the limit: farther than that stays blank, so the empty exterior is not filled.
    hull = hull_mask(x_lin, y_lin, hull_valid, xf, yf)
    allowed = binary_dilation(hull, iterations=int(factor))
    keep = (blurred >= 0.5) & allowed & np.isfinite(smooth)
    smooth = np.where(keep, smooth, np.nan)
    return xf, yf, smooth


def smooth_rect_display(
    y_axis, x_axis, z, factor=RADIAL_FACTOR,
    sigma_y=RADIAL_SIGMA_T_SAMPLES, sigma_x=RADIAL_SIGMA_S_SAMPLES,
    mask_sigma=0.8,
):
    """Same display smooth on a rectangular (T, s) ray image. No extrapolation."""
    from scipy.ndimage import gaussian_filter, map_coordinates

    z = np.asarray(z, dtype=np.float64)
    ny, nx = z.shape
    yf = _fine_axis(y_axis, factor)
    xf = _fine_axis(x_axis, factor)
    yy = np.linspace(0.0, ny - 1, len(yf))
    xx = np.linspace(0.0, nx - 1, len(xf))
    YY, XX = np.meshgrid(yy, xx, indexing='ij')
    coords = np.vstack([YY.ravel(), XX.ravel()])
    mask = np.isfinite(z).astype(np.float64)
    filled = np.where(mask > 0.0, z, 0.0)
    up_m = map_coordinates(mask, coords, order=1, mode='nearest').reshape(YY.shape)
    up_v = map_coordinates(filled, coords, order=1, mode='nearest').reshape(YY.shape)
    up = np.full(YY.shape, np.nan, dtype=np.float64)
    known = up_m >= 0.5
    up[known] = up_v[known] / np.maximum(up_m[known], 1e-6)
    smooth = _nan_gaussian(up, (float(sigma_y) * factor, float(sigma_x) * factor))
    blurred = gaussian_filter(known.astype(np.float64), sigma=float(mask_sigma) * factor, mode='constant', cval=0.0)
    smooth = np.where((blurred >= 0.5) & np.isfinite(smooth), smooth, np.nan)
    y_out = np.interp(yy, np.arange(ny), np.asarray(y_axis, dtype=np.float64))
    return y_out, xf, smooth


def _segment_distance(points, polyline):
    a = polyline[:-1]
    b = polyline[1:]
    ab = b - a
    lab2 = np.maximum(np.sum(ab * ab, axis=1), 1e-18)
    pa = points[:, None, :] - a[None, :, :]
    t = np.clip(np.sum(pa * ab[None, :, :], axis=2) / lab2, 0.0, 1.0)
    proj = a[None, :, :] + t[:, :, None] * ab[None, :, :]
    return np.linalg.norm(points[:, None, :] - proj, axis=2).min(axis=1)


def display_polyline(seg, cell, c0=None, max_dev_cells=POLYLINE_MAX_DEV_CELLS):
    """Light moving-average of a display polyline. Reject if it leaves the arc."""
    seg = np.asarray(seg, dtype=np.float64)
    if seg.ndim != 2 or seg.shape[0] < 6:
        return seg
    xy = seg[:, :2].copy()
    cell = float(cell) if cell else 1.0

    def _pass(points, radius):
        nxt = points.copy()
        for i in range(radius, len(points) - radius):
            nxt[i] = points[i - radius:i + radius + 1].mean(axis=0)
        nxt[:radius] = xy[:radius]
        nxt[-radius:] = xy[-radius:]
        return nxt

    out = _pass(_pass(xy, 2), 2)
    if float(np.max(_segment_distance(out, xy))) > max_dev_cells * cell:
        out = _pass(xy, 1)
        if float(np.max(_segment_distance(out, xy))) > max_dev_cells * cell:
            return seg
    if c0 is not None:
        c0 = np.asarray(c0, dtype=np.float64)[:2].reshape(1, 2)
        d0 = float(_segment_distance(c0, xy)[0])
        d1 = float(_segment_distance(c0, out)[0])
        if d1 < d0 - 0.1 * cell and d1 < 1.5 * cell:
            return seg
    return out


def smooth_series(values, max_dev):
    """Smooth one finite run at a time. Keep NaN gaps. Reject a large shift."""
    values = np.asarray(values, dtype=np.float64).copy()
    finite = np.isfinite(values)
    if finite.sum() < 6:
        return values
    out = values.copy()
    idx = np.flatnonzero(finite)
    splits = np.where(np.diff(idx) > 1)[0]
    starts = np.r_[idx[0], idx[splits + 1]]
    stops = np.r_[idx[splits], idx[-1]]
    for a, b in zip(starts, stops):
        seg = values[a:b + 1]
        if len(seg) < 6 or not np.all(np.isfinite(seg)):
            continue
        nxt = seg.copy()
        nxt[1:-1] = 0.25 * seg[:-2] + 0.5 * seg[1:-1] + 0.25 * seg[2:]
        nxt[0] = seg[0]
        nxt[-1] = seg[-1]
        if float(np.max(np.abs(nxt - seg))) <= float(max_dev):
            out[a:b + 1] = nxt
    return out


def _signed_area(poly):
    return 0.5 * float(np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - poly[:, 1] * np.roll(poly[:, 0], -1)))


def _resample_closed(poly, n):
    poly = np.asarray(poly, dtype=np.float64)
    if len(poly) < 4:
        return None
    if not np.allclose(poly[0], poly[-1]):
        poly = np.vstack([poly, poly[0]])
    step = np.sqrt(np.sum(np.diff(poly, axis=0) ** 2, axis=1))
    length = np.r_[0.0, np.cumsum(step)]
    if length[-1] < 1e-8:
        return None
    targets = np.linspace(0.0, length[-1], int(n), endpoint=False)
    return np.column_stack([
        np.interp(targets, length, poly[:, 0]),
        np.interp(targets, length, poly[:, 1]),
    ])


def _align_ring(previous, current):
    current = np.asarray(current, dtype=np.float64)
    if _signed_area(previous) * _signed_area(current) < 0.0:
        current = current[::-1].copy()
    k = int(np.argmin(np.sum((current - previous[0]) ** 2, axis=1)))
    return np.roll(current, -k, axis=0)


def _cap_faces(poly, offset):
    """Triangles of one ring, indices into the mesh vertex list."""
    from matplotlib.path import Path
    from scipy.spatial import QhullError
    from scipy.spatial import Delaunay

    if len(poly) < 3 or abs(_signed_area(poly)) < 1e-10:
        return []
    try:
        tri = Delaunay(poly)
    except QhullError:
        return []
    path = Path(np.vstack([poly, poly[0]]), closed=True)
    faces = []
    for a, b, c in tri.simplices:
        center = (poly[a] + poly[b] + poly[c]) / 3.0
        if path.contains_point(center, radius=1e-12):
            faces.append((offset + int(a), offset + int(b), offset + int(c)))
    return faces


def _rings_from_indicator(x_lin, y_lin, indicator, valid, hull_valid, n_ring=72, sigma_cells=DOME_SIGMA_CELLS):
    from skimage.measure import find_contours

    xf, yf, shown = smooth_scalar_display(
        x_lin, y_lin, indicator, valid, hull_valid=hull_valid,
        factor=DISPLAY_FACTOR, sigma_cells=sigma_cells, mask_sigma_cells=DISPLAY_MASK_SIGMA_CELLS,
    )
    # A zero pad closes contours that meet the window edge, so the ring follows
    # that edge instead of jumping across the blank exterior.
    padded = np.pad(np.nan_to_num(shown, nan=0.0), 1, mode='constant', constant_values=0.0)
    raw = find_contours(padded, 0.5)
    rings = []
    for contour in raw:
        if len(contour) < 8:
            continue
        cols = np.clip(contour[:, 1] - 1.0, 0.0, len(xf) - 1)
        rows = np.clip(contour[:, 0] - 1.0, 0.0, len(yf) - 1)
        xs = np.interp(cols, np.arange(len(xf)), xf)
        ys = np.interp(rows, np.arange(len(yf)), yf)
        ring = _resample_closed(np.column_stack([xs, ys]), n_ring)
        if ring is None or abs(_signed_area(ring)) < 1e-6:
            continue
        rings.append(ring)
    return rings


def _loft_chains(levels, n_ring):
    """Loft rings of matching blobs across temperature. `levels` is (T, [rings])."""
    verts = []
    faces = []
    active = []
    max_jump2 = 0.12 ** 2
    for temperature, rings in levels:
        used = set()
        next_active = []
        for chain in active:
            prev = chain['ring']
            centroid = prev.mean(axis=0)
            best_i, best_d = None, None
            for i, ring in enumerate(rings):
                if i in used:
                    continue
                dist = float(np.sum((ring.mean(axis=0) - centroid) ** 2))
                if best_d is None or dist < best_d:
                    best_i, best_d = i, dist
            if best_i is None or best_d > max_jump2:
                faces.extend(_cap_faces(chain['ring'], chain['offset']))
                continue
            ring = _align_ring(prev, rings[best_i])
            used.add(best_i)
            offset = len(verts)
            for x, y in ring:
                verts.append((float(x), float(y), float(temperature)))
            wall = []
            for i in range(n_ring):
                j = (i + 1) % n_ring
                wall.append((chain['offset'] + i, offset + i, chain['offset'] + j))
                wall.append((chain['offset'] + j, offset + i, offset + j))
            faces.extend(wall)
            next_active.append({'ring': ring, 'offset': offset})
        for i, ring in enumerate(rings):
            if i in used:
                continue
            offset = len(verts)
            for x, y in ring:
                verts.append((float(x), float(y), float(temperature)))
            faces.extend(_cap_faces(ring, offset))
            next_active.append({'ring': ring, 'offset': offset})
        active = next_active
    for chain in active:
        faces.extend(_cap_faces(chain['ring'], chain['offset']))
    if len(faces) < 4:
        return None
    arr = np.asarray(verts, dtype=np.float64)
    return {
        'x': arr[:, 0],
        'y': arr[:, 1],
        'z': arr[:, 2],
        'faces': np.asarray(faces, dtype=np.int32),
    }


def dome_mesh(
    x_lin, y_lin, temperatures, inside, valid, hull_valid,
    factor=DOME_FACTOR, t_factor=DOME_T_FACTOR,
    sigma_cells=DOME_SIGMA_CELLS, sigma_t=DOME_SIGMA_T_SLICES,
):
    """Translucent dome wall lofted from the smoothed indicator at each T.

    The contour at each stored temperature comes from that temperature's own
    indicator. Mid-temperatures are display interpolation only. Caps close the
    top and bottom of each blob. This does not replace the stored arcs.
    """
    del factor, sigma_t
    temps = np.asarray(temperatures, dtype=np.float64)
    inside = np.asarray(inside, dtype=np.float64)
    valid = np.asarray(valid, dtype=bool)
    hull_valid = np.asarray(hull_valid, dtype=bool)
    order = np.argsort(temps)
    temps, inside, valid, hull_valid = temps[order], inside[order], valid[order], hull_valid[order]
    if temps.size < 2 or not np.any(inside > 0.5):
        return None
    n_ring = 72
    levels = []
    previous = None
    for i, temperature in enumerate(temps):
        if previous is not None and int(t_factor) >= 2:
            mid_t = 0.5 * (float(previous[0]) + float(temperature))
            mid_in = 0.5 * (previous[1] + inside[i])
            mid_valid = previous[2] & valid[i]
            mid_hull = previous[3] | hull_valid[i]
            levels.append((mid_t, _rings_from_indicator(
                x_lin, y_lin, mid_in, mid_valid, mid_hull, n_ring, sigma_cells=sigma_cells,
            )))
        rings = _rings_from_indicator(
            x_lin, y_lin, inside[i], valid[i], hull_valid[i], n_ring, sigma_cells=sigma_cells,
        )
        levels.append((float(temperature), rings))
        previous = (float(temperature), inside[i], valid[i], hull_valid[i])
    return _loft_chains(levels, n_ring)
