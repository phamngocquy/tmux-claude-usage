import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import claude_usage as cu  # noqa: E402

THRESHOLDS = [(95, "red"), (80, "yellow")]


def in_future(**delta):
    return (datetime.now(timezone.utc) + timedelta(**delta, seconds=30)).isoformat()


class PieTest(unittest.TestCase):
    def test_empty_at_zero(self):
        self.assertEqual(cu.pie(0), "\U000f0130")

    def test_fills_in_eighths(self):
        self.assertEqual(cu.pie(1), "\U000f0a9e")
        self.assertEqual(cu.pie(12.5), "\U000f0a9e")
        self.assertEqual(cu.pie(13), "\U000f0a9f")
        self.assertEqual(cu.pie(100), "\U000f0aa5")

    def test_caps_above_full(self):
        self.assertEqual(cu.pie(130), "\U000f0aa5")


class UntilTest(unittest.TestCase):
    def test_minutes_only_under_an_hour(self):
        self.assertEqual(cu.until(in_future(minutes=45)), "45m")

    def test_hours_and_minutes(self):
        self.assertEqual(cu.until(in_future(hours=1, minutes=4)), "1h04m")

    def test_days_and_hours(self):
        self.assertEqual(cu.until(in_future(days=3, hours=4)), "3d4h")

    def test_past_or_invalid_is_blank(self):
        self.assertEqual(cu.until(in_future(minutes=-10)), "")
        self.assertEqual(cu.until(None), "")
        self.assertEqual(cu.until("not a date"), "")


class RenderPlanTest(unittest.TestCase):
    def plan(self, five, seven):
        return {
            "five_hour": {"pct": five, "resets_at": in_future(minutes=45)},
            "seven_day": {"pct": seven, "resets_at": None},
        }

    def test_seven_day_hidden_below_minimum(self):
        out = cu.render_plan(self.plan(35, 23), True, THRESHOLDS, seven_day_min=50)
        self.assertNotIn("7d", out)
        self.assertIn("5h 35%", out)

    def test_seven_day_dimmed_above_minimum(self):
        out = cu.render_plan(self.plan(35, 60), True, THRESHOLDS, seven_day_min=50)
        self.assertIn("#[dim]7d 60%#[nodim]", out)

    def test_seven_day_shown_in_warn_colour_whatever_the_minimum(self):
        out = cu.render_plan(self.plan(35, 85), True, THRESHOLDS, seven_day_min=90)
        self.assertIn("#[fg=yellow]7d 85%", out)

    def test_five_hour_critical_colour_and_dimmed_reset(self):
        out = cu.render_plan(self.plan(97, 0), True, THRESHOLDS, seven_day_min=50)
        self.assertTrue(out.startswith(f"#[fg=red]{cu.pie(97)} 5h 97%"))
        self.assertIn("#[dim]45m#[nodim]", out)

    def test_percentage_padded_to_two_digits(self):
        self.assertIn("5h  5%", cu.render_plan(self.plan(5, 0), False, THRESHOLDS))

    def test_reset_hidden_when_disabled(self):
        self.assertNotIn("45m", cu.render_plan(self.plan(35, 0), False, THRESHOLDS))


