import matplotlib
import pandas as pd
import pytest

matplotlib.use("Agg")

from metrology.plotting import (
    plot_asic_mf_edge_metrics,
    plot_dimension_histograms,
    plot_module_dimensions,
)


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["1", "1", "2"],
            "MODULE_LENGTH": [22.30, 22.32, 22.34],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
            "ASIC_MF_EDGE_OUTER_HV": [2.20, 2.50, 2.30],
            "ASIC_MF_EDGE_CENTER_HV": [2.00, 1.90, 2.10],
            "ASIC_MF_EDGE_OUTER_LV": [2.10, 2.20, 2.10],
            "ASIC_MF_EDGE_CENTER_LV": [1.90, 1.80, 2.00],
        }
    )


def test_plot_module_dimensions():
    figure = plot_module_dimensions(make_test_data())

    assert len(figure.axes) == 2
    length_axis = figure.axes[0]
    assert [line.get_ydata()[0] for line in length_axis.lines] == [
        pytest.approx(22.15),
        pytest.approx(22.4),
    ]
    assert length_axis.get_ylim()[0] < 22.15
    assert length_axis.get_ylim()[1] > 22.4
    width_axis = figure.axes[1]
    specification_lines = width_axis.lines
    assert [line.get_ydata()[0] for line in specification_lines] == [
        pytest.approx(40.28),
        pytest.approx(40.53),
    ]
    assert width_axis.get_ylim()[0] < 40.28
    assert width_axis.get_ylim()[1] > 40.53


def test_plot_dimension_histograms():
    figure = plot_dimension_histograms(make_test_data())

    assert len(figure.axes) == 2
    length_axis = figure.axes[0]
    assert [line.get_xdata()[0] for line in length_axis.lines] == [
        pytest.approx(22.15),
        pytest.approx(22.4),
    ]
    assert length_axis.get_xlim()[0] < 22.15
    assert length_axis.get_xlim()[1] > 22.4
    width_axis = figure.axes[1]
    specification_lines = width_axis.lines
    assert [line.get_xdata()[0] for line in specification_lines] == [
        pytest.approx(40.28),
        pytest.approx(40.53),
    ]
    assert width_axis.get_xlim()[0] < 40.28
    assert width_axis.get_xlim()[1] > 40.53


def test_plot_asic_mf_edge_metrics():
    figure = plot_asic_mf_edge_metrics(
        make_test_data(),
        module_ids=["M002", "M001"],
    )

    assert len(figure.axes) == 4
    assert figure.axes[0].get_title() == "ASIC MF Edge HV"
    for axis in figure.axes[:2]:
        specification_lines = axis.lines
        assert [line.get_ydata()[0] for line in specification_lines] == [
            pytest.approx(2.0),
            pytest.approx(2.4),
        ]
        assert axis.get_ylim()[0] < 2.0
        assert axis.get_ylim()[1] > 2.4

    hv_lower, hv_upper = figure.axes[0].get_ylim()
    assert hv_lower < 1.9
    assert hv_upper > 2.5


def test_specification_axes_expand_to_keep_out_of_range_data_visible():
    data = make_test_data()
    data.loc[0, "MODULE_WIDTH"] = 40.10
    data.loc[1, "MODULE_WIDTH"] = 40.70

    figure = plot_module_dimensions(data)
    lower, upper = figure.axes[1].get_ylim()

    assert lower < 40.10
    assert upper > 40.70
