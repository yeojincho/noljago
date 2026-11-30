"""원본 UI의 Streamlit 연결 계층 검증."""
import unittest
from pathlib import Path
from game import Game
from ui_backend import dispatch
from streamlit.testing.v1 import AppTest


class OriginalUITest(unittest.TestCase):
    def test_original_css_and_ui_preserved(self):
        self.assertEqual(Path("static/style.css").read_bytes(), Path("ui/style.css").read_bytes())
        original = Path("static/index.html").read_text(encoding="utf-8-sig").strip()
        adapted = Path("ui/index.html").read_text(encoding="utf-8-sig").strip()
        self.assertEqual(adapted, original.replace('href="/style.css"', 'href="./style.css"')
                         .replace('<script defer src="/app.js"></script>',
                                  '<script defer src="./bridge.js"></script>'))

    def test_streamlit_component_loads(self):
        app = AppTest.from_file("app.py", default_timeout=15).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.get("component_instance"))

    def test_transport_session_and_qr(self):
        game = Game()
        request = dict(id="create", path="/api/rooms",
                       body=dict(title="구름 모임", mode="manitto", duration=10, nickname="토리"))
        response = dispatch(game, request, "http://localhost:8501")
        self.assertEqual(response["status"], 200)
        token = response["body"]["token"]
        state = dispatch(game, dict(id="state", path="/api/state", token=token), "https://example.test")
        self.assertEqual(state["status"], 200)
        self.assertTrue(state["body"]["joinUrl"].startswith("https://example.test/?code="))
        self.assertTrue(state["body"]["qrData"].startswith("data:image/png;base64,"))
        forbidden = dispatch(game, dict(id="bad", path="/api/state", token="unknown"), "")
        self.assertEqual(forbidden["status"], 401)

    def test_both_demo_round_trips(self):
        for mode in ("manitto", "love"):
            game = Game()
            created = dispatch(game, dict(id="demo", path="/api/demo", body={"mode": mode}), "")
            token = created["body"]["token"]
            state = dispatch(game, dict(id="s", path="/api/state", token=token), "")["body"]
            self.assertEqual(state["phase"], "active")
            self.assertNotIn("qrData", state)
            ended = dispatch(game, dict(id="a", path="/api/action", token=token,
                                        body={"action": "demo_finish"}), "")
            self.assertEqual(ended["status"], 200)
            state = dispatch(game, dict(id="r", path="/api/state", token=token), "")["body"]
            self.assertEqual(state["phase"], "revealed")


if __name__ == "__main__":
    unittest.main()
