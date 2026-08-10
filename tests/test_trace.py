import json
from datetime import datetime, timezone

import pytest

from tooling.trace import (
    TraceWriteError,
    build_request_trace,
    write_request_trace,
)


def test_write_request_trace_as_utf8_json(tmp_path):
    trace = build_request_trace(
        query="  计算所选模块的长宽统计  ",
        tool="get_statistics",
        arguments={
            "module_ids": ["20WMOHP1000020"],
            "statistics_type": "dimension_summary",
        },
        data_file="data/data.csv",
        spec_version="v0.1",
        result={
            "tool_name": "get_statistics",
            "data": {"module_count": 1},
        },
    )

    path = write_request_trace(
        trace,
        tmp_path,
        timestamp=datetime(2026, 8, 10, 2, 3, 4, tzinfo=timezone.utc),
        trace_id="test-trace",
    )

    assert path.name == "20260810T020304.000000Z_test-trace.json"
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "Query": "计算所选模块的长宽统计",
        "Tool": "get_statistics",
        "Arguments": {
            "module_ids": ["20WMOHP1000020"],
            "statistics_type": "dimension_summary",
        },
        "Data file": "data/data.csv",
        "Spec version": "v0.1",
        "Result": {
            "tool_name": "get_statistics",
            "data": {"module_count": 1},
        },
    }


def test_write_request_trace_rejects_wrong_fields(tmp_path):
    with pytest.raises(TraceWriteError, match="Trace fields must be exactly"):
        write_request_trace({"Query": "missing fields"}, tmp_path)


def test_write_request_trace_rejects_non_json_result(tmp_path):
    trace = build_request_trace(
        query="query",
        tool=None,
        arguments=None,
        data_file="data/data.csv",
        spec_version="v0.1",
        result={"invalid": float("nan")},
    )

    with pytest.raises(TraceWriteError, match="Failed to write request trace"):
        write_request_trace(trace, tmp_path)
