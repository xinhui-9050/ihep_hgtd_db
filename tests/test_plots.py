import matplotlib
import pandas as pd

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


def test_plot_dimension_histograms():
    figure = plot_dimension_histograms(make_test_data())

    assert len(figure.axes) == 2


def test_plot_asic_mf_edge_metrics():
    figure = plot_asic_mf_edge_metrics(
        make_test_data(),
        module_ids=["M003", "M001"],
    )

    assert len(figure.axes) == 4
    assert figure.axes[0].get_title() == "ASIC MF Edge HV"
