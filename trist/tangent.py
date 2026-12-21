"""Liquid-tangent intersection that bounds the trapping dome.

Binary, at a user composition C0 and temperature T:
    the tangent line of G_l at C0 meets G_s at one or two compositions.
Ternary, at a user composition C0:
    the tangent plane of the G_l surface at C0 meets the G_s surface in an arc.

The dome is the set of compositions where G_s lies on or below that tangent,
stacked over temperature. Its boundary is the intersection locus.
Equal Gibbs energies G_s(C0)=G_l(C0) are not this boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.interpolate import CloughTocher2DInterpolator, PchipInterpolator
from scipy.optimize import least_squares

from trist.field import zero_contours


@dataclass
class TangentSlice:
    T: float
    gap: np.ndarray          # G_s - tangent. NaN outside the data.
    inside: np.ndarray       # G_s <= tangent
    valid: np.ndarray
    arcs: list = field(default_factory=list)
    gl_c0: float = np.nan
    slope_x: float = np.nan
    slope_y: float = np.nan
    x0: float = np.nan
    y0: float = np.nan


@dataclass
class TangentDome:
    x0: float
    y0: float
    slices: list
    note: str = ''

    @property
    def temperatures(self):
        return np.asarray([sl.T for sl in self.slices], dtype=np.float64)

    def gap_stack(self):
        return np.stack([sl.gap for sl in self.slices], axis=0)


def _bilinear_value_grad(x_lin, y_lin, z, x0, y0):
    """Value and (d/dx, d/dy) of a regular grid at (x0, y0).

    Returns None if the surrounding cell is incomplete. Does not extrapolate.
    """
    x_lin = np.asarray(x_lin, dtype=np.float64)
    y_lin = np.asarray(y_lin, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    if x0 < x_lin[0] or x0 > x_lin[-1] or y0 < y_lin[0] or y0 > y_lin[-1]:
        return None
    ix = int(np.searchsorted(x_lin, x0) - 1)
    iy = int(np.searchsorted(y_lin, y0) - 1)
    ix = min(max(ix, 0), len(x_lin) - 2)
    iy = min(max(iy, 0), len(y_lin) - 2)
    x1, x2 = float(x_lin[ix]), float(x_lin[ix + 1])
    y1, y2 = float(y_lin[iy]), float(y_lin[iy + 1])
    if x2 == x1 or y2 == y1:
        return None
    z00, z01 = z[iy, ix], z[iy, ix + 1]
    z10, z11 = z[iy + 1, ix], z[iy + 1, ix + 1]
    if not np.all(np.isfinite([z00, z01, z10, z11])):
        return None
    tx = (x0 - x1) / (x2 - x1)
    ty = (y0 - y1) / (y2 - y1)
    along_y0 = z00 * (1.0 - tx) + z01 * tx
    along_y1 = z10 * (1.0 - tx) + z11 * tx
    val = along_y0 * (1.0 - ty) + along_y1 * ty
    dzdx = ((z01 - z00) * (1.0 - ty) + (z11 - z10) * ty) / (x2 - x1)
    dzdy = ((z10 - z00) * (1.0 - tx) + (z11 - z01) * tx) / (y2 - y1)
    return float(val), float(dzdx), float(dzdy)


def tangent_dome(grid_field, x0, y0, compute_arcs=True):
    """Intersection of the liquid tangent plane at (x0, y0) with G_s, at each T."""
    x0 = float(x0)
    y0 = float(y0)
    if x0 < 0 or y0 < 0 or x0 + y0 > 1.0 + 1e-8:
        raise ValueError(f'C0=({x0}, {y0}) is outside the ternary simplex.')
    xx, yy = np.meshgrid(grid_field.x_lin, grid_field.y_lin)
    slices = []
    for iso in grid_field.isotherms:
        sampled = _bilinear_value_grad(grid_field.x_lin, grid_field.y_lin, iso.gl, x0, y0)
        if sampled is None:
            continue
        gl0, sx, sy = sampled
        tau = gl0 + sx * (xx - x0) + sy * (yy - y0)
        gap = np.where(iso.valid, iso.gs - tau, np.nan)
        inside = iso.valid & np.isfinite(gap) & (gap <= 0.0)
        arcs = zero_contours(grid_field.x_lin, grid_field.y_lin, gap) if compute_arcs else []
        slices.append(TangentSlice(
            T=iso.T, gap=gap, inside=inside, valid=iso.valid & np.isfinite(gap),
            arcs=arcs, gl_c0=gl0, slope_x=sx, slope_y=sy, x0=x0, y0=y0,
        ))
    if len(slices) < 2:
        raise ValueError(
            f'C0=({x0:.4f}, {y0:.4f}) is outside the Gibbs hull at too many temperatures.'
        )
    return TangentDome(
        x0=x0, y0=y0, slices=slices,
        note=(
            f'Liquid tangent plane at x({grid_field.solute_x})={x0:.4f}, '
            f'x({grid_field.solute_y})={y0:.4f}. '
            'Region = {{G_s <= tangent}}. Boundary = intersection arc.'
        ),
    )


def suggest_c0(grid_field, n_side=6):
    """Pick a window composition whose tangent dome is only partly filled at some T."""
    xs = np.linspace(float(grid_field.x_lin[0]), float(grid_field.x_lin[-1]), n_side + 2)[1:-1]
    ys = np.linspace(float(grid_field.y_lin[0]), float(grid_field.y_lin[-1]), n_side + 2)[1:-1]
    best = None
    best_score = -1
    for x0 in xs:
        for y0 in ys:
            if x0 + y0 > 1.0:
                continue
            try:
                dome = tangent_dome(grid_field, float(x0), float(y0), compute_arcs=False)
            except ValueError:
                continue
            fracs = []
            for sl in dome.slices:
                n = int(sl.valid.sum())
                fracs.append(0.0 if n == 0 else float(sl.inside.sum()) / n)
            partial = sum(1 for f in fracs if 0.05 < f < 0.95)
            opened = sum(1 for f in fracs if f > 0.02)
            score = partial * 10 + opened
            if score > best_score:
                best_score = score
                best = (float(x0), float(y0))
    if best is None:
        raise ValueError('No composition in the window has a liquid tangent inside the Gibbs hull.')
    return best


def _unique_sorted(values, tol=1e-4):
    out = []
    for value in sorted(float(v) for v in values):
        if not out or abs(value - out[-1]) > tol:
            out.append(value)
    return out


def clip_intervals_left_of_t0(intervals, t0_roots):
    """Keep only the part of each interval on the solvent side of the T0 composition.

    T0 is the composition where G_s = G_l. The dome does not cross it.
    With no in-window root, the measured interval is already on that side
    or the crossing has left the window; nothing is invented past the data.
    """
    if not t0_roots:
        return [(float(a), float(b)) for a, b in intervals]
    cap = float(min(t0_roots))
    clipped = []
    for a, b in intervals:
        a, b = float(a), float(b)
        if b <= cap:
            clipped.append((a, b))
        elif a < cap:
            clipped.append((a, cap))
    return clipped


def liquidus_temperature(levels):
    """Temperature where min(G_s - liquid tangent) crosses from below to above.

    That is the liquidus of C0: the liquid tangent at C0 is tangent to G_s.
    `levels` is an iterable of (T, minimum gap). The highest such crossing is kept.
    Temperatures above it are not part of the dome.
    """
    rows = [(float(t), float(gap)) for t, gap in levels if np.isfinite(t) and np.isfinite(gap)]
    rows.sort(key=lambda item: item[0])
    found = None
    for (t0, g0), (t1, g1) in zip(rows, rows[1:]):
        if g0 <= 0.0 < g1 or g0 < 0.0 <= g1:
            denom = g1 - g0
            w = 0.0 if denom == 0.0 else (0.0 - g0) / denom
            w = float(np.clip(w, 0.0, 1.0))
            found = t0 + w * (t1 - t0)
    return found


def _runs_below(grid, gap):
    """Closed composition intervals where gap<=0, and the crossing positions."""
    grid = np.asarray(grid, dtype=np.float64)
    gap = np.asarray(gap, dtype=np.float64)
    finite = np.isfinite(gap)
    roots = []
    for i in range(len(grid) - 1):
        a, b = gap[i], gap[i + 1]
        if not (np.isfinite(a) and np.isfinite(b)):
            continue
        if a == 0.0:
            roots.append(float(grid[i]))
        elif a * b < 0.0:
            w = a / (a - b)
            roots.append(float(grid[i] + w * (grid[i + 1] - grid[i])))
    below = finite & (gap <= 0.0)
    intervals = []
    i = 0
    n = len(grid)
    while i < n:
        if not below[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and below[j + 1]:
            j += 1
        intervals.append((float(grid[i]), float(grid[j])))
        i = j + 1
    return intervals, roots


def binary_common_tangent(grid, gl, gs):
    """Common tangent of G_l and G_s inside the sampled composition window.

    Both contact points have to lie inside the measured interval. Returns None
    when the tangent leaves that interval: the missing contact is not invented.
    The accepted line lies on or below both curves.
    """
    grid = np.asarray(grid, dtype=np.float64)
    gl = np.asarray(gl, dtype=np.float64)
    gs = np.asarray(gs, dtype=np.float64)
    if len(grid) < 8 or not (np.isfinite(gl).all() and np.isfinite(gs).all()):
        return None
    gl_i = PchipInterpolator(grid, gl)
    gs_i = PchipInterpolator(grid, gs)
    dgl = gl_i.derivative()
    dgs = gs_i.derivative()
    lo, hi = float(grid[0]), float(grid[-1])
    span = hi - lo
    if span <= 0.0:
        return None
    char = max(float(np.std(gl)), float(np.std(gs)), 1e-8)
    inset = 0.012 * span
    min_sep = max(0.006, 0.02 * span)
    trials = np.linspace(lo + inset, hi - inset, 30)
    seeds = []
    for cl in trials:
        gcl = float(gl_i(cl))
        dcl = float(dgl(cl))
        for cs in trials:
            if abs(cs - cl) < min_sep:
                continue
            slope = (float(gs_i(cs)) - gcl) / (cs - cl)
            err = abs(dcl - slope) + abs(float(dgs(cs)) - slope)
            seeds.append((err, float(cl), float(cs)))
    seeds.sort(key=lambda item: item[0])
    best = None
    seen = []
    for _err, cl0, cs0 in seeds[:10]:
        def fun(v):
            cl, cs = float(v[0]), float(v[1])
            sep = cs - cl
            if abs(sep) < min_sep:
                return [10.0, 10.0]
            slope = (float(gs_i(cs)) - float(gl_i(cl))) / sep
            scale = char / span
            return [(float(dgl(cl)) - slope) / scale, (float(dgs(cs)) - slope) / scale]

        res = least_squares(fun, [cl0, cs0], bounds=([lo, lo], [hi, hi]), max_nfev=50)
        if float(np.linalg.norm(res.fun)) > 0.015:
            continue
        cl, cs = float(res.x[0]), float(res.x[1])
        if cl <= lo + inset or cl >= hi - inset or cs <= lo + inset or cs >= hi - inset:
            continue
        if abs(cs - cl) < min_sep:
            continue
        key = (round(cl, 3), round(cs, 3))
        if key in seen:
            continue
        seen.append(key)
        slope = (float(gs_i(cs)) - float(gl_i(cl))) / (cs - cl)
        g_l = float(gl_i(cl))
        line = g_l + slope * (grid - cl)
        dip = max(float(np.max(line - gl)), float(np.max(line - gs)))
        if dip > 0.004 * char:
            continue
        rank = (dip, float(np.linalg.norm(res.fun)), -abs(cs - cl))
        if best is None or rank < best[0]:
            best = (rank, {
                'c_liquid': cl,
                'c_solid': cs,
                'slope': float(slope),
                'g_liquid': g_l,
                'g_solid': float(gs_i(cs)),
                'line': line,
            })
    return None if best is None else best[1]


def binary_scan_at_c0(samples_by_t, c0, ngrid=480):
    """samples_by_t: list of (T, x, g_solid, g_liquid) along one binary section.

    G is interpolated by PCHIP through the measured points only.
    """
    c0 = float(c0)
    out = []
    for temperature, x, gs, gl in samples_by_t:
        x = np.asarray(x, dtype=np.float64)
        gs = np.asarray(gs, dtype=np.float64)
        gl = np.asarray(gl, dtype=np.float64)
        order = np.argsort(x)
        x, gs, gl = x[order], gs[order], gl[order]
        _, uniq = np.unique(np.round(x, 8), return_index=True)
        uniq = np.sort(uniq)
        x, gs, gl = x[uniq], gs[uniq], gl[uniq]
        if len(x) < 4 or c0 < x[0] or c0 > x[-1]:
            continue
        grid = np.linspace(float(x[0]), float(x[-1]), int(ngrid))
        gl_i = PchipInterpolator(x, gl)
        gs_i = PchipInterpolator(x, gs)
        slope = float(gl_i.derivative()(c0))
        gl0 = float(gl_i(c0))
        tau = gl0 + slope * (grid - c0)
        gs_g = gs_i(grid)
        gl_g = gl_i(grid)
        gap = gs_g - tau
        intervals, roots = _runs_below(grid, gap)
        _t0_below, t0_roots = _runs_below(grid, gs_g - gl_g)
        t0_roots = _unique_sorted(t0_roots)
        out.append({
            'T': float(temperature),
            'grid': grid,
            'gs': gs_g,
            'gl': gl_g,
            'tau': tau,
            'gap': gap,
            'intervals': intervals,
            'roots': roots,
            'slope': slope,
            'gl0': gl0,
            'c0': c0,
            't0': t0_roots,
            't0_g': [float(np.interp(x, grid, gs_g)) for x in t0_roots],
            'common': binary_common_tangent(grid, gl_g, gs_g),
        })
    if len(out) < 2:
        raise ValueError(f'Binary section does not cover C0={c0}.')
    return out


def binary_edge_samples(df, solute='Li', solvent_partner='Cu', partner_atol=1e-6):
    """Rows of a ternary table with the partner solute at zero: an Al–Li edge if partner is Cu."""
    col_s = f'x({solute})'
    col_p = f'x({solvent_partner})'
    if col_s not in df.columns or col_p not in df.columns:
        raise ValueError(f'Need {col_s} and {col_p}.')
    partner = pd.to_numeric(df[col_p], errors='coerce')
    edge = df.loc[partner.notna() & (partner.abs() <= partner_atol)].copy()
    if edge.empty:
        raise ValueError(f'No rows with {col_p}=0.')
    samples = []
    for temperature, sub in edge.groupby('T (K)', sort=True):
        x = pd.to_numeric(sub[col_s], errors='coerce').to_numpy(dtype=np.float64)
        gs = pd.to_numeric(sub['G_solid (J/mol)'], errors='coerce').to_numpy(dtype=np.float64)
        gl = pd.to_numeric(sub['G_liquid (J/mol)'], errors='coerce').to_numpy(dtype=np.float64)
        ok = np.isfinite(x) & np.isfinite(gs) & np.isfinite(gl)
        if int(ok.sum()) < 4:
            continue
        samples.append((float(temperature), x[ok], gs[ok], gl[ok]))
    return samples


def suggest_binary_c0(samples):
    """A solute fraction that has a two-root cut at some temperature."""
    # Use the middle of the measured solute range as a start, then nearby trials.
    spans = []
    for _t, x, _gs, _gl in samples:
        spans.append((float(np.min(x)), float(np.max(x))))
    lo = max(s[0] for s in spans)
    hi = min(s[1] for s in spans)
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        lo = float(np.min([np.min(x) for _t, x, _gs, _gl in samples]))
        hi = float(np.max([np.max(x) for _t, x, _gs, _gl in samples]))
    trial = np.linspace(lo + 0.15 * (hi - lo), lo + 0.85 * (hi - lo), 7)
    best_c0 = float(trial[0])
    best_score = -1
    for c0 in trial:
        try:
            scan = binary_scan_at_c0(samples, float(c0))
        except ValueError:
            continue
        two = sum(1 for row in scan if len(row['roots']) >= 2)
        any_in = sum(1 for row in scan if row['intervals'])
        score = two * 10 + any_in
        if score > best_score:
            best_score = score
            best_c0 = float(c0)
    return best_c0


def audit_tangent_dome(grid_field, raw, dome, n_per_t=30):
    """Intersection-arc samples must lie on G_s = liquid tangent, within interpolation error."""
    from scipy.interpolate import griddata as gd

    col_x = grid_field.column_x()
    col_y = grid_field.column_y()
    chunks = []
    clear_neg = clear_neg_ok = 0
    clear_pos = clear_pos_ok = 0
    for sl in dome.slices:
        sub = raw[np.isclose(raw['T (K)'].to_numpy(dtype=np.float64), sl.T)]
        if len(sub) < 8:
            continue
        pts = np.column_stack([
            pd.to_numeric(sub[col_x], errors='coerce').to_numpy(dtype=np.float64),
            pd.to_numeric(sub[col_y], errors='coerce').to_numpy(dtype=np.float64),
        ])
        gs = pd.to_numeric(sub['G_solid (J/mol)'], errors='coerce').to_numpy(dtype=np.float64)
        ok = np.isfinite(pts).all(axis=1) & np.isfinite(gs)
        pts, gs = pts[ok], gs[ok]
        if pts.shape[0] < 8 or not sl.arcs:
            continue
        xy = np.vstack(sl.arcs)
        if len(xy) > n_per_t:
            xy = xy[::int(np.ceil(len(xy) / n_per_t))]
        probed = gd(pts, gs, xy, method='linear')
        tau = sl.gl_c0 + sl.slope_x * (xy[:, 0] - sl.x0) + sl.slope_y * (xy[:, 1] - sl.y0)
        err = np.abs(probed - tau)
        err = err[np.isfinite(err)]
        if err.size:
            chunks.append(err)
        tau_pts = sl.gl_c0 + sl.slope_x * (pts[:, 0] - sl.x0) + sl.slope_y * (pts[:, 1] - sl.y0)
        gap_pts = gs - tau_pts
        stride = max(1, len(pts) // 60)
        sample = pts[::stride]
        sample_gap = gap_pts[::stride]
        ix = np.array([int(np.argmin(np.abs(grid_field.x_lin - x))) for x in sample[:, 0]])
        iy = np.array([int(np.argmin(np.abs(grid_field.y_lin - y))) for y in sample[:, 1]])
        scale = float(np.nanpercentile(np.abs(gap_pts), 95)) if np.isfinite(gap_pts).any() else 1.0
        margin = max(50.0, 0.05 * scale)
        for k in range(len(sample)):
            if not sl.valid[iy[k], ix[k]]:
                continue
            if sample_gap[k] < -margin:
                clear_neg += 1
                if sl.inside[iy[k], ix[k]]:
                    clear_neg_ok += 1
            elif sample_gap[k] > margin:
                clear_pos += 1
                if not sl.inside[iy[k], ix[k]]:
                    clear_pos_ok += 1
    if not chunks:
        raise ValueError('No intersection-arc samples to compare with G_s.')
    cat = np.concatenate(chunks)
    report = {
        'n_arc_samples': int(cat.size),
        'median_abs_Gs_minus_tangent': float(np.median(cat)),
        'max_abs_Gs_minus_tangent': float(np.max(cat)),
        'tolerance': 80.0,
        'clear_negative_inside': int(clear_neg_ok),
        'clear_negative': int(clear_neg),
        'clear_positive_outside': int(clear_pos_ok),
        'clear_positive': int(clear_pos),
        'c0_x': dome.x0,
        'c0_y': dome.y0,
    }
    report['ok_arc'] = bool(report['median_abs_Gs_minus_tangent'] <= report['tolerance'])
    neg_frac = 1.0 if clear_neg == 0 else clear_neg_ok / clear_neg
    pos_frac = 1.0 if clear_pos == 0 else clear_pos_ok / clear_pos
    report['ok_sign'] = bool(neg_frac >= 0.9 and pos_frac >= 0.9)
    report['ok'] = bool(report['ok_arc'] and report['ok_sign'])
    return report


def _ct_value_grad(interp, x, y, h):
    """Value and (d/dx, d/dy). None outside the convex hull of the samples."""
    def at(xx, yy):
        val = interp(xx, yy)
        try:
            val = float(np.asarray(val).reshape(-1)[0])
        except (TypeError, IndexError, ValueError):
            return np.nan
        return val

    g0 = at(x, y)
    gx = (at(x + h, y) - at(x - h, y)) / (2.0 * h)
    gy = (at(x, y + h) - at(x, y - h)) / (2.0 * h)
    if not np.all(np.isfinite([g0, gx, gy])):
        return None
    return g0, gx, gy


def common_tangent_plane(x_lin, y_lin, gl, gs, valid, c0=None):
    """One common tangent plane of the solid and liquid surfaces.

    Both contact points stay inside the measured hull. If c0 is given, the
    plane whose tie-line passes closest to c0 is kept. Returns None when no
    supporting plane has both contacts in the window.
    """
    x_lin = np.asarray(x_lin, dtype=np.float64)
    y_lin = np.asarray(y_lin, dtype=np.float64)
    gl = np.asarray(gl, dtype=np.float64)
    gs = np.asarray(gs, dtype=np.float64)
    valid = np.asarray(valid, dtype=bool) & np.isfinite(gl) & np.isfinite(gs)
    yy, xx = np.where(valid)
    if len(xx) < 30:
        return None
    pts = np.column_stack([x_lin[xx], y_lin[yy]])
    try:
        gl_i = CloughTocher2DInterpolator(pts, gl[yy, xx])
        gs_i = CloughTocher2DInterpolator(pts, gs[yy, xx])
    except Exception:
        return None
    char = max(float(np.std(gl[valid])), float(np.std(gs[valid])), 1e-8)
    span = max(float(x_lin[-1] - x_lin[0]), float(y_lin[-1] - y_lin[0]), 1e-3)
    h = max(2.0e-4, 0.02 * min(float(np.diff(x_lin).mean()), float(np.diff(y_lin).mean())))
    # Coarse slopes on the grid, for starting guesses only.
    dgl_dy, dgl_dx = np.gradient(np.where(valid, gl, np.nan), y_lin, x_lin)
    dgs_dy, dgs_dx = np.gradient(np.where(valid, gs, np.nan), y_lin, x_lin)
    step = max(1, int(np.ceil(len(xx) / 80)))
    liquid_idx = np.arange(0, len(xx), step)
    solid_idx = liquid_idx
    seeds = []
    for i in liquid_idx:
        iy, ix = int(yy[i]), int(xx[i])
        if not np.all(np.isfinite([dgl_dx[iy, ix], dgl_dy[iy, ix]])):
            continue
        g_l = np.array([dgl_dx[iy, ix], dgl_dy[iy, ix]])
        best_j = None
        best_d = np.inf
        for j in solid_idx:
            jy, jx = int(yy[j]), int(xx[j])
            if not np.all(np.isfinite([dgs_dx[jy, jx], dgs_dy[jy, jx]])):
                continue
            sep = np.hypot(x_lin[jx] - x_lin[ix], y_lin[jy] - y_lin[iy])
            if sep < 0.02 * span:
                continue
            dist = float(np.hypot(dgs_dx[jy, jx] - g_l[0], dgs_dy[jy, jx] - g_l[1]))
            if dist < best_d:
                best_d = dist
                best_j = j
        if best_j is None:
            continue
        jy, jx = int(yy[best_j]), int(xx[best_j])
        seeds.append((best_d, pts[i], np.array([x_lin[jx], y_lin[jy]])))
    seeds.sort(key=lambda item: item[0])
    xmin, xmax = float(x_lin[0]), float(x_lin[-1])
    ymin, ymax = float(y_lin[0]), float(y_lin[-1])
    target = None if c0 is None else np.asarray(c0, dtype=np.float64)

    def residual(v):
        xl, yl, xs, ys = [float(t) for t in v]
        if xl + yl > 1.0 or xs + ys > 1.0:
            return [30.0, 30.0, 30.0]
        left = _ct_value_grad(gl_i, xl, yl, h)
        right = _ct_value_grad(gs_i, xs, ys, h)
        if left is None or right is None:
            return [30.0, 30.0, 30.0]
        g_l, sx_l, sy_l = left
        g_s, sx_s, sy_s = right
        return [
            (sx_l - sx_s) * span / char,
            (sy_l - sy_s) * span / char,
            (g_s - g_l - sx_l * (xs - xl) - sy_l * (ys - yl)) / char,
        ]

    best = None
    seen = []
    for _dist, p_l, p_s in seeds[:8]:
        res = least_squares(
            residual,
            [float(p_l[0]), float(p_l[1]), float(p_s[0]), float(p_s[1])],
            bounds=([xmin, ymin, xmin, ymin], [xmax, ymax, xmax, ymax]),
            max_nfev=40,
        )
        if float(np.linalg.norm(res.fun)) > 0.02:
            continue
        xl, yl, xs, ys = [float(t) for t in res.x]
        if np.hypot(xs - xl, ys - yl) < 0.02 * span:
            continue
        if xl + yl > 1.0 or xs + ys > 1.0:
            continue
        key = (round(xl, 3), round(yl, 3), round(xs, 3), round(ys, 3))
        if key in seen:
            continue
        left = _ct_value_grad(gl_i, xl, yl, h)
        right = _ct_value_grad(gs_i, xs, ys, h)
        if left is None or right is None:
            continue
        g_l, sx, sy = left
        plane = g_l + sx * (x_lin[xx] - xl) + sy * (y_lin[yy] - yl)
        dip = max(
            float(np.max(plane - gl[yy, xx])),
            float(np.max(plane - gs[yy, xx])),
        )
        if dip > 0.006 * char:
            continue
        seen.append(key)
        if target is None:
            dist_c0 = 0.0
        else:
            seg = np.array([xs - xl, ys - yl])
            t = float(np.dot(target - np.array([xl, yl]), seg) / np.dot(seg, seg))
            t_clip = float(np.clip(t, 0.0, 1.0))
            nearest = np.array([xl, yl]) + t_clip * seg
            dist_c0 = float(np.linalg.norm(nearest - target))
        rank = (dist_c0, dip, float(np.linalg.norm(res.fun)))
        if best is None or rank < best[0]:
            best = (rank, {
                'x_liquid': xl,
                'y_liquid': yl,
                'g_liquid': float(g_l),
                'x_solid': xs,
                'y_solid': ys,
                'g_solid': float(right[0]),
                'slope_x': float(sx),
                'slope_y': float(sy),
                'dist_c0': dist_c0,
                'dip': dip,
            })
    return None if best is None else best[1]


def section_phase_lines(field, n_rays=7, t_max=None, n_s=160):
    """Solidus and liquidus contacts along rays from the solvent.

    Each ray is treated with the binary common tangent. Contacts outside the
    measured hull are not returned. `t_max` drops isotherms above the liquidus
    of the alloy being drawn.
    """
    from trist.coords import ray_mole_fractions

    s_cap = float(min(1.0, float(field.x_lin[-1]) + float(field.y_lin[-1])))
    s_axis = np.linspace(0.0, s_cap, int(n_s))
    us = np.linspace(0.0, 1.0, int(n_rays))
    liquid, solid = [], []
    for iso in field.isotherms:
        if t_max is not None and iso.T > float(t_max) + 1e-6:
            continue
        for u in us:
            xa, xb = ray_mole_fractions(float(u), s_axis)
            gs = np.empty(len(s_axis), dtype=np.float64)
            gl = np.empty(len(s_axis), dtype=np.float64)
            n = 0
            for x, y in zip(xa, xb):
                if float(x) + float(y) > 1.0 + 1e-9:
                    break
                sg = _bilinear_value_grad(field.x_lin, field.y_lin, iso.gs, float(x), float(y))
                lg = _bilinear_value_grad(field.x_lin, field.y_lin, iso.gl, float(x), float(y))
                if sg is None or lg is None:
                    break
                gs[n] = sg[0]
                gl[n] = lg[0]
                n += 1
            if n < 8:
                continue
            common = binary_common_tangent(s_axis[:n], gl[:n], gs[:n])
            if common is None:
                continue
            for key, bucket in (('c_liquid', liquid), ('c_solid', solid)):
                xy = ray_mole_fractions(float(u), np.array([common[key]], dtype=np.float64))
                bucket.append((float(u), float(iso.T), float(xy[0][0]), float(xy[1][0])))
    return liquid, solid


def same_side_as_c0(gs, gl, valid, x_lin, y_lin, x0, y0):
    """Mask of the hull on C0's side of the Gs=Gl curve, including the curve.

    Points on the far side of T0 are excluded. If C0 itself is outside the
    hull, the mask is just the valid grid.
    """
    sampled_s = _bilinear_value_grad(x_lin, y_lin, gs, x0, y0)
    sampled_l = _bilinear_value_grad(x_lin, y_lin, gl, x0, y0)
    valid = np.asarray(valid, dtype=bool)
    if sampled_s is None or sampled_l is None:
        return valid
    sign = sampled_s[0] - sampled_l[0]
    delta = np.asarray(gs, dtype=np.float64) - np.asarray(gl, dtype=np.float64)
    finite = valid & np.isfinite(delta)
    if not np.isfinite(sign):
        return finite
    if sign < 0.0:
        return finite & (delta <= 0.0)
    if sign > 0.0:
        return finite & (delta >= 0.0)
    return finite


def pick_common_tangent_isotherm(field, c0x, c0y):
    """Isotherm in the measured set whose common tangent plane passes nearest C0."""
    wanted = (850, 860, 840, 870, 830, 880, 820, 890, 900, 810, 930, 800)
    pool = []
    for temperature in wanted:
        iso = min(field.isotherms, key=lambda item: abs(item.T - temperature))
        if all(iso is not item for item in pool):
            pool.append(iso)
    best_iso = None
    best_plane = None
    for iso in pool:
        plane = common_tangent_plane(
            field.x_lin, field.y_lin, iso.gl, iso.gs, iso.valid, c0=(c0x, c0y),
        )
        if plane is None:
            continue
        if best_plane is None or plane['dist_c0'] < best_plane['dist_c0']:
            best_iso = iso
            best_plane = plane
    if best_iso is None:
        best_iso = min(field.isotherms, key=lambda item: abs(item.T - 850.0))
    return best_iso, best_plane
