"""Load Pandat All-table Gibbs exports and pair solid with liquid.

Both G_s and G_l are required at the same (T, composition). Rows or files
that lack either value are reported and dropped. Nothing is interpolated
in place of a missing G.
"""

from __future__ import annotations

import hashlib
import os
import re

import numpy as np
import pandas as pd

from trist.coords import canonical_symbol, composition_scale, parse_comp_column, wt_to_mole_fractions

_SOLID_KEYS = ('FCC', 'BCC', 'HCP')


class GibbsLoadError(RuntimeError):
    """Paired Gibbs energies could not be built from the given tables."""


def hash_files(paths):
    """SHA-256 over file bytes, in sorted path order."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(os.path.basename(path).encode('utf-8'))
        digest.update(b'\0')
        with open(path, 'rb') as handle:
            while True:
                chunk = handle.read(1 << 20)
                if not chunk:
                    break
                digest.update(chunk)
    return digest.hexdigest()


def list_pandat_tables(folder):
    if not folder or not os.path.isdir(folder):
        raise GibbsLoadError(f'Gibbs folder does not exist: {folder}')
    paths = []
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(('.csv', '.dat')):
            paths.append(os.path.join(folder, name))
    if not paths:
        raise GibbsLoadError(f'No CSV/DAT Gibbs tables in {folder}')
    return paths


def _find_column(df, names):
    lookup = {str(c).strip().upper(): c for c in df.columns if isinstance(c, str)}
    for name in names:
        hit = lookup.get(str(name).strip().upper())
        if hit is not None:
            return hit
    return None


def _g_columns(df):
    gcols = [c for c in df.columns if isinstance(c, str) and c.strip().startswith('G(')]
    g_liq = None
    for c in gcols:
        if re.search(r'LIQUID', c, re.I):
            g_liq = c
            break
    g_sol = None
    for c in gcols:
        if c == g_liq:
            continue
        upper = c.upper()
        if any(key in upper for key in _SOLID_KEYS):
            g_sol = c
            break
    if g_sol is None:
        for c in gcols:
            if c != g_liq:
                g_sol = c
                break
    return g_liq, g_sol


def _read_pandat_table(path):
    """Pandat exports put a units row under the header."""
    try:
        df = pd.read_csv(path, sep='\t', header=0, skiprows=[1])
    except Exception as exc:
        raise GibbsLoadError(f'{os.path.basename(path)}: {exc}') from exc
    if df.shape[1] < 3:
        df = pd.read_csv(path, sep=None, engine='python', header=0, skiprows=[1])
    return df


def _mole_frame_from_weight(df, wcols, t_col, g_solid, g_liquid, phase):
    """Last resort when a table has w(*) but no x(*). Still requires real G."""
    elements = []
    series = {}
    for col, el in wcols:
        elements.append(el)
        series[el] = pd.to_numeric(df[col], errors='coerce').to_numpy(dtype=np.float64)
    converted = wt_to_mole_fractions(series, scale=None)
    if converted is None:
        raise GibbsLoadError('Weight fractions could not be converted (unknown molar mass).')
    out = pd.DataFrame({
        'T (K)': pd.to_numeric(df[t_col], errors='coerce'),
        'G_solid (J/mol)': g_solid,
        'G_liquid (J/mol)': g_liquid,
        'phase (solid)': phase,
    })
    for el, values in converted.items():
        out[f'x({el})'] = values
    return out


def load_pandat_gibbs_folder(folder, preferred_solid=None, max_files=None, log=None):
    """Pair LIQUID with the stable solid (lowest G_s, optional family preference).

    Returns (merged DataFrame, report dict).
    Mole-fraction columns x(El) are on the 0–1 scale.
    """
    paths = list_pandat_tables(folder)
    if max_files is not None:
        paths = paths[: int(max_files)]
    digest = hash_files(paths)
    skipped = []
    blocks = []
    pref = (preferred_solid or '').strip().upper() or None

    for i, path in enumerate(paths, start=1):
        name = os.path.basename(path)
        if log and (i == 1 or i == len(paths) or i % 80 == 0):
            log(f'读取 Gibbs {i} / {len(paths)}')
        try:
            raw = _read_pandat_table(path)
        except GibbsLoadError as exc:
            skipped.append({'file': name, 'reason': str(exc)})
            continue
        phase_col = _find_column(raw, ['phase_name', 'PHASE', 'PHASE_NAME', 'Phase', 'phasename'])
        t_col = _find_column(raw, ['T', 't', 'Temperature', 'Temp'])
        g_liq_col, g_sol_col = _g_columns(raw)
        if phase_col is None or t_col is None:
            skipped.append({'file': name, 'reason': 'missing phase_name or T'})
            continue
        if g_liq_col is None or g_sol_col is None:
            skipped.append({'file': name, 'reason': 'missing liquid or solid G column; G is not filled'})
            continue
        xcols = []
        for col in raw.columns:
            kind, el = parse_comp_column(col)
            if kind == 'x' and el:
                xcols.append((col, el))
        wcols = []
        for col in raw.columns:
            kind, el = parse_comp_column(col)
            if kind == 'w' and el:
                wcols.append((col, el))
        if len(xcols) < 2 and len(wcols) < 2:
            skipped.append({'file': name, 'reason': 'need at least two composition columns'})
            continue
        paired = _pair_one_table(raw, phase_col, t_col, g_liq_col, g_sol_col, xcols, wcols, pref, name)
        if paired is None or paired.empty:
            skipped.append({'file': name, 'reason': 'no solid/liquid pair at the same (T, C); G is not filled'})
            continue
        blocks.append(paired)

    if not blocks:
        preview = '; '.join(f"{s['file']}: {s['reason']}" for s in skipped[:6])
        raise GibbsLoadError(
            'No paired G_solid and G_liquid. Missing Gibbs energies are not invented. ' + preview
        )
    merged = pd.concat(blocks, ignore_index=True)
    x_names = [c for c in merged.columns if isinstance(c, str) and c.startswith('x(')]
    report = {
        'n_files': len(paths),
        'n_used': len(blocks),
        'n_skipped': len(skipped),
        'skipped': skipped[:40],
        'n_rows': int(len(merged)),
        'input_sha256': digest,
        'elements': [parse_comp_column(c)[1] for c in x_names],
        'library': 'Pandat All table_Gibbs',
        'folder': os.path.abspath(folder),
    }
    return merged, report


def _pair_one_table(raw, phase_col, t_col, g_liq_col, g_sol_col, xcols, wcols, preferred, file_name):
    raw = raw.reset_index(drop=True)
    phase = raw[phase_col].astype(str)
    upper = phase.str.upper()
    temperature = pd.to_numeric(raw[t_col], errors='coerce')
    g_liquid = pd.to_numeric(raw[g_liq_col], errors='coerce')
    g_solid = pd.to_numeric(raw[g_sol_col], errors='coerce')

    if xcols:
        comp = {}
        scale_src = []
        for col, el in xcols:
            values = pd.to_numeric(raw[col], errors='coerce')
            comp[el] = values
            scale_src.append(values.to_numpy(dtype=np.float64))
        scale = composition_scale(np.concatenate(scale_src))
        keys = {}
        for el, values in comp.items():
            keys[f'x({el})'] = (values / scale).round(8)
    else:
        # Weight path: convert first, then pair on mole fraction.
        wmap = {}
        for col, el in wcols:
            wmap[el] = pd.to_numeric(raw[col], errors='coerce').to_numpy(dtype=np.float64)
        converted = wt_to_mole_fractions(wmap, scale=None)
        if converted is None:
            return None
        keys = {f'x({el})': pd.Series(np.round(vals, 8)) for el, vals in converted.items()}

    work = pd.DataFrame(keys)
    work['T (K)'] = temperature.round(6)
    work['G_liquid (J/mol)'] = g_liquid
    work['G_solid (J/mol)'] = g_solid
    work['phase'] = phase
    work['File'] = file_name
    key_cols = ['T (K)'] + list(keys.keys())

    is_liq = upper.str.contains('LIQUID', na=False) & work['G_liquid (J/mol)'].notna()
    is_sol = work['G_solid (J/mol)'].notna() & ~upper.str.contains('LIQUID', na=False)
    solid_family = upper.map(lambda text: any(tok in str(text) for tok in _SOLID_KEYS))
    if bool(solid_family.any()):
        is_sol = is_sol & solid_family

    # Some exports already place both G values on one row.
    both = work['G_liquid (J/mol)'].notna() & work['G_solid (J/mol)'].notna() & ~is_liq
    sol = work.loc[is_sol | both].copy()
    liq = work.loc[is_liq | both, key_cols + ['G_liquid (J/mol)']].copy()
    if sol.empty or liq.empty:
        return None

    if preferred:
        sol['_pref'] = sol['phase'].astype(str).str.upper().str.contains(preferred, na=False).astype(int)
        sol = sol.sort_values(['_pref', 'G_solid (J/mol)'], ascending=[False, True], kind='mergesort')
    else:
        sol = sol.sort_values('G_solid (J/mol)', kind='mergesort')
    sol = sol.groupby(key_cols, as_index=False, sort=False).first()
    liq = liq.sort_values('G_liquid (J/mol)', kind='mergesort')
    liq = liq.groupby(key_cols, as_index=False, sort=False).first()

    keep_sol = key_cols + ['G_solid (J/mol)', 'phase', 'File']
    merged = sol[keep_sol].merge(liq, on=key_cols, how='inner')
    if merged.empty:
        return None
    merged = merged.rename(columns={'phase': 'phase (solid)'})
    merged['phase (liquid)'] = 'LIQUID'
    # Recompute. A pre-existing dG column is never trusted on its own.
    gs = merged['G_solid (J/mol)'].to_numpy(dtype=np.float64)
    gl = merged['G_liquid (J/mol)'].to_numpy(dtype=np.float64)
    if not (np.isfinite(gs).all() and np.isfinite(gl).all()):
        merged = merged[np.isfinite(gs) & np.isfinite(gl)].copy()
        gs = merged['G_solid (J/mol)'].to_numpy(dtype=np.float64)
        gl = merged['G_liquid (J/mol)'].to_numpy(dtype=np.float64)
    merged['dG = G_solid - G_liquid (J/mol)'] = gs - gl
    return merged
