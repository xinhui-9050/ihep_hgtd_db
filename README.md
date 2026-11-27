# DB_demo

HGTD module metrology demo with a deterministic pandas backend, Pydantic tool
interfaces, a local Qwen model served by Ollama, and a Streamlit frontend.

Before modifying the project, read [AGENTS.md](AGENTS.md) for the shared data,
UI, analysis, LLM, tool-interface, and testing rules.

## v0.2.0: DB import and export

This release focuses on DB maintenance. TXT reading, conversion, persistence,
and export run in `metrology/txt_import.py`, `metrology/import_store.py`, and
`metrology/workspace.py`;
`frontend/` renders Streamlit controls; `db_ui.py` retains compatibility imports only.
No LLM call is needed for this workflow.
The LLM entry point is hidden in the current UI. The existing router, tool and
trace code is retained; the previous panel is preserved in `llm_ui.py` but is
not imported or mounted by `app.py`.

1. Start `streamlit run app.py`. The dashboard loads **`data/data.csv`** by default.
   After editing this CSV externally, click **Reload data**, refresh the page or
   trigger a rerun to load the changes. In the sidebar, click **Import TXT** to add
   measurements.
2. Upload one or more TXT files and click **Preview uploaded TXT**, or put TXT
   files under `input/` (including dated subfolders) and click **Read input/ TXT**.
   This is a manual recursive preview, not continuous monitoring. Both `.TXT`
   and `.txt` work. Relative paths distinguish files with the same name.
3. Inspect the preview, confirm/edit Module SN and optional Batch, uncheck
   unwanted measurement versions, then click **Import confirmed TXT**.
   `P1000034_1.TXT` pre-fills `20WMOHP1000034`, and `T1000001.TXT` pre-fills
   `20WMOHT1000001`. The filename's `T`/`P` type code is retained in the SN;
   unrecognized filenames require
   a manually entered Module SN. Multiple selected files for the same SN are
   rejected, not silently resolved by filename order. Existing modules require
   the explicit replacement checkbox. Confirmation writes the selected measurements
   into the same `data/data.csv`; previewing alone does not save them.
4. In **Module Info**, expand a module row and click **Edit info** inside that row.
   No SN multiselect selection is required for editing. Measurement fields remain
   read-only in this form; correct them by reimporting TXT or editing the CSV.
   **Cancel** discards unsaved edits.
   Fill the HV Hybrid, LV Hybrid and Flex SN inputs; inspection and weight fields
   are under **Inspection, weights & other metadata**. Save using
   **Save module metadata**. Default relation rows are Module → Hybrid (HV/LV)
   and Module → Module_flex (empty position), matching prior local exports.
   All relation fields remain editable under **Advanced parttree editor**; add
   Sensor/ASIC rows under their real parent SNs and use **Save parttree** there.
   The two forms save separately and return to read-only details after saving.
   Only one module can be edited at a time. Collapsing the row, changing the SN
   or status filter, or leaving the page discards unsaved edits. Concurrent saves
   are checked against the revision and file contents captured when editing began.
   Metadata saves update `data/data.csv`; component edits update `data/parttree.csv`.
   Empty child SNs remain drafts. No component SN
   is inferred. Simple SN edits retain the other relationship rows. If a component
   already has child relations, change its SN and the corresponding parent links
   together in the advanced editor.
5. Existing component relations can also be loaded through **Import parttree**.
   Use the five columns in `templates/parttree.csv`, with complete module and
   component SNs. Review the preview before confirming; replacing an existing
   module tree requires explicit selection. Other modules' trees are retained.
   Direct changes to `data/parttree.csv` appear after **Reload data**, a page refresh
   or a rerun.
6. Click **Export**, then download **module_qf** and **parttree** for the selected modules. CSV headers
   and ordering come from the supplied templates under `templates/`; template
   example data is never copied into exports. Blank booleans stay blank and
   populated booleans export as `T` / `F`. Incomplete or disconnected parttree
   rows produce warnings and are excluded; invalid cycles or duplicate children
   block parttree export. Review warnings before uploading to the official DB.

