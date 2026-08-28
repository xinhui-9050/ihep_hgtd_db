from __future__ import annotations

from pathlib import Path

import pandas as pd


def _to_boolean(series: pd.Series,
                column_name: str,
               ) -> pd.Series:
    
    values = series.astype("string").str.strip().str.upper()
    mapping = {
        "T": True,
        "TRUE": True,
        "1": True,
        "F": False,
        "FALSE": False,
        "0": False,
    }
    invalid_values = values[
        values.notna() & ~values.isin(mapping)
    ].unique()

    if len(invalid_values) > 0:
        raise ValueError(
            f"Invalid boolean values in {column_name}: "
            f"{sorted(invalid_values.tolist())}"
        )

    return values.map(mapping).astype("boolean")


def load_data(csv_path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)

    required_columns = {
        "SERIAL_NUMBER",
        "BATCH",
        "MODULE_LENGTH",
        "MODULE_WIDTH",
        "ASIC_MF_EDGE_OUTER_HV",
        "ASIC_MF_EDGE_CENTER_HV",
        "ASIC_MF_EDGE_OUTER_LV",
        "ASIC_MF_EDGE_CENTER_LV",
        "MODULE_FLEX_OVERHANGS_SENSOR",
        "ROTATION_ANGLE_ASIC_MF_HV",
        "ROTATION_ANGLE_ASIC_MF_LV",
        "DISTANCE_CENTER_MF_HYBRIDS",
    }
    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(f"Missing necessary columns: {sorted(missing_columns)}")

    df["SERIAL_NUMBER"] = df["SERIAL_NUMBER"].astype("string")
    df["BATCH"] = df["BATCH"].astype("string")
    df["MODULE_LENGTH"] = pd.to_numeric(df["MODULE_LENGTH"])
    df["MODULE_WIDTH"] = pd.to_numeric(df["MODULE_WIDTH"])
    df["ASIC_MF_EDGE_OUTER_HV"] = pd.to_numeric(df["ASIC_MF_EDGE_OUTER_HV"])
    df["ASIC_MF_EDGE_CENTER_HV"] = pd.to_numeric(df["ASIC_MF_EDGE_CENTER_HV"])
    df["ASIC_MF_EDGE_OUTER_LV"] = pd.to_numeric(df["ASIC_MF_EDGE_OUTER_LV"])
    df["ASIC_MF_EDGE_CENTER_LV"] = pd.to_numeric(df["ASIC_MF_EDGE_CENTER_LV"])
    df["MODULE_FLEX_OVERHANGS_SENSOR"] = _to_boolean(
        df["MODULE_FLEX_OVERHANGS_SENSOR"],
        "MODULE_FLEX_OVERHANGS_SENSOR",
    )
    df["ROTATION_ANGLE_ASIC_MF_HV"] = pd.to_numeric(
        df["ROTATION_ANGLE_ASIC_MF_HV"]
    )
    df["ROTATION_ANGLE_ASIC_MF_LV"] = pd.to_numeric(
        df["ROTATION_ANGLE_ASIC_MF_LV"]
    )
    df["DISTANCE_CENTER_MF_HYBRIDS"] = pd.to_numeric(
        df["DISTANCE_CENTER_MF_HYBRIDS"]
    )

    return df
