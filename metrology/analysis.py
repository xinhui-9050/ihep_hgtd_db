import pandas as pd

from .query import search_modules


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


def calculate_dimension_statistics(df: pd.DataFrame,
                                   batch: str | None = None,
                                  ) -> dict[str, str | float | None]:
    
    result = search_modules(df, batch=batch)

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    return {
        "BATCH": batch,
        "MODULE_COUNT": len(result),
        "MODULE_LENGTH": _calculate_statistics(result["MODULE_LENGTH"]),
        "MODULE_WIDTH": _calculate_statistics(result["MODULE_WIDTH"]),
        "ASIC_MF_EDGE_OUTER_HV": _calculate_statistics(result["ASIC_MF_EDGE_OUTER_HV"]),
        "ASIC_MF_EDGE_CENTER_HV": _calculate_statistics(result["ASIC_MF_EDGE_CENTER_HV"]),
        "ASIC_MF_EDGE_OUTER_LV": _calculate_statistics(result["ASIC_MF_EDGE_OUTER_LV"]),
        "ASIC_MF_EDGE_CENTER_LV": _calculate_statistics(result["ASIC_MF_EDGE_CENTER_LV"]),
    }

def  calculate_asic_mf_edge_metrics(df: pd.DataFrame,
                                    module_ids: list[str] | None = None,
                                   ) -> list[dict[str, object]]:
    
    result = df.copy()

    return result.reset_index(drop=True)

