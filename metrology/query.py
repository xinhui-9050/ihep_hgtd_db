import pandas as pd


def search_modules(
    df: pd.DataFrame,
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


def get_module_data(
    df: pd.DataFrame,
    serial_number: str,
) -> dict[str, str | float | None]:
    result = search_modules(df, module_ids=[serial_number])

    if result.empty:
        raise ValueError(f"未找到模块: {serial_number}")

    if len(result) > 1:
        raise ValueError(f"模块SN重复: {serial_number}")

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
    }
