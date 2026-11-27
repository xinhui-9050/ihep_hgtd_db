# LLM_DB Development Rules

## 当前约定（2026-11-20，优先于下方历史 UI 描述）

- 控制 token 消耗，只检查相关文件和必要差异，不重复梳理项目或扩展功能。
- **只改代码和验证，不要 git add、commit、tag、push；用户自行发布。**
- 保留现有工作区修改、用户格式和 specs。data/data.csv 是网页的当前数据源，
  上传 TXT 确认导入及网页保存会更新它；不再把 CSV 当作只读历史文件。
- 网页每次重新运行读取 data/data.csv 和 data/parttree.csv；直接编辑文件后可点
  Reload data 或刷新网页。CSV 的测量/手工字段优先于 JSON 中的旧副本，包括空值。
  parttree.csv 沿用模板的五列，通过完整 Module/组件 SN 关联，可预览后确认导入，
  基本组件输入和高级关系表保存都写回该文件；保留多级关系和未填完的草稿。
  metrology/workspace.py 统一加载与保存；modules.json 保留来源、revision、删除归档
  和同步快照，不作为覆盖 CSV 的第二份测量数据源。读取不自动改写文件。
  TXT 导入、手工信息保存、关系导入、删除共用文件快照检查和写入事务；表单/预览
  开始后的 CSV、parttree 或 JSON 修改必须使旧保存失败，避免覆盖外部更新。
  首次迁移遵从用户选择：已有 CSV 测量为准，保留网页新增的手工信息和组件关系。
  分享包仍使用独立只读 JSON 快照，打包默认从当前 CSV 工作区生成。
- ASSEMBLY_DATE 为可选的模块组装日期，格式严格为 YYYY-MM-DD 且必须是有效日历日期。
  CSV 和详情/编辑表中放在 BATCH 后；未知日期留空，不从导入时间或文件名推断。
  TXT 重导入保留已有组装日期，官方 module_qf 模板不新增该列。
  Overview 用按组装日期的每日数量、累计数量和状态汇总代替批次汇总；日期未填的
  模块单独计数，不放入时间线或有日期累计。原有总数、状态饼图和尺寸图保留。
  组装进度图独占一行；日期按先后等间距排列，柱宽统一，不按实际日期间隔拉伸。
- 当前前端为常驻桌面侧栏：Overview / Module Info 图标文字按钮及导入/导出。
  新会话默认 Overview，展示全部模块且不显示 SN 选择；单一完整 SN multiselect
  仅放在 Module Info 主区顶部，筛选同步作用于列表、统计、图，切页保留选择。
