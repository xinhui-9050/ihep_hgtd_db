import json

import matplotlib
import pandas as pd
import pytest

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from metrology.histograms import HISTOGRAM_GROUPS, plot_metrology_histograms
from metrology.specifications import load_loading_specs
from metrology.txt_import import TXT_FIELDS, convert_txt
from tests.test_txt_import import sample_txt


@pytest.fixture(autouse=True)
def close_figures():
    yield
    plt.close("all")


def test_catalog_covers_all_imported_measurements_and_glue_weight():
    fields = [item[0] for group in HISTOGRAM_GROUPS.values() for item in group]
    assert set(fields) == set(TXT_FIELDS) | {"GLUE_WEIGHT"}
    assert len(fields) == len(set(fields))


@pytest.mark.parametrize("group", HISTOGRAM_GROUPS)
def test_groups_use_stored_units_spec_limits_and_do_not_mutate(group):
    df = pd.DataFrame([convert_txt(sample_txt(), "T1000001.TXT")])
    df["GLUE_WEIGHT"] = "10"
    original = df.copy(deep=True)
    specs = load_loading_specs()["loading"]
    figure = plot_metrology_histograms(df, group, bins=7)
    assert len(figure.axes) == len(HISTOGRAM_GROUPS[group])
    for axis, (field, _, unit, spec_name) in zip(figure.axes, HISTOGRAM_GROUPS[group]):
        assert axis.get_xlabel() == f"{field} ({unit})"
        assert "N=1 · Missing/invalid=0" in axis.get_title()
        assert sum(bar.get_height() for bar in axis.patches) == 1
        spec = specs[spec_name]
        bounds = ([-spec["maximum_absolute"], spec["maximum_absolute"]]
                  if "maximum_absolute" in spec else [spec["minimum"], spec["maximum"]])
        assert [line.get_xdata()[0] for line in axis.lines] == pytest.approx(bounds)
        lo, hi = axis.get_xlim()
        assert lo < min(*bounds, float(df[field].iloc[0]))
        assert hi > max(*bounds, float(df[field].iloc[0]))
        assert all(lo <= bar.get_x() <= bar.get_x() + bar.get_width() <= hi + 1e-9
                   for bar in axis.patches)
    pd.testing.assert_frame_equal(df, original)


def test_missing_invalid_infinite_values_are_excluded_but_zero_is_counted():
    df = pd.DataFrame({"GLUE_WEIGHT": [None, "", "invalid", float("inf"), float("-inf"), 0, "10"]})
    axis = plot_metrology_histograms(df, "Glue amount").axes[0]
    assert "N=2 · Missing/invalid=5" in axis.get_title()
    assert sum(bar.get_height() for bar in axis.patches) == 2
    assert axis.get_xlim()[0] < 0


@pytest.mark.parametrize("df,missing", [(pd.DataFrame(index=[0, 1]), 2),
                                       (pd.DataFrame({"GLUE_WEIGHT": [None, pd.NA]}), 2),
                                       (pd.DataFrame(), 0)])
def test_absent_empty_or_unfilled_data_shows_unknown_not_zero(df, missing):
    axis = plot_metrology_histograms(df, "Glue amount").axes[0]
    assert not axis.patches
    assert f"N=0 · Missing/invalid={missing}" in axis.get_title()
    assert any("No measurements / UNKNOWN" in text.get_text() for text in axis.texts)


def test_limits_follow_json_disabled_specs_are_gray_and_hidden_fields_are_absent(tmp_path):
    specs = load_loading_specs()
    spec = specs["loading"]["glue_weight"]
    spec.update(minimum=2, maximum=8, enabled=False)
    path = tmp_path / "specs.json"
    path.write_text(json.dumps(specs))
    axis = plot_metrology_histograms(pd.DataFrame({"GLUE_WEIGHT": [1, 10]}), "Glue amount", specs_path=path).axes[0]
    assert [line.get_xdata()[0] for line in axis.lines] == [2, 8]
    assert all(line.get_color() == "gray" and "Disabled spec" in line.get_label() for line in axis.lines)
    assert sum(bar.get_height() for bar in axis.patches) == 2
    spec["visible"] = False
    path.write_text(json.dumps(specs))
    axis = plot_metrology_histograms(pd.DataFrame(), "Glue amount", specs_path=path).axes[0]
    assert not axis.lines and not axis.patches
    assert "No visible measurements" in axis.texts[0].get_text()


def test_four_glue_positions_remain_separate_and_gaps_are_not_converted_twice():
    data = pd.DataFrame({
        "THICKNESS_HV_C": [1.6, 1.7], "THICKNESS_HV_WB": [None, 1.8],
        "THICKNESS_LV_C": [1.5, None], "THICKNESS_LV_WB": [1.9, 1.85],
        "ASIC_GAP": [300, 450], "GAP_SENSORS_CONNECTOR_SIDE": [50, 200],
        "GAP_SENSORS_WB_SIDE": [40, 250],
    })
    heights = plot_metrology_histograms(data, "Loading glue heights")
    assert [sum(bar.get_height() for bar in ax.patches) for ax in heights.axes] == [2, 1, 1, 2]
    gaps = plot_metrology_histograms(data, "Module gaps")
    assert gaps.axes[0].get_xlim()[1] < 1000
    assert gaps.axes[2].get_xlim()[0] < 40 and gaps.axes[2].get_xlim()[1] > 250


@pytest.mark.parametrize("bins", [0, -1, True, 1.5, "10"])
def test_invalid_bins_rejected(bins):
    with pytest.raises(ValueError, match="positive integer"):
        plot_metrology_histograms(pd.DataFrame(), bins=bins)


def test_unknown_group_rejected():
    with pytest.raises(ValueError, match="Unknown histogram group"):
        plot_metrology_histograms(pd.DataFrame(), group="unknown")
