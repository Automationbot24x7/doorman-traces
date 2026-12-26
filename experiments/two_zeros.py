"""Read the SDK's emitted spans for two Doorman checks with the same known items.

The data comes from the Python SDK transport, before any upload. This report
contains an allowlist of fields. It excludes SDK context, paths and messages.
"""

from experiments.scope_probe import CID, attributes


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inspect(events, spans):
    """Cross-check what the caller saw against what Sentry would receive."""
    results = [e for e in events if e["kind"] == "result"]
    require([r["mode"] for r in results] == ["repeat", "outage"], "Expected the two checks in order")
    cid = events[0]["conversation"]
    require(len({r["trace"] for r in results}) == 2, "Each turn must have its own trace")
    rows = []
    for result in results:
        trace = result["trace"]
        group = [(s, attributes(s)) for s in spans if s["trace_id"] == trace]
        agents = [(s, a) for s, a in group if a.get("sentry.op") == "gen_ai.invoke_agent"]
        tools = [(s, a) for s, a in group if a.get("sentry.op") == "gen_ai.execute_tool"]
        chats = [a for _, a in group if a.get("sentry.op") == "gen_ai.chat"]
        require(len(agents) == 1 and len(tools) == 2, "Expected one agent with both lookups")
        parent, attrs = agents[0]
        require(all(a.get(CID) == cid for _, a in agents + tools), "A span would be lost in Conversations")
        require(all(s["parent_span_id"] == parent["span_id"] for s, _ in tools), "Orphaned tool")
        tools.sort(key=lambda pair: pair[1]["source.index"])
        require([a.get("gen_ai.tool.name") for _, a in tools] == ["look", "look"], "Unexpected tools")
        require([a["source.index"] for _, a in tools] == [1, 2], "A source was missed")
        require(len(chats) == attrs["model.calls"] == result["usage"]["calls"] == 0, "Unexpected chat")
        require(result["usage"]["input"] == result["usage"]["output"] == 0, "Unexpected token usage")
        missing = result["mode"] == "outage"
        require([s["status"] for s, _ in tools] == ["ok", "error" if missing else "ok"], "Tool status")
        error = tools[1][1].get("error.type")
        require(error == ("FileNotFoundError" if missing else None), "Unexpected error type")
        require(parent["status"] == ("error" if missing else "ok"), "Agent did not reflect the tool")
        require(attrs["check.complete"] == (not missing), "Incorrect completeness")
        outcome = "incomplete" if missing else "unchanged"
        require(attrs["check.outcome"] == result["status"] == outcome, "Trace disagrees with the answer")
        rows.append(
            {
                "trace": trace,
                "conversation": cid,
                "case": result["mode"],
                "look": [a.get("error.type", s["status"]) for s, a in tools],
                "chats": len(chats),
                "tokens": sum(a["gen_ai.usage.total_tokens"] for a in chats),
                "outcome": attrs["check.outcome"],
                "complete": attrs["check.complete"],
                "answer": result["text"].splitlines()[0],
            }
        )
    return rows


def report(rows):
    lines = [
        "Two checks. Same question. Same conversation.",
        "Sentry Python SDK | in-memory transport | no upload",
        "",
        "Case     Board   Mail                Chats   Tokens   Outcome",
    ]
    for r in rows:
        board, mail = r["look"]
        lines.append(f"{r['case']:<9}{board:<8}{mail:<20}{r['chats']:<8}{r['tokens']:<9}{r['outcome']}")
    lines.append("")
    for r in rows:
        lines.append(f"{r['case']:<9}{r['trace']}   {r['answer']}")
    return "\n".join(lines)
