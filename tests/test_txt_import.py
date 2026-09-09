from decimal import Decimal

import pytest

from metrology.txt_import import (
    EXPECTED_TAGS, calculate_center_gap, convert_txt, prefill_module_sn,
    preview_input_directory, preview_txt_files, read_measurements,
)


# Real P1000034_1.TXT measurements, 20260902 batch; no component SNs in TXT.
SAMPLE_VALUES = [
    "40.47528", "22.29854", "2.18446", "2.24749", "2.23706", "2.29926",
    "0.46372", "0.16679", "0.18076", "0.00126", "0.00494", "0.21495",
    "0.09631", "1.68539", "1.66972", "1.66058", "1.66971", "0.00529",
    "0.00653", "0.00383", "0.00845",
]


def sample_txt(values=None):
    values = SAMPLE_VALUES if values is None else values
    return "metrology_v10.RTN sample\r\n" + "".join(
        f"{tag} +{value}\r\nEOM\r\n" for tag, value in zip(EXPECTED_TAGS, values)
    ) + "EOT\r\n"


@pytest.mark.parametrize("filename,expected", [
    ("P1000034_1.TXT", "20WMOHP1000034"),
    ("p1000034_v7_2.txt", "20WMOHP1000034"),
    ("20WMOHP1000034.txt", "20WMOHP1000034"),
    ("T1000001.TXT", "20WMOHT1000001"),
    ("P1000001.TXT", "20WMOHP1000001"),
    ("T1000001_2.TXT", "20WMOHT1000001"),
    ("t1000001_v7_2.txt", "20WMOHT1000001"),
    ("20WMOHT1000001.txt", "20WMOHT1000001"),
    ("X1000001.TXT", ""),
    ("unknown.txt", ""), ("P1000034-extra.txt", ""),
])
def test_sn_prefill(filename, expected):
    assert prefill_module_sn(filename) == expected


def test_preview_preserves_filename_sn_type():
    records, errors = preview_txt_files([
        (f"{kind}1000001.TXT", sample_txt().encode()) for kind in ["T", "P"]
    ])
    assert not errors
    assert [record["measurements"]["SERIAL_NUMBER"] for record in records] == [
        "20WMOHT1000001", "20WMOHP1000001",
    ]


def test_real_sample_mapping_and_units():
    row = convert_txt(sample_txt(), "P1000034_1.TXT")
    expected = {
        "MODULE_WIDTH": "40.47528", "MODULE_LENGTH": "22.29854",
        "ASIC_MF_EDGE_OUTER_LV": "2.18446", "ASIC_MF_EDGE_CENTER_LV": "2.24749",
        "ASIC_MF_EDGE_CENTER_HV": "2.23706", "ASIC_MF_EDGE_OUTER_HV": "2.29926",
        "ASIC_GAP": "463.72000", "GAP_SENSORS_WB_SIDE": "166.79000",
        "GAP_SENSORS_CONNECTOR_SIDE": "180.76000", "ROTATION_ANGLE_SENSORS": "0.00310",
        "DISTANCE_CENTER_MF_HYBRIDS": "0.15563",
        "THICKNESS_LV_WB": "1.68539", "THICKNESS_LV_C": "1.66972",
        "THICKNESS_HV_C": "1.66058", "THICKNESS_HV_WB": "1.66971",
        "ROTATION_ANGLE_ASIC_MF_LV": "0.00591", "ROTATION_ANGLE_ASIC_MF_HV": "0.00614",
    }
    for field, value in expected.items():
        assert Decimal(row[field]) == Decimal(value), field
    for field in ["GLUE_WB", "GLUE_SIDE", "GLUE_HV", "WB_FAILED", "MODULE_WEIGHT",
                  "MODULE_FLEX_OVERHANGS_SENSOR", "PULL_TEST_ASIC_0"]:
        assert row[field] is None


@pytest.mark.parametrize("count", [0, 6, 19, 20])
def test_reject_incomplete_layout(count):
    with pytest.raises(ValueError, match="21 measurements"):
        read_measurements(sample_txt(SAMPLE_VALUES[:count]))


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "abc"])
def test_reject_invalid_numbers(bad):
    with pytest.raises(ValueError):
        read_measurements(sample_txt().replace("+40.47528", bad))