Only the confirmed **21-measurement** layout is accepted. Incorrect item counts,
tags and numbers produce per-file errors; valid files can still be imported.
The sentinel `±999.99999` becomes missing data. Sensor and ASIC gaps are converted
from mm to µm, dimensions/thickness remain mm, and rotations remain degrees.
The center-distance calculation uses left `abs(first)` and right `-abs(second)`,
then `(left - right) / 2`. There is no 0.1-dependent sign switch.

The live workspace uses three files:

- **`data/data.csv`** supplies the module list, measurements, Batch, inspection
  flags, weights and other saved metadata. Its values are authoritative on every
  page rerun; an old JSON measurement snapshot cannot override a CSV change.
  The optional **`ASSEMBLY_DATE`** column follows `BATCH` and records the module's
  assembly date as `YYYY-MM-DD` (for example, `2026-11-18`). Unknown dates stay
  blank. The date is editable immediately after Batch in the module details form;
  invalid formats or impossible calendar dates are rejected. TXT reimport retains
  a saved date and never infers it from the import time or filename.
- **`data/parttree.csv`** supplies component relationships using the existing
  five-column template. Basic component fields, the advanced editor and confirmed
  parttree imports save here. Draft rows with empty child SNs are retained locally;
  incomplete rows are excluded from the official-template export with warnings.
- **`data/imported/modules.json`** retains source provenance, revisions, deletion
  archives and saved snapshots. When no parttree CSV exists yet, existing JSON
  relationships are available during the transition; reading alone does not
  rewrite the workspace.

All CSV module rows are displayed, including rows not imported from TXT. An empty
CSV shows an empty workspace with an import prompt. TXT reimport replaces only
TXT measurement fields and source provenance, retaining manual flags, weights,
Batch (unless a new nonblank Batch is supplied), and component relationships.
`ASIC_GAP`, `BATCH`, and manually entered `GLUE_WEIGHT` are kept in the workspace
CSV but omitted from module_qf export because that template has no corresponding
columns. No glue weight is estimated from module weight. The four established
inspection defaults still apply; other missing measurements and weights remain
missing. Import does not change the specification limits.

Overview groups assembly progress by `ASSEMBLY_DATE` instead of Batch, with daily
counts, cumulative counts and loading-status totals. The chart occupies its own
row, with chronological dates spaced equally and uniform bar widths. Modules
without a date are listed separately and excluded from the dated cumulative count. The standard
module_qf export keeps its original columns and does not include `ASSEMBLY_DATE`.

Saved provenance records source filename, relative input path (for folder
imports), SHA-256 and import time. Saves guard the JSON revision and hashes of
the CSV and parttree files, so an old form or preview cannot overwrite an
external edit. Related file writes use a common lock and roll back if a save
fails. Deletion removes selected module rows and relations from the live CSVs
and archives their complete records in JSON. Back up all three workspace files
along with the original TXT files. Refresh the page after external file edits;
there is no background file watcher.

The specification files and source TXT files are unchanged by this workflow.
Exports are local CSV downloads; no remote HGTD DB upload or metrology acquisition
is performed. Shared demos are read-only snapshots of the current workspace and
do not remain connected to the live CSV files.
See [CHANGELOG.md](CHANGELOG.md) for the release scope.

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
- `frontend/pages.py`: Overview and Module Info rendering with explicit data/spec/store inputs.
- `frontend/editor.py`: inline metadata forms and a shared single/batch deletion confirmation flow.
- `frontend/state.py`: editor snapshots, cancellation, navigation and filter callbacks; no DB writes.
- `frontend/transfers.py`: TXT and parttree preview/import and template export controls.
- `ui_tables.py`: pure display tables and formatting, without Streamlit calls.
- `metrology/histograms.py`: grouped measurement histograms with stored units,
  missing-data counts and JSON specification reference lines.
- `metrology/module_metadata.py`: editable-field whitelist and component relation rules,
  shared by the editor and storage layer.
- `metrology/workspace.py`: CSV-authoritative loading, parttree association and
  guarded saves across the CSV files and JSON snapshots. Legacy standalone JSON
  helpers remain in `metrology/import_store.py`.

Keep new UI code in its owning `frontend/` module, not in the compatibility shim `db_ui.py`.
Backend modules never import UI modules. Sharing uses an explicit runtime-file allowlist in
`tooling/build_share_demo.py`; update it when adding runtime modules, and run the isolated bundle test.

