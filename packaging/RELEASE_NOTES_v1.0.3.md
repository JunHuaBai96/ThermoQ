# ThermoQ v1.0.3 — Release notes (vs v1.0.2)

**Tag:** `v1.0.3`  
**Installer:** `ThermoQ-1.0.3-Windows-Setup.exe`  
**Requires:** Windows 10/11 64-bit — **no Python install needed**

## What's new since v1.0.2

### TriST — liquid tangent at C0

Complete solute trapping now uses the liquid Gibbs energy at a composition C0:

- Binary: tangent line of `G_liquid` at C0.
- Ternary: tangent plane of `G_liquid` at C0.
- Dome: `{G_solid <= tangent}`.
- Boundary: intersection of that tangent with `G_solid`.
- Purple T0 (`G_solid = G_liquid`) is a reference only. It is not the dome boundary.

This is not the old `{ΔG = Gs − Gl ≤ 0}` region.

### GUI

- Pandat TriST page: **Complete-trapping figures (tangent at C0)**.
- Ternary C0 and the binary-edge composition can be entered. Blank fields use suggested values; the log and `manifest.json` record `user` or `suggested`.
- Default output folder: `TriST_tangent_dome`.
- **Build legacy {ΔG≤0} / T0 workbook** and **Visualize TriST** still open old workbooks. Those results are labeled as the old definition.
- Thermo-Calc TriST page does not run the new calculation. It only builds the legacy workbook.

### Packaging

- Windows installer and file version resources bumped to **1.0.3**.
- The `trist` package is listed in the PyInstaller hidden imports.

## Upgrade from v1.0.2

1. Install `ThermoQ-1.0.3-Windows-Setup.exe`.
2. Existing `Documents\ThermoQ` plot outputs are unchanged.
3. Re-run Pandat TriST → Complete-trapping figures for the new tangent dome. Old workbooks still open, and remain the old `{ΔG ≤ 0}` / T0 result.

---

## 相对 v1.0.2 的升级说明（中文摘要）

TriST 改为在 C0 处作液相 Gibbs 能的切线（二元）或切面（三元）。穹隆是 `{G_solid ≤ 切线/切面}`，边界是与 `G_solid` 的交线。T0 只作参照，不再把区域写成 `{ΔG ≤ 0}`。

Pandat 的 TriST 页可以填写三元 C0 和二元边上的成分。旧工作簿仍可打开，但界面标明那是旧的 `{ΔG≤0}` / T0 结果。Thermo-Calc 的 TriST 页目前不能走新计算。
