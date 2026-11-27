import json
from copy import deepcopy

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from metrology.plotting import plot_assembly_progress
from metrology.statistics import summarize_assembly_progress


def assembly_records():
    data = pd.DataFrame({
        "SERIAL_NUMBER": [f"M{number}" for number in range(1, 8)],
        "BATCH": ["later", "earlier", "3", "4", "5", "6", "7"],
        "ASSEMBLY_DATE": ["2025-10-10", "2024-02-29", None,
                          "2025-01-01", "2025-01-01", "", "  "],
    }, index=[3, 8, 10, 12, 20, 22, 30])
    names = ["GOOD_FOR_LOADING", "BAD", "UNKNOWN", "GOOD_AS_SPARE",
             "GOOD_FOR_LOADING", "BAD", "UNKNOWN"]
    statuses = {sn: {"STATUS": status} for sn, status in zip(data.SERIAL_NUMBER, names)}
    return data, statuses


def test_dates_group_chronologically_with_same_day_counts_and_separate_undated():
    data, statuses = assembly_records()
    before_data, before_status = data.copy(deep=True), deepcopy(statuses)
    # Unselected classifier results must not inflate counts.
    statuses["OUTSIDE"] = {"STATUS": "BAD"}
    progress = summarize_assembly_progress(data, statuses)
    rows = progress["ROWS"]
    assert [row["ASSEMBLY_DATE"] for row in rows] == [
        "2024-02-29", "2025-01-01", "2025-10-10", None,
    ]
    assert [row["MODULE_COUNT"] for row in rows] == [1, 2, 1, 3]
    assert [row["CUMULATIVE_COUNT"] for row in rows] == [1, 3, 4, None]
    assert rows[0]["BAD"] == 1
    assert rows[1]["GOOD_FOR_LOADING"] == rows[1]["GOOD_AS_SPARE"] == 1
    assert rows[2]["GOOD_FOR_LOADING"] == 1
    assert rows[3]["BAD"] == 1 and rows[3]["UNKNOWN"] == 2
    assert (progress["TOTAL_COUNT"], progress["DATED_COUNT"], progress["UNDATED_COUNT"]) == (7, 4, 3)
    assert json.loads(json.dumps(progress, allow_nan=False)) == progress
    pd.testing.assert_frame_equal(data, before_data)
    assert {sn: statuses[sn] for sn in before_status} == before_status


@pytest.mark.parametrize("missing_dates", [True, False])
def test_no_assembly_date_never_uses_batch_or_an_import_timestamp(missing_dates):
    data = pd.DataFrame({"SERIAL_NUMBER": ["A", "B"], "BATCH": ["2026-11-20", "8"],
                         "IMPORTED_AT": ["2026-11-20", "2026-11-21"]})
    if missing_dates:
        data["ASSEMBLY_DATE"] = [pd.NA, float("nan")]
    statuses = {"A": {"STATUS": "GOOD_FOR_LOADING"}, "B": {"STATUS": "UNKNOWN"}}
    progress = summarize_assembly_progress(data, statuses)
    assert progress["DATED_COUNT"] == 0 and progress["UNDATED_COUNT"] == 2
    assert len(progress["ROWS"]) == 1
    assert progress["ROWS"][0]["ASSEMBLY_DATE"] is None
    assert progress["ROWS"][0]["CUMULATIVE_COUNT"] is None


@pytest.mark.parametrize("value", ["2025-02-29", "2024-02-30", "2026-13-01", "01/02/2026", "20260101"])
def test_invalid_or_ambiguous_calendar_dates_are_rejected(value):
    data = pd.DataFrame({"SERIAL_NUMBER": ["A"], "ASSEMBLY_DATE": [value]})
    with pytest.raises(ValueError, match="ASSEMBLY_DATE.*YYYY-MM-DD"):
        summarize_assembly_progress(data, {"A": {"STATUS": "BAD"}})


def test_duplicate_module_or_missing_classification_cannot_silently_change_counts():
    with pytest.raises(ValueError, match="unique, nonempty"):
        summarize_assembly_progress(pd.DataFrame({"SERIAL_NUMBER": ["A", "A"]}),
                                    {"A": {"STATUS": "BAD"}})
    with pytest.raises(ValueError, match="valid loading status"):
        summarize_assembly_progress(pd.DataFrame({"SERIAL_NUMBER": ["A"]}), {})
    with pytest.raises(ValueError, match="valid loading status"):
        summarize_assembly_progress(pd.DataFrame({"SERIAL_NUMBER": ["A"]}),
                                    {"A": {"STATUS": "invented"}})


