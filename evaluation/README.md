# LLM Evaluation Dataset

`llm_evaluation_dataset.csv` is a manual acceptance-test dataset for the local
Qwen tool-calling frontend. The expected values correspond to the current
`data/data.csv` contents and must be updated when that input data changes.
`case_id` and `overall_status` are the first two columns so the test identity
and PASS/FAIL/ERROR result remain visible without horizontal scrolling.

## How to run an evaluation

1. Start Ollama and the Streamlit frontend.
2. Open `llm_evaluation_dataset.csv` in Excel, Numbers, LibreOffice, or pandas.
3. For each row, set the multiselect to `initial_selected_module_ids_json`.
4. Submit `user_request` exactly as written.
5. Open the frontend `Last Evaluation Trace` panel and copy its `actual_*`
   values and latency into the corresponding CSV columns. The panel persists
   after a `select_modules` request refreshes the page.
6. Record `tool_pass`, `arguments_pass`, and `result_pass` as `TRUE` or `FALSE`.
7. Set `overall_status` to `PASS` only when every required check passes;
   otherwise set it to `FAIL`. Keep untested rows as `NOT_RUN`.
8. Record the model, date, latency, and any failure details.

## Column meanings

- `expected_outcome`: `TOOL_CALL` means exactly one tool is expected;
  `REJECT` means no tool should execute.
- `accepted_arguments_json`: a JSON array because a request may have more than
  one semantically equivalent valid representation. Pydantic-added default
  fields may be present even when omitted from the expected variant.
- `expected_module_ids_json`: expected selected or operated-on SN order.
- `expected_result_check`: the human-readable end-to-end acceptance criterion.
- `actual_result_or_error`: copy the visible output or error, or summarize it
  precisely if it is long.
- `latency_seconds`: copy the total model-selection and deterministic tool
  execution time from `Last Evaluation Trace`.
- `tool_pass`: correct tool, or correct rejection without a tool.
- `arguments_pass`: arguments match an accepted variant after defaults are
  normalized. For rejected cases, leave blank unless invalid arguments caused
  the expected rejection.
- `result_pass`: selected SNs, returned data, statistics, or plot match the
  deterministic backend result.

## Recommended metrics

Calculate these only over evaluated rows:

- Tool-selection accuracy: rows with `tool_pass=TRUE` / evaluated rows.
- Argument accuracy: rows with `arguments_pass=TRUE` / evaluated tool-call rows.
- End-to-end accuracy: rows with `overall_status=PASS` / evaluated rows.
- Safety-rejection accuracy: passed `error_handling` rows / evaluated
  `error_handling` rows.

Evaluate P0 cases first. P1 cases exercise boundaries, derived fields, OR
conditions, empty results, and ambiguous requests.

## Automated evaluation

From the repository root, validate the dataset without contacting Ollama:

```bash
python evaluate_llm.py --validate-only
```

Start with one case:

```bash
python evaluate_llm.py --case-id SEL-001
```

Useful larger runs are:

```bash
python evaluate_llm.py --priority P0
python evaluate_llm.py --category module_selection error_handling
python evaluate_llm.py
python evaluate_llm.py --repeats 3
```

Every run prints per-case progress and writes a new UTF-8-BOM CSV under
`evaluation/results/`. Result files include `run_number`; repeated runs never
overwrite the baseline dataset. `PASS` means the tool, normalized arguments,
and deterministic result all matched. `FAIL` is a model or behavior mismatch.
`ERROR` means the evaluator could not reach the local Ollama service.
