# DB_demo

HGTD module metrology demo with a deterministic pandas backend, Pydantic tool
interfaces, a local Qwen model served by Ollama, and a Streamlit frontend.

Before modifying the project, read [AGENTS.md](AGENTS.md) for the shared data,
UI, analysis, LLM, tool-interface, and testing rules.

## Architecture

```text
Natural-language request
  -> Qwen3-4B-Instruct selects one tool and extracts arguments
  -> Pydantic validates the arguments
  -> execute_tool() dispatches deterministic pandas code
  -> select_modules updates the Streamlit SN multiselect when requested
  -> presentation.py formats text or Streamlit displays a Figure
```

The model does not calculate measurements, statistics, plots, or loading
status. It is only an intent and argument adapter.

The code is separated by responsibility:

- `metrology/`: deterministic loading, query, statistics, ASIC metrics,
  loading status, specification loading, and plotting.
- `config/loading_specs.json`: version-controlled loading limits, units, and
  inclusive or exclusive boundary definitions.
- `config/spec_column_bindings.json`: version-controlled mapping from each
  loading-spec name to its source CSV columns.
- `tooling/`: Pydantic tool schemas, registry, dispatch, fixed requests, and
  readable result formatting.
- `llm_adapter/`: Ollama configuration and natural-language tool routing.
- `evaluation/`: version-controlled evaluation baseline and automated runner;
  generated files under `evaluation/results/` are ignored by Git.
- `app.py`, `demo.py`, and `evaluate_llm.py`: runnable entry points.

## Loading specifications

`config/loading_specs.json` is the authoritative source for the executable
loading classification. It covers glue spillage, module width and length,
ASIC gap, hybrids-to-flex alignment, inter-sensor gap, assembly thickness,
glue weight, and wire-bond tests. The runtime always reads the values, units,
and inclusive or exclusive boundaries from the `loading` object; limits are
not duplicated as Python constants.

Every entry under `loading` has two independent switches:

- `"enabled": false` excludes that criterion from the total classification.
  Its measured value can still be displayed, with the result shown as
  `SKIPPED`.
- `"visible": false` hides that criterion from the detailed DB table. It does
  not change whether the criterion participates in classification.

The classifier returns one of `GOOD_FOR_LOADING`, `GOOD_AS_SPARE`, `BAD`, or
`UNKNOWN`. A disabled criterion is neutral. An enabled criterion with missing
data remains unknown unless a known bad condition takes precedence.

`ASIC_GAP` and `GLUE_WEIGHT` are optional CSV columns. If they are absent,
the loader creates them as missing values so the page can display them. Their
default loading checks, together with the wire-bond-test check, are disabled
until the data is ready; this is controlled only by the JSON switches.

`metrology/specifications.py` validates the JSON before any module is
classified. Missing fields, unsupported units, invalid types, and inconsistent
ranges raise an error instead of silently changing a loading decision.

`spec_column_bindings.json` makes the data provenance of each loading rule
explicit. In particular, `asic_mf_edge_mean` binds to the four HV/LV OUTER and
CENTER source columns used to calculate the two deterministic means. The app
validates these bindings against the loaded CSV before accepting requests.

## Request traces

Every submitted natural-language request writes one UTF-8 JSON file under
`logs/traces/`. Runtime trace files are ignored by Git. Each trace contains:

- `Query`
- `Tool`
- `Arguments`
- `Data file`
- `Spec version`
- `Result`

Successful traces store `ToolResult.to_llm_payload()`, so plot figures are not
embedded in JSON. Rejected or failed requests store a null tool and arguments
plus the error in `Result`. The `Last Evaluation Trace` panel shows the path of
the persisted trace file.

## Python setup on macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

## Local model setup

Install Ollama for the operating system, start the Ollama service, and pull the
non-thinking 4B model:

```bash
ollama pull qwen3:4b-instruct
ollama list
```

Verify the local API:

