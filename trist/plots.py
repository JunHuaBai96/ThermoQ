"""Figures for the liquid-tangent intersection dome.

Binary: tangent line of G_l at the user composition C0, intersections with G_s.
Ternary: tangent plane of G_l at C0, intersection arc with the G_s surface.
Liquidus and solidus are not drawn: a Gibbs table does not contain them.
"""

from __future__ import annotations

import os

import numpy as np
from matplotlib.colors import TwoSlopeNorm

from trist.coords import ray_mole_fractions, ternary_cartesian


def _style():
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        'font.size': 10,
        'axes.labelsize': 10,
        'axes.titlesize': 11,
        'figure.dpi': 120,
        'savefig.dpi': 160,
        'axes.linewidth': 0.8,
    })
    return plt


def _draw_binary_g_panel(ax, row, c0, solute, legend=False, xlim=None, ylim=None):
    """One G–C isotherm: liquid tangent at C0, and the solid–liquid common tangent."""
    ax.plot(row['grid'], row['gl'], color='#1f4e79', lw=1.6, label=r'$G_l$')
    ax.plot(row['grid'], row['gs'], color='#8c2f39', lw=1.6, label=r'$G_s$')
    ax.plot(row['grid'], row['tau'], color='#1a1a1a', lw=1.2, ls='--', label='liquid tangent at C0')
    common = row.get('common')
    if common is not None:
        ax.plot(
            row['grid'], common['line'], color='#0b6e4f', lw=1.15, ls='-.',
            label='common tangent', zorder=3,
        )
        ax.plot(
            [common['c_liquid'], common['c_solid']],
            [common['g_liquid'], common['g_solid']],
            color='#0b6e4f', lw=2.2, solid_capstyle='round', zorder=4,
        )
        ax.scatter(
            [common['c_liquid'], common['c_solid']],
            [common['g_liquid'], common['g_solid']],
            c='#0b6e4f', s=36, marker='D', zorder=5, label='common-tangent contact',
        )
    if row.get('t0'):
        ax.scatter(
            row['t0'], row['t0_g'], s=46, facecolors='none', edgecolors='#6c3483',
            linewidths=1.5, marker='o', zorder=6, label='T0 (Gs = Gl)',
        )
    for left, right in row['intervals']:
        ax.axvspan(left, right, color='#4c78a8', alpha=0.18)
    if row['roots']:
        yr = np.interp(row['roots'], row['grid'], row['tau'])
        ax.scatter(row['roots'], yr, c='k', s=28, zorder=4, label='intersection')
    ax.axvline(c0, color='#c0392b', lw=1.0, ls=':', label=f'C0 = {c0:.3f}')
    if xlim is not None:
        ax.set_xlim(*xlim)
    if ylim is not None:
        ax.set_ylim(*ylim)
    else:
        finite = np.concatenate([row['gs'], row['gl']])
        finite = finite[np.isfinite(finite)]
        if finite.size:
            pad = 0.08 * (float(finite.max()) - float(finite.min()) + 1.0)
            ax.set_ylim(float(finite.min()) - pad, float(finite.max()) + pad)
    ax.set_xlabel(f'x({solute})')
    ax.set_ylabel('G (J/mol)')
    if legend:
        ax.legend(frameon=False, fontsize=7)


def _zoom_around_construction(row, c0):
    """Frame the G–X inset on C0, the tangent intersections, and T0."""
    if row is None:
        return (0.0, 0.05), (-2000.0, 0.0)
    marks = [float(c0)]
    marks.extend(float(x) for x in (row.get('roots') or []))
    marks.extend(float(x) for x in (row.get('t0') or []))
    common = row.get('common')
    if common is not None:
        marks.extend([float(common['c_liquid']), float(common['c_solid'])])
    grid = row['grid']
    span = float(grid[-1] - grid[0])
    pad = max(0.008, 0.08 * (max(marks) - min(marks) + 1e-6))
    x_lo = max(float(grid[0]), min(marks) - pad)
    x_hi = min(float(grid[-1]), max(marks) + pad)
    if x_hi - x_lo < 0.04 * span:
        mid = 0.5 * (x_lo + x_hi)
        half = 0.02 * span
        x_lo = max(float(grid[0]), mid - half)
        x_hi = min(float(grid[-1]), mid + half)
    inside = (grid >= x_lo) & (grid <= x_hi)
    gvals = np.concatenate([row['gs'][inside], row['gl'][inside]])
    gvals = gvals[np.isfinite(gvals)]
    if gvals.size == 0:
        return (x_lo, x_hi), (-2000.0, 0.0)
    g_pad = 0.08 * (float(gvals.max()) - float(gvals.min()) + 1.0)
    return (x_lo, x_hi), (float(gvals.min()) - g_pad, float(gvals.max()) + g_pad)


def _liquidus_of_scan(scan):
    from trist.tangent import liquidus_temperature
    return liquidus_temperature(
        (row['T'], float(np.nanmin(row['gs'] - row['tau']))) for row in scan
    )


def _dome_intervals(row):
    from trist.tangent import clip_intervals_left_of_t0
    return clip_intervals_left_of_t0(row['intervals'], row.get('t0') or [])


