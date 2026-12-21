"""Mole-fraction coordinates, simplex mask, and rays from the solvent vertex."""

from __future__ import annotations

import re

import numpy as np

from periodic_table import PERIODIC_TABLE

_SYMBOL = {k.upper(): k for k in PERIODIC_TABLE}


def canonical_symbol(symbol):
    if symbol is None:
        return ''
    key = str(symbol).strip().upper()
    return _SYMBOL.get(key, key[:1].upper() + key[1:].lower() if key else '')


def parse_comp_column(name):
    """'x(Cu)' / 'w(AL)' → ('x'|'w', 'Cu') or (None, None)."""
    if not isinstance(name, str):
        return None, None
    m = re.match(r'^\s*([xw])\(\s*([A-Za-z]{1,3})\s*\)\s*$', name.strip(), re.IGNORECASE)
    if not m:
        return None, None
    return m.group(1).lower(), canonical_symbol(m.group(2))


def composition_scale(values, fallback=1.0):
    """1.0 for mole/mass fraction, 100.0 for percent."""
    arr = np.asarray(values, dtype=np.float64).ravel()
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return float(fallback)
    if float(np.nanmax(arr)) > 1.5:
        return 100.0
    return 1.0


def wt_to_mole_fractions(w_by_el, scale=None):
    """Weight fraction or weight percent → mole fractions that sum to 1.

    Returns None if any element has no molar mass. Does not invent compositions.
    """
    if not w_by_el:
        return None
    els = list(w_by_el.keys())
    canon = []
    for el in els:
        c = canonical_symbol(el)
        if c not in PERIODIC_TABLE:
            return None
        canon.append(c)
    arrays = {c: np.asarray(w_by_el[el], dtype=np.float64) for c, el in zip(canon, els)}
    if scale is None:
        scale = composition_scale(np.concatenate([a.ravel() for a in arrays.values()]))
    moles = []
    for c in canon:
        moles.append(arrays[c] / float(scale) / float(PERIODIC_TABLE[c]['mass']))
    moles = np.stack(moles, axis=0)
    total = np.sum(moles, axis=0)
    bad = ~np.isfinite(total) | (total <= 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        xf = moles / total
    xf[:, bad] = np.nan
    return {c: xf[i] for i, c in enumerate(canon)}


def simplex_mask(x, y, total=1.0, atol=None):
    """x ≥ 0, y ≥ 0, x + y ≤ total (solvent mole fraction ≥ 0)."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    tot = float(total)
    if atol is None:
        atol = max(1e-9, 1e-8 * abs(tot))
    return (x >= -atol) & (y >= -atol) & ((x + y) <= (tot + atol))


def solvent_mole_fraction(x_solute_a, x_solute_b):
    return 1.0 - np.asarray(x_solute_a, dtype=np.float64) - np.asarray(x_solute_b, dtype=np.float64)


def ternary_cartesian(x_solute_a, x_solute_b, solute_a_vertex='left'):
    """Map mole fractions onto an equilateral triangle.

    Solvent vertex is the top. solute_a is the bottom-left vertex,
    solute_b the bottom-right vertex. Inputs are solute mole fractions;
    the solvent fraction is the complement.
    """
    xa = np.asarray(x_solute_a, dtype=np.float64)
    xb = np.asarray(x_solute_b, dtype=np.float64)
    xs = solvent_mole_fraction(xa, xb)
    height = np.sqrt(3.0) / 2.0
    # vertices: solute_a (0, 0), solute_b (1, 0), solvent (0.5, height)
    X = xa * 0.0 + xb * 1.0 + xs * 0.5
    Y = xa * 0.0 + xb * 0.0 + xs * height
    return X, Y


def ray_mole_fractions(u, s):
    """Compositions on a ray from the pure solvent.

    s = x_a + x_b is the total solute mole fraction (0 at the solvent vertex).
    u = x_b / (x_a + x_b) is the fraction of that solute which is solute b.
    u = 0 runs toward pure solute a; u = 1 runs toward pure solute b.
    """
    s = np.asarray(s, dtype=np.float64)
    u = float(u)
    if not (0.0 <= u <= 1.0):
        raise ValueError('ray fraction u must be in [0, 1]')
    x_b = s * u
    x_a = s * (1.0 - u)
    return x_a, x_b
