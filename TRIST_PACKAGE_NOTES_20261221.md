# TriST 主程序修订、Windows 封装与 GitHub 发布（2026-12-21）

任务：`thermoq_trist_main_package_github_20261221`。本机仓库 `C:\Users\17868\OneDrive\文档\GitHub\ThermoQ`。科学定义以作者 2026-12-17 目视确认的填色图为准。

## 冻结定义

- 在名义成分 C0 处，作液相 Gibbs 能的切线（二元）或切面（三元）。
- 穹隆是 `{G_solid <= tangent}`。
- 边界是该切线/切面与 `G_solid` 的交线。
- 紫色 T0 只作参照，不是穹隆边界。
- 已确认成分未改：Al–Mg–Si 三元 C0 = `(x(Mg), x(Si)) = (0.0610, 0.0138)`，Al–Si 边 `x(Si)=0.037`；Ti–Fe–Cu 三元 C0 = `(x(Cu), x(Fe)) = (0.0178, 0.0541)`，Ti–Fe 边 `x(Fe)=0.224`。三元 C0 与二元边上的切点不是同一个数。

## 改了哪些文件和 GUI 文字

科学计算仍走已有的 `trist.pipeline.run_pandat_folder` 与 `trist.tangent`。本轮把对外说明、GUI 入口、C0 输入和封装接到这套定义上。

- `trist/__init__.py`：说明改为切线/切面穹隆；导出 `parse_gui_c0` 与 `run_pandat_folder`。
- `trist/criterion.py`：`ΔG^{ls} = Gs − Gl` 只用于 T0 参照；`trapping_mask` 是 T0 内侧，不是穹隆。
- `trist/pipeline.py`：新增 `parse_gui_c0`；`run_pandat_folder` 接受 `c0_x`、`c0_y`、`c0_binary`；日志和 `manifest.json` 写入 `c0_ternary_source` / `c0_binary_source`（`user` 或 `suggested`）。三元两个坐标必须同时给出或同时留空。
- `main.py`：`APP_VERSION = 1.0.3`。Pandat TriST 页增加三元 C0 与二元边成分输入；完全溶质截留按钮、日志和完成提示改为切线/切面定义；默认输出目录为 `TriST_tangent_dome`。`--trist-cst` 仍可在无 GUI 时跑同一套计算。
- `test/test_trist_cst.py`：23 项，覆盖切线穹隆、GUI C0 解析、旧定义不再作为新穹隆、凸包末顶点保留。
- 版本与封装：`README.md`、`requirements.txt`、`packaging/README.md`、`packaging/ThermoQ.spec`、`packaging/thermoq.iss`、`packaging/file_version_info.txt`、`packaging/build_windows.ps1`、`packaging/RELEASE_NOTES_v1.0.3.md`。`ThermoQ.spec` 的 `hiddenimports` 显式列入 `trist` 及其子模块。
- `.gitignore`：忽略 `test/_trist_*/` 与只读哈希快照，避免把确认图和大体积回归结果提交进 git。

未改科学数值的文件（本轮 SHA256 与开工前一致）：

- `trist/display_smooth.py` `9a0564912bfad4adc46c208c47ef5e3523a937dd0f7d1972ad81a14b24a10a73`（`hull_mask` 仍为首点接到末尾、`closed=False`）
- `trist/plots.py` `b7c55188a698727b613056542be2cdeefd94e914e13a42c2e97c8144c9dec761`
- `trist/tangent.py` `71bfbe8d932fc5da27decd540dbcd030a967fd86832ce46af9be40ccb1719293`

2026-12-16 显示平滑与 2026-12-17 覆盖修复保留。未引入 `(Va)c`、Kikuchi–Tani，未编造 D 或 Γ。未改 Q、P、矢量场、CET。

## 旧 `{ΔG ≤ 0}` 路径

旧工作簿流程仍可打开，但不再作为新结果：

- 按钮改为「生成旧版 {ΔG≤0} / T0 工作簿」/ `Build legacy {ΔG≤0} / T0 workbook`。
- 完成提示写明这是旧的 `{ΔG ≤ 0}` / T0 结果，不是新的切线穹隆。
- Visualize TriST 的筛选文字标明「Legacy: only dG ≤ 0 (T0 interior, not the new dome)」。
- Thermo-Calc 的 TriST 页写明：本页不能走新的 C0 切线/切面计算，只生成旧版工作簿。缺 Gibbs 时报错，不补假的 G。新图走 Extract Pandat Results → TriST Zone，数据路径是 Pandat `All table_Gibbs`。

## GUI 如何指定 C0

Pandat TriST 页有三个输入框：三元 C0 的 x、三元 C0 的 y、二元边上的成分。留空则用程序建议值。日志和 `manifest.json` 记录实际用的是 `user` 还是 `suggested`。三元两个坐标只填一个会提示错误。二元边成分与三元 C0 分开填写，程序不会把二者当成同一个数。

回归重算与封装自检传入的是确认成分，manifest 中 `c0_ternary_source` 与 `c0_binary_source` 均为 `user`。

## 回归对照

重算输出在新目录，未覆盖确认图：

- `test/_trist_AlMgSi_COST_mainfix_20261221/`
- `test/_trist_TiFeCu_Bo2013_mainfix_20261221/`

对照目录：

- `test/_trist_AlMgSi_COST_fill_20261217/`
- `test/_trist_TiFeCu_Bo2013_fill_20261217/`

