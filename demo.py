"""Run four checks on disposable, fictional feeds with a real local model.

For the full run, start llama-server as described in README.md. SENTRY_DSN
is optional. Use --proof to run the two zero-token cases entirely offline.
"""

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import doorman as agent

BASE = "The lantern festival opens in winter. Entries have closed."
JUNK = "Weekend sale. Save 20% on our entire collection of desk lamps."
NEWS = "The Lantern Jam finalists are out. Your entry is on the shortlist."
CASES = ("arrival", "repeat", "outage", "recovery")


def ready(timeout=90):
    """A listening port alone does not mean the model has finished loading."""
    url = urlsplit(agent.URL)
    if url.hostname not in {"127.0.0.1", "::1", "localhost"} or url.scheme != "http":
        raise ValueError("The model must be on this machine")
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    end = time.monotonic() + timeout
    while True:
        try:
            with local.open(f"http://{url.netloc}/health", timeout=3) as response:
                if json.load(response).get("status") == "ok":
                    return
        except (OSError, ValueError):
            pass
        if time.monotonic() >= end:
            raise RuntimeError("Start llama-server on the port in DOORMAN_URL before running the demo.")
        time.sleep(1)


def run(emit, only=None):
    selected = {only} if isinstance(only, str) else set(only or CASES)
    cid = "lantern-" + uuid.uuid4().hex[:10]
    emit({"kind": "start", "conversation": cid, "model": agent.MODEL})
    with tempfile.TemporaryDirectory() as folder:
        page = {"t": 0, "context": 0}
        desk = Path(folder)
        board, mail = desk / "board.txt", desk / "mail.txt"
        book = agent.Book()
        book.learn(BASE)
        if "arrival" not in selected and selected.intersection({"repeat", "outage"}):
            # Seed the exact items the reader already saw on arrival.
            book.learn(JUNK)
            book.learn(NEWS)
        for mode in CASES:
            if mode not in selected:
                continue
            board.write_text(BASE + "\n" + JUNK, encoding="utf8")
            mail.write_text(NEWS, encoding="utf8")
            if mode == "outage":
                mail.unlink()
            elif mode == "recovery":
                mail.write_text("The judges moved the results date to January 12.", encoding="utf8")
            emit({"kind": "ask", "mode": mode, "question": "any news?"})

            def read(path, label):
                try:
                    result = agent.read_lines(path)
                    emit({"kind": "tool", "name": label, "count": len(result)})
                    return result
                except OSError:
                    emit({"kind": "tool", "name": label, "failed": True})
                    raise

            sources = {"board": lambda: read(board, "board"), "mail": lambda: read(mail, "mail")}
            r = agent.at_the_door(
                "any news?",
                page,
                sources,
                book.knows,
                agent.sorter(),
                cid,
                **{"demo.case": mode, "data.origin": "fictional feeds"},
            )
            page["t"] = time.time()
            if not r["partial"]:
                for _, item in agent.excerpts(r):
                    book.learn(item[: agent.WIDTH])
            emit(
                {
                    "kind": "result",
                    "mode": mode,
                    "status": r["status"],
                    "usage": r["usage"],
                    "trace": r["trace"],
                    "text": agent.words(r),
                    "elapsed": round(r["seconds"], 3),
                    "sources": r["sources"],
                    "closed": len(r["closed"]),
                    "seen": r["seen"],
                    "known": r["known"],
                    "candidates": len(r["pile"]),
                    "priority": len(r["up"]),
                }
            )
            if r["sort_failed"]:
                raise RuntimeError("Local model did not answer. Check llama-server and DOORMAN_URL.")
            if mode == "outage" and r["status"] != "incomplete":
                raise AssertionError("A missing source must never be presented as quiet.")
            if mode == "repeat" and (r["usage"]["calls"] or r["status"] != "unchanged"):
                raise AssertionError("Previously shown items should not require another model call.")


def console(event):
    k = event["kind"]
    if k == "start":
        print(f"DOORMAN  /  {event['model']}  /  {event['conversation']}")
    elif k == "ask":
        print(f"\n{event['mode'].upper()}   > {event['question']}")
    elif k == "tool":
        print("  look", event["name"], "FAILED" if event.get("failed") else f"{event['count']} found")
    else:
        u = event["usage"]
        print(f"  {u['calls']} model calls  |  {u['input']} in  |  {u['output']} out")
        print(event["text"])
        if os.environ.get("SENTRY_DSN"):
            print("  trace", event["trace"])
    sys.stdout.flush()


def proof(as_json=False):
    """Run the two real lookups twice. Inspect actual envelopes without sending them."""
    from experiments.scope_probe import local_client
    from experiments.two_zeros import inspect, report

    transport = local_client()
    events = []
    run(events.append, ("repeat", "outage"))
    agent.sentry_sdk.flush(10)
    rows = inspect(events, transport.spans)
    print(json.dumps(rows, indent=2) if as_json else report(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--case", choices=CASES)
    mode.add_argument(
        "--proof", action="store_true", help="Compare two real checks offline using Sentry SDK spans"
    )
    parser.add_argument("--json", action="store_true", help="Print events, or the --proof report, as JSON")
    args = parser.parse_args()
    if args.proof:
        proof(args.json)
        sys.exit(0)
    if args.case not in ("repeat", "outage"):
        ready()
    agent.trace(os.environ.get("SENTRY_DSN"), "lantern-demo")
    try:
        run((lambda e: print(json.dumps(e), flush=True)) if args.json else console, args.case)
    finally:
        agent.sentry_sdk.flush(10)
