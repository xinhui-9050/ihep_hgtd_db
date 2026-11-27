from __future__ import annotations

import pandas as pd

from .data_loader import normalize_iso_dates
from .module_query import search_modules


def _to_float_or_none(value: float) -> float | None:
    if pd.isna(value):
        return None

    return float(value)


def _calculate_statistics(series: pd.Series) -> dict[str, int | float | None]:
    return {
        "VALID_COUNT": int(series.count()),
        "MISSING_COUNT": int(series.isna().sum()),
        "MEAN": _to_float_or_none(series.mean()),
        "STD": _to_float_or_none(series.std()),
        "MIN": _to_float_or_none(series.min()),
        "Q1": _to_float_or_none(series.quantile(0.25)),
        "MEDIAN": _to_float_or_none(series.median()),
        "Q3": _to_float_or_none(series.quantile(0.75)),
        "MAX": _to_float_or_none(series.max()),
    }


def calculate_dimension_statistics(
    df: pd.DataFrame,
    batch: str | None = None,
) -> dict[str, object]:
    result = search_modules(df, batch=batch)

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    return {
        "BATCH": batch,
        "MODULE_COUNT": len(result),
        "MODULE_LENGTH": _calculate_statistics(result["MODULE_LENGTH"]),
        "MODULE_WIDTH": _calculate_statistics(result["MODULE_WIDTH"]),
        "ASIC_MF_EDGE_OUTER_HV": _calculate_statistics(
            result["ASIC_MF_EDGE_OUTER_HV"]
        ),
        "ASIC_MF_EDGE_CENTER_HV": _calculate_statistics(
            result["ASIC_MF_EDGE_CENTER_HV"]
        ),
        "ASIC_MF_EDGE_OUTER_LV": _calculate_statistics(
            result["ASIC_MF_EDGE_OUTER_LV"]
        ),
        "ASIC_MF_EDGE_CENTER_LV": _calculate_statistics(
            result["ASIC_MF_EDGE_CENTER_LV"]
        ),
    }


def summarize_assembly_progress(
    df: pd.DataFrame,
    loading_status: dict[str, dict[str, object]],
) -> dict[str, object]:
    """Count unique modules by assembly date, using their existing classification.

    Unknown dates form a separate row and never enter the dated cumulative count.
    No assembly date is inferred from Batch, import timestamps or module numbers.
    """
    if "SERIAL_NUMBER" not in df:
        raise ValueError("Assembly progress requires SERIAL_NUMBER")
    serials = df["SERIAL_NUMBER"].tolist()
    if (any(not isinstance(sn, str) or not sn.strip() for sn in serials)
            or len(set(serials)) != len(serials)):
        raise ValueError("Assembly progress requires unique, nonempty SERIAL_NUMBER values")
    dates = normalize_iso_dates(
        df.get("ASSEMBLY_DATE", pd.Series(None, index=df.index, dtype="string")),
        "ASSEMBLY_DATE",
    )
    statuses = ("GOOD_FOR_LOADING", "GOOD_AS_SPARE", "BAD", "UNKNOWN")
    grouped = {}
    for sn, value in zip(serials, dates):
        if sn not in loading_status or loading_status[sn].get("STATUS") not in statuses:
            raise ValueError(f"Assembly progress requires a valid loading status for {sn}")
        assembly_date = None if pd.isna(value) else str(value)
        if assembly_date not in grouped:
            grouped[assembly_date] = {
                "ASSEMBLY_DATE": assembly_date, "MODULE_COUNT": 0,
                "CUMULATIVE_COUNT": None, **dict.fromkeys(statuses, 0),
            }
        grouped[assembly_date]["MODULE_COUNT"] += 1
        grouped[assembly_date][loading_status[sn]["STATUS"]] += 1

    cumulative, rows = 0, []
    for assembly_date in sorted(value for value in grouped if value is not None):
        row = grouped[assembly_date]
        cumulative += row["MODULE_COUNT"]
        row["CUMULATIVE_COUNT"] = cumulative
        rows.append(row)
    undated = grouped.get(None)
    if undated is not None:
        rows.append(undated)
    return {
        "ROWS": rows, "TOTAL_COUNT": len(serials), "DATED_COUNT": cumulative,
        "UNDATED_COUNT": 0 if undated is None else undated["MODULE_COUNT"],
    }
