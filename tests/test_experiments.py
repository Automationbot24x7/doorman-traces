"""Test the published scoring method and the book runner without paid calls."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import sentry_sdk

from experiments import book, grade, run_book, verify
from experiments.scope_probe import attributes, local_client


class ExperimentTest(unittest.TestCase):
    def test_all_published_totals(self):
        with redirect_stdout(StringIO()):
            verify.book()
            verify.replay()
            verify.session()

    def test_score_only_displays_text_a_reader_saw(self):
        item = "abcdefghij " * 22 + "shortlisted"
        got = grade.compare("shortlisted", [], [item], [], [item])
        self.assertEqual(got, {"first": "miss", "source": "listed", "ranked": "miss", "expanded": "listed"})
        self.assertEqual(grade.grade("shortlisted", [], ["none"] * 12 + [item]), "miss")
        self.assertEqual(grade.grade("shortlisted", ["a" * 301 + "shortlisted"], []), "miss")
        self.assertEqual(grade.grade(None, ["advert"], []), "flagged")
        self.assertEqual(grade.grade(None, [], ["advert"]), "quiet")
        self.assertEqual(grade.compare(None, None, [], [], [])["first"], "error")

    def test_book_trial_with_stubbed_calls(self):
        a = dict(end=10, durations={"ephemeral_1h_input_tokens": 51000})
        b = dict(
            asked=3616,
            start=3618,
            end=3620,
            read=51000,
            wrote=34,
            new=3,
            out=10,
            usd=0.0006,
            api_ms=2000,
            err="",
        )
        with (
            patch.object(run_book, "invoke", side_effect=[a, b]) as call,
            patch.object(run_book.time, "sleep"),
        ):
            row = run_book.one("example", "test text", "1h", 60.1, ".")
        x, y = call.call_args_list
        self.assertEqual(x.args[2][-2], "--session-id")
        self.assertEqual(y.args[2][-2], "--resume")
        self.assertEqual(x.args[2][-1], y.args[2][-1])
        self.assertEqual(y.args[1], "any news?")
        self.assertEqual(row["late"]["wait"], 60.13)

    def test_incompatible_cache_stops_before_follow_up(self):
        with patch.object(run_book, "invoke", return_value={"durations": {}}) as call:
            with self.assertRaises(RuntimeError):
                run_book.one("example", "book", "1h", 60, ".")
        self.assertEqual(call.call_count, 1)

    def test_measured_spans_use_distinct_parent_and_call_times(self):
        import time

        end = time.time() - 1
        row = {
            "open": {"end": end - 3610, "err": ""},
            "clock": "1h",
            "plan": 60.10,
            "late": dict(
                asked=end - 4,
                end=end,
                read=51000,
                wrote=34,
                new=3,
                out=10,
                usd=0.0006,
                api_ms=2000,
                err="",
                wait=60.13,
            ),
        }
        out = local_client()
        book.emit(row, 1, 2)
        sentry_sdk.flush()
        by_name = {s["name"]: attributes(s) for s in out.spans}
        self.assertEqual(len(by_name), 4)
        self.assertEqual(by_name["any news?"]["test.plan"], "60.10 min")
        self.assertEqual(by_name["chat claude-haiku-5-5"]["gen_ai.usage.total_tokens"], 51047)
        self.assertEqual(by_name["timed wait"]["sentry.op"], "test.wait")