Module Info → Plots → Histograms provides horizontal groups for Dimensions,
Glue amount (`GLUE_WEIGHT`, mg), Module gaps (ASIC and both sensor sides, um),
Loading glue heights (four `THICKNESS_*` positions, mm), and Alignment (edge
distances, rotations and center distance). Histograms follow the current SN and
status selection. Missing/invalid values are excluded rather than filled with zero;
empty fields show UNKNOWN. Disabled specs use gray reference lines, hidden specs
are not plotted, and out-of-spec measurements remain visible. These plots do not
change the loading classification or calculate missing glue weight.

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

The sidebar stays expanded on desktop, with larger navigation buttons.
The single SN selector sits below the HGTD Metrology title on Module Info only.
Leave it empty to show all modules; selecting SNs filters the list,
statistics and plots together. Exporting requires explicit SN selections;
editing targets the expanded module row.

- **Module Info** is one continuous page: Module List Summary, then
  Statistics, then Plots. GOOD / SPARE / BAD / UNKNOWN use green / yellow / red /
  gray status cards and row markers, with text labels as well as colors.
  Click a status button to filter the module table, statistics and plots; click
  the active status again to clear it. Counts describe the current SN
  scope, so other statuses remain selectable. The list uses aligned table-style
  columns with colored STATUS badges. Click anywhere on a module row to show its
  combined Details & Checks table directly beneath that row, before the next
  module. Click the row again to collapse it; no selection checkbox is needed.
  Multiple rows may be open independently. Unchecked
  metadata has no pass/fail; disabled checks show SKIPPED and enabled checks
  lacking data show ⚠ MISSING in PASS. This marks an incomplete check, not an
  automatic overall UNKNOWN classification. Plots use a horizontal menu and render only the selected chart.
  No Modules/Analysis tabs remain.
- **Overview** is the default page for a new session, showing status and size
  charts plus assembly progress by date. It always shows all modules without an SN
  selector. Returning to Module Info restores its previous SN selection.
- Import and export buttons live in the sidebar. Editing is inline in the
  expanded module row, with explicit save/cancel actions. Full parttree and issue
  details stay folded.

`ui.css` controls presentation only. Stateful module expanders use the locally
validated Streamlit 1.60 API; `requirements.txt` records this minimum version.

In the combined Details & Checks table, FIELD text is black for enabled criteria
and gray for disabled criteria. Only the field-name text is styled, not its
background or other cells. Ordinary metadata stays unchanged and hidden specs
stay hidden. There is no separate loading-criteria panel.
Boolean values display as True/False in VALUE; missing values display as blank
cells while remaining missing in the underlying data.
The redundant REQUIRED column is hidden without changing backend requirements.

Raw ASIC-to-flex OUTER/CENTER rows and their HV/LV aliases show the same configured
range as the MEAN rows (mm). Each raw sensor-gap row shows the average-sensor-gap
range (um). These supplemental point checks are computed by the backend for
detail display only; aggregate loading rules remain unchanged. ASIC_GAP appears
beside the module dimensions, even when disabled (unless `visible` is false).
TXT import supplies ASIC_GAP from its measured value and saves it in the CSV.
A CSV without that field displays a missing value; missing TXT measurements are
not estimated from other dimensions or old snapshots.

Import errors and parttree export omissions are summarized once, with details
available on expansion. **Close panel** leaves saved data unchanged.

### Preserved LLM panel (currently hidden)

`llm_ui.py` preserves the previous natural-language panel for a future explicit
re-enable. It is not reachable in the current frontend. The following examples
document the retained router's capabilities, not current UI controls:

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

In the preserved LLM panel (not mounted in the current app), `Last Evaluation Trace` shows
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
3. For natural-language requests only, install and start Ollama separately.
4. For natural-language requests only, run `ollama pull qwen3:4b-instruct`.
5. Run `python -m pytest -q`.
6. Optionally run the real-model integration test.
7. Start the frontend with `streamlit run app.py`.

No model weight, virtual environment, or API key needs to be copied from the
original machine. On Windows, use `.\.venv\Scripts\Activate.ps1` instead of
`source .venv/bin/activate`.
