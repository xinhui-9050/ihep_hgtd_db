from pathlib import Path

import pandas as pd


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

    return df