- Module Info 是单页：Module List Summary → Statistics → Plots。
  GOOD/SPARE/BAD/UNKNOWN 分别用绿/黄/红/灰色，保留文字标签。
  点击四色状态按钮筛选，再点当前状态取消；统计/图同步，计数保留当前 SN 范围。
  模块列表用列对齐的表格式折叠行，STATUS 为四色标签；点击整行即可在
  当行下方展开合并的 Details & Checks 表，再点收起，不使用行选择复选框。
  不重复展示测量值。启用判据的 PASS=None 显示 ⚠ MISSING，禁用项 SKIPPED；
  普通元数据的 PASS 留空，不在 UI 重算判选，也不把缺失项直接等同于模块 UNKNOWN。
  Plots 使用横向单选菜单，只渲染选中的图。
  Histograms 下用横向分组展示全部 TXT metrology 量及 GLUE_WEIGHT：尺寸、胶量(mg)、
  ASIC/两侧 sensor gap(um)、四个胶点厚度(mm)、edge/rotation/center distance。
  实现位于 metrology/histograms.py；沿用 SN/状态筛选、存储单位和 specs JSON，
  标明样本/缺失数，缺失不填 0；禁用规格灰线参考，visible=false 隐藏，越界数据不裁掉。
  不使用独立 Loading criteria 面板；详情表 FIELD 列仅改文字颜色：
  启用判据黑色，禁用判据灰色，不加色框或背景色；普通元数据保持原样。
  visible=false 保持隐藏，未启用项不参与分类。
  详情表不显示 REQUIRED 列，布尔项仅在 VALUE 显示 True/False。
  测量值/上下界的 None/NaN/NA 显示为空白，底层缺失语义保留，不填 0/False。
  DB 默认值的例外：GLUE_WB、GLUE_SIDE、GLUE_HV、MODULE_FLEX_OVERHANGS_SENSOR
  未填时统一默认 False，保留已有 True。规则集中在 import_store.apply_inspection_defaults；
  读取旧记录时在副本中应用，导入/保存/演示快照中落盘，读取不自动改写原文件。
  编辑表单复用同一规则，其他字段仍缺失留空；不改变旧 CSV 分析接口的缺失语义。
  仅在传给 Streamlit 的显示副本中 fillna("")；Styler na_rep 不足以隐藏 None，
  回归需校验实际 Arrow 数据而不只是 Styler 格式化输出。
  ASIC_MF_EDGE 原始点和 HV/LV OUTER/CENTER 别名复用 asic_mf_edge_mean 范围；
  原始 GAP_SENSORS 两项复用 average_sensor_gap 范围，单位分别为 mm / um。
  补充单点检查由 metrology/loading.py 的 build_module_detail_checks 提供，
  只补详情，不替换总体分类的均值/组合规则。ASIC_GAP 放在 MODULE_LENGTH 后，
  仍遵守 JSON 的 enabled/visible，不因展示而启用，不为旧 CSV 猜测缺失值。
  Overview 的已有图表保留，不恢复旧 Modules/Analysis 分页。
- ui.css 只控制显示；展开状态使用本地已验证的 Streamlit 1.60 API。
  app.py 仅负责启动/加载/导航；frontend/pages.py 显式接收数据/specs/store，不读取入口全局变量。
  frontend/editor.py 保留独立基本信息/高级 parttree 保存表单和共用删除确认流程。
  frontend/state.py 集中管理会话快照和取消，frontend/transfers.py 负责导入/导出控件；
  db_ui.py 仅保留旧导入兼容，不再添加实现。组件关系规则和可编辑字段白名单
  统一在 metrology/module_metadata.py；存储层不能反向依赖前端。
  新增运行模块需同步 tooling/build_share_demo.py 的分享包 allowlist，并验证独立运行。
  不丢失已有子件关系。
  编辑入口为模块展开区内的 Edit info，不需要先选 SN；取消/保存后返回只读。
  一次只编辑一个模块，TXT 测量值不可在表单修改。切页/改筛选/收起模块丢弃未保存草稿。
  编辑开始时保存记录与 revision 快照，防止旧表单覆盖并发更新；嵌套编辑折叠框
  不应用外层模块行的表格 CSS。
  Delete 不与 Edit 并列；先 Edit info，再展开 Delete this module，输入完整 SN 确认。
  批量操作复用顶部 SN 多选框，仅明确选中且当前可见的模块进入 Edit selected modules；
  空选择不允许批量删除。Edit 内再展开删除区，列出完整 SN 清单，输入 DELETE 数量确认。
  单个/批量删除均使用开始 Edit 时的 revision，批量先校验全部目标再一次原子保存。
  后端在同一次原子写入中归档完整记录到 modules.json 的 deleted_modules 并移出 modules；
  不删除原始 TXT，不删除其他模块。取消/切页/筛选/收起退出确认；只读演示不提供删除。
- LLM 入口隐藏，旧面板保留在 llm_ui.py，当前 app 不导入、不调用。
  下方自然语言 UI 规则仅适用于用户明确重新启用时。
