"""Run the rewritten complete-solute-trapping calculation and write figures."""

from __future__ import annotations

import json
import os

from trist.field import build_field
from trist.gibbs_io import GibbsLoadError, load_pandat_gibbs_folder
from trist.plots import write_figure_set
from trist.tangent import (
    audit_tangent_dome,
    binary_edge_samples,
    binary_scan_at_c0,
    suggest_binary_c0,
    suggest_c0,
    tangent_dome,
)


class TristRunError(RuntimeError):
    pass


def _optional_float(text):
    if text is None:
        return None
    value = str(text).strip()
    if not value:
        return None
    return float(value)


def parse_gui_c0(c0_x_text, c0_y_text, c0_binary_text):
    """Parse optional GUI C0 fields.

    Blank ternary fields mean the program suggestion. Both ternary coordinates
    must be filled together. The binary-edge composition is independent: it is
    not the same number as the ternary C0.
    """
    try:
        c0_x = _optional_float(c0_x_text)
        c0_y = _optional_float(c0_y_text)
        c0_binary = _optional_float(c0_binary_text)
    except ValueError as exc:
        raise ValueError('C0 must be a mole fraction, for example 0.0610.') from exc
    if (c0_x is None) != (c0_y is None):
        raise ValueError('Fill both ternary C0 coordinates, or leave both blank to use the suggested value.')
    for name, value in (('c0_x', c0_x), ('c0_y', c0_y), ('c0_binary', c0_binary)):
        if value is not None and (value < 0.0 or value > 1.0):
            raise ValueError(f'{name}={value:g} is outside [0, 1].')
    return c0_x, c0_y, c0_binary