def test_reject_wrong_tags_extra_values_and_unknown_records():
    for text in [sample_txt().replace("WID", "DST", 1), sample_txt() + "WID 1\n",
                 sample_txt().replace("WID +40.47528", "WID 40 41"),
                 sample_txt().replace("WID", "OTHER", 1)]:
        with pytest.raises(ValueError):
            read_measurements(text)


def test_reject_unfinished_acquisition():
    with pytest.raises(ValueError, match="Missing EOT"):
        read_measurements(sample_txt().replace("EOT", ""))


@pytest.mark.parametrize("sentinel", ["999.99999", "-999.99999"])
def test_sentinel_propagation(sentinel):
    text = sample_txt().replace("+0.16679", sentinel).replace("+0.00126", sentinel)
    text = text.replace("+0.21495", sentinel).replace("+0.00529", sentinel)
    row = convert_txt(text, "P1000034.TXT")
    for field in ["GAP_SENSORS_WB_SIDE", "ROTATION_ANGLE_SENSORS",
                  "DISTANCE_CENTER_MF_HYBRIDS", "ROTATION_ANGLE_ASIC_MF_LV"]:
        assert row[field] is None


@pytest.mark.parametrize("first,second,expected", [
    ("0.09999", "0.02", "0.059995"), ("0.1", "-0.02", "0.06"),
    ("0.10001", "0.02", "0.060005"), ("-0.1", "0.02", "0.06"),
    ("0.10164", "0.03154", "0.06659"), ("0.08", "-0.06", "0.07"),
    ("-0.08", "-0.06", "0.07"), ("0", "0", "0"),
])
def test_center_distance_uses_fixed_left_positive_right_negative(first, second, expected):
    assert calculate_center_gap(Decimal(first), Decimal(second)) == Decimal(expected)
    assert calculate_center_gap(None, Decimal(second)) is None
    assert calculate_center_gap(Decimal(first), None) is None
    assert calculate_center_gap(None, None) is None


def test_txt_conversion_does_not_flip_center_sign_at_point_one():
    values = SAMPLE_VALUES.copy()
    values[11:13] = ["0.08", "0.06"]
    row = convert_txt(sample_txt(values), "P1000034.TXT")
    assert Decimal(row["DISTANCE_CENTER_MF_HYBRIDS"]) == Decimal("0.07")


def test_batch_skips_bad_and_non_txt_files(tmp_path):
    (tmp_path / "P1000034.tXt").write_text(sample_txt())
    (tmp_path / "bad.TXT").write_text(sample_txt(SAMPLE_VALUES[:19]))
    (tmp_path / "ignored.csv").write_text("not a TXT")
    records, errors = preview_input_directory(tmp_path)
    assert len(records) == len(errors) == 1
    assert records[0]["measurements"]["SERIAL_NUMBER"] == "20WMOHP1000034"
    assert len(records[0]["source"]["sha256"]) == 64
    records, errors = preview_txt_files([("bad.txt", b"\xff"), ("bad.csv", b"1")])
    assert records == []
    assert len(errors) == 2


def test_recursive_preview_keeps_paths_and_all_versions_for_manual_choice(tmp_path):
    for batch in ("20260902", "20260907"):
        folder = tmp_path / "metrology" / "module" / batch / "data"
        folder.mkdir(parents=True)
        (folder / "P1000034.TXT").write_text(sample_txt())
    (folder / "bad.TXT").write_text("incomplete")
    records, errors = preview_input_directory(tmp_path)
    assert len(records) == 2  # Neither version is silently selected or dropped.
    assert {r["measurements"]["SERIAL_NUMBER"] for r in records} == {"20WMOHP1000034"}
    assert {r["source"]["relative_path"] for r in records} == {
        "metrology/module/20260902/data/P1000034.TXT",
        "metrology/module/20260907/data/P1000034.TXT",
    }
    assert errors[0]["filename"] == "metrology/module/20260907/data/bad.TXT"
