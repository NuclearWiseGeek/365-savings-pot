import io
import json
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from streamlit_app import TARGET, inr, normalize

SECRETS = {"APPS_SCRIPT_URL": "https://sheet.invalid/exec", "APP_PASSCODE": "correct horse"}


def start(secrets=None):
    app = AppTest.from_file("streamlit_app.py", default_timeout=30)
    for key, value in (secrets or {}).items():
        app.secrets[key] = value
    return app.run()


def click(app, label):
    next(b for b in app.button if b.label == label).click()
    return app.run()


def unlock(app, passcode):
    app.text_input[1].input(passcode)
    return click(app, "Unlock my pot")


class FakeSheet:
    """Stands in for apps-script/Code.gs."""

    def __init__(self):
        self.days = [{"day": 7, "cut": True, "dateSaved": "2026-01-02"}]
        self.calls = []

    def __call__(self, request, timeout):
        body = json.loads(request.data)
        self.calls.append(body)
        if body["action"] == "setDay":
            self.days = [d for d in self.days if d["day"] != body["day"]]
            self.days.append({k: body[k] for k in ("day", "cut", "dateSaved")})
        return io.BytesIO(json.dumps({"ok": True, "days": self.days}).encode())


def test_money():
    assert TARGET == 667950
    assert [inr(n) for n in (0, 10, 3650, 45000, 667950)] == ["₹0", "₹10", "₹3,650", "₹45,000", "₹6,67,950"]
    assert len(normalize([{"day": 999, "cut": True}])) == 365
    assert normalize([{"day": 1, "cut": True, "dateSaved": "2 Jan"}])[1]["dateSaved"] == ""


def test_demo_cut_and_uncut():
    app = start()
    assert not app.exception
    app.button(key="day_3").click().run()
    click(app, "Mark ₹30 cut")
    assert app.session_state.days[3]["cut"]

    app.pills[0].set_value("Cut").run()
    app.button(key="day_3").click().run()
    click(app, "Un-cut this day")
    assert not app.session_state.days[3]["cut"]
    assert not app.exception


def test_wrong_passcode_never_reaches_the_sheet():
    sheet = FakeSheet()
    with patch("urllib.request.urlopen", sheet):
        app = unlock(start(SECRETS), "guess")
    assert not app.session_state.live
    assert sheet.calls == []


def test_url_without_passcode_stays_locked():
    app = start({"APPS_SCRIPT_URL": SECRETS["APPS_SCRIPT_URL"]})
    assert not any(b.label == "Unlock my pot" for b in app.button)


def test_live_cut_is_written_to_the_sheet():
    sheet = FakeSheet()
    with patch("urllib.request.urlopen", sheet):
        app = unlock(start(SECRETS), SECRETS["APP_PASSCODE"])
        assert app.session_state.live
        assert [n for n, d in app.session_state.days.items() if d["cut"]] == [7]
        app.button(key="day_3").click().run()
        click(app, "Mark ₹30 cut")
    assert sheet.calls[-1]["action"] == "setDay"
    assert sheet.calls[-1]["day"] == 3 and sheet.calls[-1]["cut"] is True
    assert app.session_state.days[3]["cut"]


def test_failed_sync_keeps_the_day_open_and_hides_the_url():
    with patch("urllib.request.urlopen", FakeSheet()):
        app = unlock(start(SECRETS), SECRETS["APP_PASSCODE"])
        app.button(key="day_3").click().run()
    with patch("urllib.request.urlopen", side_effect=OSError(SECRETS["APPS_SCRIPT_URL"])):
        click(app, "Mark ₹30 cut")
    assert not app.session_state.days[3]["cut"]
    assert app.error and "sheet.invalid" not in app.error[0].value