- TXT 后端已实现于 metrology/txt_import.py、metrology/import_store.py，网页读写由
  metrology/workspace.py 连接 CSV 与来源/归档存储。默认展示 data/data.csv 中的全部模块。
  空 CSV 显示导入提示。Read input/ TXT 递归扫描子目录并保留相对路径，
  先预览、手动确认版本再保存；不自动导入/选择最新版本，不删除旧 CSV 或手工草稿。
  确认后的测量值与手工信息保存在同一记录；重导入保留手工字段和 parttree。
  中心距按 TXT 第 12/13 项作为左/右距离：左 abs(first)、右 -abs(second)，
  结果 (左-右)/2；不再使用 first>0.1 判断符号，任一缺失则结果缺失。
  文件名 T/P 类型位原样进入完整 SN；组件信息写回 data/parttree.csv 并保留 JSON 快照。
  不改变数值计算和判选规则。
- 验证：MPLBACKEND=Agg .venv/bin/python -m pytest -q tests/test_app.py，
  然后完整 pytest -q。只报告实际结果，不把历史测试计数当作当前通过证明。

## Purpose

This repository is an HGTD module metrology application built around a
deterministic pandas backend. Keep the numerical analysis, specification
checks, and loading decisions independent from the frontend and any future
LLM integration.

## Project Structure

- `metrology/data_loader.py`: CSV loading, required-column checks, and type
  conversion.
- `metrology/module_query.py`: module lookup, filtering, ordering, and
  selection rules.
- `metrology/statistics.py`: deterministic dimension statistics.
- `metrology/asic_metrics.py`: ASIC MF Edge derived values and specification
  checks.
- `metrology/loading.py`: deterministic loading-status classification.
- `metrology/specifications.py`: loading-specification JSON loading and
  validation.
- `metrology/plotting.py`: Matplotlib figure creation.
- `tooling/schemas.py`: Pydantic input models for tool calls.
- `tooling/registry.py`: tool registry, validation, and dispatch.
- `tooling/fixed_requests.py`: fixed request-to-tool mapping without an LLM.
- `tooling/presentation.py`: deterministic readable-text formatting.
- `tooling/trace.py`: JSON request-trace construction and persistence.
- `llm_adapter/ollama_client.py`: local Ollama configuration and client.
- `llm_adapter/tool_router.py`: tool selection and guarded dispatch.
- `evaluation/runner.py`: evaluation loading, execution, scoring, and output.
- `demo.py`: root command-line entry point.
- `evaluate_llm.py`: root automated LLM evaluation entry point.
- `app.py`: thin Streamlit frontend.
- `tests/`: automated tests corresponding to the modules above.
- `config/loading_specs.json`: authoritative loading limits, units, and
  boundary inclusivity.
- `config/spec_column_bindings.json`: auditable mapping from loading-spec
  names to the real CSV columns used by those checks.
- `data/data.csv`: project data; do not edit it unless explicitly requested.

Do not move business calculations into `app.py`, `demo.py`, or an LLM prompt.
Those layers may select inputs and display outputs, but must call the functions
under `metrology/` for actual work.

The frontend natural-language request path must call
`llm_adapter/tool_router.py`, then render the deterministic tool result through
`tooling/presentation.py`. `tooling/fixed_requests.py` remains the
deterministic no-LLM fallback and
must not be turned into a second natural-language parser. Do not add free-form
parsing or hidden calculations directly to the frontend.

## SN Selection and Ordering

The Streamlit module selector has an agreed behavior that must be preserved:

1. Use one `st.multiselect` control.
2. Display only the complete `SERIAL_NUMBER` in each option.
3. Use the multiselect's built-in typing and search behavior.
4. Do not add a separate SN text input.
5. Sort primarily by the trailing numeric part of `SERIAL_NUMBER` as a number,
   not as text.
6. Use `BATCH` as the hidden secondary sort key.
7. Do not include Batch in the displayed option label.

Example: numeric suffixes must appear as `8, 9, 10`, not `10, 8, 9`.