```bash
curl --noproxy '*' http://127.0.0.1:11434/api/version
```

Test the model:

```bash
curl --noproxy '*' \
  http://127.0.0.1:11434/api/chat \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen3:4b-instruct","messages":[{"role":"user","content":"只回复HTTP正常"}],"stream":false,"options":{"num_ctx":4096,"num_predict":64}}'
```

The project creates an explicit Ollama client with `trust_env=False`, so local
model requests do not use `ALL_PROXY`, Privoxy, or an SSH SOCKS proxy. External
proxy configuration is otherwise unchanged.

The default LLM settings are:

| Environment variable | Default |
| --- | --- |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | `qwen3:4b-instruct` |
| `OLLAMA_NUM_CTX` | `4096` |
| `OLLAMA_NUM_PREDICT` | `256` |
| `OLLAMA_KEEP_ALIVE` | `5m` |

These variables are optional. The Ollama model files are stored outside this
repository and are not transferred by Git.

## Windows setup

Ollama runs as a native Windows application and serves the same local API at
`http://localhost:11434`. Use Windows 10 22H2 or newer, install
[Ollama for Windows](https://ollama.com/download/windows), and start it from the
Start menu. The Ollama tray application runs in the background and makes the
`ollama` command available in PowerShell. See the
[official Windows documentation](https://docs.ollama.com/windows) for current
GPU-driver and installation requirements.

Open PowerShell in the cloned repository and create the Python environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks the activation script, allow it only for the current
PowerShell process and retry activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Download and verify the local model:

```powershell
ollama pull qwen3:4b-instruct
ollama list
curl.exe --noproxy "*" http://127.0.0.1:11434/api/version
```

Use `curl.exe`, not the PowerShell `curl` alias, when testing proxy bypass. The
Python application itself uses `trust_env=False`, so requests from this project
to Ollama do not enter a Windows HTTP proxy, Privoxy, or an SSH SOCKS tunnel.

Run the deterministic tests:

```powershell
python -m pytest -q
```

Optionally verify the supported natural-language tool mappings against the
real local model:

```powershell
$env:RUN_OLLAMA_INTEGRATION = "1"
python -m pytest -q tests/test_llm_integration.py
Remove-Item Env:RUN_OLLAMA_INTEGRATION
```

Start the frontend:

```powershell
streamlit run app.py
```

By default, Windows keeps downloaded models under the user's `.ollama`
directory. If the system drive has insufficient space, set the user
environment variable `OLLAMA_MODELS` to another directory, quit the Ollama
tray application, and start it again. Do not place the model directory inside
this Git repository.

## Streamlit frontend

```bash
source .venv/bin/activate
streamlit run app.py
```

Use the `Natural Language Request` tab to select modules or operate on the
current selection. Manual preselection is not required for a selection
request. Example selection requests:

- `选择20号模块`
- `选择20-23号模块`
- `选择所有模块`
- `选择BATCH等于4的模块`
- `选择模块长度大于22.31 mm的模块`
- `选择所有Good for loading的模块`
- `选择Good as spare的模块`
- `选择Bad的模块`
- `选择Loading状态未知的模块`

Example requests operating on the current selection:

- `查看所选模块数据`
- `计算所选模块的长宽统计`
- `计算所选模块的 ASIC MF Edge 指标`
- `画出所选模块的长宽分布`
- `画出所选模块的长宽直方图`
- `画出所选模块的 ASIC MF Edge 分布`

For exact SNs, `select_modules` may choose only from SNs that exist in the
loaded data. A range such as `20-23号` means the inclusive range of trailing SN
numbers. Conditional selection supports CSV columns and the derived
`ASIC_MF_EDGE_HV_MEAN`, `ASIC_MF_EDGE_HV_DIFFERENCE`,
`ASIC_MF_EDGE_LV_MEAN`, `ASIC_MF_EDGE_LV_DIFFERENCE`, and `LOADING_STATUS`
fields. Multiple conditions use AND by default; explicit alternatives use OR.

The router rejects explicit multi-action requests instead of executing only
one action. Numeric filters must include their threshold in the user request;
model-generated numbers are not accepted. A deterministic guard also preserves
explicit OR semantics and repairs narrowly defined tool-argument formatting
errors without inventing fields or values.

After selection, the selected SN list remains an allowlist for data,
statistics, and plot tools. One request may call exactly one tool; split a
selection-and-plot, data-and-plot, or other multi-action request into separate
submissions.

The SN selector remains sorted by the numeric suffix of `SERIAL_NUMBER`, then
by `BATCH`. The dropdown displays only the serial number and supports its
built-in typing and search behavior.

## Command-line demo

The deterministic CLI does not require Ollama:

```bash
python demo.py \
  --sn 20WMOHP1000020 20WMOHP1000021 \
  --actions data statistics loading-status
```

It executes only the explicitly requested actions.

## Tool interface

```python
from metrology.data_loader import load_data
from tooling.registry import execute_tool, get_tool_definitions

df = load_data("data/data.csv")

result = execute_tool(
    df,
    "get_statistics",
    {
        "module_ids": ["20WMOHP1000020", "20WMOHP1000021"],
        "statistics_type": "dimension_summary",
    },
)

print(result.data)
```

Available tools:

- `select_modules`
- `get_module_data`
- `get_statistics`
- `create_plot`

`get_tool_definitions()` returns their names, descriptions, and Pydantic input
schemas. `llm_adapter.tool_router.get_ollama_tool_definitions()` converts the
same schemas to Ollama's function-tool format; there is no duplicated prompt
schema.

## Manual LLM evaluation

Use [`evaluation/llm_evaluation_dataset.csv`](evaluation/llm_evaluation_dataset.csv)
to record repeatable frontend acceptance tests for tool selection, arguments,
selected SNs, results, rejection behavior, and latency. The companion
[`evaluation/README.md`](evaluation/README.md) defines the columns, PASS/FAIL
rules, and recommended metrics. Expected SN results are tied to the current
`data/data.csv` and must be refreshed if the input dataset changes.

After each natural-language request, expand `Last Evaluation Trace` to inspect
the model, selected tool, normalized arguments, actual SNs, result or error,
and total latency. The trace is stored in Streamlit session state so it remains
visible after a module-selection request reruns the page.

Validate the complete baseline without calling Ollama:

```bash
python evaluate_llm.py --validate-only
```

Run one case first:

```bash
python evaluate_llm.py --case-id SEL-001
```

Run all P0 cases, or repeat the complete dataset three times:

```bash
python evaluate_llm.py --priority P0
python evaluate_llm.py --repeats 3
```

The evaluator prints progress and a PASS/FAIL/ERROR summary, then writes a
timestamped UTF-8-BOM CSV under `evaluation/results/`. Use `--category`,
`--case-id`, and `--output` to narrow the run or choose an output path. Add
`--fail-on-failure` when a non-zero exit code is required for CI.

## Tests

Run the deterministic suite:

```bash
python -m pytest -q
```

The LLM unit tests use fake Ollama responses. To run the optional test against
the real local Qwen model:

```bash
RUN_OLLAMA_INTEGRATION=1 \
  python -m pytest -q tests/test_llm_integration.py
```

## Moving to another machine

After cloning the repository:

1. Create and activate `.venv`.
2. Install `requirements.txt`.
3. Install and start Ollama separately.
4. Run `ollama pull qwen3:4b-instruct`.
5. Run `python -m pytest -q`.
6. Optionally run the real-model integration test.
7. Start the frontend with `streamlit run app.py`.

No model weight, virtual environment, or API key needs to be copied from the
original machine. On Windows, use `.\.venv\Scripts\Activate.ps1` instead of
`source .venv/bin/activate`.