def run_pandat_folder(
    folder,
    out_dir,
    solvent=None,
    solute_x=None,
    solute_y=None,
    ngrid=71,
    library='Pandat / Al-Cu-Li COST',
    temperatures=None,
    max_files=None,
    log=None,
    preferred_solid=None,
    c0_x=None,
    c0_y=None,
    c0_binary=None,
):
    """Load Pandat Gibbs tables and write the tangent-intersection dome.

    At composition C0 the liquid Gibbs energy supplies the tangent line (binary)
    or tangent plane (ternary). The dome is where the solid Gibbs energy lies
    on or below that tangent. The boundary is the intersection.
    """
    if log is None:
        log = lambda _msg: None
    try:
        merged, report = load_pandat_gibbs_folder(
            folder, preferred_solid=preferred_solid, max_files=max_files, log=log,
        )
    except GibbsLoadError as exc:
        raise TristRunError(str(exc)) from exc
    log(f"配对 {report['n_rows']} 行，跳过 {report['n_skipped']} 个文件。")
    field = build_field(
        merged,
        solvent=solvent,
        solute_x=solute_x,
        solute_y=solute_y,
        ngrid=ngrid,
        library=library or report['library'],
        input_sha256=report['input_sha256'],
        note=f"folder={report['folder']}",
    )
    log(
        f"溶剂 {field.solvent}，横轴 x({field.solute_x})，纵轴 x({field.solute_y})，"
        f"{len(field.isotherms)} 个等温面。"
    )
    if c0_x is None or c0_y is None:
        if c0_x is not None or c0_y is not None:
            raise TristRunError('Specify both ternary C0 coordinates, or neither.')
        c0_x, c0_y = suggest_c0(field)
        c0_ternary_source = 'suggested'
        log(
            f'三元 C0 使用建议值：x({field.solute_x})={c0_x:.4f}, '
            f'x({field.solute_y})={c0_y:.4f}'
        )
    else:
        c0_ternary_source = 'user'
        log(
            f'三元 C0 使用用户值：x({field.solute_x})={float(c0_x):.4f}, '
            f'x({field.solute_y})={float(c0_y):.4f}'
        )
    dome = tangent_dome(field, c0_x, c0_y, compute_arcs=True)
    log(f'三元切面穹隆：{len(dome.slices)} 个温度。')
    edge = binary_edge_samples(merged, solute=field.solute_y, solvent_partner=field.solute_x)
    if c0_binary is None:
        c0_binary = suggest_binary_c0(edge)
        c0_binary_source = 'suggested'
        log(
            f'二元边上的成分使用建议值：x({field.solute_y})={c0_binary:.4f}'
            f'（x({field.solute_x})=0 边；与三元 C0 不是同一个数）'
        )
    else:
        c0_binary_source = 'user'
        log(
            f'二元边上的成分使用用户值：x({field.solute_y})={float(c0_binary):.4f}'
            f'（x({field.solute_x})=0 边）'
        )
    binary_scan = binary_scan_at_c0(edge, c0_binary)
    os.makedirs(out_dir, exist_ok=True)
    paths = write_figure_set(
        out_dir, field, dome, binary_scan, c0_binary, temperatures=temperatures,
    )
    audit = audit_tangent_dome(field, merged, dome)
    manifest = {
        'definition': (
            'At C0, tangent of G_liquid; dome = {G_solid <= tangent}; '
            'boundary = intersection of that tangent with G_solid.'
        ),
        'library': library or report['library'],
        'folder': report['folder'],
        'input_sha256': report['input_sha256'],
        'n_files': report['n_files'],
        'n_used': report['n_used'],
        'n_skipped': report['n_skipped'],
        'skipped_preview': report['skipped'],
        'n_rows': report['n_rows'],
        'c0_x': dome.x0,
        'c0_y': dome.y0,
        'c0_binary': c0_binary,
        'c0_ternary_source': c0_ternary_source,
        'c0_binary_source': c0_binary_source,
        'solute_x': field.solute_x,
        'solute_y': field.solute_y,
        'n_isotherms': len(field.isotherms),
        'T_min_K': float(field.temperatures.min()),
        'T_max_K': float(field.temperatures.max()),
        'ngrid': int(len(field.x_lin)),
        'figures': paths,
        'boundary_audit': audit,
        'note': field.note,
        'letter_ready': False,
    }
    manifest_path = os.path.join(out_dir, 'manifest.json')
    with open(manifest_path, 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
    audit_path = os.path.join(out_dir, 'boundary_audit.json')
    with open(audit_path, 'w', encoding='utf-8') as handle:
        json.dump(audit, handle, ensure_ascii=False, indent=2)
    if not audit['ok']:
        raise TristRunError(
            'Intersection-arc samples are not on G_s = liquid tangent, or the sign check failed. '
            f'See {audit_path}'
        )
    log(f'图已写入 {out_dir}')
    return manifest


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(
        description='Tangent-intersection trapping dome from Pandat Gibbs tables.',
    )
    parser.add_argument('--folder', required=True, help='All table_Gibbs folder')
    parser.add_argument('--out', required=True, help='Output directory for PNG and manifest')
    parser.add_argument('--solvent', default=None, help='Solvent / vertex element, e.g. Al')
    parser.add_argument('--solute-x', default=None)
    parser.add_argument('--solute-y', default=None)
    parser.add_argument('--ngrid', type=int, default=71)
    parser.add_argument('--library', default='Pandat / Al-Cu-Li COST')
    parser.add_argument('--c0-x', type=float, default=None, help='Ternary C0, mole fraction of the x solute')
    parser.add_argument('--c0-y', type=float, default=None, help='Ternary C0, mole fraction of the y solute')
    parser.add_argument('--c0-binary', type=float, default=None, help='Binary-edge C0, solute mole fraction')
    parser.add_argument('--max-files', type=int, default=None)
    args = parser.parse_args(argv)
    manifest = run_pandat_folder(
        args.folder,
        args.out,
        solvent=args.solvent,
        solute_x=args.solute_x,
        solute_y=args.solute_y,
        ngrid=args.ngrid,
        library=args.library,
        c0_x=args.c0_x,
        c0_y=args.c0_y,
        c0_binary=args.c0_binary,
        max_files=args.max_files,
        log=print,
    )
    print('input_sha256', manifest['input_sha256'])
    print('C0 ternary', manifest['c0_x'], manifest['c0_y'])
    print('C0 binary', manifest['c0_binary'])
    print('median |Gs - tangent|', manifest['boundary_audit']['median_abs_Gs_minus_tangent'])
    return 0