Implement and reuse this rule through
`sort_modules_by_serial_number()` in `metrology/module_query.py`. Do not
duplicate the sorting logic in the frontend.

`search_modules()` has a separate responsibility: when the caller explicitly
provides a list of module IDs, it must preserve the caller's requested order.

Natural-language selection uses the `select_modules` tool and updates the same
multiselect through Streamlit session state. It supports exact complete SNs,
inclusive ranges of trailing SN numbers, all modules, and deterministic field
conditions. Range, all, and condition results use the standard SN/BATCH sort.
Do not parse these requests directly in `app.py`.

## Data and Return Rules

- `SERIAL_NUMBER` is the canonical module identifier.
- Preserve the column names and units from the loaded CSV.
- Inspect the real CSV before adding a field or assuming its type or unit.
- Represent missing scalar values returned to callers as `None` where the
  existing API does so.
- Do not silently treat missing measurements as passing a check.
- Raise a clear error for missing or non-unique requested modules.
- Return plain dictionaries and lists from query and analysis interfaces when
  the result may be serialized.
- Plotting functions return a Matplotlib `Figure`; they do not show or save it.

## Analysis Rules

- ASIC MF Edge `MEAN` is the average of `OUTER` and `CENTER`.
- ASIC MF Edge `DIFFERENCE` is signed: `OUTER - CENTER`.
- If either member of a pair is missing, its derived mean and difference are
  `None`.
- Numerical calculations and pass/fail decisions must remain deterministic.
- Never invent limits. Confirm new limits, units, inclusivity, and missing-data
  behavior in the project requirements before implementing them.

The current hard-indicator loading classification is:

- Flex overhang is false.
- Module width is within the inclusive range `[40.28, 40.53]` mm.
- HV and LV ASIC-to-flex mean distances are each within `[2.0, 2.4]` mm.
- Absolute HV and LV rotation angles are each `< 0.1` degrees.
- Absolute flex-to-hybrid center distance is `< 0.1` mm.
- Missing required data produces `UNKNOWN`, unless another known check already
  fails.
- Wire-bonding feasibility is intentionally not part of the current result.

These values and boundary rules are stored in `config/loading_specs.json` and
validated by `metrology/specifications.py`. `metrology/loading.py` must read
that file rather than duplicate numerical limits in Python constants. Do not
change these rules or the configuration schema without explicit confirmation.

## Tool Interface

The public tools are:

- `select_modules`
- `get_module_data`
- `get_statistics`
- `create_plot`

Pydantic validates tool arguments. `execute_tool()` dispatches to the existing
deterministic functions; it must not reimplement their calculations.

Keep tool results split as follows:

- `ToolResult.data`: JSON-serializable result and metadata.
- `ToolResult.figure`: optional Matplotlib figure.
- `ToolResult.to_llm_payload()`: serializable content only, without the figure.

An LLM may interpret intent, choose a tool, extract arguments, and explain a
result. It must not calculate measurements, statistics, or loading status.

## Local LLM Interface

The current local inference configuration is:

- Ollama at `http://127.0.0.1:11434`.
- `qwen3:4b-instruct`, not the thinking-only `qwen3:4b` tag.
- Context length `4096` and maximum output `256` by default.
- Non-streaming responses and a five-minute keep-alive by default.
- An explicit Ollama `Client` with `trust_env=False` so localhost requests do
  not enter the user's external proxy chain.

Keep the model name, host, context length, output length, and keep-alive
configurable through the environment variables documented in `README.md`.
Do not add API keys for the local server or expose Ollama on `0.0.0.0`.

`get_ollama_tool_definitions()` must convert the existing Pydantic-generated
tool schemas. Do not manually maintain a second schema in a prompt.

