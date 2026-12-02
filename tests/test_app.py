import re
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app import create_app
from stats import build_stats


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.tmp.name) / "t.db")
        runner = self.app.test_cli_runner()
        for name in ("sage", "tato"):
            runner.invoke(args=["add-user", name, "--password", "test-password"])

    def tearDown(self):
        self.tmp.cleanup()

    def token(self, client, url):
        return re.search(r'name="csrf" value="(\w+)"', client.get(url).get_data(as_text=True)).group(1)

    def login(self, name):
        c = self.app.test_client()
        r = c.post("/login", data={"csrf": self.token(c, "/login"), "name": name, "password": "test-password"})
        self.assertEqual(r.status_code, 302)
        return c

    def test_needs_login_and_csrf(self):
        c = self.app.test_client()
        self.assertEqual(c.get("/").status_code, 302)
        self.assertEqual(self.login("sage").post("/filament/new", data={}).status_code, 400)

    def test_two_people_share_data(self):
        a, b = self.login("sage"), self.login("tato")
        a.post("/filament/new", data={"csrf": self.token(a, "/filament/new"), "type": "PLA", "color": "Чорний",
                                      "hex": "#000000", "maker": "Bambu Lab", "count": "1"})
        csrf = self.token(b, "/")
        b.post("/filament/1/step", data={"csrf": csrf, "delta": "1"})
        self.assertIn("<strong>2</strong>", a.get("/").get_data(as_text=True))
        self.assertEqual(a.get("/filament/1").status_code, 200)
        for _ in range(5):
            b.post("/filament/1/step", data={"csrf": csrf, "delta": "-1"})
        self.assertIn("<strong>0</strong>", a.get("/").get_data(as_text=True))
        b.post("/errors/new", data={"csrf": csrf, "printer": "2", "happened": "2026-12-02T12:00",
                                    "text": "Засмітилось сопло", "done": "0"})
        page = a.get("/errors").get_data(as_text=True)
        self.assertIn("Засмітилось сопло", page)
        self.assertIn("Катерина", page)
        self.assertEqual(a.get("/errors/1").status_code, 200)
        a.post("/errors/1/delete", data={"csrf": self.token(a, "/errors/1")})
        self.assertNotIn("Засмітилось", a.get("/errors").get_data(as_text=True))

    def add(self, c, count, color="Чорний"):
        c.post("/filament/new", data={"csrf": self.token(c, "/filament/new"), "type": "PLA", "color": color,
                                      "hex": "#000000", "maker": "Bambu Lab", "count": str(count)})

    def test_low_stock_and_suggestions(self):
        c = self.login("sage")
        self.add(c, 16)
        self.assertNotIn("ДОЗАМОВИТИ", c.get("/").get_data(as_text=True))
        c.post("/filament/1/step", data={"csrf": self.token(c, "/"), "delta": "-1"})
        self.assertIn("ДОЗАМОВИТИ", c.get("/").get_data(as_text=True))
        self.assertIn('<option value="Bambu Lab">', c.get("/filament/new").get_data(as_text=True))
        c.post("/errors/new", data={"csrf": self.token(c, "/"), "printer": "1", "happened": "2026-12-02T12:00",
                                    "text": "Обрив нитки", "code": "TEST-1"})
        form = c.get("/errors/new").get_data(as_text=True)
        self.assertIn('<option value="Обрив нитки">', form)
        self.assertIn('<option value="TEST-1">', form)

    def test_usage_statistics_and_undo(self):
        c = self.login("sage")
        self.add(c, 1)
        csrf = self.token(c, "/")
        for _ in range(3):  # only one spool exists, so only one use is recorded
            c.post("/filament/1/step", data={"csrf": csrf, "delta": "-1"})
        for period in ("week", "month", "year", "all"):
            page = c.get(f"/stats?period={period}").get_data(as_text=True)
            self.assertIn("<b>1</b>", page)
        c.post("/stats/1/undo", data={"csrf": csrf})
        c.post("/stats/1/undo", data={"csrf": csrf})
        self.assertIn("<strong>1</strong>", c.get("/").get_data(as_text=True))
        self.assertIn("<b>0</b>", c.get("/stats").get_data(as_text=True))

    def test_periods_and_averages(self):
        rows = [{"used_at": d + " 10:00", "label": "PLA", "spools": 1}
                for d in ("2026-12-02", "2026-11-26", "2026-11-25", "2026-01-01", "2025-12-31")]
        today, since = date(2026, 12, 2), date(2025, 12, 31)
        week, month, year, ever = (build_stats(rows, p, today, since) for p in ("week", "month", "year", "all"))
        self.assertEqual([week["total"], month["total"], year["total"], ever["total"]], [2, 3, 4, 5])
        self.assertEqual([len(week["bars"]), len(month["bars"]), len(year["bars"]), len(ever["bars"])], [7, 30, 12, 13])
        self.assertAlmostEqual(week["per_day"], 2 / 7)
        self.assertEqual(build_stats(rows[:1], "year", today, today)["days"], 1)

    def test_removed_user_loses_access(self):
        b = self.login("tato")
        self.app.test_cli_runner().invoke(args=["remove-user", "tato"])
        self.assertEqual(b.get("/").status_code, 302)


if __name__ == "__main__":
    unittest.main()
