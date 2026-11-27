"""Presentation-only tables; values and pass/fail come from the backend."""
import pandas as pd

from tooling.presentation import format_pass_indicator


def module_row_label(row: dict) -> str:
    """Five Markdown cells for the native, keyboard-accessible row expander."""
    cells = []
    for field in ["SERIAL_NUMBER", "BATCH", "MODULE_WIDTH", "MODULE_LENGTH"]:
        value = row.get(field)
        text = "—" if pd.isna(value) else str(value)
        if field in {"MODULE_WIDTH", "MODULE_LENGTH"} and not pd.isna(value):
            text = f"{value:.5f}"
        fence = "`"
        while fence in text:
            fence += "`"
        cells.append(f"{fence} {text} {fence}")
    # STATUS comes from the four fixed presentation labels, never user HTML.
    return " ".join(cells) + f" **{row['STATUS']}**"


CHECK_FIELDS = {
    "FLEX_OVERHANG": "MODULE_FLEX_OVERHANGS_SENSOR",
    "HV_ROTATION": "ROTATION_ANGLE_ASIC_MF_HV",
    "LV_ROTATION": "ROTATION_ANGLE_ASIC_MF_LV",
    "CENTER_DISTANCE": "DISTANCE_CENTER_MF_HYBRIDS",
    "SENSOR_ROTATION": "ROTATION_ANGLE_SENSORS",
}


def module_detail_table(values: dict, checks: dict) -> pd.DataFrame:
    rows = {field: {"VALUE": value} for field, value in values.items()}
    for name, check in checks.items():
        field = CHECK_FIELDS.get(name, name)
        if not check.get("VISIBLE", True):
            rows.pop(field, None)
            continue
        rows[field] = {
            key: value for key, value in check.items()
            if key not in {"VISIBLE", "ENABLED", "PASS", "REQUIRED"}
        }
        if not check.get("ENABLED", True):
            rows[field]["PASS"] = "SKIPPED"
        elif check.get("PASS") is None:
            rows[field]["PASS"] = "⚠ MISSING"
        else:
            rows[field]["PASS"] = format_pass_indicator(check["PASS"])
    leading = ["SERIAL_NUMBER", "BATCH", "ASSEMBLY_DATE", "MODULE_WIDTH", "MODULE_LENGTH", "ASIC_GAP"]
    order = [field for field in leading if field in rows] + [field for field in rows if field not in leading]
    table = pd.DataFrame.from_dict(rows, orient="index").reindex(order)
    columns = [field for field in ("VALUE", "MIN", "MAX", "PASS") if field in table.columns]
    columns += [field for field in table.columns if field not in columns]
    return table.reindex(columns=columns).rename_axis("FIELD").astype("string")


def styled_module_detail_table(values: dict, checks: dict):
    """Style FIELD cells, since Streamlit does not color the dataframe index."""
    enabled_fields = {
        CHECK_FIELDS.get(name, name): check.get("ENABLED", True)
        for name, check in checks.items()
    }

    def field_color(field):
        if field not in enabled_fields:
            return ""  # Ordinary metadata keeps its existing appearance.
        return "color: #000000" if enabled_fields[field] else "color: #808080"

    # Streamlit renders Arrow nulls as "None" even with Styler na_rep="".
    # Clear nulls only in the display copy, not the backend/detail data.
    return (module_detail_table(values, checks).reset_index().fillna("").style
            .map(field_color, subset=["FIELD"]))


def build_asic_metrics_table(
    metrics: dict[str, dict[str, object]],
) -> pd.DataFrame:
    rows = []

    for serial_number, module_metrics in metrics.items():
        rows.append(
            {
                "SERIAL_NUMBER": serial_number,
                "BATCH": module_metrics["BATCH"],
                "HV_OUTER": module_metrics["HV"]["OUTER"],
                "HV_CENTER": module_metrics["HV"]["CENTER"],
                "HV_MEAN": module_metrics["HV"]["MEAN"],
                "HV_DIFFERENCE": module_metrics["HV"]["DIFFERENCE"],
                "LV_OUTER": module_metrics["LV"]["OUTER"],
                "LV_CENTER": module_metrics["LV"]["CENTER"],
                "LV_MEAN": module_metrics["LV"]["MEAN"],
                "LV_DIFFERENCE": module_metrics["LV"]["DIFFERENCE"],
            }
        )

    return pd.DataFrame(rows)
