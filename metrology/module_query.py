from __future__ import annotations

import pandas as pd


def _serial_number_suffixes(df: pd.DataFrame) -> pd.Series:
    serial_numbers = df["SERIAL_NUMBER"].astype("string")
    suffixes = serial_numbers.str.extract(r"(\d+)$", expand=False)
    return pd.to_numeric(suffixes, errors="coerce")


def _serial_number_range_values(
    df: pd.DataFrame,
    start_suffix: int,
    end_suffix: int,
) -> pd.Series:
    width = max(len(str(start_suffix)), len(str(end_suffix)))
    serial_numbers = df["SERIAL_NUMBER"].astype("string")
    trailing_digits = serial_numbers.str.extract(
        r"(\d+)$",
        expand=False,
    )
    return pd.to_numeric(
        trailing_digits.str[-width:],
        errors="coerce",
    )


def sort_modules_by_serial_number(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    serial_numbers = result["SERIAL_NUMBER"].astype("string")
    batch_numbers = pd.to_numeric(result["BATCH"], errors="coerce")

    return (
        result.assign(
            _SERIAL_NUMBER_SUFFIX=pd.to_numeric(
                _serial_number_suffixes(result),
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


def _condition_mask(
    df: pd.DataFrame,
    condition: dict[str, object],
) -> pd.Series:
    field = str(condition["field"])
    operator = str(condition["operator"])

    if field not in df.columns:
        raise ValueError(f"Unknown selection field: {field}")

    series = df[field]

    if operator == "is_missing":
        return series.isna()

    if operator == "is_not_missing":
        return series.notna()

    value = condition.get("value")

    if operator in {"lt", "le", "gt", "ge", "between"}:
        numeric_series = pd.to_numeric(series, errors="coerce")

        try:
            numeric_value = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Selection value for {field} must be numeric"
            ) from error

        if operator == "lt":
            return numeric_series < numeric_value
        if operator == "le":
            return numeric_series <= numeric_value
        if operator == "gt":
            return numeric_series > numeric_value
        if operator == "ge":
            return numeric_series >= numeric_value

        try:
            upper_value = float(condition.get("upper_value"))
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Upper selection value for {field} must be numeric"
            ) from error

        if numeric_value > upper_value:
            raise ValueError(
                f"Lower selection value exceeds upper value for {field}"
            )

        return numeric_series.between(
            numeric_value,
            upper_value,
            inclusive="both",
        )

    if operator == "contains":
        return (
            series.astype("string")
            .str.contains(str(value), case=False, regex=False, na=False)
        )

    if pd.api.types.is_bool_dtype(series.dtype):
        if isinstance(value, bool):
            comparable_value = value
        elif str(value).strip().lower() in {"true", "t", "1"}:
            comparable_value = True
        elif str(value).strip().lower() in {"false", "f", "0"}:
            comparable_value = False
        else:
            raise ValueError(
                f"Selection value for {field} must be boolean"
            )
        mask = series == comparable_value
    elif pd.api.types.is_numeric_dtype(series.dtype):
        try:
            comparable_value = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Selection value for {field} must be numeric"
            ) from error
        mask = series == comparable_value
    else:
        mask = (
            series.astype("string").str.casefold()
            == str(value).strip().casefold()
        )

    if operator == "eq":
        return mask.fillna(False)

    if operator == "ne":
        return (~mask).fillna(False) & series.notna()

    raise ValueError(f"Unknown selection operator: {operator}")


def select_module_serial_numbers(
    df: pd.DataFrame,
    *,
    selection_type: str,
    module_ids: list[str] | None = None,
    start_suffix: int | None = None,
    end_suffix: int | None = None,
    conditions: list[dict[str, object]] | None = None,
    condition_match: str = "all",
) -> list[str]:
    if selection_type == "serial_numbers":
        requested_ids = module_ids or []
        available_ids = set(df["SERIAL_NUMBER"].astype(str))
        missing_ids = [
            module_id
            for module_id in requested_ids
            if module_id not in available_ids
        ]

        if missing_ids:
            raise ValueError(f"Modules not found: {', '.join(missing_ids)}")

        return requested_ids

    if selection_type == "all":
        selected = df
    elif selection_type == "serial_number_range":
        if start_suffix is None or end_suffix is None:
            raise ValueError("SN suffix range requires both bounds")
        suffixes = _serial_number_range_values(
            df,
            start_suffix,
            end_suffix,
        )
        selected = df[
            suffixes.between(start_suffix, end_suffix, inclusive="both")
        ]
    elif selection_type == "conditions":
        resolved_conditions = conditions or []

        if not resolved_conditions:
            raise ValueError("At least one selection condition is required")

        masks = [
            _condition_mask(df, condition)
            for condition in resolved_conditions
        ]
        combined_mask = masks[0]

        for mask in masks[1:]:
            if condition_match == "all":
                combined_mask = combined_mask & mask
            elif condition_match == "any":
                combined_mask = combined_mask | mask
            else:
                raise ValueError(
                    f"Unknown condition match mode: {condition_match}"
                )

        selected = df[combined_mask]
    else:
        raise ValueError(f"Unknown selection type: {selection_type}")

    sorted_modules = sort_modules_by_serial_number(selected)
    return (
        sorted_modules["SERIAL_NUMBER"]
        .astype(str)
        .drop_duplicates()
        .tolist()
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