The selected SN list is an allowlist for `get_module_data`, `get_statistics`,
and `create_plot`. `select_modules` is the only tool allowed to choose from the
complete available SN list. Reject unknown tools, invalid arguments,
unavailable or unselected module IDs, missing tool calls, and multiple tool
calls. One request accepts exactly one tool call. Ask the user to split a
selection-and-analysis or other multi-action request instead of silently
executing part of it.

For natural-language SN ranges such as `20-23号`, interpret the numbers as an
inclusive range of the trailing numeric part of `SERIAL_NUMBER`. Condition
filters may use real CSV columns and the deterministic derived ASIC MF Edge
mean/difference and `LOADING_STATUS` fields. Multiple conditions default to
logical AND; use logical OR only when the user explicitly asks for alternatives.

The tool router must deterministically reject requests that explicitly combine
multiple tool actions and numeric filters that omit a threshold. Numeric
condition values returned by the model must be grounded in numbers present in
the request. For condition selection, explicit OR language controls
`condition_match`, and narrowly defined normalization may repair split
`between` bounds or restore a repeated same-field equality value only when the
field and every value are explicit in the request. These guards must never
invent a field, value, limit, or calculation.

Preserve the agreed Chinese plot semantics: `长宽分布` or `每个模块的长宽`
selects `module_dimensions`; only an explicit `直方图` or `histogram` selects
`dimension_histograms`.

The model is called only to select the tool and extract arguments. Do not send
the numerical tool result back to the model in the current version. Use
`tooling/presentation.py` for deterministic readable output and display plot
figures directly.

The Streamlit frontend must persist the latest natural-language evaluation
trace in session state before a selection-triggered rerun. Display the request,
model, tool, normalized arguments, actual module IDs, result or error, and total
latency in `Last Evaluation Trace` so manual evaluation rows remain auditable.

Automated evaluation must read the version-controlled baseline under
`evaluation/`, normalize accepted arguments through the same Pydantic tool
models, distinguish model failures from Ollama infrastructure errors, and
write timestamped UTF-8-BOM result CSVs under ignored `evaluation/results/`.
Do not overwrite the baseline dataset with run results.

Ollama model files live outside the repository and must never be committed.

Each submitted natural-language request must write one UTF-8 JSON trace under
the ignored `logs/traces/` directory. The trace records `Query`, `Tool`,
`Arguments`, `Data file`, `Spec version`, and the serializable deterministic
`Result`. Plot figures must not be embedded in the JSON. Failed requests are
recorded with null tool and arguments and an error result.

## Command-Line Behavior

Keep the directly runnable root entry point:

```bash
python demo.py --sn SN1 SN2 --actions data statistics
```

Both `--sn` and `--actions` are required. Execute only the actions explicitly
supplied on the command line. If no action is supplied, argparse must report an
error before loading or processing data.

## Implementation Style

- Prefer small explicit functions, dictionaries, lists, and DataFrames.
- Do not introduce a class hierarchy unless persistent state or an external
  resource genuinely requires one.
- Preserve public function behavior unless a requested change explicitly
  replaces it.
- Keep the Streamlit frontend thin and avoid premature FastAPI, SQL, RAG, MCP,
  Docker, or multi-agent architecture.
- Check `git status` before editing and preserve unrelated working-tree
  changes.

## Verification

Install and test from the repository root:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

Ordinary tests must mock the Ollama response and must not depend on a running
model. The opt-in real-model integration test is:

```bash
RUN_OLLAMA_INTEGRATION=1 python -m pytest -q tests/test_llm_integration.py
```

Run it only when Ollama is available locally with `qwen3:4b-instruct` pulled.

For every behavior change:

- Add or update a focused automated test.
- Test normal, boundary, missing, invalid, and ambiguous inputs where relevant.
- Run the affected test file first, then the complete suite.
- For Streamlit changes, verify that the app starts and the relevant widgets
  render without exceptions.
- For LLM changes, separately report deterministic unit-test results and any
  opt-in real-model integration result.
- Report only tests actually executed; do not claim success for skipped tests.