def test_empty_progress_has_no_fabricated_date_or_cumulative_row():
    progress = summarize_assembly_progress(pd.DataFrame({"SERIAL_NUMBER": []}), {})
    assert progress == {"ROWS": [], "TOTAL_COUNT": 0, "DATED_COUNT": 0, "UNDATED_COUNT": 0}


def test_plot_uses_daily_status_counts_and_dated_cumulative_only():
    data, statuses = assembly_records()
    progress = summarize_assembly_progress(data, statuses)
    figure = plot_assembly_progress(progress)
    try:
        assert len(figure.axes) == 2
        daily, cumulative = figure.axes
        assert [bar.get_height() for bar in daily.containers[0]] == [0, 1, 1]
        assert [bar.get_height() for bar in daily.containers[1]] == [0, 1, 0]
        assert [bar.get_height() for bar in daily.containers[2]] == [1, 0, 0]
        assert [bar.get_height() for bar in daily.containers[3]] == [0, 0, 0]
        assert list(cumulative.lines[0].get_ydata()) == [1, 3, 4]
        assert list(cumulative.lines[0].get_xdata()) == [0, 1, 2]
        assert [tick.get_text() for tick in daily.get_xticklabels()] == [
            "2024-02-29", "2025-01-01", "2025-10-10",
        ]
        assert cumulative.lines[0].get_drawstyle() == "steps-post"
        assert daily.get_xlabel() == "Assembly date"
        assert cumulative.get_ylabel() == "Cumulative assembled modules"
    finally:
        plt.close(figure)


def test_all_missing_plot_explains_absence_without_a_timeline():
    progress = summarize_assembly_progress(pd.DataFrame({"SERIAL_NUMBER": ["A"]}),
                                           {"A": {"STATUS": "UNKNOWN"}})
    figure = plot_assembly_progress(progress)
    try:
        assert len(figure.axes) == 1
        axis = figure.axes[0]
        assert not axis.axison and not axis.lines and not axis.patches
        assert "No assembly dates recorded" in [text.get_text() for text in axis.texts]
        assert "Date not recorded: 1 modules" in [text.get_text() for text in axis.texts]
    finally:
        plt.close(figure)


def test_one_recorded_day_has_one_date_tick_and_one_cumulative_point():
    progress = summarize_assembly_progress(
        pd.DataFrame({"SERIAL_NUMBER": ["A"], "ASSEMBLY_DATE": ["2024-02-29"]}),
        {"A": {"STATUS": "GOOD_FOR_LOADING"}},
    )
    figure = plot_assembly_progress(progress)
    try:
        assert [tick.get_text() for tick in figure.axes[0].get_xticklabels()] == ["2024-02-29"]
        assert list(figure.axes[1].lines[0].get_ydata()) == [1]
    finally:
        plt.close(figure)


def test_uneven_date_gaps_have_equal_spacing_and_uniform_bar_widths():
    dates = ["2025-11-10", "2026-09-02", "2026-09-03", "2026-11-18"]
    data = pd.DataFrame({"SERIAL_NUMBER": ["A", "B", "C", "D"], "ASSEMBLY_DATE": dates})
    progress = summarize_assembly_progress(
        data, {sn: {"STATUS": "GOOD_FOR_LOADING"} for sn in data.SERIAL_NUMBER},
    )
    figure = plot_assembly_progress(progress)
    try:
        figure.canvas.draw()
        daily, cumulative = figure.axes
        bars = daily.containers[0]
        centers = [bar.get_x() + bar.get_width() / 2 for bar in bars]
        gaps = [right - left for left, right in zip(centers, centers[1:])]
        assert gaps == pytest.approx([gaps[0]] * len(gaps))
        assert [bar.get_width() for bar in bars] == pytest.approx([bars[0].get_width()] * len(bars))
        assert list(cumulative.lines[0].get_xdata()) == pytest.approx(centers)
        assert list(daily.get_xticks()) == pytest.approx(centers)
        assert [tick.get_text() for tick in daily.get_xticklabels()] == dates
        for bar in bars:
            assert bar.get_window_extent().width >= 5
        for left, right in zip(bars, bars[1:]):
            assert left.get_x() + left.get_width() < right.get_x()
        for stack in daily.containers[1:]:
            assert [bar.get_width() for bar in stack] == [bar.get_width() for bar in bars]
        assert [bar.get_height() for bar in bars] == [1, 1, 1, 1]
        assert list(cumulative.lines[0].get_ydata()) == [1, 2, 3, 4]
    finally:
        plt.close(figure)
