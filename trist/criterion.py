"""Same-composition Gibbs difference, used only as the T0 reference.

Symbol:
    ΔG^{ls}(C, T) = G_s(C, T) − G_l(C, T)

T0 is the zero level set ΔG^{ls} = 0. The set {ΔG^{ls} ≤ 0} is the
solid-stable side of T0. Neither set defines the TriST trapping dome.

The dome is computed in trist.tangent: at C0, take the liquid tangent
line or plane; the dome is {G_solid <= that tangent}; the boundary is
the intersection. Purple T0 curves on the figures are a reference only.
"""

from __future__ import annotations

import numpy as np


def delta_g_ls(g_solid, g_liquid):
    """ΔG^{ls} = G_s − G_l at the same composition and temperature.

    Missing Gibbs energies stay NaN. This function never invents a G value.
    """
    gs = np.asarray(g_solid, dtype=np.float64)
    gl = np.asarray(g_liquid, dtype=np.float64)
    out = np.full(np.broadcast(gs, gl).shape, np.nan, dtype=np.float64)
    ok = np.isfinite(gs) & np.isfinite(gl)
    out[ok] = gs[ok] - gl[ok]
    return out


def trapping_mask(dg, valid=None):
    """T0-reference mask: ΔG^{ls} ≤ 0 on valid samples. Not the TriST dome."""
    dg = np.asarray(dg, dtype=np.float64)
    if valid is None:
        valid = np.isfinite(dg)
    else:
        valid = np.asarray(valid, dtype=bool) & np.isfinite(dg)
    inside = valid & (dg <= 0.0)
    return inside, dg, valid


def analytic_binary_t0(composition):
    """Synthetic T0(C) / K for the binary self-check. C is solute mole fraction."""
    c = np.asarray(composition, dtype=np.float64)
    return 1000.0 - 600.0 * c


def analytic_binary_delta_g(composition, temperature):
    """ΔG^{ls} = α (T − T0(C)), α = 8 J/mol/K > 0.

    Then ΔG^{ls} ≤ 0 exactly when T ≤ T0(C): the trapping region sits under T0
    and grows as temperature falls from the pure-solvent melting point.
    """
    c = np.asarray(composition, dtype=np.float64)
    t = np.asarray(temperature, dtype=np.float64)
    return 8.0 * (t - analytic_binary_t0(c))


def analytic_binary_g_liquid(composition, temperature):
    """Smooth liquid curve used only to draw the binary G–C schematic."""
    c = np.asarray(composition, dtype=np.float64)
    # temperature is accepted so each isotherm can sit on its own panel;
    # the mixing shape is composition-driven for a readable crossing.
    _ = temperature
    return 1800.0 * (c - 0.35) ** 2 + 40.0 * c


def analytic_binary_g_solid(composition, temperature):
    """G_s = G_l + ΔG^{ls}. The sign of ΔG^{ls} is the trapping criterion."""
    return analytic_binary_g_liquid(composition, temperature) + analytic_binary_delta_g(
        composition, temperature
    )


def analytic_ternary_t0(x_solute_a, x_solute_b):
    """Synthetic T0(x, y) / K. Pure solvent (0, 0) melts at 1000 K."""
    x = np.asarray(x_solute_a, dtype=np.float64)
    y = np.asarray(x_solute_b, dtype=np.float64)
    return 1000.0 - 500.0 * x - 700.0 * y


def analytic_ternary_delta_g(x_solute_a, x_solute_b, temperature):
    """ΔG^{ls} = α (T − T0), so the region is T ≤ T0 inside the simplex."""
    t0 = analytic_ternary_t0(x_solute_a, x_solute_b)
    t = np.asarray(temperature, dtype=np.float64)
    return 6.0 * (t - t0)
