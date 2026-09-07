from streamlit.testing.v1 import AppTest


def test_app_allows_natural_language_request_without_manual_selection():
    app = AppTest.from_file("app.py").run(timeout=30)

    assert not app.exception
    assert len(app.multiselect) == 1
    assert len(app.text_input) == 1
    assert app.text_input[0].label == "Request"


def test_app_renders_natural_language_request_after_module_selection():
    app = AppTest.from_file("app.py").run(timeout=30)

    assert not app.exception
    assert len(app.multiselect) == 1

    app.multiselect[0].select("20WMOHP1000020")
    app.run(timeout=30)

    assert not app.exception
    assert len(app.text_input) == 1
    assert app.text_input[0].label == "Request"
    assert "Run request" in [button.label for button in app.button]
    assert [metric.label for metric in app.metric] == [
        "Selected modules",
        "Good for loading",
        "Good as spare",
        "Bad",
        "Unknown",
    ]


def test_app_displays_persisted_evaluation_trace():
    app = AppTest.from_file("app.py").run(timeout=30)
    app.session_state["last_evaluation_trace"] = {
        "request": "选择20号模块",
        "model": "qwen3:4b-instruct",
        "status": "SUCCESS",
        "actual_tool": "select_modules",
        "actual_arguments": {
            "selection_type": "serial_number_range",
            "start_suffix": 20,
            "end_suffix": 20,
        },
        "actual_module_ids": ["20WMOHP1000020"],
        "actual_result_or_error": "已选择1个模块",
        "latency_seconds": 1.25,
    }

    app.run(timeout=30)

    assert not app.exception
    assert "Last Evaluation Trace" in [
        expander.label
        for expander in app.expander
    ]
