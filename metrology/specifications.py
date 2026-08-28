from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any


DEFAULT_LOADING_SPECS_PATH = (
    Path(__file__).parents[1] / "config" / "loading_specs.json"
)
DEFAULT_SPEC_COLUMN_BINDINGS_PATH = (
    Path(__file__).parents[1] / "config" / "spec_column_bindings.json"
)


def _require_keys(
    value: dict[str, Any],
    expected: set[str],
    location: str,
) -> None:
    actual = set(value)
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)

    if missing:
        raise ValueError(f"{location} is missing fields: {missing}")

    if unexpected:
        raise ValueError(f"{location} has unexpected fields: {unexpected}")


def _require_mapping(value: object, location: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object")

    return value


def _require_boolean(value: object, location: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{location} must be a boolean")

    return value


def _require_string(value: object, location: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{location} must be a non-empty string")

    return value


def _require_schema_version(
    value: object,
    location: str,
    *,
    expected: int = 1,
) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value != expected
    ):
        raise ValueError(f"{location} must be integer {expected}")

    return value


def _require_number(value: object, location: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{location} must be a number")

    result = float(value)

    if not math.isfinite(result):
        raise ValueError(f"{location} must be finite")

    return result


def _require_unit(value: object, expected: str, location: str) -> str:
    if value != expected:
        raise ValueError(f"{location} must be {expected!r}")

    return expected


def load_loading_specs(
    path: str | Path | None = None,
) -> dict[str, Any]:
    resolved_path = (
        Path(path) if path is not None else DEFAULT_LOADING_SPECS_PATH
    )

    try:
        with resolved_path.open(encoding="utf-8") as source:
            document = json.load(source)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Loading specifications are not valid JSON: {resolved_path}"
        ) from error

    root = _require_mapping(document, "loading specifications")
    _require_keys(
        root,
        {
            "schema_version",
            "spec_version",
            "source",
            "photo_uploads",
            "requirements",
            "loading",
        },
        "loading specifications",
    )
    schema_version = _require_schema_version(
        root["schema_version"],
        "loading specifications.schema_version",
        expected=2,
    )
    spec_version = _require_string(
        root["spec_version"],
        "loading specifications.spec_version",
    )

    source = _require_mapping(root["source"], "source")
    _require_keys(
        source,
        {"title", "edms_document_id", "edms_version", "url", "scope"},
        "source",
    )
    normalized_source = {
        key: _require_string(value, f"source.{key}")
        for key, value in source.items()
    }

    photo_uploads = _require_mapping(
        root["photo_uploads"],
        "photo_uploads",
    )
    _require_keys(
        photo_uploads,
        {"status", "required_photos"},
        "photo_uploads",
    )
    photo_status = _require_string(
        photo_uploads["status"],
        "photo_uploads.status",
    )
    required_photos = photo_uploads["required_photos"]
    if not isinstance(required_photos, list):
        raise ValueError("photo_uploads.required_photos must be a list")

    normalized_photos = [
        _require_string(photo, "photo_uploads.required_photos")
        for photo in required_photos
    ]

    requirements = _require_mapping(root["requirements"], "requirements")
    _require_keys(
        requirements,
        {
            "glue_spillage",
            "module_dimensions",
            "hybrids_to_flex_alignment",
            "inter_sensor_gap",
            "assembly_thickness",
            "module_weight",
            "wire_bond_tests",
        },
        "requirements",
    )

    for requirement_name, requirement in requirements.items():
        requirement_mapping = _require_mapping(
            requirement,
            f"requirements.{requirement_name}",
        )
        if "acceptance" not in requirement_mapping:
            raise ValueError(
                f"requirements.{requirement_name} is missing fields: "
                "['acceptance']"
            )

        _require_mapping(
            requirement_mapping["acceptance"],
            f"requirements.{requirement_name}.acceptance",
        )

    loading = _require_mapping(root["loading"], "loading")
    _require_keys(
        loading,
        {
            "flex_overhang",
            "module_width",
            "asic_mf_edge_mean",
            "rotation_angle",
            "center_distance",
        },
        "loading",
    )

    flex_overhang = _require_mapping(
        loading["flex_overhang"],
        "loading.flex_overhang",
    )
    _require_keys(
        flex_overhang,
        {"required_value"},
        "loading.flex_overhang",
    )
    required_overhang_value = _require_boolean(
        flex_overhang["required_value"],
        "loading.flex_overhang.required_value",
    )

    module_width = _require_mapping(
        loading["module_width"],
        "loading.module_width",
    )
    _require_keys(
        module_width,
        {
            "unit",
            "minimum",
            "maximum",
            "minimum_inclusive",
            "maximum_inclusive",
        },
        "loading.module_width",
    )
    module_width_minimum = _require_number(
        module_width["minimum"],
        "loading.module_width.minimum",
    )
    module_width_maximum = _require_number(
        module_width["maximum"],
        "loading.module_width.maximum",
    )

    if module_width_minimum > module_width_maximum:
        raise ValueError(
            "loading.module_width.minimum must not exceed maximum"
        )

    module_width_minimum_inclusive = _require_boolean(
        module_width["minimum_inclusive"],
        "loading.module_width.minimum_inclusive",
    )
    module_width_maximum_inclusive = _require_boolean(
        module_width["maximum_inclusive"],
        "loading.module_width.maximum_inclusive",
    )
    module_width_unit = _require_unit(
        module_width["unit"],
        "mm",
        "loading.module_width.unit",
    )

    mean = _require_mapping(
        loading["asic_mf_edge_mean"],
        "loading.asic_mf_edge_mean",
    )
    _require_keys(
        mean,
        {
            "unit",
            "minimum",
            "maximum",
            "minimum_inclusive",
            "maximum_inclusive",
        },
        "loading.asic_mf_edge_mean",
    )
    mean_minimum = _require_number(
        mean["minimum"],
        "loading.asic_mf_edge_mean.minimum",
    )
    mean_maximum = _require_number(
        mean["maximum"],
        "loading.asic_mf_edge_mean.maximum",
    )

    if mean_minimum > mean_maximum:
        raise ValueError(
            "loading.asic_mf_edge_mean.minimum must not exceed maximum"
        )

    mean_minimum_inclusive = _require_boolean(
        mean["minimum_inclusive"],
        "loading.asic_mf_edge_mean.minimum_inclusive",
    )
    mean_maximum_inclusive = _require_boolean(
        mean["maximum_inclusive"],
        "loading.asic_mf_edge_mean.maximum_inclusive",
    )
    mean_unit = _require_unit(
        mean["unit"],
        "mm",
        "loading.asic_mf_edge_mean.unit",
    )

    rotation = _require_mapping(
        loading["rotation_angle"],
        "loading.rotation_angle",
    )
    _require_keys(
        rotation,
        {"unit", "maximum_absolute", "inclusive"},
        "loading.rotation_angle",
    )
    rotation_maximum = _require_number(
        rotation["maximum_absolute"],
        "loading.rotation_angle.maximum_absolute",
    )

    if rotation_maximum < 0:
        raise ValueError(
            "loading.rotation_angle.maximum_absolute must not be negative"
        )

    rotation_inclusive = _require_boolean(
        rotation["inclusive"],
        "loading.rotation_angle.inclusive",
    )
    rotation_unit = _require_unit(
        rotation["unit"],
        "degree",
        "loading.rotation_angle.unit",
    )

    center_distance = _require_mapping(
        loading["center_distance"],
        "loading.center_distance",
    )
    _require_keys(
        center_distance,
        {"unit", "maximum_absolute", "inclusive"},
        "loading.center_distance",
    )
    center_distance_maximum = _require_number(
        center_distance["maximum_absolute"],
        "loading.center_distance.maximum_absolute",
    )

    if center_distance_maximum < 0:
        raise ValueError(
            "loading.center_distance.maximum_absolute must not be negative"
        )

    center_distance_inclusive = _require_boolean(
        center_distance["inclusive"],
        "loading.center_distance.inclusive",
    )
    center_distance_unit = _require_unit(
        center_distance["unit"],
        "mm",
        "loading.center_distance.unit",
    )

    return {
        "schema_version": schema_version,
        "spec_version": spec_version,
        "source": normalized_source,
        "photo_uploads": {
            "status": photo_status,
            "required_photos": normalized_photos,
        },
        "requirements": requirements,
        "loading": {
            "flex_overhang": {
                "required_value": required_overhang_value,
            },
            "module_width": {
                "unit": module_width_unit,
                "minimum": module_width_minimum,
                "maximum": module_width_maximum,
                "minimum_inclusive": module_width_minimum_inclusive,
                "maximum_inclusive": module_width_maximum_inclusive,
            },
            "asic_mf_edge_mean": {
                "unit": mean_unit,
                "minimum": mean_minimum,
                "maximum": mean_maximum,
                "minimum_inclusive": mean_minimum_inclusive,
                "maximum_inclusive": mean_maximum_inclusive,
            },
            "rotation_angle": {
                "unit": rotation_unit,
                "maximum_absolute": rotation_maximum,
                "inclusive": rotation_inclusive,
            },
            "center_distance": {
                "unit": center_distance_unit,
                "maximum_absolute": center_distance_maximum,
                "inclusive": center_distance_inclusive,
            },
        },
    }


def load_spec_column_bindings(
    path: str | Path | None = None,
    *,
    spec_names: Iterable[str] | None = None,
    csv_columns: Iterable[str] | None = None,
) -> dict[str, Any]:
    resolved_path = (
        Path(path)
        if path is not None
        else DEFAULT_SPEC_COLUMN_BINDINGS_PATH
    )

    try:
        with resolved_path.open(encoding="utf-8") as source:
            document = json.load(source)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Spec column bindings are not valid JSON: {resolved_path}"
        ) from error

    root = _require_mapping(document, "spec column bindings")
    _require_keys(root, {"schema_version", "bindings"}, "spec column bindings")
    schema_version = _require_schema_version(
        root["schema_version"],
        "spec column bindings.schema_version",
    )
    bindings = _require_mapping(root["bindings"], "bindings")

    if spec_names is not None:
        expected_spec_names = set(spec_names)
        actual_spec_names = set(bindings)
        missing = sorted(expected_spec_names - actual_spec_names)
        unexpected = sorted(actual_spec_names - expected_spec_names)

        if missing:
            raise ValueError(f"bindings are missing specs: {missing}")

        if unexpected:
            raise ValueError(f"bindings contain unknown specs: {unexpected}")

    available_columns = set(csv_columns) if csv_columns is not None else None
    normalized_bindings: dict[str, dict[str, list[str]]] = {}

    for spec_name, binding_value in bindings.items():
        binding = _require_mapping(binding_value, f"bindings.{spec_name}")
        _require_keys(binding, {"csv_columns"}, f"bindings.{spec_name}")
        columns = binding["csv_columns"]

        if not isinstance(columns, list) or not columns:
            raise ValueError(
                f"bindings.{spec_name}.csv_columns must be a non-empty list"
            )

        normalized_columns = [
            _require_string(
                column,
                f"bindings.{spec_name}.csv_columns",
            )
            for column in columns
        ]

        if len(normalized_columns) != len(set(normalized_columns)):
            raise ValueError(
                f"bindings.{spec_name}.csv_columns must be unique"
            )

        if available_columns is not None:
            missing_columns = sorted(
                set(normalized_columns) - available_columns
            )

            if missing_columns:
                raise ValueError(
                    f"bindings.{spec_name} references missing CSV columns: "
                    f"{missing_columns}"
                )

        normalized_bindings[spec_name] = {
            "csv_columns": normalized_columns,
        }

    return {
        "schema_version": schema_version,
        "bindings": normalized_bindings,
    }
