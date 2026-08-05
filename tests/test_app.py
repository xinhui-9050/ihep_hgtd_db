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
