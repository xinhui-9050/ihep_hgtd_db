import json

import pytest

from metrology.data_loader import load_data
from metrology.specifications import (
    load_loading_specs,
    load_spec_column_bindings,
)


def test_load_default_loading_specs():
    specifications = load_loading_specs()
    loading = specifications["loading"]

    assert specifications["schema_version"] == 1
    assert specifications["spec_version"] == "v0.1"
    assert loading["flex_overhang"]["required_value"] is False
    assert loading["module_width"] == {
        "unit": "mm",
        "minimum": 40.28,
        "maximum": 40.53,
        "minimum_inclusive": True,
        "maximum_inclusive": True,
    }
    assert loading["asic_mf_edge_mean"] == {
        "unit": "mm",
        "minimum": 2.0,
        "maximum": 2.4,
        "minimum_inclusive": True,
        "maximum_inclusive": True,
    }
    assert loading["rotation_angle"] == {
        "unit": "degree",
        "maximum_absolute": 0.1,
        "inclusive": False,
    }
    assert loading["center_distance"] == {
        "unit": "mm",
        "maximum_absolute": 0.1,
        "inclusive": False,
    }


def test_reject_loading_specs_with_reversed_mean_range(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["asic_mf_edge_mean"]["minimum"] = 2.5
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    with pytest.raises(ValueError, match="minimum must not exceed maximum"):
        load_loading_specs(path)


def test_reject_loading_specs_with_reversed_width_range(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["module_width"]["minimum"] = 40.54
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    with pytest.raises(ValueError, match="module_width.minimum"):
        load_loading_specs(path)


def test_reject_loading_specs_with_wrong_unit(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["rotation_angle"]["unit"] = "radian"
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    with pytest.raises(ValueError, match="must be 'degree'"):
        load_loading_specs(path)


def test_reject_boolean_loading_schema_version(tmp_path):
    specifications = load_loading_specs()
    specifications["schema_version"] = True
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    with pytest.raises(ValueError, match="must be integer 1"):
        load_loading_specs(path)


def test_load_spec_column_bindings_against_specs_and_real_csv():
    specifications = load_loading_specs()
    df = load_data("data/data.csv")

    document = load_spec_column_bindings(
        spec_names=specifications["loading"],
        csv_columns=df.columns,
    )

    assert set(document["bindings"]) == set(specifications["loading"])
    assert document["bindings"]["module_width"]["csv_columns"] == [
        "MODULE_WIDTH"
    ]
    assert document["bindings"]["asic_mf_edge_mean"]["csv_columns"] == [
        "ASIC_MF_EDGE_OUTER_HV",
        "ASIC_MF_EDGE_CENTER_HV",
        "ASIC_MF_EDGE_OUTER_LV",
        "ASIC_MF_EDGE_CENTER_LV",
    ]


def test_reject_binding_to_missing_csv_column(tmp_path):
    document = load_spec_column_bindings()
    document["bindings"]["center_distance"]["csv_columns"] = [
        "NOT_A_REAL_COLUMN"
    ]
    path = tmp_path / "spec_column_bindings.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match="missing CSV columns"):
        load_spec_column_bindings(
            path,
            csv_columns=load_data("data/data.csv").columns,
        )
