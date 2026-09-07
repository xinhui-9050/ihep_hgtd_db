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

    assert specifications["schema_version"] == 2
    assert specifications["spec_version"] == "v0.3"
    assert specifications["source"]["edms_document_id"] == "2061517"
    assert specifications["photo_uploads"] == {
        "status": "not_specified_in_provided_text",
        "required_photos": [],
    }
    assert set(specifications["requirements"]) == {
        "glue_spillage",
        "module_dimensions",
        "hybrids_to_flex_alignment",
        "inter_sensor_gap",
        "assembly_thickness",
        "module_weight",
        "wire_bond_tests",
    }
    assert loading["flex_overhang"]["required_value"] is False
    assert loading["module_width"] == {
        "enabled": True,
        "visible": True,
        "unit": "mm",
        "minimum": 40.28,
        "maximum": 40.53,
        "minimum_inclusive": True,
        "maximum_inclusive": True,
    }
    assert loading["module_length"] == {
        "enabled": True,
        "visible": True,
        "unit": "mm",
        "minimum": 22.15,
        "maximum": 22.4,
        "minimum_inclusive": True,
        "maximum_inclusive": True,
    }
    assert loading["asic_mf_edge_mean"] == {
        "enabled": True,
        "visible": True,
        "unit": "mm",
        "minimum": 2.0,
        "maximum": 2.4,
        "minimum_inclusive": True,
        "maximum_inclusive": True,
    }
    assert loading["rotation_angle"] == {
        "enabled": True,
        "visible": True,
        "unit": "degree",
        "maximum_absolute": 0.1,
        "inclusive": False,
    }
    assert loading["center_distance"] == {
        "enabled": True,
        "visible": True,
        "unit": "mm",
        "maximum_absolute": 0.1,
        "inclusive": False,
    }
    assert loading["asic_gap"]["minimum"] == 290
    assert loading["asic_gap"]["maximum"] == 440
    assert loading["minimum_sensor_gap"]["minimum_inclusive"] is True
    assert loading["average_sensor_gap"]["maximum"] == 200
    assert loading["module_thickness"]["minimum"] == 1.525
    assert loading["module_thickness"]["maximum"] == 1.805
    assert loading["glue_weight"]["minimum"] == 5
    assert loading["glue_weight"]["maximum"] == 15
    assert loading["wire_bond"]["minimum_pull_force"] == 8
    assert loading["asic_gap"]["enabled"] is False
    assert loading["glue_weight"]["enabled"] is False
    assert loading["wire_bond"]["enabled"] is False
    assert all(specification["visible"] for specification in loading.values())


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


def test_reject_non_boolean_loading_switch(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["module_width"]["enabled"] = "false"
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="loading.module_width.enabled must be a boolean",
    ):
        load_loading_specs(path)


def test_reject_boolean_loading_schema_version(tmp_path):
    specifications = load_loading_specs()
    specifications["schema_version"] = True
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    with pytest.raises(ValueError, match="must be integer 2"):
        load_loading_specs(path)


def test_load_full_acceptance_requirements():
    requirements = load_loading_specs()["requirements"]

    assert requirements["glue_spillage"]["acceptance"][
        "good_for_loading"
    ]["all"] == [
        {"field": "glue_wb", "operator": "eq", "value": False},
        {"field": "glue_side", "operator": "eq", "value": False},
        {"field": "glue_hv", "operator": "eq", "value": False},
    ]
    sensor_gap = requirements["inter_sensor_gap"]["acceptance"]
    assert sensor_gap["good_for_loading"]["minimum_sensor_gap"] == {
        "unit": "um",
        "minimum": 50,
        "minimum_inclusive": True,
    }
    assert sensor_gap["good_for_loading"]["average_sensor_gap"][
        "minimum_inclusive"
    ] is True
    thickness = requirements["assembly_thickness"]["acceptance"]
    assert thickness["good_for_loading"]["minimum"] == 1.635
    assert thickness["good_for_loading"]["maximum"] == 1.815
    pull_force = requirements["wire_bond_tests"]["acceptance"][
        "good_for_loading"
    ]["pull_force"]
    assert pull_force["minimum"] == 8
    assert pull_force["minimum_inclusive"] is True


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