两套 mainfix 与对应 fill 图一致的项目：

| 项目 | Al–Mg–Si COST | Ti–Fe–Cu Bo2013 |
|------|----------------|-----------------|
| definition | At C0, tangent of G_liquid; dome = {G_solid <= tangent}; boundary = intersection of that tangent with G_solid. | 同左 |
| input_sha256 | `886c0014c65b8be6f1c16066436ee00138e6c36d82733cd5665f77e9244ecf16` | `b512c8772c2df1b8665958cc06edf9e3fc1ee8d8f8b2129580263730be13c98c` |
| C0 | `(0.06098942142857143, 0.013778332857142857)`，二元边 `0.03697185983333333` | `(0.01782179142857143, 0.05407648428571429)`，二元边 `0.22427564183333334` |
| 温度窗口 | 300–1000 K，71 个等温面，`ngrid=51` | 300–2000 K，171 个等温面，`ngrid=41` |
| `01` below tangent | 0.00 / 0.71 / 0.77 / 0.77 / 0.84 / 0.93 | 0.00 / 0.61 / 0.45 / 0.40 / 0.48 / 0.55 |
| boundary_audit | 与 fill 图逐项相同，`ok=true` | 与 fill 图逐项相同，`ok=true` |
| letter_ready | false | false |

显示：Al–Mg–Si 的 `01` 填色连续，未见斜切空白；`02` 蓝色穹隆连续。紫色 T0 仍在交线旁作参照。

`python test\test_trist_cst.py`：23 tests，OK。

## 安装包

- 便携程序：`dist\ThermoQ\ThermoQ.exe`
- 安装包：`dist\ThermoQ-1.0.3-Windows-Setup.exe`
- 大小：202669604 字节
- SHA256：`12d76ae0e8eee1211bb8066c0d5035ef85410816500abd589e69584c50a0d5f8`
- 已发布的 `dist\ThermoQ-1.0.2-Windows-Setup.exe` 仍在，大小 180695571 字节，未被覆盖。
- PyInstaller `build\ThermoQ\PYZ-00.toc` 含 `trist`、`trist.pipeline`、`trist.tangent`、`trist.plots` 等模块。

封装后自检：`dist\ThermoQ\ThermoQ.exe --trist-cst` 对 Al–Mg–Si COST 写出完整图集到 `test/_trist_frozen_selfcheck_20261221/`。退出码 0。manifest 定义、C0、`input_sha256`、审计与确认图一致；`01` 的 below tangent 仍为 0.00 / 0.71 / 0.77 / 0.77 / 0.84 / 0.93。

用户手册 PDF 仍为上一版封面版本号；本次发布说明以 README 与 `packaging/RELEASE_NOTES_v1.0.3.md` 为准。

## GitHub

- 程序修订提交：`fa5bc09114505f78190884d09b69e3c6c828ec2a`（`main`，普通 push，未 force push）
- Release：https://github.com/JunHuaBai96/ThermoQ/releases/tag/v1.0.3
- 标题：`ThermoQ 1.0.3 Windows Setup`
- 标签 `v1.0.3` 指向 `fa5bc09114505f78190884d09b69e3c6c828ec2a`
- 附件：`ThermoQ-1.0.3-Windows-Setup.exe`
- 远端附件大小：202669604 字节
- 远端附件 SHA256：`12d76ae0e8eee1211bb8066c0d5035ef85410816500abd589e69584c50a0d5f8`
- 从 Release 下载的 `ThermoQ-1.0.3-Windows-Setup.exe`：202669604 字节，SHA256 `12d76ae0e8eee1211bb8066c0d5035ef85410816500abd589e69584c50a0d5f8`，与本地自检安装包一致
- `v1.0.2` Release 仍在，安装包 `ThermoQ-1.0.2-Windows-Setup.exe` 大小 180695571 字节，SHA256 `cb3156ca136317aae8a3c6553313c42b3e7e4ceb4c22566e7500168a527b1de0`

标签推送后，仓库的 Windows installer 工作流曾用 CI 重建的安装包替换附件。该 CI 文件大小与本地自检通过的安装包不同。已把本地自检通过的 `ThermoQ-1.0.3-Windows-Setup.exe` 重新挂回 Release。此后以页面上的 202669604 字节和上述 SHA256 为准。

本说明文件在 Release 标签之后提交，因此 `v1.0.3` 标签仍指向程序修订提交 `fa5bc0911`。`main` 随后包含本说明。

## 只读图目录和论文

开工时对下列只读目录做了 SHA256 快照（`test/_trist_readonly_hash_20261221.json`）。上传前复核 90 个文件，哈希与大小均未变：

- `test/_trist_AlMgSi_COST/`
- `test/_trist_TiFeCu_Bo2013/`
- `test/_trist_AlMgSi_COST_smooth_20261216/`
- `test/_trist_TiFeCu_Bo2013_smooth_20261216/`
- `test/_trist_AlMgSi_COST_fill_20261217/`
- `test/_trist_TiFeCu_Bo2013_fill_20261217/`

未改 Letter 或主文。本仓库工作树中没有 `Seminar` 目录。未提交 `__pycache__`、`dist/`、`build/`、确认图、回归图、论文稿，以及任何 z-library PDF。未提交 `TRIST_REWRITE_NOTES.md` 与 `scripts/paper_case_exports/`。
