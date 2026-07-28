import matplotlib
import pandas as pd

matplotlib.use("Agg")

from metrology.plots import plot_dimension_histograms, plot_module_dimensions


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["1", "1", "2"],
            "MODULE_LENGTH": [22.30, 22.32, 22.34],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
        }
    )


def test_plot_module_dimensions():
    figure = plot_module_dimensions(make_test_data())

    assert len(figure.axes) == 2


def test_plot_dimension_histograms():
    figure = plot_dimension_histograms(make_test_data())

    assert len(figure.axes) == 2
