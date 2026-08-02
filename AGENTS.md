# LLM_DB Development Rules

## Purpose

This repository is an HGTD module metrology application built around a
deterministic pandas backend. Keep the numerical analysis, specification
checks, and loading decisions independent from the frontend and any future
LLM integration.

## Project Structure

- `metrology/data.py`: CSV loading, required-column checks, and type conversion.
- `metrology/query.py`: module lookup, filtering, ordering, and selection rules.
- `metrology/analysis.py`: statistics, derived values, and deterministic checks.
- `metrology/plots.py`: Matplotlib figure creation.
- `metrology/schemas.py`: Pydantic input models for tool calls.
- `metrology/tools.py`: tool registry, validation, and dispatch.
- `metrology/fixed_requests.py`: fixed request-to-tool mapping without an LLM.
- `metrology/presentation.py`: deterministic readable-text formatting.
- `demo.py`: root command-line entry point.
- `app.py`: thin Streamlit frontend.
- `tests/`: automated tests corresponding to the modules above.
- `data/data.csv`: project data; do not edit it unless explicitly requested.

Do not move business calculations into `app.py`, `demo.py`, or an LLM prompt.
Those layers may select inputs and display outputs, but must call the functions
under `metrology/` for actual work.

The pre-LLM frontend supports only the fixed requests declared in
`metrology/fixed_requests.py`. Keep their mapping deterministic and render the
result through `metrology/presentation.py`. Do not add free-form parsing or
hidden calculations to the frontend.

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
`sort_modules_by_serial_number()` in `metrology/query.py`. Do not duplicate the
sorting logic in the frontend.

`search_modules()` has a separate responsibility: when the caller explicitly
provides a list of module IDs, it must preserve the caller's requested order.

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
- HV and LV ASIC-to-flex mean distances are each within `[2.0, 2.4]` mm.
- Absolute HV and LV rotation angles are each `< 0.1` degrees.
- Absolute flex-to-hybrid center distance is `< 0.1` mm.
- Missing required data produces `UNKNOWN`, unless another known check already
  fails.
- Wire-bonding feasibility is intentionally not part of the current result.

Do not change these rules without explicit confirmation.

## Tool Interface

The initial public tools are:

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

For every behavior change:

- Add or update a focused automated test.
- Test normal, boundary, missing, invalid, and ambiguous inputs where relevant.
- Run the affected test file first, then the complete suite.
- For Streamlit changes, verify that the app starts and the relevant widgets
  render without exceptions.
- Report only tests actually executed; do not claim success for skipped tests.
