"""Grid ΔG^{ls}(C, T) inside the composition window. No fill outside the hull."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.interpolate import griddata

from trist.coords import parse_comp_column, simplex_mask
from trist.criterion import delta_g_ls, trapping_mask


class FieldError(RuntimeError):
    pass


@dataclass
class Isotherm:
    T: float
    dg: np.ndarray
    gs: np.ndarray
    gl: np.ndarray
    inside: np.ndarray
    valid: np.ndarray
    contours: list = field(default_factory=list)


@dataclass
class TrappingField:
    solvent: str
    solute_x: str
    solute_y: str
    x_lin: np.ndarray
    y_lin: np.ndarray
    isotherms: list
    elements: tuple
    n_raw: int
    library: str = ''
    input_sha256: str = ''
    note: str = ''

    @property
    def temperatures(self):
        return np.asarray([iso.T for iso in self.isotherms], dtype=np.float64)

    def dg_stack(self):
        return np.stack([iso.dg for iso in self.isotherms], axis=0)

    def column_x(self):
        return f'x({self.solute_x})'

    def column_y(self):
        return f'x({self.solute_y})'


def _require_scipy_grid():
    if griddata is None:
        raise FieldError('scipy is required to interpolate Gibbs energies. No values are filled in.')


def choose_solvent(df, x_columns, solvent=None):
    elements = [parse_comp_column(c)[1] for c in x_columns]
    if solvent:
        solvent = solvent.strip()
        # match case via column symbols
        for el in elements:
            if el.lower() == solvent.lower():
                return el
        raise FieldError(f'Solvent {solvent} is not in {elements}')
    medians = []
    for col, el in zip(x_columns, elements):
        medians.append((float(np.nanmedian(pd.to_numeric(df[col], errors='coerce'))), el))
    medians.sort(reverse=True)
    return medians[0][1]


def build_field(df, solvent=None, solute_x=None, solute_y=None, ngrid=71, library='', input_sha256='', note=''):
    """Interpolate G_s and G_l on each isotherm, then set ΔG^{ls} = G_s − G_l.

    The rectangular grid is masked to the simplex. griddata(linear) leaves
    NaN outside the convex hull of the measured compositions.
    """
    _require_scipy_grid()
    if df is None or len(df) == 0:
        raise FieldError('No Gibbs rows.')
    need_g = ['G_solid (J/mol)', 'G_liquid (J/mol)', 'T (K)']
    for col in need_g:
        if col not in df.columns:
            raise FieldError(f'Missing column {col}. G is not invented.')
    x_columns = [c for c in df.columns if parse_comp_column(c)[0] == 'x']
    if len(x_columns) < 3:
        raise FieldError(
            f'Need three mole-fraction columns for a ternary window, found {x_columns}.'
        )
    if len(x_columns) > 3:
        raise FieldError(
            f'More than three elements in {x_columns}. Pass an explicit ternary table.'
        )
    solvent_el = choose_solvent(df, x_columns, solvent=solvent)
    solutes = [parse_comp_column(c)[1] for c in x_columns if parse_comp_column(c)[1] != solvent_el]
    if solute_x and solute_y:
        sx = next(el for el in solutes if el.lower() == solute_x.lower())
        sy = next(el for el in solutes if el.lower() == solute_y.lower())
    else:
        sx, sy = sorted(solutes)
    col_x = f'x({sx})'
    col_y = f'x({sy})'

    work = df.copy()
    for col in [col_x, col_y, 'T (K)', 'G_solid (J/mol)', 'G_liquid (J/mol)']:
        work[col] = pd.to_numeric(work[col], errors='coerce')
    before = len(work)
    work = work.dropna(subset=[col_x, col_y, 'T (K)', 'G_solid (J/mol)', 'G_liquid (J/mol)'])
    dropped = before - len(work)
    if work.empty:
        raise FieldError(f'All {before} rows lack a finite G_s, G_l pair or composition.')

    ngrid = int(max(25, min(160, ngrid)))
    x_vals = work[col_x].to_numpy(dtype=np.float64)
    y_vals = work[col_y].to_numpy(dtype=np.float64)
    # Stay inside the measured window and the simplex. Do not extend to the
    # pure-solute corners when those compositions were not calculated.
    x_min = max(0.0, float(np.min(x_vals)))
    y_min = max(0.0, float(np.min(y_vals)))
    x_max = min(1.0, float(np.max(x_vals)))
    y_max = min(1.0, float(np.max(y_vals)))
    if x_max - x_min < 1e-8 or y_max - y_min < 1e-8:
        raise FieldError('Composition window is degenerate.')
    x_lin = np.linspace(x_min, x_max, ngrid)
    y_lin = np.linspace(y_min, y_max, ngrid)
    gx, gy = np.meshgrid(x_lin, y_lin)
    simplex = simplex_mask(gx, gy, total=1.0)

    isotherms = []
    temps = sorted(float(t) for t in work['T (K)'].unique())
    for temperature in temps:
        sub = work[np.isclose(work['T (K)'].to_numpy(dtype=np.float64), temperature)]
        if len(sub) < 8:
            continue
        pts = np.column_stack([
            sub[col_x].to_numpy(dtype=np.float64),
            sub[col_y].to_numpy(dtype=np.float64),
        ])
        gs = sub['G_solid (J/mol)'].to_numpy(dtype=np.float64)
        gl = sub['G_liquid (J/mol)'].to_numpy(dtype=np.float64)
        gs_grid = griddata(pts, gs, (gx, gy), method='linear')
        gl_grid = griddata(pts, gl, (gx, gy), method='linear')
        if gs_grid is None or gl_grid is None:
            continue
        gs_grid = np.where(simplex, gs_grid, np.nan)
        gl_grid = np.where(simplex, gl_grid, np.nan)
        dg = delta_g_ls(gs_grid, gl_grid)
        inside, dg, valid = trapping_mask(dg)
        valid = valid & simplex
        inside = inside & valid
        if int(valid.sum()) < 15:
            continue
        contours = zero_contours(x_lin, y_lin, np.where(valid, dg, np.nan))
        isotherms.append(Isotherm(
            T=float(temperature),
            dg=np.where(valid, dg, np.nan),
            gs=np.where(valid, gs_grid, np.nan),
            gl=np.where(valid, gl_grid, np.nan),
            inside=inside,
            valid=valid,
            contours=contours,
        ))
    if len(isotherms) < 2:
        raise FieldError('Fewer than two isotherms with paired G_s and G_l inside the window.')

    built = TrappingField(
        solvent=solvent_el,
        solute_x=sx,
        solute_y=sy,
        x_lin=x_lin,
        y_lin=y_lin,
        isotherms=isotherms,
        elements=(solvent_el, sx, sy),
        n_raw=int(len(work)),
        library=library,
        input_sha256=input_sha256,
        note=(
            f'{note} Gridded G_s and G_l. Dropped rows missing G: {dropped}. '
            'No values outside the data convex hull. '
            'The trapping dome is the liquid-tangent intersection, not the T0 line.'
        ).strip(),
    )
    return built


def zero_contours(x_lin, y_lin, z):
    """Polylines of z = 0. Empty if the level is absent. Does not invent a curve."""
    z = np.asarray(z, dtype=np.float64)
    finite = z[np.isfinite(z)]
    if finite.size < 8:
        return []
    if not (np.any(finite <= 0.0) and np.any(finite >= 0.0)):
        return []
    import matplotlib.pyplot as plt

    fig = plt.figure()
    ax = fig.add_subplot(111)
    try:
        cs = ax.contour(np.asarray(x_lin), np.asarray(y_lin), z, levels=[0.0])
        segs = []
        allsegs = getattr(cs, 'allsegs', None)
        if allsegs:
            for seg in allsegs[0]:
                arr = np.asarray(seg, dtype=np.float64)
                if arr.ndim == 2 and len(arr) >= 2:
                    segs.append(arr)
        return segs
    finally:
        plt.close(fig)


def t0_surface(field: TrappingField):
    """Single-valued T0(x, y): highest T where ΔG^{ls} changes sign.

    Compositions that stay positive or stay negative throughout the calculated
    temperature window are left NaN. T0 is not extrapolated past the data.
    """
    temps = field.temperatures
    stack = field.dg_stack()
    t0 = np.full(stack.shape[1:], np.nan, dtype=np.float64)
    for i in range(len(temps) - 1):
        a = stack[i]
        b = stack[i + 1]
        denom = a - b
        ok = np.isfinite(a) & np.isfinite(b) & (a * b <= 0.0) & (np.abs(denom) > 0.0)
        # a + w (b-a) = 0 → w = a / (a-b)
        w = np.zeros(a.shape, dtype=np.float64)
        w[ok] = a[ok] / denom[ok]
        w = np.clip(w, 0.0, 1.0)
        t_cross = temps[i] + w * (temps[i + 1] - temps[i])
        # Later (higher-T, if temps ascend) crossings overwrite, keeping the
        # uppermost zero. Temps are stored ascending.
        t0[ok] = t_cross[ok]
    return t0


def audit_boundary(field: TrappingField, raw: pd.DataFrame, n_per_t=40, dg_tol=None):
    """Sample T0 polylines and re-interpolate raw ΔG^{ls}. They must sit near 0.

    Also checks that raw points with a clear sign fall on that side of the mask.
    """
    from scipy.interpolate import griddata as gd

    col_x = field.column_x()
    col_y = field.column_y()
    abs_on_boundary = []
    n_boundary = 0
    clear_neg_ok = 0
    clear_neg = 0
    clear_pos_ok = 0
    clear_pos = 0
    span_samples = []

    for iso in field.isotherms:
        sub = raw[np.isclose(raw['T (K)'].to_numpy(dtype=np.float64), iso.T)]
        if len(sub) < 8 or not iso.contours:
            continue
        pts = np.column_stack([
            pd.to_numeric(sub[col_x], errors='coerce').to_numpy(dtype=np.float64),
            pd.to_numeric(sub[col_y], errors='coerce').to_numpy(dtype=np.float64),
        ])
        gs = pd.to_numeric(sub['G_solid (J/mol)'], errors='coerce').to_numpy(dtype=np.float64)
        gl = pd.to_numeric(sub['G_liquid (J/mol)'], errors='coerce').to_numpy(dtype=np.float64)
        dg_pts = delta_g_ls(gs, gl)
        ok = np.isfinite(pts).all(axis=1) & np.isfinite(dg_pts)
        pts, dg_pts = pts[ok], dg_pts[ok]
        if pts.shape[0] < 8:
            continue
        span_samples.append(float(np.nanpercentile(np.abs(dg_pts), 95)))
        pieces = []
        for seg in iso.contours:
            pieces.append(seg)
        if not pieces:
            continue
        xy = np.vstack(pieces)
        if len(xy) > n_per_t:
            step = int(np.ceil(len(xy) / n_per_t))
            xy = xy[::step]
        probed = gd(pts, dg_pts, xy, method='linear')
        probed = probed[np.isfinite(probed)]
        if probed.size:
            abs_on_boundary.append(np.abs(probed))
            n_boundary += int(probed.size)

        # Sign check on a stride of raw points, using the gridded mask.
        stride = max(1, len(pts) // 80)
        sample = pts[::stride]
        sample_dg = dg_pts[::stride]
        gx = field.x_lin
        gy = field.y_lin
        ix = np.array([int(np.argmin(np.abs(gx - x))) for x in sample[:, 0]])
        iy = np.array([int(np.argmin(np.abs(gy - y))) for y in sample[:, 1]])
        margin = 0.0
        if span_samples:
            margin = 0.05 * span_samples[-1]
        margin = max(margin, 50.0)
        for k in range(len(sample)):
            if not iso.valid[iy[k], ix[k]]:
                continue
            val = sample_dg[k]
            if val < -margin:
                clear_neg += 1
                if iso.inside[iy[k], ix[k]]:
                    clear_neg_ok += 1
            elif val > margin:
                clear_pos += 1
                if not iso.inside[iy[k], ix[k]]:
                    clear_pos_ok += 1

    if not abs_on_boundary:
        raise FieldError('Boundary audit found no ΔG=0 samples to compare with the tables.')
    cat = np.concatenate(abs_on_boundary)
    scale = float(np.median(span_samples)) if span_samples else 1.0
    if dg_tol is None:
        dg_tol = max(80.0, 0.03 * scale)
    report = {
        'n_boundary_samples': int(n_boundary),
        'median_abs_dG_J_per_mol': float(np.median(cat)),
        'max_abs_dG_J_per_mol': float(np.max(cat)),
        'tolerance_J_per_mol': float(dg_tol),
        'p95_abs_dG_raw': float(scale),
        'clear_negative_inside': int(clear_neg_ok),
        'clear_negative': int(clear_neg),
        'clear_positive_outside': int(clear_pos_ok),
        'clear_positive': int(clear_pos),
        'ok_boundary_near_zero': bool(np.median(cat) <= dg_tol and np.percentile(cat, 90) <= 3.0 * dg_tol),
    }
    neg_frac = 1.0 if clear_neg == 0 else clear_neg_ok / clear_neg
    pos_frac = 1.0 if clear_pos == 0 else clear_pos_ok / clear_pos
    report['ok_sign'] = bool(neg_frac >= 0.95 and pos_frac >= 0.95)
    report['ok'] = bool(report['ok_boundary_near_zero'] and report['ok_sign'])
    return report
