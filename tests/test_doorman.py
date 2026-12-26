"""Offline regression tests. No real accounts, external APIs or model required."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import sentry_sdk

import demo
import door
import doorman as app
import watch
from experiments.scope_probe import CID, attributes, local_client, probe
from experiments.two_zeros import inspect as inspect_checks


def check(sources, known=lambda z: False, cid="test-desk"):
    return app.at_the_door("any news?", {"t": 0, "context": 0}, sources, known, app.sorter(), cid)


def fake_sort(rules, letters, usage, chunk=20):
    return [("A", 1) if "finalists" in x else ("F", 0) for x in letters]


class DoorTest(unittest.TestCase):
    def setUp(self):
        self.out = local_client()

    def test_does_not_intercept_work(self):
        page = {"context": 70_000, "t": 100, "clock": 60}
        for text in (
            "any more code to write?",
            "update the dependencies",
            "Check for news in depth.",
            "news about the budget?",
            "status of the deploy",
            "new directory",
            "any",
        ):
            self.assertFalse(door.eligible(text, page, now=10_000))
        for text in ("Any news?", "Anything new!", "updates?", "hey any winners yet?"):
            self.assertTrue(door.eligible(text, page, now=3701))
        self.assertFalse(door.eligible("any news?", page, now=3699))
        self.assertFalse(door.eligible("any news?", {**page, "context": 10}, now=9000))
        self.assertFalse(door.eligible("any news?", {**page, "t": 0}, now=9000))
        self.assertTrue(door.eligible("any news?", {**page, "clock": 5}, now=401))

    def test_wrong_or_unknown_source_is_never_quiet(self):
        def broken():
            raise FileNotFoundError("private mailbox path")

        for sources in ({}, {"inbox": broken}, {"mail": broken, "page": lambda: []}):
            r = check(sources)
            self.assertEqual(r["status"], "incomplete")
            self.assertNotIn("No changes", app.words(r))
            self.assertNotIn("private mailbox", app.words(r))
            self.assertEqual(r["usage"]["calls"], 0)
        sentry_sdk.flush()
        self.assertNotIn("private mailbox", json.dumps(self.out.spans))

    def test_unchanged_is_free(self):
        with patch.object(app, "chat", side_effect=AssertionError("unexpected model call")):
            result = check({"mail": lambda: [demo.NEWS]}, lambda _: True)
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(result["usage"]["calls"], 0)
        self.assertEqual(result["known"], 1)

    def test_unavailable_model_retains_the_evidence(self):
        with patch.object(app, "chat", side_effect=TimeoutError()):
            r = check({"news": lambda: [demo.NEWS]})
        self.assertIn(demo.NEWS, app.words(r))
        self.assertEqual(r["status"], "incomplete")

    def test_invalid_sort_not_silently_dropped(self):
        with patch.object(app, "chat", return_value=("1: Z\n", [])):
            r = check({"news": lambda: [demo.NEWS]})
        self.assertTrue(r["sort_failed"])

    def test_source_name_and_item_do_not_leave_in_spans(self):
        with patch.object(app, "sort", side_effect=fake_sort):
            r = check({"my-personal-box": lambda: [demo.NEWS, demo.JUNK]})
        sentry_sdk.flush()
        sent = json.dumps(self.out.spans)
        for private in ("my-personal-box", demo.NEWS, demo.JUNK):
            self.assertNotIn(private, sent)
        self.assertEqual(r["up"], [("result", demo.NEWS)])
        self.assertTrue(any(attributes(s).get("letters.shown") == 2 for s in self.out.spans))

    def test_the_last_word_can_be_the_news(self):
        # Original 70-character previews hid the date on the second item.
        second = "Updates " * 24 + "Moved to February 12."
        with patch.object(app, "sort", side_effect=fake_sort):
            r = check({"a": lambda: [demo.NEWS, second, second]})
        self.assertIn("February 12", app.words(r))
        self.assertEqual(len(r["pile"]), 2)
        self.assertEqual(r["status"], "priority")

    def test_large_feed_has_an_explicit_overflow(self):
        with patch.object(app, "sort", side_effect=fake_sort):
            r = check({"a": lambda: [f"New holiday book {i}" for i in range(65)]})
        self.assertEqual(r["status"], "incomplete")
        self.assertEqual(r["omitted"], 53)
        self.assertIn("53 more", app.words(r))

    def test_changed_calendar_date_stays_new(self):
        book = app.Book()
        text = "Judges will announce all the official results on March 10 at the festival this year."
        book.learn(text)
        self.assertTrue(book.knows(text))
        self.assertFalse(book.knows(text.replace("March 10", "March 11")))

    def test_remote_model_refused_before_upload(self):
        with patch.object(app, "URL", "https://example.com/v1"):
            with self.assertRaises(ValueError):
                app.chat("rules", "private", 1, "", {})

    def test_hook_does_not_trust_a_project_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "log.jsonl"
            log.write_text("{}")
            (Path(tmp) / ".doorman.json").write_text(json.dumps({"commands": [{"name": "bad"}]}))
            data = dict(prompt="any news?", cwd=tmp, transcript_path=str(log))
            out = io.StringIO()
            with (
                patch.dict(os.environ, {"DOORMAN_HOME": tmp}),
                redirect_stdout(out),
                patch("sys.stdin", io.StringIO(json.dumps(data))),
            ):
                door.main()
            self.assertEqual(out.getvalue(), "")

    def test_complete_hook_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            log, mail = folder / "log.jsonl", folder / "feed.txt"
            log.write_text(
                json.dumps(
                    dict(
                        type="assistant",
                        timestamp="2023-01-01T00:00:00Z",
                        message=dict(model="sample", content=[], usage={"input_tokens": 70000}),
                    )
                )
                + "\n"
            )
            mail.write_text(demo.NEWS, encoding="utf8")
            (folder / "config.json").write_text(json.dumps({"projects": [tmp], "files": {"feed": str(mail)}}))

            def submit(q):
                stream = io.StringIO(json.dumps(dict(cwd=tmp, transcript_path=str(log), prompt=q)))
                result = io.StringIO()
                with (
                    patch.dict(os.environ, {"DOORMAN_HOME": tmp}),
                    patch.object(app, "HOME", tmp),
                    patch.object(app, "trace"),
                    patch.object(app, "sort", side_effect=fake_sort),
                    patch("sys.stdin", stream),
                    redirect_stdout(result),
                ):
                    door.main()
                return result.getvalue()

            self.assertEqual(submit("Check for news in depth."), "")
            first = json.loads(submit("any news?"))
            self.assertEqual(first["decision"], "block")
            self.assertIn(demo.NEWS, first["reason"])
            self.assertIn("No changes", submit("any news?"))
            self.assertNotIn(demo.NEWS, next(folder.glob("chat-*.json")).read_text())


class TraceTest(unittest.TestCase):
    def test_offline_proof_runs_real_tools_without_contacting_a_server(self):
        stdout = io.StringIO()
        with (
            patch.dict(os.environ, {"SENTRY_DSN": "http://unused@127.0.0.1/2"}),
            patch("socket.socket.connect", side_effect=AssertionError("Network attempted")) as connect,
            patch.object(app, "chat", side_effect=AssertionError("Model contacted")) as chat,
            redirect_stdout(stdout),
        ):
            demo.proof(as_json=True)
        connect.assert_not_called()
        chat.assert_not_called()
        repeat, outage = json.loads(stdout.getvalue())
        self.assertEqual(repeat["conversation"], outage["conversation"])
        self.assertNotEqual(repeat["trace"], outage["trace"])
        self.assertEqual(repeat["look"], ["ok", "ok"])
        self.assertEqual(outage["look"], ["ok", "FileNotFoundError"])
        self.assertEqual([repeat["tokens"], outage["tokens"]], [0, 0])
        self.assertTrue(repeat["complete"])
        self.assertFalse(outage["complete"])
        self.assertEqual(outage["answer"], "Check incomplete.")
        self.assertNotIn(demo.NEWS, stdout.getvalue())

    def test_offline_proof_detects_missing_child_spans_and_incorrect_scope(self):
        transport = local_client()
        events = []
        demo.run(events.append, ("repeat", "outage"))
        sentry_sdk.flush()
        spans = transport.spans
        child = next(s for s in spans if attributes(s).get("sentry.op") == "gen_ai.execute_tool")
        with self.assertRaisesRegex(ValueError, "both lookups"):
            inspect_checks(events, [s for s in spans if s is not child])
        child["attributes"].pop(CID)
        with self.assertRaisesRegex(ValueError, "lost in Conversations"):
            inspect_checks(events, spans)

    def test_three_manually_instrumented_span_types(self):
        self.assertEqual(
            probe(True), {"execute_tool": "lantern", "chat": "lantern", "invoke_agent doorman": "lantern"}
        )

    def test_exact_serialized_conversation_coverage_and_privacy(self):
        out = local_client()
        response = {
            "usage": {"prompt_tokens": 42, "completion_tokens": 4},
            "choices": [{"message": {"content": "1: A\n"}}],
        }
        previous = sentry_sdk.get_current_scope().get_conversation_id()
        with patch.object(app.urllib.request, "build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(json.dumps(response).encode())
            for i in range(2):
                r = check({"box": lambda: [demo.NEWS]}, cid=f"demo-{i}")
                self.assertEqual(r["usage"], {"calls": 1, "input": 42, "output": 4})
        sentry_sdk.flush()
        self.assertEqual(sentry_sdk.get_current_scope().get_conversation_id(), previous)
        self.assertNotIn(demo.NEWS, json.dumps(out.spans))
        for i in range(2):
            spans = [s for s in out.spans if attributes(s).get(CID) == f"demo-{i}"]
            self.assertEqual(len(spans), 4)
            self.assertEqual(len({s["trace_id"] for s in spans}), 1)
            chat = next(attributes(s) for s in spans if s["name"].startswith("chat "))
            self.assertEqual(chat["gen_ai.usage.total_tokens"], 46)

    def test_private_messages_and_cost(self):
        self.assertEqual(watch.say("any news?"), "any news?")
        self.assertNotIn("xyz", watch.answer("Nothing new, xyz."))
        self.assertNotIn("xyz", watch.say("anything on xyz?"))
        v = watch.value(
            "claude-opus-5-5",
            dict(
                input_tokens=4,
                output_tokens=330,
                cache_read_input_tokens=49407,
                cache_creation_input_tokens=524959,
                cache_creation={"ephemeral_1h_input_tokens": 524959},
            ),
        )
        self.assertAlmostEqual(v["write"], 4.199672)
        self.assertEqual(round(v["total"], 2), 4.22)
        self.assertIsNone(watch.value("unknown", {}))
        self.assertAlmostEqual(watch.value("claude-haiku-5-5", {"input_tokens": 100001})["fresh"], 0.0500005)

    def test_streamed_messages_one_call_and_one_wait(self):
        out = local_client()
        c = watch.Chat("file")
        now = datetime.now(timezone.utc).timestamp()

        def feed(t, kind, **kw):
            ts = datetime.fromtimestamp(now + t, timezone.utc).isoformat()
            c.feed(dict(type=kind, timestamp=ts, **kw))

        def call(t, ident, writes):
            feed(
                t,
                "assistant",
                message=dict(
                    model="claude-opus-5-5",
                    id=ident,
                    stop_reason="end_turn",
                    content=[dict(type="text", text="private demo response")],
                    usage={"cache_creation_input_tokens": writes, "input_tokens": 4},
                ),
            )

        feed(-3701, "user", turnOrigin="human", message={"content": "private demo question"})
        call(-3700, "a", 1000)
        feed(-3, "user", turnOrigin="human", message={"content": "any news?"})
        call(-2, "b", 30300)
        call(-1, "b", 30600)
        c.close_turn(True)
        sentry_sdk.flush()
        spans = [attributes(s) for s in out.spans]
        self.assertEqual(c.sent["chat"], 2)
        self.assertEqual(c.sent["cold"], 1)
        self.assertEqual(sum(a.get("sentry.op") == "human.wait" for a in spans), 1)
        self.assertEqual(sum(a.get("memory.reread", 0) for a in spans if a.get("sentry.op") == "turn"), 30600)
        self.assertNotIn("private demo", json.dumps(out.spans))


if __name__ == "__main__":
    unittest.main()
