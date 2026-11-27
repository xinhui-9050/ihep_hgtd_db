from __future__ import annotations

from datetime import date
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
    return normalize_data(df)


def normalize_iso_dates(series: pd.Series, column_name: str) -> pd.Series:
    """Keep optional dates as ISO strings and reject invalid calendar dates."""
    values = series.astype("string").str.strip().replace("", pd.NA)
    invalid = []
    for value in values.dropna().unique():
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError("Noncanonical date")
        except ValueError:
            invalid.append(value)
    if invalid:
        raise ValueError(
            f"{column_name} must use YYYY-MM-DD and be a valid calendar date: {invalid}"
        )
    return values


def normalize_data(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the same schema and type checks to CSV and imported records."""
    df = df.copy().replace("", pd.NA)

    required_columns = {
        "SERIAL_NUMBER",
        "BATCH",
        "MODULE_LENGTH",
        "MODULE_WIDTH",
        "GLUE_WB",
        "GLUE_SIDE",
        "GLUE_HV",
        "ASIC_MF_EDGE_OUTER_HV",
        "ASIC_MF_EDGE_CENTER_HV",
        "ASIC_MF_EDGE_OUTER_LV",
        "ASIC_MF_EDGE_CENTER_LV",
        "MODULE_FLEX_OVERHANGS_SENSOR",
        "ROTATION_ANGLE_ASIC_MF_HV",
        "ROTATION_ANGLE_ASIC_MF_LV",
        "DISTANCE_CENTER_MF_HYBRIDS",
        "GAP_SENSORS_CONNECTOR_SIDE",
        "GAP_SENSORS_WB_SIDE",
        "ROTATION_ANGLE_SENSORS",
        "THICKNESS_HV_C",
        "THICKNESS_HV_WB",
        "THICKNESS_LV_C",
        "THICKNESS_LV_WB",
        "MODULE_WEIGHT",
        "WB_TOUCH_EACH_OTHER",
        "WB_REWORK",
        "WB_FAILED",
        "PULL_TEST_ASIC_0",
        "PULL_TEST_ASIC_1",
    }
    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(f"Missing necessary columns: {sorted(missing_columns)}")

    for optional_column in ["ASIC_GAP", "GLUE_WEIGHT", "ASSEMBLY_DATE"]:
        if optional_column not in df.columns:
            df[optional_column] = pd.NA

    df["SERIAL_NUMBER"] = df["SERIAL_NUMBER"].astype("string")
    df["BATCH"] = df["BATCH"].astype("string")
    df["ASSEMBLY_DATE"] = normalize_iso_dates(df["ASSEMBLY_DATE"], "ASSEMBLY_DATE")
    df["MODULE_LENGTH"] = pd.to_numeric(df["MODULE_LENGTH"])
    df["MODULE_WIDTH"] = pd.to_numeric(df["MODULE_WIDTH"])
    df["GLUE_WB"] = _to_boolean(df["GLUE_WB"], "GLUE_WB")
    df["GLUE_SIDE"] = _to_boolean(df["GLUE_SIDE"], "GLUE_SIDE")
    df["GLUE_HV"] = _to_boolean(df["GLUE_HV"], "GLUE_HV")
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
    df["ASIC_GAP"] = pd.to_numeric(df["ASIC_GAP"])
    df["GAP_SENSORS_CONNECTOR_SIDE"] = pd.to_numeric(
        df["GAP_SENSORS_CONNECTOR_SIDE"]
    )
    df["GAP_SENSORS_WB_SIDE"] = pd.to_numeric(
        df["GAP_SENSORS_WB_SIDE"]
    )
    df["ROTATION_ANGLE_SENSORS"] = pd.to_numeric(
        df["ROTATION_ANGLE_SENSORS"]
    )
    df["THICKNESS_HV_C"] = pd.to_numeric(df["THICKNESS_HV_C"])
    df["THICKNESS_HV_WB"] = pd.to_numeric(df["THICKNESS_HV_WB"])
    df["THICKNESS_LV_C"] = pd.to_numeric(df["THICKNESS_LV_C"])
    df["THICKNESS_LV_WB"] = pd.to_numeric(df["THICKNESS_LV_WB"])
    df["MODULE_WEIGHT"] = pd.to_numeric(df["MODULE_WEIGHT"])
    df["GLUE_WEIGHT"] = pd.to_numeric(df["GLUE_WEIGHT"])
    df["WB_TOUCH_EACH_OTHER"] = _to_boolean(
        df["WB_TOUCH_EACH_OTHER"],
        "WB_TOUCH_EACH_OTHER",
    )
    df["WB_REWORK"] = _to_boolean(df["WB_REWORK"], "WB_REWORK")
    df["WB_FAILED"] = _to_boolean(df["WB_FAILED"], "WB_FAILED")
    df["PULL_TEST_ASIC_0"] = pd.to_numeric(df["PULL_TEST_ASIC_0"])
    df["PULL_TEST_ASIC_1"] = pd.to_numeric(df["PULL_TEST_ASIC_1"])

    return df
