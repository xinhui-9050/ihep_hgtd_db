# DB_demo

Before modifying the project, read [AGENTS.md](AGENTS.md) for the shared data,
UI, analysis, tool-interface, and testing rules.

## Getting started

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

## Command-line demo

```bash
python demo.py \
  --sn 20WMOHP1000020 20WMOHP1000021 \
  --actions data statistics loading-status
```

## Streamlit frontend

```bash
streamlit run app.py
```

The SN selector is sorted by the numeric suffix of `SERIAL_NUMBER`, then by
`BATCH`. The dropdown displays only the serial number and supports its built-in
typing and search behavior.

After selecting modules, the `Readable Request` tab supports two deterministic
requests without an LLM:

- `查看所选模块数据`
- `查看所选模块长宽统计`

The selected sentence is converted to an existing tool call, and the
structured result is rendered as readable Chinese text in the frontend.

## Tool interface

```python
from metrology.data import load_data
from metrology.tools import execute_tool, get_tool_definitions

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

- `get_module_data`
- `get_statistics`
- `create_plot`

`get_tool_definitions()` returns their names, descriptions, and input schemas.
`execute_tool()` validates the arguments and calls the existing deterministic
analysis functions. Plot results keep the Matplotlib figure in
`result.figure`; `result.to_llm_payload()` contains only serializable data.
