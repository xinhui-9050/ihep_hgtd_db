# LLM_DB Development Rules

## 当前交接（2026-09-08，优先于下方历史 UI 描述）

- 用户要求控制 token 消耗：只读与当前任务直接相关的文件，不重复梳理项目，
  不主动扩展功能。现在交给其他 API 接续验证，不需要从头实现。
- **只改代码和验证；不要 git add、commit、tag、push。发布由用户自行操作。**
- 本轮仅整理 Streamlit 前端；不修改后端判选逻辑、specs 或 `data/data.csv`。
  不改用户的代码格式。工作区已有多轮未提交修改，包括用户自己的 `.gitignore`
  和模板文件，必须保留。

### 已写入工作区的内容

- `app.py`：首页为 Data，另有 Analysis；保留一个完整 SN multiselect。
  未选择时显示全部模块，编辑/导出必须明确选择模块。
  首页显示模块概览与状态，点击后才显示导入、编辑、导出面板。
  Analysis 内保留统计、判选详情和绘图，每次只生成选中的图形类型。
- `db_ui.py`：三个常用组件 SN 输入；其他手工字段折叠；完整 parttree
  使用独立高级编辑表单。基本编辑必须保留已有 Sensor/ASIC 等关系。
  若修改的组件 SN 已被子关系引用，提示在高级表中同步修改，避免关系断开。
  导入错误和导出缺项只显示一条汇总，详情折叠；关闭面板不保存。
- LLM **暂时隐藏，不删除后端**。旧面板移至 `llm_ui.py`，当前 app 不导入、
  不挂载、不调用它。下方自然语言 UI/trace 规则仅适用于以后明确重新启用时。
- `README.md`、`CHANGELOG.md` 已同步新入口；`tests/test_app.py` 已改为新布局测试。
- 前一轮已实现的后端在 `metrology/txt_import.py`、`metrology/import_store.py`：
  21 项 TXT → template 数据，SN 类型位保留 T/P（例如 T1000001 →
  20WMOHT1000001），持久化到 `data/imported/modules.json`，保留手工信息，
  导出 module_qf/parttree；不要为本轮 UI 整理重写这些功能。

### 下一位 API 只需接续这些事项

1. 查看当前差异，确认界面符合上述收简方向；如发现问题，仅作必要修复。
2. 运行 `MPLBACKEND=Agg .venv/bin/python -m pytest -q tests/test_app.py`，
   然后运行 `MPLBACKEND=Agg .venv/bin/python -m pytest -q`。
3. 上一轮已确认 UI 测试 **7 passed**；之后补了“组件已有子关系时阻止简单
   改名”的保护和测试，该次重跑结果未取回，需重新验证。
   **152 passed / 11 skipped 是前端整理之前的全量结果，不能当作当前结果。**
4. AppTest 已覆盖首页不调用 LLM/绘图、分析页切换、导入、两种编辑与保存、
   关闭面板、导出提示汇总。尚未做真实浏览器视觉验收，也尚未完成本轮全量回归。
5. 简短报告实际验证结果和剩余问题，交还用户；不要操作 Git 或自行发布 v0.2.0。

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
