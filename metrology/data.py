from pathlib import Path

import pandas as pd


def load_data(csv_path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)

    required_columns = {
        "SERIAL_NUMBER",
        "BATCH",
        "MODULE_LENGTH",
        "MODULE_WIDTH",
    }
    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(f"CSV缺少必要字段: {sorted(missing_columns)}")

    df["SERIAL_NUMBER"] = df["SERIAL_NUMBER"].astype("string")
    df["BATCH"] = df["BATCH"].astype("string")
    df["MODULE_LENGTH"] = pd.to_numeric(df["MODULE_LENGTH"])
    df["MODULE_WIDTH"] = pd.to_numeric(df["MODULE_WIDTH"])

    return df
