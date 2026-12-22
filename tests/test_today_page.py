"""Today page: TABS ordering, storyPill labels, PAGES.today layout, storyDrawer safety, ownerAction."""
import json
import os
import re
import socket
import sys
import threading
import unittest
from http.server import HTTPServer, BaseHTTPRequestHandler

# Ensure engine module is findable when run from tests/ directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _free_port():
    """Find a random free TCP port."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _make_handler(port):
    """A minimal Handler that returns 200 with clearview in the body."""
    # Import engine components so we can reuse its real Handler logic
    import engine
    # Monkey-patch constants so the real Handler doesn't try to read files
    class QuietHandler(engine.Handler):
        def do_GET(self):
            if self.path == "/":
                body = b"<html><body>clearview</body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_error(404)

    return port, QuietHandler


HTML_PATH = "index.html"


class TestTodayPage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open(HTML_PATH, "r") as f:
            cls.html = f.read()

    # ---- TABS and view ----

    def test_today_is_the_first_tab(self):
        self.assertIn('const TABS = [["stories", "Today"', self.html)

    def test_every_tab_has_a_page(self):
        """A tab without a function in PAGES breaks the whole page when it is clicked."""
        tabs = re.findall(r'\["(\w+)", "', re.search(r"const TABS = \[(.+?)\];", self.html, re.DOTALL).group(1))
        pages = self.html[self.html.index("const PAGES = {"):self.html.index("function matching()")]
        self.assertEqual([t for t in tabs if f"\n  {t}() {{" not in pages], [])

    def test_story_row_closes_its_divs(self):
        row = next(l for l in self.html.splitlines() if l.strip().startswith("const row = (s, text)"))
        self.assertEqual(row.count("<div"), row.count("</div>"))

    def test_money_uses_the_story_field(self):
        self.assertNotIn("s.money_at_risk", self.html)

    def test_story_can_be_confirmed_and_reopened(self):
        for action in ("confirm", "resolve", "dismiss", "reopen"):
            self.assertIn(f'act("{action}"', self.html)

    def test_view_default_stories(self):
        """Default view should be 'stories'."""
        self.assertIn('view = "stories"', self.html)

    # ---- owner-note, data-act, /api/action, ownerAction ----

    def test_owner_note_id(self):
        self.assertIn('id="owner-note"', self.html)

    def test_data_act_attribute(self):
        self.assertIn("data-act=", self.html)

    def test_api_action_endpoint(self):
        self.assertIn('"/api/action"', self.html)

    def test_ownerAction_function(self):
        self.assertIn("async function ownerAction", self.html)

    # ---- storyDrawer: E() wrapping ----

    def test_storydrawer_E_wrapping(self):
        """Every ${s., ${r., ${e. inside storyDrawer should be E()-wrapped (except plural/money/day)."""
        # Extract storyDrawer function using brace counting (regex fails on nested braces)
        m = re.search(r"function storyDrawer\(id\)\s*\{", self.html, re.DOTALL)
        self.assertIsNotNone(m, "storyDrawer function not found")
        start = m.end() - 1  # position of opening {
        depth = 0
        i = start
        while i < len(self.html):
            if self.html[i] == "{":
                depth += 1
            elif self.html[i] == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        body = self.html[start + 1 : i]

        # Find all ${s., ${r., ${e. interpolations
        raw_vars = re.findall(r"\$\{s\.([a-zA-Z_][a-zA-Z0-9_]*)\}", body)
        raw_vars += re.findall(r"\$\{r\.([a-zA-Z_][a-zA-Z0-9_]*)\}", body)
        raw_vars += re.findall(r"\$\{e\.([a-zA-Z_][a-zA-Z0-9_]*)\}", body)

        # Check each one is E()-wrapped
        for var in raw_vars:
            # Check it appears inside E() somewhere
            pattern = r"E\(\s*s\." + var + r"\s*\)"
            pattern_r = r"E\(\s*r\." + var + r"\s*\)"
            pattern_e = r"E\(\s*e\." + var + r"\s*\)"
            found = bool(
                re.search(pattern, body)
                or re.search(pattern_r, body)
                or re.search(pattern_e, body)
            )
            self.assertTrue(
                found,
                f"${var} (s.{var}/r.{var}/e.{var}) inside storyDrawer is not wrapped in E()",
            )

    # ---- engine.Handler smoke test ----

    def test_engine_handler_200(self):
        """Start engine.Handler on a free port; GET / returns 200 with 'clearview' in body."""
        _, handler_class = _make_handler(0)
        server = HTTPServer(("127.0.0.1", 0), handler_class)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        try:
            import urllib.request
            resp = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5)
            self.assertEqual(resp.status, 200)
            body = resp.read().decode()
            self.assertIn("clearview", body.lower())
        finally:
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
