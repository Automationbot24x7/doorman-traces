"""Export the measured book trials to Sentry, using their original times.

Requires the raw logs made by run_book.py. These stay on the experimenter's
machine. For the public numerical projection see docs/data/timings.json.
"""

import argparse
import json
import os
from pathlib import Path

import sentry_sdk
from sentry_sdk import traces


def emit(row, index, batch):
    a, b = row["open"], row["late"]
    if not b or a["err"] or b["err"] or not b["wrote"] + b["read"]:
        raise ValueError("Incomplete trial")
    ttl = {"5m": 5, "1h": 60}[row["clock"]]
    number = f"{batch}-{index:03}"
    cid = f"book-{ttl}m-{number}"
    label = f"{row['plan']:05.2f} min"
    start = a["end"]
    # The client reported total API duration. The inferred start is an estimate.
    call = max(b["asked"], b["end"] - b["api_ms"] / 1000)
    cold = int(b["read"] < (b["read"] + b["new"] + b["wrote"]) / 2)
    tags = {
        "test.trial": number,
        "test.round": batch,
        "test.setting": row["clock"],
        "test.plan": label,
        "human.wait_minutes": b["wait"],
        "memory.clock_minutes": ttl,
        "memory.cold": cold,
        "memory.state": "cold" if cold else "warm",
        "memory.reread": b["wrote"] if cold else 0,
        "cache.written": b["wrote"],
        "cache.read": b["read"],
        "answer.api_ms": b["api_ms"],
        "turn.value_usd": b["usd"],
        "sent": "from log",
        "gen_ai.conversation.id": cid,
    }
    with sentry_sdk.isolation_scope():
        sentry_sdk.get_current_scope().set_conversation_id(cid)
        traces.new_trace()
        root = traces.start_span(
            "any news?",
            parent_span=None,
            active=False,
            start_timestamp=start,
            attributes={"sentry.op": "turn", **tags},
        )
        traces.start_span(
            "timed wait",
            parent_span=root,
            start_timestamp=start,
            active=False,
            attributes={"sentry.op": "test.wait", **tags},
        ).end(b["asked"])
        agent = traces.start_span(
            "invoke_agent book keeper",
            parent_span=root,
            active=False,
            start_timestamp=b["asked"],
            attributes={
                "sentry.op": "gen_ai.invoke_agent",
                "gen_ai.operation.name": "invoke_agent",
                "gen_ai.agent.name": "book keeper",
                **tags,
            },
        )
        total = b["new"] + b["read"] + b["wrote"]
        traces.start_span(
            "chat claude-haiku-5-5",
            parent_span=agent,
            active=False,
            start_timestamp=call,
            attributes={
                "sentry.op": "gen_ai.chat",
                "gen_ai.operation.name": "chat",
                "gen_ai.agent.name": "book keeper",
                "gen_ai.provider.name": "anthropic",
                "gen_ai.request.model": "claude-haiku-5-5",
                "gen_ai.response.model": "claude-haiku-5-5",
                "gen_ai.usage.input_tokens": total,
                "gen_ai.usage.output_tokens": b["out"],
                "gen_ai.usage.total_tokens": total + b["out"],
                "gen_ai.usage.cache_read.input_tokens": b["read"],
                "gen_ai.usage.cache_creation.input_tokens": b["wrote"],
                "gen_ai.cost.total_tokens": b["usd"],
                **tags,
            },
        ).end(b["end"])
        agent.end(b["end"])
        root.end(b["end"])
        return root.trace_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    if not os.environ.get("SENTRY_DSN"):
        parser.error("Set SENTRY_DSN to your own project DSN")
    sentry_sdk.init(
        dsn=os.environ["SENTRY_DSN"],
        traces_sample_rate=1.0,
        default_integrations=False,
        environment="book-test",
        release="doorman@2.0",
        server_name="laptop",
    )
    for batch, path in enumerate(args.logs, 1):
        for index, line in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
            r = json.loads(line)
            trace_id = emit(r, index, batch)
            print(batch, index, r["clock"], r["late"]["wait"], r["late"]["wrote"], trace_id)
        sentry_sdk.flush(20)


if __name__ == "__main__":
    main()
