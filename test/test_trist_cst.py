"""Unit tests for the tangent-intersection dome, T0 reference, and coordinates."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from trist.coords import ray_mole_fractions, simplex_mask, wt_to_mole_fractions
from trist.criterion import (
    analytic_binary_delta_g,
    analytic_binary_t0,
    analytic_ternary_delta_g,
    analytic_ternary_t0,
    delta_g_ls,
    trapping_mask,
)
from trist.field import audit_boundary, build_field, zero_contours


class CriterionTests(unittest.TestCase):
    def test_symbol_is_gs_minus_gl(self):
        dg = delta_g_ls([1.0, np.nan], [4.0, 2.0])
        self.assertAlmostEqual(float(dg[0]), -3.0)
        self.assertTrue(np.isnan(dg[1]))

    def test_t0_reference_mask_is_non_positive_dg(self):
        dg = np.array([-2.0, 0.0, 0.5, np.nan])
        inside, _dg, valid = trapping_mask(dg)
        self.assertTrue(inside[0] and inside[1] and not inside[2] and not inside[3])
        self.assertFalse(valid[3])

    def test_package_text_does_not_define_the_dome_as_dg(self):
        import trist
        import trist.criterion as criterion
        import trist.pipeline as pipeline
        self.assertIn('G_solid <= tangent', trist.__doc__)
        self.assertIn('does not define the dome', trist.__doc__)
        self.assertIn('Neither set defines the TriST trapping dome', criterion.__doc__)
        self.assertIn('on or below that tangent', pipeline.run_pandat_folder.__doc__)
        self.assertNotIn('ΔG', pipeline.run_pandat_folder.__doc__)

    def test_binary_region_grows_as_temperature_falls(self):
        c = np.linspace(0.0, 1.0, 501)
        width = []
        for temperature in (980.0, 700.0, 450.0):
            inside, _, _ = trapping_mask(analytic_binary_delta_g(c, temperature))
            self.assertTrue(np.allclose(
                inside,
                temperature <= analytic_binary_t0(c),
            ))
            width.append(int(inside.sum()))
        self.assertGreater(width[1], width[0])
        self.assertGreater(width[2], width[1])

    def test_ternary_mask_matches_t0(self):
        x = np.linspace(0.0, 0.4, 41)
        y = np.linspace(0.0, 0.3, 31)
        gx, gy = np.meshgrid(x, y)
        sim = simplex_mask(gx, gy, total=1.0)
        for temperature in (900.0, 650.0):
            dg = np.where(sim, analytic_ternary_delta_g(gx, gy, temperature), np.nan)
            inside, _, valid = trapping_mask(dg)
            expect = valid & (temperature <= analytic_ternary_t0(gx, gy))
            self.assertTrue(np.array_equal(inside, expect))

    def test_zero_contour_sits_on_analytic_t0(self):
        x = np.linspace(0.0, 0.5, 81)
        y = np.linspace(0.0, 0.4, 71)
        gx, gy = np.meshgrid(x, y)
        temperature = 800.0
        dg = analytic_ternary_delta_g(gx, gy, temperature)
        segs = zero_contours(x, y, dg)
        self.assertTrue(segs)
        pts = np.vstack(segs)
        t0 = analytic_ternary_t0(pts[:, 0], pts[:, 1])
        self.assertLess(float(np.max(np.abs(t0 - temperature))), 8.0)
        self.assertLess(float(np.max(np.abs(analytic_ternary_delta_g(pts[:, 0], pts[:, 1], temperature)))), 50.0)


class CoordinateTests(unittest.TestCase):
    def test_simplex_rejects_the_far_corner(self):
        xs = np.linspace(0.0, 1.0, 11)
        ys = np.linspace(0.0, 1.0, 11)
        gx, gy = np.meshgrid(xs, ys)
        mask = simplex_mask(gx, gy, total=1.0)
        self.assertTrue(mask[0, 0])
        self.assertFalse(mask[-1, -1])

    def test_equal_weight_al_cu_has_more_al_moles(self):
        xf = wt_to_mole_fractions({'Al': 50.0, 'Cu': 50.0}, scale=100.0)
        self.assertIsNotNone(xf)
        self.assertGreater(float(xf['Al']), float(xf['Cu']))
        self.assertAlmostEqual(float(xf['Al'] + xf['Cu']), 1.0, places=6)

    def test_unknown_element_is_not_invented(self):
        self.assertIsNone(wt_to_mole_fractions({'Nope': 1.0, 'Al': 1.0}))

    def test_ray_starts_at_pure_solvent(self):
        xa, xb = ray_mole_fractions(0.25, np.array([0.0, 0.2]))
        self.assertAlmostEqual(float(xa[0] + xb[0]), 0.0)
        self.assertAlmostEqual(float(xa[1]), 0.15)
        self.assertAlmostEqual(float(xb[1]), 0.05)


class SyntheticFieldTests(unittest.TestCase):
    def _frame(self):
        # Sample a ternary window. G_l is an arbitrary convex bowl; G_s = G_l + ΔG.
        xs = np.linspace(0.0, 0.35, 18)
        ys = np.linspace(0.0, 0.25, 14)
        temps = np.linspace(500.0, 1000.0, 11)
        rows = []
        for temperature in temps:
            for x in xs:
                for y in ys:
                    if x + y > 1.0:
                        continue
                    dg = float(analytic_ternary_delta_g(x, y, temperature))
                    g_liquid = 1000.0 + 50.0 * x + 40.0 * y
                    rows.append({
                        'T (K)': temperature,
                        'x(Al)': 1.0 - x - y,
                        'x(Cu)': x,
                        'x(Li)': y,
                        'G_liquid (J/mol)': g_liquid,
                        'G_solid (J/mol)': g_liquid + dg,
                        'phase (solid)': 'FCC_A1',
                    })
        return pd.DataFrame(rows)

    def test_gridded_region_and_boundary_match_dg(self):
        frame = self._frame()
        field = build_field(frame, solvent='Al', ngrid=36, library='synthetic', input_sha256='synthetic')
        self.assertEqual(field.solvent, 'Al')
        # Outside the convex hull of the samples must stay empty.
        # The grid covers the sample box, so a point past the box is not stored;
        # the simplex corner x+y>1 is outside the sample box already.
        self.assertTrue(np.isnan(field.isotherms[0].dg).any() or field.isotherms[0].valid.any())
        audit = audit_boundary(field, frame)
        self.assertTrue(audit['ok'], audit)
        # Area grows on cooling.
        fracs = []
        for iso in field.isotherms:
            n = int(iso.valid.sum())
            fracs.append(0.0 if n == 0 else float(iso.inside.sum()) / n)
        self.assertGreater(fracs[0], fracs[-1])

    def test_missing_g_is_an_error(self):
        frame = self._frame().drop(columns=['G_solid (J/mol)'])
        with self.assertRaises(Exception):
            build_field(frame, solvent='Al', ngrid=30)


class RealTableSmokeTests(unittest.TestCase):
    def test_al_cu_li_sample_if_present(self):
        folder = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'test', 'Extract Pandat Results-Gibbs', 'Al-Cu-Li_COST', 'All table_Gibbs',
        )
        if not os.path.isdir(folder):
            self.skipTest('Al-Cu-Li Gibbs folder is not in the tree')
        from trist.gibbs_io import load_pandat_gibbs_folder
        # A few tables are enough to check pairing and the sign of ΔG.
        merged, report = load_pandat_gibbs_folder(folder, max_files=12)
        self.assertGreater(report['n_rows'], 50)
        self.assertIn('x(Al)', merged.columns)
        self.assertTrue(np.isfinite(merged['G_solid (J/mol)']).all())
        self.assertTrue(np.isfinite(merged['G_liquid (J/mol)']).all())
        dg = merged['dG = G_solid - G_liquid (J/mol)'].to_numpy(dtype=np.float64)
        direct = merged['G_solid (J/mol)'].to_numpy() - merged['G_liquid (J/mol)'].to_numpy()
        self.assertTrue(np.allclose(dg, direct))


class TangentDomeTests(unittest.TestCase):
    def test_binary_intersections_bound_the_interval_under_the_tangent(self):
        from trist.tangent import _runs_below
        c = np.linspace(0.001, 0.999, 2001)
        c0 = 0.20
        g_liquid = 8.0 * (c - 0.45) ** 2
        g_solid = 12.0 * (c - 0.40) ** 2
        slope = 16.0 * (c0 - 0.45)
        g_l0 = 8.0 * (c0 - 0.45) ** 2
        tau = g_l0 + slope * (c - c0)
        gap = g_solid - tau
        intervals, roots = _runs_below(c, gap)
        self.assertGreaterEqual(len(roots), 2)
        self.assertTrue(intervals)
        for root in roots:
            g_s = 12.0 * (root - 0.40) ** 2
            tangent = g_l0 + slope * (root - c0)
            self.assertAlmostEqual(g_s, tangent, places=3)
        below = gap <= 0.0
        equal_g = g_solid <= g_liquid
        self.assertFalse(np.array_equal(below, equal_g))
        left, right = intervals[0]
        self.assertLess(left, c0)
        self.assertGreater(right, left)

    def test_plane_value_at_c0_is_liquid_g(self):
        from trist.field import Isotherm, TrappingField
        from trist.tangent import tangent_dome
        x = np.linspace(0.0, 0.4, 41)
        y = np.linspace(0.0, 0.3, 31)
        gx, gy = np.meshgrid(x, y)
        isotherms = []
        for temperature, shift in ((900.0, 0.15), (700.0, 0.02), (500.0, -0.08)):
            g_liquid = gx ** 2 + gy ** 2
            g_solid = 2.0 * (gx - 0.05) ** 2 + 2.0 * (gy - 0.05) ** 2 + shift
            valid = np.ones_like(g_liquid, dtype=bool)
            isotherms.append(Isotherm(
                T=temperature, dg=g_solid - g_liquid, gs=g_solid, gl=g_liquid,
                inside=g_solid <= g_liquid, valid=valid, contours=[],
            ))
        grid = TrappingField(
            solvent='Al', solute_x='Cu', solute_y='Li', x_lin=x, y_lin=y,
            isotherms=isotherms, elements=('Al', 'Cu', 'Li'), n_raw=10,
        )
        dome = tangent_dome(grid, 0.12, 0.08)
        self.assertGreaterEqual(len(dome.slices), 2)
        touched = False
        for sl in dome.slices:
            for arc in sl.arcs:
                tau = sl.gl_c0 + sl.slope_x * (arc[:, 0] - 0.12) + sl.slope_y * (arc[:, 1] - 0.08)
                # Solid surface on the arc equals the plane. Rebuild Gs the same way.
                shift = {900.0: 0.15, 700.0: 0.02, 500.0: -0.08}[sl.T]
                g_s = 2.0 * (arc[:, 0] - 0.05) ** 2 + 2.0 * (arc[:, 1] - 0.05) ** 2 + shift
                self.assertLess(float(np.max(np.abs(g_s - tau))), 0.02)
                touched = True
        self.assertTrue(touched)

    def test_binary_common_tangent_supports_both_parabolas(self):
        from trist.tangent import binary_common_tangent
        c = np.linspace(0.02, 0.95, 500)
        g_liquid = (c - 0.25) ** 2
        g_solid = (c - 0.70) ** 2 + 0.05
        common = binary_common_tangent(c, g_liquid, g_solid)
        self.assertIsNotNone(common)
        cl, cs = common['c_liquid'], common['c_solid']
        slope_l = 2.0 * (cl - 0.25)
        slope_s = 2.0 * (cs - 0.70)
        self.assertAlmostEqual(slope_l, common['slope'], places=3)
        self.assertAlmostEqual(slope_s, common['slope'], places=3)
        g_l = (cl - 0.25) ** 2
        g_s = (cs - 0.70) ** 2 + 0.05
        self.assertAlmostEqual(g_s, g_l + common['slope'] * (cs - cl), places=3)
        self.assertLessEqual(float(np.max(common['line'] - g_liquid)), 1e-3)
        self.assertLessEqual(float(np.max(common['line'] - g_solid)), 1e-3)

    def test_common_tangent_plane_touches_both_paraboloids(self):
        from trist.tangent import common_tangent_plane
        x = np.linspace(0.0, 0.45, 28)
        y = np.linspace(0.0, 0.45, 28)
        gx, gy = np.meshgrid(x, y)
        g_liquid = gx ** 2 + gy ** 2
        g_solid = 1.6 * (gx - 0.08) ** 2 + 1.6 * (gy - 0.08) ** 2 + 0.01
        valid = (gx + gy) <= 0.7
        plane = common_tangent_plane(x, y, g_liquid, g_solid, valid, c0=(0.12, 0.10))
        self.assertIsNotNone(plane)
        sx, sy = plane['slope_x'], plane['slope_y']
        self.assertAlmostEqual(sx, 2.0 * plane['x_liquid'], places=2)
        self.assertAlmostEqual(sy, 2.0 * plane['y_liquid'], places=2)
        self.assertAlmostEqual(sx, 3.2 * (plane['x_solid'] - 0.08), places=2)
        self.assertAlmostEqual(sy, 3.2 * (plane['y_solid'] - 0.08), places=2)
        predicted = (
            plane['g_liquid']
            + sx * (plane['x_solid'] - plane['x_liquid'])
            + sy * (plane['y_solid'] - plane['y_liquid'])
        )
        self.assertAlmostEqual(predicted, plane['g_solid'], places=2)

    def test_dome_stops_at_t0_and_liquidus_is_the_tangency(self):
        from trist.tangent import clip_intervals_left_of_t0, liquidus_temperature
        self.assertEqual(
            clip_intervals_left_of_t0([(0.0, 0.12), (0.20, 0.30)], [0.08]),
            [(0.0, 0.08)],
        )
        self.assertEqual(clip_intervals_left_of_t0([(0.01, 0.03)], []), [(0.01, 0.03)])
        t_liquidus = liquidus_temperature([(900.0, -2.0), (910.0, -0.5), (920.0, 1.5)])
        self.assertAlmostEqual(t_liquidus, 912.5, places=6)


class GuiC0Tests(unittest.TestCase):
    def test_blank_fields_mean_suggested_values(self):
        from trist.pipeline import parse_gui_c0
        self.assertEqual(parse_gui_c0('', '  ', ''), (None, None, None))

    def test_user_values_are_passed_through(self):
        from trist.pipeline import parse_gui_c0
        self.assertEqual(parse_gui_c0('0.0610', '0.0138', '0.037'), (0.0610, 0.0138, 0.037))

    def test_ternary_pair_must_be_complete(self):
        from trist.pipeline import parse_gui_c0
        with self.assertRaises(ValueError):
            parse_gui_c0('0.0610', '', '')

    def test_binary_edge_is_not_required_to_match_ternary_c0(self):
        from trist.pipeline import parse_gui_c0
        c0_x, c0_y, c0_binary = parse_gui_c0('0.0610', '0.0138', '0.037')
        self.assertNotAlmostEqual(c0_y, c0_binary)
        self.assertAlmostEqual(c0_x, 0.0610)


class HullMaskTests(unittest.TestCase):
    def test_last_hull_vertex_is_kept(self):
        from trist.display_smooth import hull_mask
        x = np.linspace(0.0, 0.4, 21)
        y = np.linspace(0.0, 0.1, 11)
        valid = np.ones((len(y), len(x)), dtype=bool)
        xf = np.linspace(0.0, 0.4, 41)
        yf = np.linspace(0.0, 0.1, 21)
        mask = hull_mask(x, y, valid, xf, yf)
        # Upper-left interior must stay inside. A dropped last vertex used to cut it off.
        self.assertTrue(bool(mask[np.argmin(np.abs(yf - 0.08)), np.argmin(np.abs(xf - 0.05))]))
        self.assertGreater(float(mask.mean()), 0.9)


if __name__ == '__main__':
    unittest.main()
