<div align="center">

<img src="assets/banner.zh-CN.svg" width="100%" alt="expdiff · 是分数变了，还是单位变了？">

[English](README.md) · **简体中文** · [CI](https://github.com/llwwx/expdiff/actions/workflows/ci.yml) · [许可](LICENSE)

**按键对齐两版实验表，区分量纲错误、缺失行、噪声和指标退步。**

</div>

**1 分钟上手 · 新结果是否漏掉了测试集？** 对比[旧表](examples/broken/09_incomplete_run/v1.csv)和[新表](examples/broken/09_incomplete_run/v2.csv)，验证集准确率从 0.80 升到 0.83，但测试集整行和 RMSE 整列都消失了。在项目根目录用 Python 3.9+ 运行以下命令。

```bash
python -m pip install .
expdiff examples/broken/09_incomplete_run/v1.csv examples/broken/09_incomplete_run/v2.csv --key dataset --require-baseline
```

```text
expdiff: error: incomplete baseline: 1 row(s) [["Test"]], 1 column(s) ["rmse"]
```

`--require-baseline` 在写入报告前检查对齐后的行键和列名，缺失时返回 `2`，允许新增行列。建议用 `--key` 指定稳定的主键。这项检查不统计每个随机种子，也不逐个验证单元格。加上 `--fail-on-regression` 还能检查指标退化。离线打开[演示页](space/index.html)，选择 **09 Incomplete Run**，勾选 **Require baseline** 即可复现。

[下载演示视频 · 34.4 秒 · 1080p · 3.3 MB](https://github.com/llwwx/expdiff/releases/download/showcase-20261230/expdiff-demo.mp4) · [双语字幕](https://github.com/llwwx/expdiff/releases/download/showcase-20261230/expdiff-demo.vtt) · [实测导出 `expdiff.json`](https://github.com/llwwx/expdiff/releases/download/showcase-20261230/expdiff.json) · [发布页](https://github.com/llwwx/expdiff/releases/tag/showcase-20261230)

<a href="https://github.com/llwwx/expdiff/releases/tag/showcase-20261230"><img src="assets/preview.webp" alt="分数上升的同时，测试集还在吗？" width="100%"></a>

解压仓库后，双击 [assets/watch.html](assets/watch.html) 可按章节播放，也可选取已下载的 MP4 离线观看。

<div align="center">

[为什么需要 expdiff？](#为什么需要-expdiff) · [快速上手](#快速上手) · [解读结果](#解读结果) · [输入、输出与退出码](#输入输出与退出码) · [发布前验证](#发布前验证)

</div>

## 为什么需要 expdiff？


在论文消融、模型迭代和 CI 评测中，常规的 `git diff` 或简单的 `v2 - v1` 脚本会静默放过大量致命错误：

| 典型陷阱（见 [`examples/broken/`](examples/broken/)） | 原始表片段（`A → B`） | 朴素 `git` / `v2 − v1` | `expdiff` 语义判定与审计 |
|---|---|---|---|
| **01 量纲错配** | `OA`: `0.8942 → 89.10` | 误报 `+88.21` 暴涨 | `ANOMALY` · `SCALE_MISMATCH`（提示 `x100? -0.32`） |
| **02 极性反转** | `RMSE`: `2.104 → 2.391` | 误报 `+0.287` 提升 | `REGRESSED`（自动识别 `RMSE ↓` 越小越好） |
| **03 行列重排与 `±` 写法** | 行倒序、列重排、`±` 改为 `+-` | 100% 文本行报红 | 按主键对齐，精准定位仅 `Ours` 变化（`+0.92 mIoU`） |
| **04 种子噪声** | `Acc`: `94.12±0.65 → 94.16±0.65` | 误报 `+0.04` 涨点 | `NOISE`（`|+0.04| ≤ 2.0 × 合并 σ = 1.30`） |
| **05 子集隐藏退化** | `Overall +0.80`, `Hard −8.50` | 总指标看似上涨 | `HIDDEN_REGRESSION`（CI 门禁拦截 **FAIL**） |
| **06 不公平开销对比** | `Latency`: `18.4 (V100) → 11.2 (A100)` | 误报加速 `−39%` | `ANOMALY` · `HARDWARE_CHANGED` + `OVERHEAD_MISSING` |
| **07 原始多种子日志** | 每个 `(task, method)` 5 条 `JSONL` | 无法按行相减 | 行序无关聚合为 `mean ± 样本 std` 后对比 |

---

<p align="center">
  <img src="assets/concept.zh-CN.svg" width="960" alt="先核对计分单位，再比较结果">
</p>

## 快速上手

Python 3.9 及以上，从仓库安装后检查自带失败案例：

```bash
git clone https://github.com/llwwx/expdiff.git
cd expdiff
python -m pip install .
expdiff examples/broken/01_scale_mismatch/v1.csv examples/broken/01_scale_mismatch/v2.csv --fail-on-regression --no-color
```

实际输出摘要：

```text
= unchanged 4  ! anomaly 8
! SCALE_MISMATCH: oa: 4 cell(s) mix a [0,1] ratio with a [0,100] percentage
! SCALE_MISMATCH: aa: 4 cell(s) mix a [0,1] ratio with a [0,100] percentage
```

预期退出码 `1`。这不是性能真实提升，而是 OA 和 AA 的量纲混用。正常 LaTeX 样例可验证预期退出码 `0`：

```bash
expdiff examples/healthy/v1.tex examples/healthy/v2.tex --fail-on-regression --no-color
```

对于自己的实验表，常用命令为 `expdiff old.csv new.csv --key dataset,method --fail-on-regression`；也可追加 `--json` 获得完整机器可读报告。使用自带表格应在仓库目录中运行，离线网页演示需在本地打开。

<p align="center">
  <img src="assets/demo.zh-CN.svg" width="960" alt="examples/broken/01_scale_mismatch · CSV">
</p>

终端示例的工作目录为 `examples/broken/01_scale_mismatch/`。[消融报告](docs/ablation_report.md) · [重构报告](docs/refactor_report.md) · [离线演示](space/index.html)

## 解读结果

四行的 OA 和 AA 从比例换成了百分数，Kappa 则完全不变。对整张表统一乘 100 会破坏原本正确的列。

```python
from expdiff import diff_tables, read_path

folder = "examples/broken/01_scale_mismatch/"
report = diff_tables(read_path(folder + "v1.csv"), read_path(folder + "v2.csv"))
anomalies = [c for c in report.to_dict()["cells"] if c["code"] == "SCALE_MISMATCH"]
assert len(anomalies) == 8 and all(c["delta"] is None for c in anomalies)
```

安装后可将这条命令加入 CI，检查示例是否通过。

```bash
expdiff examples/healthy/v1.tex examples/healthy/v2.tex --fail-on-regression --no-color
```

## 输入、输出与退出码

| 项目 | 约束 |
| --- | --- |
| `--key` | 用逗号分隔主键列。最多一个输入可用 `-` 读取标准输入。 |
| `--higher` / `--lower` | 为方向不明确的指标指定优劣方向。 |
| `--noise-k` / `--min-delta` | 两个阈值均须是有限非负数。 |
| `--json` | 省略路径时写到标准输出。各报告路径必须互异。 |

`0` 比较完成 · `1` 启用 `--fail-on-regression` 后检测到回退或异常 · `2` 参数或文件错误。

示例报告中的部分字段

```json
{"schema":"expdiff/1","key":["dataset","method"],"failing":true}
```

## 系统架构与核心能力

<p align="center">
  <img src="figures/fig1_overview.png" alt="expdiff 架构与六类静默陷阱对比" width="100%"/>
</p>

- **零第三方运行时依赖**：纯 Python 3.9+ 标准库实现（5 个模块，严格遵循 `E501` ≤ 110 字符行宽），无需 `numpy` / `pandas`，可直接运行在离线超算登录节点、笔记本和 CI 容器中。
- **5 种输入格式自动识别**：`CSV`、`TSV`、`JSONL`（含逐 seed 原始实验日志）、`Markdown` 管道表、以及 `LaTeX` `tabular` / `booktabs`（原生支持 `\multirow` 向下填充、`\multicolumn`、`\mathbf`/`\textbf`、`_{\pm ...}`、`%`、`*`、`†`、`**加粗**`、`(std)`、`+-`、`+/-`）。
- **5 种输出格式与 CI 门禁**：
  - 色盲友好的 **ANSI 终端表**（Okabe–Ito 配色，自动遵循 `NO_COLOR` 并支持纯 ASCII 回退）
  - **Markdown** PR/实验对比摘要（`--md`）
  - 论文可直接编译的 **LaTeX `booktabs`** 表（按首主键分组自动粗体最优、下划线次优，附彩色上标 Δ，`--latex`）
  - 矢量 **SVG** 发散热图（`--svg`）
  - 规范化、行列顺序无关的 **JSON (`expdiff/1`)** 报告（`--json`）
  - **`--fail-on-regression`**：存在任意退化、异常、量纲错配、隐藏子集退化或重复主键时返回退出码 `1`（输入/用法错误返回 `2`）。
- **零服务器离线交互网页（[`space/index.html`](space/index.html)）**：内置与 Python 核心逐行对齐的纯 JS 引擎（[`space/engine.js`](space/engine.js)），通过 [`tests/test_js_parity.py`](tests/test_js_parity.py) 在 Node.js 下验证 示例、240 个基准案例及对抗样例的结构化 JSON 一致性。

---

## 更多使用方式

```bash
# 开启 CI 退化门禁（捕获隐藏子集退化并返回退出码 1）
expdiff examples/broken/05_hidden_subgroup/v1.csv examples/broken/05_hidden_subgroup/v2.csv --fail-on-regression

# 自动聚合逐 seed 原始 JSONL 日志
expdiff examples/broken/07_raw_seed_runs/v1.jsonl examples/broken/07_raw_seed_runs/v2.jsonl

# 对比两份 LaTeX booktabs 表并同时导出 Markdown / LaTeX / SVG / JSON
expdiff examples/healthy/v1.tex examples/healthy/v2.tex \
  --md summary.md --latex diff.tex --svg diff.svg --json report.json

# 以下命令以用户自己的 old.csv / new.csv 为例
cat old.csv | expdiff - new.csv --format csv --higher custom_score --lower latency --only regressed
```

### 常用命令行参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--key COLS` | 自动推断 | 逗号分隔的主键列 |
| `--format FMT` | `auto` | `auto` / `csv` / `tsv` / `jsonl` / `markdown` / `latex` |
| `--higher / --lower COLS` | 表头 `↑↓` / 词表 | 手动覆盖指标越高越好或越低越好 |
| `--noise-k FLOAT` | `2.0` | 噪声带阈值 `|Δ| ≤ k · √((σ_A² + σ_B²)/2)`（`k=2.0` 对应 `±1σ` 误差棒重叠） |
| `--min-delta FLOAT` | `0.0` | `|Δ| ≤ min-delta` 直接判为 `NOISE` |
| `--only MODE` | `all` | 终端表格过滤：`all` / `changed` / `regressed` |
| `--json [PATH]` / `--md` / `--latex` / `--svg` | — | 导出各格式报告（`--json` 不带路径时直接输出到 stdout） |
| `--require-baseline` | 关闭 | 缺少对齐后的基线行或列时，在写出前返回 `2`。行、列各最多预览三项。 |
| `--fail-on-regression` | 关闭 | 存在退化、异常或关键审计告警时返回退出码 `1` |
| `--color {auto,always,never}` / `--no-color` | `auto` | 自动检测 TTY 与 `NO_COLOR` 环境变量 |

报告输出路径不得与输入表文件或其他报告重复。使用单个 `-` 输出目标即可单独管道传递报告，不夹带终端表格；非法阈值或输出失败返回退出码 `2`。旧式 ASCII 终端上的 JSON 保留 Unicode 转义，可被标准 JSON 解析器完整恢复。

---

## 离线交互演示页

直接用浏览器打开 [`space/index.html`](space/index.html) 即可离线运行（无需启动后端、无需联网）：

- 一键切换全部 9 组内置案例（8 组典型陷阱 + 1 组健康 LaTeX 案例）
- 支持实时粘贴编辑、拖拽/上传本地表格文件、以及一键 `Swap A ↔ B` 对调验证反对称性
- 支持实时调节主键、极性覆盖、`noise-k` 滑块与单元格过滤器，即时渲染矩阵视图、SVG 热图、LaTeX、Markdown 与 JSON

---

## 消融实验与重构实测结果

以下数值是报告所记录的历史基准快照；近期 CLI 安全加固后的代码规模和耗时未经重新计时，不把历史结果宣称为当前版本的新测量。

全部评测基于确定性注入真值基准集（**240 组对比用例、8,210 个配对单元格**，覆盖遥感定量表 `rs`、分割消融表 `seg`、多种子原始日志 `seed`、以及论文装饰表 `paper`；可通过 `python -m benchmarks.ablation` 与 `python -m benchmarks.perf` 完整复现）。

### 1. 证据驱动的消融升级（详见 [`docs/ablation_report.md`](docs/ablation_report.md)）

<p align="center">
  <img src="figures/fig2_ablation.png" alt="模块消融、噪声带扫描与升级前后对比" width="100%"/>
</p>

| 评测指标（240 用例 / 8,210 单元格） | 升级前 (`v0`) | 升级后 (`v1` / `v2`) | 关键改进依据 |
|---|---:|---:|---|
| 单元格判定准确率 | 0.9773 | **0.9942** | 合并 σ 阈值 `k = 2.0` + 逐单元格量纲比值守卫 |
| CI 门禁 F1 | 0.9796 | **0.9938** | 消除随机噪声与开销列误报 |
| 测量错误检测 F1 | 0.9817 | **1.0000** | 逐单元格配对比值可捕获单格粘贴的小数错配 |
| 隐藏子集退化 F1 | 0.8191 | **1.0000** | 将延迟/参数量等开销列排除出子集候选 |
| 噪声误报率 | 12.77% | **2.45%** | `k = 2.0` 在多种子集上优于 Welch t 检验（`0.9903` 准确率） |
| 虚假涨点率 | 1.54% | **0.27%** | 组合升级收益 |

### 2. 第三阶段重构：耗时、内存与真实代码规模（详见 [`docs/refactor_report.md`](docs/refactor_report.md)）

<p align="center">
  <img src="figures/fig3_perf_sloc.png" alt="v0/v1/v2 万行耗时、十万行线性扩展与词法 token 代码体量对比" width="100%"/>
</p>

| 版本 | 模块数 | 词法 Token | 代码字符数 | 超 110 字符行 | 240 基准准确率 | 1 万行核心 (`diff`) | 1 万行全流程 (`+to_dict`) | 1 万行峰值内存（核心 / 全流程） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `v0`（升级前） | 6 | 12,332 | 35,380 | 28 | 0.9773 | 3.98 s | 4.04 s | 63.8 / 83.9 MiB |
| `v1`（参考基准） | 6 | 11,776 | 34,011 | 26 | 0.9942 | 2.31 s | 2.83 s | 57.2 / 83.9 MiB |
| **`v2`（实测快照）** | **5** | **10,767（−8.6%）** | **30,572（−10.1%）** | **0** | **0.9942** | **0.34 s（较 v1 快 6.8×）** | **0.71 s（较 v1 快 4.0×）** | **51.4 / 66.2 MiB（−21.1%）** |

*（代码体量按不受换行影响的词法 token 与代码字符数统计，并开启 `E501` 限制所有代码行 ≤ 110 字符；关于早期 100× / −50% 激进目标未达成的诚实复盘见 [`docs/refactor_report.md`](docs/refactor_report.md)。）*

### 3. 真实审计案例热图总览

<p align="center">
  <img src="figures/fig4_case_heatmaps.png" alt="四组典型审计案例热图" width="100%"/>
</p>

---

## 目录结构

```text
expdiff/
├── src/expdiff/           # 运行时仅依赖标准库，共 5 个 Python 模块，每行最多 110 个字符
│   ├── core.py            # 解析、跨种子聚合、对齐、审计和统一的 Report
│   ├── render.py          # 终端文本、Markdown、LaTeX、SVG 与 JSON
│   ├── cli.py             # 命令行与退出码
│   ├── polarity.json      # 指标方向、开销、硬件、种子和聚合词表
│   ├── __init__.py        # 公开接口
│   └── __main__.py        # python -m expdiff 入口
├── space/                 # 离线静态网页，测试与 Python 结果的一致性
├── examples/              # 8 组诊断样例和 1 组健康 LaTeX 样例，每组都有 expected.json
├── benchmarks/            # 240 组确定性样例、消融、性能及 v0/v1 参考实现
├── tests/                 # 样例、性质、命令行、JS 对照及规范测试
├── scripts/               # 代码规模统计、网页样例打包、800 dpi PNG 与 EPS 生成
├── figures/               # 800 dpi PNG 和纯矢量 EPS
├── docs/                  # 消融与第三阶段重构报告
├── .github/workflows/     # 跨系统 Python 和 Node.js 验证
├── AGENTS.md / CLAUDE.md  # 工程规范由 tests/test_rules.py 核验
└── 补充声明.txt            # 复现条件、参考样式与适用边界
```

## 开发与验证

```bash
# 运行代码检查（含 E501 行宽）与全量测试（示例契约、Hypothesis 性质证明、v1 对拍、Node JS 等价性、规则守卫）
ruff check src tests scripts benchmarks
pytest -v

# 复现消融、性能对比、网页示例打包与 800 dpi PNG + EPS 配图
python -m benchmarks.ablation
python -m benchmarks.perf
python scripts/build_space_examples.py
python scripts/make_figures.py
```

## 适用边界与贡献

- 噪声带规则用于发现值得复核的差异，不替代正式统计显著性检验，也不能证明实验公平或没有数据泄漏。
- 主键自动推断存在歧义时，请显式指定 `--key` 与指标方向；量纲和硬件告警仅报告证据，不替你修正实验值。
- 通过 [Issues](https://github.com/llwwx/expdiff/issues) 提交复现案例；优先提供脱敏的两版最小表格、命令、期望结果和实际 JSON。核心语义修改应遵守 [AGENTS.md](AGENTS.md) 的 Python/JS 等价、测试和无第三方依赖约束。

## 发布前验证

<img src="assets/badges.zh-CN.svg" alt="expdiff 0.1.0 · Python · 标准库 · Ruff">

在独立环境中，从干净的仓库根目录运行。完整平台组合见 [CI 配置](.github/workflows/ci.yml)。

浏览器逻辑一致性测试还需要 Node.js。

```bash
python -m pip install ".[test]" build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m pytest -v
python -m build
python tools/check_release.py dist
```

## 许可协议

MIT License — 详见 [LICENSE](LICENSE)；关于环境、基准真值、配图规范与已知边界说明请参阅 [补充声明.txt](补充声明.txt)。