def save_binary_tangent(path, scan, c0, solute='Li', solvent='Al', partner='Cu'):
    """Real binary section: tangent at C0, T0, common tangent, and the T–C dome.

    The dome is drawn only at and below the liquidus of C0, and only on the
    solvent side of the T0 composition (Gs = Gl).
    """
    plt = _style()
    from matplotlib.patches import Rectangle

    t_liquidus = _liquidus_of_scan(scan)
    ranked_all = sorted(scan, key=lambda row: row['T'])
    if t_liquidus is None:
        ranked = ranked_all
    else:
        ranked = [row for row in ranked_all if row['T'] <= t_liquidus + 1e-6]
    two = [row for row in ranked if len(row['roots']) >= 2]
    one = [row for row in ranked if len(row['roots']) == 1]
    panels = []
    for row in ((two[-1:] + two[:1]) + one[len(one)//2:len(one)//2+1]):
        if row not in panels:
            panels.append(row)
    if len(panels) < 3:
        filled = [row for row in ranked if row['intervals']]
        for row in (filled[:1] + filled[len(filled) // 2:len(filled) // 2 + 1] + filled[-1:]):
            if row not in panels:
                panels.append(row)
            if len(panels) >= 3:
                break
    panels = sorted(panels[:3], key=lambda row: row['T'], reverse=True)
    # Magnify the hottest panel that still has two intersections with G_s.
    closed = [row for row in panels if len(row.get('roots') or []) >= 2]
    zoom_row = max(closed, key=lambda row: row['T']) if closed else (panels[0] if panels else None)
    zoom_xlim, zoom_ylim = _zoom_around_construction(zoom_row, c0)
    ncols = max(len(panels), 1)
    fig = plt.figure(figsize=(10.6, 10.2), layout='constrained')
    grid = fig.add_gridspec(3, ncols, height_ratios=(1.05, 1.15, 1.15))
    for i, row in enumerate(panels):
        ax = fig.add_subplot(grid[0, i])
        _draw_binary_g_panel(ax, row, c0, solute, legend=(i == 0))
        title = f'T = {row["T"]:.0f} K'
        if row.get('common') is None:
            title += '\ncommon tangent outside measured window'
        ax.set_title(title)
        if zoom_row is not None and row is zoom_row:
            ax.add_patch(Rectangle(
                (zoom_xlim[0], zoom_ylim[0]),
                zoom_xlim[1] - zoom_xlim[0],
                zoom_ylim[1] - zoom_ylim[0],
                fill=False, edgecolor='#b8860b', linewidth=1.1, linestyle='--', zorder=5,
            ))
    if zoom_row is not None:
        axz = fig.add_subplot(grid[1, :])
        _draw_binary_g_panel(
            axz, zoom_row, c0, solute, legend=True, xlim=zoom_xlim, ylim=zoom_ylim,
        )
        axz.set_title(
            f'T = {zoom_row["T"]:.0f} K, enlarged'
            rf'    $x({solute})$ = {zoom_xlim[0]:.3f} to {zoom_xlim[1]:.3f}'
        )
    ax = fig.add_subplot(grid[2, :])
    lows, highs, temps = [], [], []
    for row in ranked:
        dome = _dome_intervals(row)
        if not dome:
            continue
        lows.append(min(a for a, _b in dome))
        highs.append(max(b for _a, b in dome))
        temps.append(row['T'])
    if temps:
        ax.fill_betweenx(temps, lows, highs, color='#4c78a8', alpha=0.35, label=r'dome: $G_s \leq$ tangent, left of T0')
        ax.plot(lows, temps, color='#1a1a1a', lw=1.2)
        ax.plot(highs, temps, color='#1a1a1a', lw=1.2, label='dome edge')
    t0_x, t0_t = [], []
    liq_x, liq_t, sol_x, sol_t = [], [], [], []
    for row in ranked:
        if row.get('t0'):
            t0_x.append(min(row['t0']))
            t0_t.append(row['T'])
        common = row.get('common')
        if common is not None:
            liq_x.append(common['c_liquid'])
            liq_t.append(row['T'])
            sol_x.append(common['c_solid'])
            sol_t.append(row['T'])
    if t0_x:
        ax.plot(t0_x, t0_t, color='#6c3483', lw=1.7, label='T0 (Gs = Gl)')
    if liq_x:
        order = np.argsort(liq_t)
        liq_x = [liq_x[i] for i in order]
        liq_t = [liq_t[i] for i in order]
        if t_liquidus is not None:
            liq_x.append(c0)
            liq_t.append(t_liquidus)
        ax.plot(liq_x, liq_t, color='#1f4e79', lw=1.5, label='liquidus')
        ax.plot(sol_x, sol_t, color='#8c2f39', lw=1.5, label='solidus')
    for row in ranked:
        if row['roots']:
            ax.scatter(row['roots'], np.full(len(row['roots']), row['T']), c='k', s=12, zorder=3)
    ax.axvline(c0, color='#c0392b', lw=1.2, ls=':', label=f'C0 = x({solute}) = {c0:.3f}')
    if t_liquidus is not None:
        ax.scatter([c0], [t_liquidus], c='#1f4e79', marker='*', s=70, zorder=5, label='liquidus at C0')
        ax.set_ylim(min(row['T'] for row in ranked) - 10.0, t_liquidus + 8.0)
    ax.set_xlabel(f'x({solute})')
    ax.set_ylabel('T (K)')
    ax.set_title(
        f'{solvent}–{solute} edge, x({partner})=0. '
        'Dome from the liquidus of C0 downward, on the solvent side of T0.'
    )
    ax.legend(frameon=False, fontsize=7, loc='best')
    fig.suptitle(
        rf'Binary tangent construction at $x({solute})={c0:.3f}$',
    )
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path


def save_binary_gx_series(path, scan, c0, solute='Li'):
    """G–X isotherms from the liquidus of C0 down to the lowest tabulated T.

    Each panel carries the common tangent when both contacts lie in the
    measured window, and the T0 point where G_s meets G_l.
    """
    plt = _style()
    t_liquidus = _liquidus_of_scan(scan)
    rows = sorted(scan, key=lambda row: row['T'], reverse=True)
    if t_liquidus is not None:
        rows = [row for row in rows if row['T'] <= t_liquidus + 1e-6]
    if not rows:
        rows = sorted(scan, key=lambda row: row['T'], reverse=True)
    ncols = 8
    nrows = int(np.ceil(len(rows) / ncols))
    fig, axes = plt.subplots(
        nrows, ncols, figsize=(2.25 * ncols, 2.25 * nrows), squeeze=False, layout='constrained',
    )
    for i, row in enumerate(rows):
        ax = axes[i // ncols][i % ncols]
        _draw_binary_g_panel(ax, row, c0, solute, legend=False)
        ax.set_title(f'{row["T"]:.0f} K', fontsize=8)
        ax.tick_params(labelsize=6)
        if i // ncols != nrows - 1:
            ax.set_xlabel('')
        if i % ncols != 0:
            ax.set_ylabel('')
    for j in range(len(rows), nrows * ncols):
        axes[j // ncols][j % ncols].axis('off')
    top = f'{t_liquidus:.0f} K' if t_liquidus is not None else 'the top of the table'
    fig.suptitle(
        f'G–X from the liquidus of x({solute})={c0:.3f} ({top}) down to 300 K\n'
        'green = common tangent, purple circle = T0 (Gs = Gl)'
    )
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path


def _inside_fraction(iso):
    n = int(iso.valid.sum())
    if n == 0:
        return 0.0
    return float(iso.inside.sum()) / float(n)


def _spread_isotherms(field, count):
    n = len(field.isotherms)
    count = min(count, n)
    idx = np.unique(np.round(np.linspace(0, n - 1, count)).astype(int))
    chosen = [field.isotherms[int(i)] for i in idx]
    chosen.sort(key=lambda iso: iso.T, reverse=True)
    return chosen


def _transition_isotherms(field, count, items=None):
    """Temperatures where the area below the liquid tangent is opening."""
    pool = list(field.isotherms if items is None else items)
    fracs = [_inside_fraction(iso) for iso in pool]
    partial = [i for i, frac in enumerate(fracs) if 0.02 < frac < 0.98]
    if len(partial) < 2:
        count = min(count, len(pool))
        idx = np.unique(np.round(np.linspace(0, len(pool) - 1, count)).astype(int))
        chosen = [pool[int(i)] for i in idx]
        chosen.sort(key=lambda iso: iso.T, reverse=True)
        return chosen
    i0 = max(0, partial[0] - 1)
    i1 = min(len(fracs) - 1, partial[-1] + 1)
    idx = np.unique(np.round(np.linspace(i0, i1, count)).astype(int))
    chosen = [pool[int(i)] for i in idx]
    chosen.sort(key=lambda iso: iso.T, reverse=True)
    return chosen


def _gap_and_arcs(iso):
    gap = iso.gap if hasattr(iso, 'gap') else iso.dg
    arcs = iso.arcs if hasattr(iso, 'arcs') else iso.contours
    return gap, arcs


def _window_valid(field, iso):
    """Measured window at this temperature, before the C0-side clip used for drawing."""
    src = min(field.isotherms, key=lambda item: abs(item.T - iso.T))
    return src.valid


def _composition_limits(field, masks, extra_xy=None, pad=0.02):
    """Axis box of the measured (or panel) support. Shared across multi-panel figures."""
    xs, ys = [], []
    for mask in masks:
        yy, xx = np.where(np.asarray(mask, dtype=bool))
        if len(xx):
            xs.append(np.asarray(field.x_lin, dtype=np.float64)[xx])
            ys.append(np.asarray(field.y_lin, dtype=np.float64)[yy])
    if extra_xy is not None:
        for x, y in extra_xy:
            if np.isfinite(x) and np.isfinite(y):
                xs.append(np.asarray([float(x)], dtype=np.float64))
                ys.append(np.asarray([float(y)], dtype=np.float64))
    if not xs:
        return (
            (float(field.x_lin[0]), float(field.x_lin[-1])),
            (float(field.y_lin[0]), float(field.y_lin[-1])),
        )
    x = np.concatenate(xs)
    y = np.concatenate(ys)
    dx = max(float(x.max() - x.min()), 1e-6)
    dy = max(float(y.max() - y.min()), 1e-6)
    return (
        (float(x.min()) - pad * dx, float(x.max()) + pad * dx),
        (float(y.min()) - pad * dy, float(y.max()) + pad * dy),
    )


def _finite_span(axis, finite_along, pad=0.02):
    """Tight display limits along one axis where the other dimension still has data."""
    axis = np.asarray(axis, dtype=np.float64)
    keep = np.asarray(finite_along, dtype=bool)
    if not np.any(keep):
        return float(axis[0]), float(axis[-1])
    values = axis[keep]
    span = max(float(values.max() - values.min()), 1e-6)
    return float(values.min()) - pad * span, float(values.max()) + pad * span


def _plot_arc(ax, seg, cell, c0=None, z=None, **plot_kw):
    from trist.display_smooth import display_polyline

    sm = display_polyline(seg, cell, c0=c0)
    if z is None:
        ax.plot(sm[:, 0], sm[:, 1], **plot_kw)
    else:
        ax.plot(sm[:, 0], sm[:, 1], np.full(len(sm), z), **plot_kw)


def _draw_window_panel(ax, field, iso, norm, cmap, c0=None, xlim=None, ylim=None):
    """Solute window. Color is G_s minus the liquid tangent plane. Blank = no Gibbs data.

    The fill is a display copy: upsampled and Gaussian-smoothed. The black arc
    and the below-tangent fraction stay on the unsmoothed intersection.
    """
    from trist.display_smooth import cell_size, smooth_scalar_display

    gap, arcs = _gap_and_arcs(iso)
    xf, yf, shown = smooth_scalar_display(
        field.x_lin, field.y_lin, gap, iso.valid, hull_valid=_window_valid(field, iso),
    )
    gx, gy = np.meshgrid(xf, yf)
    mesh = ax.contourf(gx, gy, shown, levels=160, norm=norm, cmap=cmap)
    cell = cell_size(field.x_lin, field.y_lin)
    for seg in arcs:
        _plot_arc(ax, seg, cell, c0=c0, color='#111111', lw=1.3)
    if c0 is not None:
        ax.scatter([c0[0]], [c0[1]], c='#c0392b', s=36, marker='*', zorder=5)
    if xlim is None:
        xlim = (float(field.x_lin[0]), float(field.x_lin[-1]))
    if ylim is None:
        ylim = (float(field.y_lin[0]), float(field.y_lin[-1]))
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xlabel(f'x({field.solute_x})')
    ax.set_ylabel(f'x({field.solute_y})')
    frac = _inside_fraction(iso)
    ax.set_title(f'T = {iso.T:.0f} K\nbelow tangent: {frac:.2f}', fontsize=9)
    return mesh, frac


def _dg_norm(field, isotherms):
    chunks = []
    for iso in isotherms:
        gap, _arcs = _gap_and_arcs(iso)
        v = gap[iso.valid]
        if v.size:
            chunks.append(v)
    cat = np.concatenate(chunks) if chunks else np.array([-1.0, 1.0])
    lo = float(np.percentile(cat, 8))
    hi = float(np.percentile(cat, 92))
    lo = min(lo, -1.0)
    hi = max(hi, 1.0)
    return TwoSlopeNorm(vmin=lo, vcenter=0.0, vmax=hi)


def _view_on_c0_side(field, sl, dome):
    """Tangent slice restricted to T0's C0 side. The original slice is unchanged."""
    from trist.tangent import same_side_as_c0

    iso = min(field.isotherms, key=lambda item: abs(item.T - sl.T))
    side = same_side_as_c0(iso.gs, iso.gl, iso.valid, field.x_lin, field.y_lin, dome.x0, dome.y0)
    view = type('ClippedSlice', (), {})()
    view.T = sl.T
    view.gap = np.where(side, sl.gap, np.nan)
    view.arcs = sl.arcs
    view.valid = sl.valid & side
    view.inside = sl.inside & side
    view.t0 = iso.contours
    return view


def _slices_from_liquidus(field, dome):
    from trist.tangent import liquidus_temperature

    t_liquidus = liquidus_temperature(
        (sl.T, float(np.nanmin(sl.gap))) for sl in dome.slices if np.isfinite(sl.gap).any()
    )
    pool = [sl for sl in dome.slices if t_liquidus is None or sl.T <= t_liquidus + 1e-6]
    return t_liquidus, [_view_on_c0_side(field, sl, dome) for sl in pool]


def save_evolution(path, field, dome, n_panels=6):
    plt = _style()
    _t_liquidus, pool = _slices_from_liquidus(field, dome)
    chosen = _transition_isotherms(field, n_panels, items=pool)
    norm = _dg_norm(field, chosen)
    cmap = plt.get_cmap('RdBu_r')
    extras = [(dome.x0, dome.y0)]
    for iso in chosen:
        for seg in _gap_and_arcs(iso)[1]:
            extras.extend(np.asarray(seg, dtype=np.float64)[:, :2].tolist())
        for seg in getattr(iso, 't0', []):
            extras.extend(np.asarray(seg, dtype=np.float64)[:, :2].tolist())
    xlim, ylim = _composition_limits(
        field, [_window_valid(field, iso) for iso in chosen], extra_xy=extras,
    )
    ncols = 3
    nrows = int(np.ceil(len(chosen) / ncols))
    fig, axes = plt.subplots(
        nrows, ncols, figsize=(3.6 * ncols, 3.55 * nrows), squeeze=False, layout='constrained',
    )
    last = None
    fracs = []
    from trist.display_smooth import cell_size
    cell = cell_size(field.x_lin, field.y_lin)
    for i, iso in enumerate(chosen):
        ax = axes[i // ncols][i % ncols]
        last, frac = _draw_window_panel(
            ax, field, iso, norm, cmap, c0=(dome.x0, dome.y0), xlim=xlim, ylim=ylim,
        )
        for seg in getattr(iso, 't0', []):
            _plot_arc(ax, seg, cell, c0=(dome.x0, dome.y0), color='#6c3483', lw=1.2)
        fracs.append((iso.T, frac))
    for j in range(len(chosen), nrows * ncols):
        axes[j // ncols][j % ncols].axis('off')
    fig.suptitle(
        rf'{field.solvent}–{field.solute_x}–{field.solute_y}: '
        rf'liquid tangent plane at ({dome.x0:.3f}, {dome.y0:.3f}). '
        r'Black = intersection with $G_s$. Star = C0.'
    )
    if last is not None:
        fig.colorbar(last, ax=axes.ravel().tolist(), shrink=0.85, label=r'$G_s -$ liquid tangent (J/mol)')
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path, fracs


def save_isotherms(path, field, dome, temperatures=None):
    plt = _style()
    if temperatures:
        chosen = []
        for temperature in temperatures:
            iso = min(dome.slices, key=lambda item: abs(item.T - float(temperature)))
            if iso not in chosen:
                chosen.append(iso)
    else:
        chosen = _transition_isotherms(field, 3, items=dome.slices)
    norm = _dg_norm(field, chosen)
    cmap = plt.get_cmap('RdBu_r')
    extras = [(dome.x0, dome.y0)]
    for iso in chosen:
        for seg in _gap_and_arcs(iso)[1]:
            extras.extend(np.asarray(seg, dtype=np.float64)[:, :2].tolist())
    xlim, ylim = _composition_limits(
        field, [_window_valid(field, iso) for iso in chosen], extra_xy=extras,
    )
    fig, axes = plt.subplots(
        1, len(chosen), figsize=(4.2 * len(chosen), 4.5), squeeze=False, layout='constrained',
    )
    last = None
    for ax, iso in zip(axes[0], chosen):
        last, _frac = _draw_window_panel(
            ax, field, iso, norm, cmap, c0=(dome.x0, dome.y0), xlim=xlim, ylim=ylim,
        )
    fig.suptitle(
        r'Isotherm of the tangent-plane cut: color $G_s-$tangent, black = intersection arc.'
    )
    if last is not None:
        fig.colorbar(last, ax=axes.ravel().tolist(), shrink=0.85, label=r'$G_s -$ liquid tangent (J/mol)')
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path


def _dome_display_mesh(field, slices):
    """Display isosurface of the C0-side dome. The slices themselves are unchanged."""
    from trist.display_smooth import dome_mesh

    ordered = sorted(slices, key=lambda sl: sl.T)
    if len(ordered) < 2:
        return None
    inside = np.stack([np.asarray(sl.inside, dtype=np.float64) for sl in ordered], axis=0)
    valid = np.stack([np.asarray(sl.valid, dtype=bool) for sl in ordered], axis=0)
    hull = np.stack([np.asarray(_window_valid(field, sl), dtype=bool) for sl in ordered], axis=0)
    return dome_mesh(
        field.x_lin, field.y_lin,
        [sl.T for sl in ordered],
        inside, valid, hull,
    )


def save_surface(path, field, dome):
    """Stack the intersection arcs in temperature. The stack is the dome surface."""
    plt = _style()
    fig = plt.figure(figsize=(8.2, 6.2))
    ax = fig.add_subplot(111, projection='3d')
    from trist.display_smooth import cell_size

    _t_liquidus, pool = _slices_from_liquidus(field, dome)
    mesh = _dome_display_mesh(field, pool)
    if mesh is not None:
        surface = ax.plot_trisurf(
            mesh['x'], mesh['y'], mesh['z'], triangles=mesh['faces'],
            color='#4c78a8', alpha=0.32, linewidth=0, antialiased=False, shade=False,
        )
        surface.set_edgecolor((0, 0, 0, 0))
    show = _transition_isotherms(field, 10, items=pool)
    cell = cell_size(field.x_lin, field.y_lin)
    for sl in show:
        for seg in sl.arcs:
            _plot_arc(
                ax, seg, cell, c0=(dome.x0, dome.y0), z=sl.T,
                color='#1a1a1a', lw=1.0,
            )
    shown_t = np.array([sl.T for sl in pool], dtype=np.float64)
    t_lo = float(shown_t.min()) if shown_t.size else float(dome.temperatures.min())
    t_hi = float(_t_liquidus) if _t_liquidus is not None else (
        float(shown_t.max()) if shown_t.size else float(dome.temperatures.max())
    )
    ax.plot([dome.x0, dome.x0], [dome.y0, dome.y0], [t_lo, t_hi], color='#c0392b', lw=1.4)
    ax.scatter([dome.x0], [dome.y0], [(t_lo + t_hi) / 2], c='#c0392b', marker='*', s=40)
    extras = [(dome.x0, dome.y0)]
    for sl in show:
        for seg in sl.arcs:
            extras.extend(np.asarray(seg, dtype=np.float64)[:, :2].tolist())
    xlim, ylim = _composition_limits(
        field, [_window_valid(field, sl) for sl in pool], extra_xy=extras,
    )
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xlabel(f'x({field.solute_x})')
    ax.set_ylabel(f'x({field.solute_y})')
    ax.set_zlabel('T (K)')
    ax.set_title(
        'Dome: liquid tangent plane at C0 (star) cut by the solid surface\n'
        'black arcs = intersection, blue = G_s on or below the plane'
    )
    ax.view_init(elev=28, azim=-58)
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path


def _ray_dg(x_lin, y_lin, temps, u, s_axis, interp_dg, interp_valid):
    """G_s minus the liquid tangent on one solvent ray. Shape (nT, nS)."""
    tt, ss = np.meshgrid(temps, s_axis, indexing='ij')
    x_solute_y = ss * float(u)
    x_solute_x = ss * (1.0 - float(u))
    pts = np.column_stack([tt.ravel(), x_solute_y.ravel(), x_solute_x.ravel()])
    dg = interp_dg(pts).reshape(tt.shape)
    valid = interp_valid(pts).reshape(tt.shape) > 0.5
    return np.where(valid, dg, np.nan)


def _t0_along_ray(temps, dg):
    t0 = np.full(dg.shape[1], np.nan)
    for j in range(dg.shape[1]):
        col = dg[:, j]
        for i in range(len(temps) - 1):
            a, b = col[i], col[i + 1]
            if not (np.isfinite(a) and np.isfinite(b)):
                continue
            if a == 0.0:
                t0[j] = temps[i]
            elif a * b <= 0.0 and (a - b) != 0.0:
                w = float(np.clip(a / (a - b), 0.0, 1.0))
                t0[j] = temps[i] + w * (temps[i + 1] - temps[i])
    return t0


def save_radial(path, field, dome, n_rays=5):
    """Rays from the solvent through the tangent-plane dome of one C0."""
    plt = _style()
    from scipy.interpolate import RegularGridInterpolator

    temps = dome.temperatures
    stack = dome.gap_stack()
    valid_stack = np.stack([sl.valid.astype(np.float64) for sl in dome.slices], axis=0)
    dg_fill = np.where(np.isfinite(stack), stack, 0.0)
    interp_dg = RegularGridInterpolator(
        (temps, field.y_lin, field.x_lin), dg_fill,
        bounds_error=False, fill_value=np.nan,
    )
    interp_valid = RegularGridInterpolator(
        (temps, field.y_lin, field.x_lin), valid_stack,
        bounds_error=False, fill_value=0.0,
    )
    s_cap = float(min(1.0, np.max(field.x_lin) + np.max(field.y_lin)))
    s_axis = np.linspace(0.0, s_cap, 140)
    us = list(np.linspace(0.0, 1.0, n_rays))
    s0 = float(dome.x0 + dome.y0)
    if s0 > 1e-8:
        us.append(float(dome.y0 / s0))
    fig = plt.figure(figsize=(8.4, 1.45 * len(us) + 0.8))
    grid = fig.add_gridspec(len(us), 2, width_ratios=(4.2, 1.3), wspace=0.28, hspace=0.45)
    inset = fig.add_subplot(grid[:, 1])
    colors = plt.get_cmap('viridis')(np.linspace(0.1, 0.9, len(us)))
    last = None
    last_ax = None
    finite_chunks = []
    ray_dg = []
    for u in us:
        dg = _ray_dg(field.x_lin, field.y_lin, temps, u, s_axis, interp_dg, interp_valid)
        ray_dg.append(dg)
        if np.isfinite(dg).any():
            finite_chunks.append(dg[np.isfinite(dg)])
    if finite_chunks:
        cat = np.concatenate(finite_chunks)
        norm = TwoSlopeNorm(
            vmin=min(float(np.percentile(cat, 8)), -1.0),
            vcenter=0.0,
            vmax=max(float(np.percentile(cat, 92)), 1.0),
        )
    else:
        norm = TwoSlopeNorm(vmin=-1.0, vcenter=0.0, vmax=1.0)
    cmap = plt.get_cmap('RdBu_r')
    from trist.display_smooth import smooth_rect_display, smooth_series
    for i, (u, color) in enumerate(zip(us, colors)):
        ax = fig.add_subplot(grid[i, 0])
        dg = ray_dg[i]
        t_fine, s_fine, shown = smooth_rect_display(temps, s_axis, dg)
        sf, tf = np.meshgrid(s_fine, t_fine)
        last = ax.contourf(sf, tf, shown, levels=160, cmap=cmap, norm=norm)
        boundary = _t0_along_ray(temps, dg)
        step_t = float(np.median(np.diff(temps))) if len(temps) > 1 else 1.0
        boundary = smooth_series(boundary, max_dev=0.25 * step_t)
        ax.plot(s_axis, boundary, color=color, lw=1.5)
        if i == len(us) - 1 and s0 > 1e-8:
            ax.axvline(s0, color='#c0392b', lw=1.0, ls=':')
        s_lo, s_hi = _finite_span(s_axis, np.any(np.isfinite(dg), axis=0))
        t_lo, t_hi = _finite_span(temps, np.any(np.isfinite(dg), axis=1))
        if i == len(us) - 1 and s0 > 1e-8:
            s_lo = min(s_lo, s0)
            s_hi = max(s_hi, s0)
        ax.set_xlim(s_lo, s_hi)
        ax.set_ylim(t_lo, t_hi)
        ax.set_ylabel('T (K)')
        last_ax = ax
        ax.set_title(
            rf'ray $x({field.solute_y})/(x({field.solute_x})+x({field.solute_y}))={u:.2f}$',
            loc='left', fontsize=9,
        )
        xa, xb = ray_mole_fractions(u, s_axis)
        xt, yt = ternary_cartesian(xa, xb)
        inset.plot(xt, yt, color=color, lw=1.3)
    last_ax.set_xlabel(rf'solute mole fraction $1-x({field.solvent})$')
    inset.set_aspect('equal', adjustable='box')
    inset.set_title(f'{field.solvent} vertex')
    inset.set_xticks([])
    inset.set_yticks([])
    if last is not None:
        fig.colorbar(last, ax=inset, fraction=0.08, pad=0.04, label=r'$G_s -$ tangent (J/mol)')
    fig.suptitle(
        rf'Rays through the dome of C0=({dome.x0:.3f}, {dome.y0:.3f}). '
        r'Curve = intersection with $G_s$.',
        y=1.01,
    )
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path


def _masked_plane(x_lin, y_lin, valid, origin, slope, near):
    """Plane values on the grid, blank outside the hull and outside `near`."""
    xx, yy = np.meshgrid(x_lin, y_lin)
    z = origin[2] + slope[0] * (xx - origin[0]) + slope[1] * (yy - origin[1])
    return np.where(valid & near, z, np.nan)


def _subtract_plane(z, x_lin, y_lin, origin, slope):
    xx, yy = np.meshgrid(x_lin, y_lin)
    ref = origin[2] + slope[0] * (xx - origin[0]) + slope[1] * (yy - origin[1])
    return np.where(np.isfinite(z), z - ref, np.nan), ref


def _lift_segments(field, zgrid, segments, shift, origin_xy):
    """Sample a composition polyline onto a Gibbs surface, in the plotted z."""
    from trist.tangent import _bilinear_value_grad

    lifted = []
    x0, y0 = origin_xy
    for seg in segments:
        xs, ys, zs = [], [], []
        for x, y in np.asarray(seg, dtype=np.float64):
            got = _bilinear_value_grad(field.x_lin, field.y_lin, zgrid, float(x), float(y))
            if got is None:
                if len(xs) >= 2:
                    lifted.append((xs, ys, zs))
                xs, ys, zs = [], [], []
                continue
            g = got[0]
            if shift is not None:
                g = g - (shift[0][2] + shift[1][0] * (float(x) - x0) + shift[1][1] * (float(y) - y0))
            xs.append(float(x))
            ys.append(float(y))
            zs.append(float(g))
        if len(xs) >= 2:
            lifted.append((xs, ys, zs))
    return lifted


def save_gibbs_surfaces_3d(
    path, field, iso, c0, plane=None, liquid_tangent=None, with_planes=False,
    t0_segments=None, liquid_xy=None, solid_xy=None,
):
    """Solid and liquid Gibbs surfaces at one temperature, in the composition window.

    The vertical axis is G minus the liquid tangent plane at C0. That subtraction
    is one linear function of composition, so contacts stay contacts. `with_planes`
    then draws that tangent plane (the zero plane) and the common tangent plane.
    """
    plt = _style()
    from matplotlib.lines import Line2D

    x0, y0 = float(c0[0]), float(c0[1])
    xx, yy = np.meshgrid(field.x_lin, field.y_lin)
    if liquid_tangent is None:
        gl_show = np.array(iso.gl, dtype=np.float64, copy=True)
        gs_show = np.array(iso.gs, dtype=np.float64, copy=True)
        zlabel = 'G (J/mol)'
        shift = None
    else:
        g0, sx, sy = liquid_tangent
        shift = ((x0, y0, g0), (sx, sy))
        gl_show, _ref = _subtract_plane(iso.gl, field.x_lin, field.y_lin, shift[0], shift[1])
        gs_show, _ref = _subtract_plane(iso.gs, field.x_lin, field.y_lin, shift[0], shift[1])
        zlabel = r'$G-\tau(C0)$ (J/mol)'
    fig = plt.figure(figsize=(8.8, 6.8))
    ax = fig.add_subplot(111, projection='3d')
    ax.plot_surface(
        xx, yy, np.ma.masked_invalid(gl_show), color='#1f4e79', alpha=0.72,
        linewidth=0, antialiased=False, shade=True,
    )
    ax.plot_surface(
        xx, yy, np.ma.masked_invalid(gs_show), color='#8c2f39', alpha=0.55,
        linewidth=0, antialiased=False, shade=True,
    )
    handles = [
        Line2D([0], [0], color='#1f4e79', lw=6, alpha=0.8, label=r'$G_l$'),
        Line2D([0], [0], color='#8c2f39', lw=6, alpha=0.8, label=r'$G_s$'),
    ]
    title = (
        f'{field.solvent}–{field.solute_x}–{field.solute_y} at T = {iso.T:.0f} K\n'
        'Gibbs surfaces on the measured window'
    )
    if shift is not None:
        title += '\nvertical axis subtracts the liquid tangent at C0'
        ax.scatter([x0], [y0], [0.0], c='#c0392b', marker='*', s=70, depthshade=False)
        handles.append(Line2D([0], [0], color='#c0392b', marker='*', lw=0, label='C0 on liquid tangent'))
    if with_planes and shift is not None:
        dist = np.hypot(xx - x0, yy - y0)
        near = iso.valid & (dist <= 0.055)
        z_tau = np.where(near, 0.0, np.nan)
        ax.plot_surface(
            xx, yy, np.ma.masked_invalid(z_tau), color='#c4a35a', alpha=0.28,
            linewidth=0, antialiased=False, shade=False,
        )
        handles.append(Line2D([0], [0], color='#c4a35a', lw=6, alpha=0.85, label='liquid tangent at C0'))
        title = (
            f'{field.solvent}–{field.solute_x}–{field.solute_y} at T = {iso.T:.0f} K\n'
            'liquid tangent at C0 (gold, zero plane) and common tangent (green)'
        )
    if with_planes and plane is not None and shift is not None:
        xl, yl = plane['x_liquid'], plane['y_liquid']
        xs, ys = plane['x_solid'], plane['y_solid']
        seg = np.array([xs - xl, ys - yl], dtype=np.float64)
        seg_len2 = float(np.dot(seg, seg))
        if seg_len2 > 0:
            t = ((xx - xl) * seg[0] + (yy - yl) * seg[1]) / seg_len2
            nearest = np.stack([xl + t * seg[0], yl + t * seg[1]], axis=0)
            dist_line = np.hypot(xx - nearest[0], yy - nearest[1])
            on_span = (t >= -0.05) & (t <= 1.05)
            near = iso.valid & on_span & (dist_line <= 0.028)
        else:
            near = iso.valid & (np.hypot(xx - xl, yy - yl) <= 0.04)
        z_abs = _masked_plane(
            field.x_lin, field.y_lin, iso.valid,
            (xl, yl, plane['g_liquid']),
            (plane['slope_x'], plane['slope_y']),
            near,
        )
        z_plane, _ref = _subtract_plane(z_abs, field.x_lin, field.y_lin, shift[0], shift[1])
        ax.plot_surface(
            xx, yy, np.ma.masked_invalid(z_plane), color='#0b6e4f', alpha=0.45,
            linewidth=0, antialiased=False, shade=False,
        )
        g_l_show = plane['g_liquid'] - (
            shift[0][2] + shift[1][0] * (xl - x0) + shift[1][1] * (yl - y0)
        )
        g_s_show = plane['g_solid'] - (
            shift[0][2] + shift[1][0] * (xs - x0) + shift[1][1] * (ys - y0)
        )
        ax.plot([xl, xs], [yl, ys], [g_l_show, g_s_show], color='#0b6e4f', lw=2.2)
        ax.scatter(
            [xl, xs], [yl, ys], [g_l_show, g_s_show],
            c='#0b6e4f', marker='D', s=32, depthshade=False,
        )
        handles.append(Line2D([0], [0], color='#0b6e4f', lw=6, alpha=0.9, label='common tangent plane'))
    if t0_segments:
        for xs, ys, zs in _lift_segments(field, iso.gl, t0_segments, shift, (x0, y0)):
            ax.plot(xs, ys, zs, color='#6c3483', lw=2.0)
        handles.append(Line2D([0], [0], color='#6c3483', lw=2, label='T0 (Gs = Gl)'))
    if liquid_xy is not None and len(liquid_xy) >= 2:
        for xs, ys, zs in _lift_segments(field, iso.gl, [np.asarray(liquid_xy, dtype=np.float64)], shift, (x0, y0)):
            ax.plot(xs, ys, zs, color='#1f4e79', lw=2.0)
        handles.append(Line2D([0], [0], color='#1f4e79', lw=2, label='liquidus'))
    if solid_xy is not None and len(solid_xy) >= 2:
        for xs, ys, zs in _lift_segments(field, iso.gs, [np.asarray(solid_xy, dtype=np.float64)], shift, (x0, y0)):
            ax.plot(xs, ys, zs, color='#8c2f39', lw=2.0)
        handles.append(Line2D([0], [0], color='#8c2f39', lw=2, label='solidus'))
    if with_planes and plane is None:
        title += '\ncommon tangent plane outside measured window'
    finite = np.concatenate([
        gl_show[np.isfinite(gl_show)],
        gs_show[np.isfinite(gs_show)],
    ])
    if finite.size:
        z0, z1 = np.percentile(finite, [2, 98])
        pad = 0.12 * (float(z1) - float(z0) + 1.0)
        ax.set_zlim(float(z0) - pad, float(z1) + pad)
    ax.set_xlabel(f'x({field.solute_x})')
    ax.set_ylabel(f'x({field.solute_y})')
    ax.set_zlabel(zlabel, labelpad=10)
    ax.set_title(title)
    ax.view_init(elev=22, azim=-125)
    ax.legend(handles=handles, frameon=False, fontsize=8, loc='upper left')
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)
    return path


def _phase_curve_at_t(records, temperature):
    """Order one isotherm's ray contacts into a composition polyline."""
    here = [item for item in records if abs(item[1] - temperature) < 1e-6]
    here.sort(key=lambda item: item[0])
    if len(here) < 2:
        return None
    return np.array([[item[2], item[3]] for item in here], dtype=np.float64)


def save_region_gif(path, field, dome, t_liquidus=None):
    """Composition-window frames of the dome as temperature falls from the liquidus."""
    import io

    from PIL import Image

    from trist.tangent import same_side_as_c0

    plt = _style()
    by_t = {iso.T: iso for iso in field.isotherms}
    slices = [sl for sl in dome.slices if t_liquidus is None or sl.T <= t_liquidus + 1e-6]
    slices = sorted(slices, key=lambda sl: sl.T, reverse=True)
    if not slices:
        slices = sorted(dome.slices, key=lambda sl: sl.T, reverse=True)
    extras = [(dome.x0, dome.y0)]
    masks = []
    for sl in slices:
        iso = by_t.get(sl.T)
        if iso is None:
            iso = min(field.isotherms, key=lambda item: abs(item.T - sl.T))
        masks.append(iso.valid)
        for seg in iso.contours:
            extras.extend(np.asarray(seg, dtype=np.float64)[:, :2].tolist())
    xlim, ylim = _composition_limits(field, masks, extra_xy=extras)
    frames = []
    from matplotlib.colors import ListedColormap
    from trist.display_smooth import cell_size, smooth_scalar_display
    cell = cell_size(field.x_lin, field.y_lin)
    for sl in slices:
        iso = by_t.get(sl.T)
        if iso is None:
            iso = min(field.isotherms, key=lambda item: abs(item.T - sl.T))
        side = same_side_as_c0(iso.gs, iso.gl, iso.valid, field.x_lin, field.y_lin, dome.x0, dome.y0)
        indicator = np.where(sl.inside & side, 1.0, 0.0)
        xf, yf, shown = smooth_scalar_display(
            field.x_lin, field.y_lin, indicator, iso.valid, hull_valid=iso.valid,
        )
        fig, ax = plt.subplots(figsize=(5.6, 4.8))
        gx, gy = np.meshgrid(xf, yf)
        ax.contourf(
            gx, gy, shown, levels=np.linspace(0.0, 1.0, 64),
            cmap=ListedColormap(['#f3efe6', '#4c78a8']).resampled(64), vmin=0.0, vmax=1.0,
        )
        for seg in iso.contours:
            _plot_arc(ax, seg, cell, c0=(dome.x0, dome.y0), color='#6c3483', lw=1.6)
        ax.scatter([dome.x0], [dome.y0], c='#c0392b', marker='*', s=50, zorder=5)
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
        ax.set_xlabel(f'x({field.solute_x})')
        ax.set_ylabel(f'x({field.solute_y})')
        ax.set_title(f'T = {sl.T:.0f} K    blue = dome on the C0 side of T0')
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=110)
        plt.close(fig)
        buf.seek(0)
        frames.append(Image.open(buf).convert('RGB').copy())
        buf.close()
    if not frames:
        return path
    frames[0].save(
        path, save_all=True, append_images=frames[1:], duration=160, loop=0, optimize=False,
    )
    return path


def save_phase_html(path, field, dome, t_liquidus, liquid, solid, preview_png=None):
    """Interactive (x, y, T) view: T0 surface, liquidus, solidus, and the dome."""
    import plotly.graph_objects as go

    from trist.field import t0_surface

    t0 = t0_surface(field)
    if t_liquidus is not None:
        t0 = np.where(np.isfinite(t0) & (t0 <= t_liquidus + 1e-6), t0, np.nan)
    fig = go.Figure()
    fig.add_trace(go.Surface(
        x=field.x_lin, y=field.y_lin, z=t0,
        opacity=0.55, colorscale='Purples', showscale=False, name='T0',
        hovertemplate='x=%{x:.3f}<br>y=%{y:.3f}<br>T0=%{z:.0f} K',
    ))
    _t_cut, pool = _slices_from_liquidus(field, dome)
    mesh = _dome_display_mesh(field, pool)
    if mesh is not None:
        faces = mesh['faces']
        fig.add_trace(go.Mesh3d(
            x=mesh['x'], y=mesh['y'], z=mesh['z'],
            i=faces[:, 0], j=faces[:, 1], k=faces[:, 2],
            color='#4c78a8', opacity=0.35, name='dome',
            flatshading=False,
            lighting=dict(ambient=0.82, diffuse=0.35, specular=0.05, roughness=0.9),
            hoverinfo='skip',
        ))
    for records, name, color in ((liquid, 'liquidus', '#1f4e79'), (solid, 'solidus', '#8c2f39')):
        first = True
        rays = {}
        for u, temperature, x, y in records:
            rays.setdefault(u, []).append((temperature, x, y))
        for pts in rays.values():
            pts.sort()
            fig.add_trace(go.Scatter3d(
                x=[p[1] for p in pts], y=[p[2] for p in pts], z=[p[0] for p in pts],
                mode='lines', name=name, legendgroup=name, showlegend=first,
                line=dict(color=color, width=4),
            ))
            first = False
    fig.add_trace(go.Scatter3d(
        x=[dome.x0, dome.x0], y=[dome.y0, dome.y0],
        z=[float(np.nanmin(dome.temperatures)), float(t_liquidus if t_liquidus is not None else np.nanmax(dome.temperatures))],
        mode='lines', name='C0', line=dict(color='#c0392b', width=4),
    ))
    top = f'{t_liquidus:.0f} K' if t_liquidus is not None else 'table top'
    xlim, ylim = _composition_limits(
        field, [_window_valid(field, sl) for sl in pool], extra_xy=[(dome.x0, dome.y0)],
    )
    fig.update_layout(
        title=f'T0 surface, liquidus, solidus, and the dome at and below {top}',
        scene=dict(
            xaxis=dict(title=f'x({field.solute_x})', range=list(xlim)),
            yaxis=dict(title=f'x({field.solute_y})', range=list(ylim)),
            zaxis_title='T (K)',
            aspectmode='manual',
            aspectratio=dict(x=1, y=1, z=0.8),
        ),
        legend=dict(itemsizing='constant'),
        margin=dict(l=0, r=0, t=48, b=0),
    )
    fig.write_html(path, include_plotlyjs=True)
    if preview_png:
        _write_phase_preview(preview_png, fig)
    return path


def _write_phase_preview(path, fig):
    """Static view of the interactive phase figure."""
    try:
        fig.write_image(path, width=1200, height=860, scale=1)
        return path
    except Exception:
        return _mpl_phase_preview(path, fig)


def _mpl_phase_preview(path, fig):
    """Used when kaleido cannot render the Plotly figure."""
    plt = _style()
    figm = plt.figure(figsize=(8.2, 6.2))
    ax = figm.add_subplot(111, projection='3d')
    for trace in fig.data:
        if trace.type == 'surface':
            z = np.ma.masked_invalid(np.asarray(trace.z, dtype=np.float64))
            x = np.asarray(trace.x, dtype=np.float64)
            y = np.asarray(trace.y, dtype=np.float64)
            if x.ndim == 1 and y.ndim == 1:
                x, y = np.meshgrid(x, y)
            ax.plot_surface(
                x, y, z, color='#6c3483', alpha=0.28, linewidth=0,
                antialiased=False, shade=False,
            )
        elif trace.type == 'mesh3d':
            tri = np.column_stack([
                np.asarray(trace.i), np.asarray(trace.j), np.asarray(trace.k),
            ])
            surf = ax.plot_trisurf(
                np.asarray(trace.x, dtype=np.float64),
                np.asarray(trace.y, dtype=np.float64),
                np.asarray(trace.z, dtype=np.float64),
                triangles=tri, color='#4c78a8', alpha=0.45,
                linewidth=0, antialiased=False, shade=False,
            )
            surf.set_edgecolor((0, 0, 0, 0))
        elif trace.type == 'scatter3d':
            color = '#333333'
            if trace.line is not None and getattr(trace.line, 'color', None):
                color = trace.line.color
            ax.plot(
                np.asarray(trace.x, dtype=np.float64),
                np.asarray(trace.y, dtype=np.float64),
                np.asarray(trace.z, dtype=np.float64),
                color=color, lw=1.3,
            )
    scene = fig.layout.scene
    ax.set_xlabel(scene.xaxis.title.text if scene and scene.xaxis.title else '')
    ax.set_ylabel(scene.yaxis.title.text if scene and scene.yaxis.title else '')
    ax.set_zlabel(scene.zaxis.title.text if scene and scene.zaxis.title else '')
    ax.set_title(fig.layout.title.text if fig.layout.title else '')
    ax.view_init(elev=28, azim=-58)
    figm.savefig(path, bbox_inches='tight')
    plt.close(figm)
    return path


def save_gibbs_html(path, field, iso, c0, liquid_tangent, plane, t0_segments, liquid_xy, solid_xy):
    """Interactive Gibbs surfaces at one temperature, with T0 and the phase curves."""
    import plotly.graph_objects as go

    x0, y0 = float(c0[0]), float(c0[1])
    shift = None
    if liquid_tangent is not None:
        g0, sx, sy = liquid_tangent
        shift = ((x0, y0, g0), (sx, sy))
        gl, _ref = _subtract_plane(iso.gl, field.x_lin, field.y_lin, shift[0], shift[1])
        gs, _ref = _subtract_plane(iso.gs, field.x_lin, field.y_lin, shift[0], shift[1])
        ztitle = 'G - liquid tangent at C0 (J/mol)'
    else:
        gl = np.array(iso.gl, dtype=np.float64, copy=True)
        gs = np.array(iso.gs, dtype=np.float64, copy=True)
        ztitle = 'G (J/mol)'
    fig = go.Figure()
    fig.add_trace(go.Surface(
        x=field.x_lin, y=field.y_lin, z=gl, opacity=0.75,
        colorscale=[[0, '#d6e2f0'], [1, '#1f4e79']], showscale=False, name='G_l',
    ))
    fig.add_trace(go.Surface(
        x=field.x_lin, y=field.y_lin, z=gs, opacity=0.65,
        colorscale=[[0, '#f3d6d8'], [1, '#8c2f39']], showscale=False, name='G_s',
    ))
    for xs, ys, zs in _lift_segments(field, iso.gl, t0_segments or [], shift, (x0, y0)):
        fig.add_trace(go.Scatter3d(
            x=xs, y=ys, z=zs, mode='lines', name='T0',
            line=dict(color='#6c3483', width=6),
        ))
    if liquid_xy is not None and len(liquid_xy) >= 2:
        for xs, ys, zs in _lift_segments(field, iso.gl, [liquid_xy], shift, (x0, y0)):
            fig.add_trace(go.Scatter3d(
                x=xs, y=ys, z=zs, mode='lines', name='liquidus', line=dict(color='#1f4e79', width=6),
            ))
    if solid_xy is not None and len(solid_xy) >= 2:
        for xs, ys, zs in _lift_segments(field, iso.gs, [solid_xy], shift, (x0, y0)):
            fig.add_trace(go.Scatter3d(
                x=xs, y=ys, z=zs, mode='lines', name='solidus', line=dict(color='#8c2f39', width=6),
            ))
    if shift is not None:
        fig.add_trace(go.Scatter3d(
            x=[x0], y=[y0], z=[0.0], mode='markers', name='C0',
            marker=dict(size=5, color='#c0392b', symbol='diamond'),
        ))
    if plane is not None and shift is not None:
        xl, yl = plane['x_liquid'], plane['y_liquid']
        xs, ys = plane['x_solid'], plane['y_solid']
        g_l = plane['g_liquid'] - (shift[0][2] + shift[1][0] * (xl - x0) + shift[1][1] * (yl - y0))
        g_s = plane['g_solid'] - (shift[0][2] + shift[1][0] * (xs - x0) + shift[1][1] * (ys - y0))
        fig.add_trace(go.Scatter3d(
            x=[xl, xs], y=[yl, ys], z=[g_l, g_s], mode='lines+markers', name='common tangent',
            line=dict(color='#0b6e4f', width=6),
        ))
    fig.update_layout(
        title=f'Gibbs surfaces at {iso.T:.0f} K, with T0 and the solidus/liquidus section',
        scene=dict(
            xaxis_title=f'x({field.solute_x})',
            yaxis_title=f'x({field.solute_y})',
            zaxis_title=ztitle,
        ),
        margin=dict(l=0, r=0, t=48, b=0),
    )
    fig.write_html(path, include_plotlyjs=True)
    return path


def write_figure_set(out_dir, field, dome, binary_scan, binary_c0, temperatures=None):
    from trist.field import zero_contours
    from trist.tangent import _bilinear_value_grad, liquidus_temperature, pick_common_tangent_isotherm, section_phase_lines

    os.makedirs(out_dir, exist_ok=True)
    t_liquidus = liquidus_temperature(
        (sl.T, float(np.nanmin(sl.gap))) for sl in dome.slices if np.isfinite(sl.gap).any()
    )
    iso, plane = pick_common_tangent_isotherm(field, dome.x0, dome.y0)
    if t_liquidus is not None and iso.T > t_liquidus + 1e-6:
        iso = min(
            (item for item in field.isotherms if item.T <= t_liquidus + 1e-6),
            key=lambda item: abs(item.T - t_liquidus),
        )
        plane = None
    sampled = _bilinear_value_grad(field.x_lin, field.y_lin, iso.gl, dome.x0, dome.y0)
    liquid_tangent = None if sampled is None else (sampled[0], sampled[1], sampled[2])
    liquid_pts, solid_pts = section_phase_lines(field, n_rays=7, t_max=t_liquidus)
    t0_segments = zero_contours(
        field.x_lin, field.y_lin, np.where(iso.valid, iso.gs - iso.gl, np.nan),
    )
    liquid_xy = _phase_curve_at_t(liquid_pts, iso.T)
    solid_xy = _phase_curve_at_t(solid_pts, iso.T)
    surface_path = os.path.join(out_dir, '05_gibbs_surfaces_3d.png')
    planes_path = os.path.join(out_dir, '06_gibbs_planes_3d.png')
    paths = {
        'binary': save_binary_tangent(
            os.path.join(out_dir, '00_binary_principle.png'),
            binary_scan, binary_c0,
            solute=field.solute_y, solvent=field.solvent, partner=field.solute_x,
        ),
        'binary_gx': save_binary_gx_series(
            os.path.join(out_dir, '00b_binary_GX_series.png'),
            binary_scan, binary_c0, solute=field.solute_y,
        ),
        'evolution': save_evolution(os.path.join(out_dir, '01_evolution.png'), field, dome)[0],
        'surface': save_surface(os.path.join(out_dir, '02_surface_3d.png'), field, dome),
        'isothermal': save_isotherms(
            os.path.join(out_dir, '03_isothermal.png'), field, dome, temperatures=temperatures,
        ),
        'radial': save_radial(os.path.join(out_dir, '04_radial_TX.png'), field, dome),
        'gibbs_surfaces': save_gibbs_surfaces_3d(
            surface_path, field, iso, (dome.x0, dome.y0),
            liquid_tangent=liquid_tangent, with_planes=False,
        ),
        'gibbs_planes': save_gibbs_surfaces_3d(
            planes_path, field, iso, (dome.x0, dome.y0),
            plane=plane, liquid_tangent=liquid_tangent, with_planes=True,
            t0_segments=t0_segments, liquid_xy=liquid_xy, solid_xy=solid_xy,
        ),
        'gibbs_html': save_gibbs_html(
            os.path.join(out_dir, '07_gibbs_interactive.html'),
            field, iso, (dome.x0, dome.y0), liquid_tangent, plane,
            t0_segments, liquid_xy, solid_xy,
        ),
        'phase_html': save_phase_html(
            os.path.join(out_dir, '08_phases_TX_interactive.html'),
            field, dome, t_liquidus, liquid_pts, solid_pts,
            preview_png=os.path.join(out_dir, '08_phases_TX_preview.png'),
        ),
        'region_gif': save_region_gif(
            os.path.join(out_dir, '09_region_evolution.gif'),
            field, dome, t_liquidus,
        ),
    }
    return paths
