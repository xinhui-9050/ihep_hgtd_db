import pandas as pd


def sort_modules_by_serial_number(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    serial_numbers = result["SERIAL_NUMBER"].astype("string")
    serial_number_suffixes = serial_numbers.str.extract(
        r"(\d+)$",
        expand=False,
    )
    batch_numbers = pd.to_numeric(result["BATCH"], errors="coerce")

    return (
        result.assign(
            _SERIAL_NUMBER_SUFFIX=pd.to_numeric(
                serial_number_suffixes,
                errors="coerce",
            ),
            _BATCH_NUMBER=batch_numbers,
            _BATCH_TEXT=result["BATCH"].astype("string"),
            _SERIAL_NUMBER_TEXT=serial_numbers,
        )
        .sort_values(
            [
                "_SERIAL_NUMBER_SUFFIX",
                "_BATCH_NUMBER",
                "_BATCH_TEXT",
                "_SERIAL_NUMBER_TEXT",
            ],
            kind="stable",
            na_position="last",
        )
        .drop(
            columns=[
                "_SERIAL_NUMBER_SUFFIX",
                "_BATCH_NUMBER",
                "_BATCH_TEXT",
                "_SERIAL_NUMBER_TEXT",
            ]
        )
        .reset_index(drop=True)
    )


def search_modules(df: pd.DataFrame,
                   module_ids: list[str] | None = None,
                   batch: str | None = None,
                  ) -> pd.DataFrame:
    result = df.copy()

    if module_ids is not None:
        result = result[result["SERIAL_NUMBER"].isin(module_ids)]
        module_order = {
            module_id: position
            for position, module_id in enumerate(module_ids)
        }
        result = (
            result.assign(
                _MODULE_ORDER=result["SERIAL_NUMBER"].map(module_order)
            )
            .sort_values("_MODULE_ORDER", kind="stable")
            .drop(columns="_MODULE_ORDER")
        )

    if batch is not None:
        result = result[result["BATCH"] == batch]

    return result.reset_index(drop=True)


def get_module_data(df: pd.DataFrame,
                    serial_number: str,
                   ) -> dict[str, str | float | None]:
    result = search_modules(df, module_ids=[serial_number])

    if result.empty:
        raise ValueError(f"Cannot find module: {serial_number}")

    if len(result) > 1:
        raise ValueError(f"Module SN is not unique: {serial_number}")

    module = result.iloc[0]

    return {
        "SERIAL_NUMBER": str(module["SERIAL_NUMBER"]),
        "BATCH": str(module["BATCH"]),
        "MODULE_LENGTH": (
            None
            if pd.isna(module["MODULE_LENGTH"])
            else float(module["MODULE_LENGTH"])
        ),
        "MODULE_WIDTH": (
            None
            if pd.isna(module["MODULE_WIDTH"])
            else float(module["MODULE_WIDTH"])
        ),
        "ASIC_MF_EDGE_OUTER_HV": (
            None
            if pd.isna(module["ASIC_MF_EDGE_OUTER_HV"])
            else float(module["ASIC_MF_EDGE_OUTER_HV"])
        ),
        "ASIC_MF_EDGE_CENTER_HV": (
            None
            if pd.isna(module["ASIC_MF_EDGE_CENTER_HV"])
            else float(module["ASIC_MF_EDGE_CENTER_HV"])
        ),
        "ASIC_MF_EDGE_OUTER_LV": (
            None
            if pd.isna(module["ASIC_MF_EDGE_OUTER_LV"])
            else float(module["ASIC_MF_EDGE_OUTER_LV"])
        ),
        "ASIC_MF_EDGE_CENTER_LV": (
            None
            if pd.isna(module["ASIC_MF_EDGE_CENTER_LV"])
            else float(module["ASIC_MF_EDGE_CENTER_LV"])
        ),
        
    }