class LineCostTest(unittest.TestCase):
    CUTOFF = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()

    def line(self, usage, msg_id="m1", model="claude-sonnet-4-5", ts="2026-01-01T10:00:00Z"):
        entry = {
            "timestamp": ts,
            "requestId": "r1",
            "message": {"id": msg_id, "model": model, "usage": usage},
        }
        return json.dumps(entry).encode()

    def test_prices_every_token_kind(self):
        usage = {
            "input_tokens": 1_000_000,
            "output_tokens": 1_000_000,
            "cache_read_input_tokens": 1_000_000,
            "cache_creation_input_tokens": 2_000_000,
            "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000},
        }
        # sonnet-4: 3 in + 15 out + 0.30 read + 3*1.25 (5m write) + 3*2 (1h write)
        self.assertAlmostEqual(cu.line_cost(self.line(usage), self.CUTOFF, set()), 28.05)

    def test_counts_each_message_once(self):
        seen = set()
        raw = self.line({"output_tokens": 1_000_000})
        self.assertAlmostEqual(cu.line_cost(raw, self.CUTOFF, seen), 15.0)
        self.assertEqual(cu.line_cost(raw, self.CUTOFF, seen), 0.0)

    def test_fast_mode_doubles(self):
        raw = self.line({"output_tokens": 1_000_000, "speed": "fast"})
        self.assertAlmostEqual(cu.line_cost(raw, self.CUTOFF, set()), 30.0)

    def test_ignores_lines_before_cutoff_and_unknown_models(self):
        usage = {"output_tokens": 1_000_000}
        self.assertEqual(cu.line_cost(self.line(usage, ts="2025-12-31T23:59:00Z"), self.CUTOFF, set()), 0.0)
        self.assertEqual(cu.line_cost(self.line(usage, model="gpt-x"), self.CUTOFF, set()), 0.0)
        self.assertEqual(cu.line_cost(b"not json", self.CUTOFF, set()), 0.0)


class PidAliveTest(unittest.TestCase):
    def test_rejects_non_int(self):
        self.assertFalse(cu.pid_alive(None))
        self.assertFalse(cu.pid_alive("123"))

    def test_dead_pid(self):
        with mock.patch("os.kill", side_effect=ProcessLookupError):
            self.assertFalse(cu.pid_alive(4242, "100"))

    def test_start_time_must_match(self):
        with mock.patch("os.kill"), mock.patch.object(cu, "proc_start_time", return_value="100"):
            self.assertTrue(cu.pid_alive(4242, "100"))
            self.assertTrue(cu.pid_alive(4242, 100))
            self.assertFalse(cu.pid_alive(4242, "99"))

    def test_trusts_pid_without_proc(self):
        with mock.patch("os.kill"), mock.patch.object(cu, "proc_start_time", return_value=None):
            self.assertTrue(cu.pid_alive(4242, "100"))

    @unittest.skipUnless(Path("/proc/self/stat").exists(), "needs /proc")
    def test_reads_own_start_time(self):
        start = cu.proc_start_time(os.getpid())
        self.assertTrue(start.isdigit())
        self.assertTrue(cu.pid_alive(os.getpid(), start))


class SessionsTest(unittest.TestCase):
    def test_one_entry_per_name_busy_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / "sessions"
            sessions.mkdir()
            files = {
                "1.json": {"pid": 1, "name": "api", "status": "idle"},
                "2.json": {"pid": 2, "name": "api", "status": "busy"},
                "3.json": {"pid": 3, "name": "docs", "status": "idle"},
                "4.json": {"pid": 4, "name": "gone", "status": "busy"},
                "5.json": {"peerToken": "no pid"},
            }
            for name, body in files.items():
                (sessions / name).write_text(json.dumps(body))
            with mock.patch.object(cu, "CLAUDE_DIR", Path(tmp)), mock.patch.object(
                cu, "pid_alive", side_effect=lambda pid, start=None: pid in (1, 2, 3)
            ):
                self.assertEqual(cu.sessions(), {"api": True, "docs": False})
                self.assertEqual(cu.agents(), (1, 2))


class DetailsTest(unittest.TestCase):
    def test_lists_working_sessions_first(self):
        text = cu.details(None, None, {"zeta": True, "alpha": False})
        self.assertIn("unavailable", text)
        self.assertIn("1 working / 2 open", text)
        self.assertLess(text.index("zeta"), text.index("alpha"))
        self.assertNotIn("Today", text)

    def test_shows_cost_when_given(self):
        self.assertIn("$12.34", cu.details(None, 12.34, {}))


if __name__ == "__main__":
    unittest.main()
