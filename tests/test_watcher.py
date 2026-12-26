"""No network access. Exercise the time window and incomplete log records."""

import json
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import sentry_sdk

import watch
from experiments.scope_probe import attributes, local_client


def item(t, role, **fields):
    return dict(timestamp=datetime.fromtimestamp(t, timezone.utc).isoformat(), type=role, message=fields)


def example(t, label):
    return [
        item(t, "user", content="any news?"),
        item(
            t + 1,
            "assistant",
            id=label,
            model="claude-opus-5-5",
            content=[],
            stop_reason="end_turn",
            usage={
                "input_tokens": 4,
                "cache_creation_input_tokens": 60000,
                "cache_creation": {"ephemeral_1h_input_tokens": 60000},
            },
        ),
    ]


class WatcherTest(unittest.TestCase):
    def test_last_fragment_is_read_only_on_completed_file(self):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "fixture.jsonl"
            a, b = map(json.dumps, example(time.time() - 60, "one"))
            log.write_bytes((a + "\n" + b[:20]).encode())
            c = watch.Chat(log)
            self.assertEqual([d["type"] for d in c.lines()], ["user"])
            with log.open("ab") as f:
                f.write(b[20:].encode())
            self.assertFalse(list(c.lines()))
            self.assertEqual([d["type"] for d in c.lines(final=True)], ["assistant"])
            self.assertFalse(list(c.lines(final=True)))

    def test_oversized_and_malformed_entries_do_not_hang(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(watch, "MAX_LINE_BYTES", 500):
            log = Path(temp) / "fixture.jsonl"
            log.write_bytes(b'{"type":"user","x":"' + b"x" * 2_100_000)
            c = watch.Chat(log)
            self.assertFalse(list(c.lines()))
            self.assertLessEqual(len(c.buf), 500)
            with log.open("ab") as f:
                f.write(b'"}\n{"type":"user","oops":}\n')
                f.write(json.dumps(example(time.time(), "two")[0]).encode() + b"\n")
            self.assertEqual([d["type"] for d in c.lines()], ["user"])
            c.feed({"type": "user", "timestamp": "invalid"})

    def test_window_chosen_from_prompt_timestamp(self):
        out = local_client()
        now = time.time() - 120
        c = watch.Chat("window", live=False, window=(now + 1, now + 10))
        for offset in (0, 9.5, 12):
            for d in example(now + offset, str(offset)):
                c.feed(d)
        c.close_turn(True)
        sentry_sdk.flush()
        self.assertEqual(c.sent["chat"], 1)
        turns = [attributes(s) for s in out.spans if attributes(s).get("sentry.op") == "turn"]
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]["answer.seconds"], 1.0)

    def test_reminder_once_only_after_large_one_hour_write(self):
        local_client()
        c = watch.Chat("file")
        start = time.time() - 3500
        for d in example(start, "three"):
            c.feed(d, emit=False)
        c.close_turn(False)
        self.assertIsNone(c.reminder(start + 2999))
        self.assertIn(c.cid, c.reminder(start + 3010))
        self.assertIsNone(c.reminder(start + 3011))
        self.assertIsNone(c.reminder(start + 4000))


if __name__ == "__main__":
    unittest.main()
