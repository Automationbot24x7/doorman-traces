"""Send what a coding agent does to Sentry Agent Tracing, live, by reading the log files it already writes.

One turn (a message and its answer) becomes one trace:

    "any news?"
      human.wait          the silence before the message
      invoke_agent
        chat <model>      one model call: tokens, memory hits, memory re-reads, list-price value
        execute_tool ...  one tool call: name, time, why it failed, how old the browser tab was that it asked for

Privacy: numbers and tool names only. Message text leaves this computer only when it is one of the
harmless phrases in PLAIN below ("any news?"). Everything else is sent as "[private, 214 characters]".
"""

import argparse
import collections
import glob
import hashlib
import json
import os
import re
import time
from datetime import datetime

import sentry_sdk
from sentry_sdk import traces

AGENT = "big agent"
MAX_LINE_BYTES = 8_000_000
# list prices in USD per million tokens: fresh input, 5-minute memory write, 1-hour memory write, memory read, output
PRICE = {
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5-6": (4, 5, 8, 0.20, 20),
    "claude-fable-5-2": (8, 10, 16, 0.20, 40),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
}
PLAIN = re.compile(
    r"^(so |ok |hi |hey |and )*(any|any news|any new|any new ones|anything|anything new|news|new|updates?|any updates?|check again|"
    r"any winners?( yet)?|any results?( yet)?|win or loss( or new)?|win or new|winners or new|any luck)[ ?.!]*$",
    re.I,
)
ANY_NEWS = re.compile(
    r"^(?!.*(pending|progress|\bstarts?\b|catch|project|deadline|paid|\bdue\b|http|other free))(so |ok |hi |hey |and )*(any\b|anything\b|news\b|"
    r"update|updates|new\b|status|winner|win or|annouc|announc|check again|what('s| is)? new|results?\b|got any|is there any|are there any)",
    re.I,
)  # the same question in all its spellings (up to 45 characters)
FAILED = (
    (
        "browser_tab_gone",
        r"tab group for this session|no tab available|no longer open|not in the same group|no tab with id",
    ),
    ("page_element_gone", r"ref is stale|no element found with reference|is not shown on"),
    ("person_said_no", r"user doesn't want to"),
    ("no_such_tool", r"no such tool available"),
    ("empty_page", r"no text content found|reports zero size"),
    ("timeout", r"timed? ?out|did not respond within"),
    ("connection_lost", r"not connected|connection was lost|did not arrive|disconnected"),
    ("command_failed", r"exit code|command failed|command was aborted|no such file|not found|traceback"),
    ("page_error", r"javascript_tool failed|security check failed"),
)
QUIET = re.compile(
    r"^\W*(nothing new|nothing yet|still nothing|no news|no results yet|no winners yet|no new results)[^.:!\n]{0,24}[.:!]",
    re.I,
)


def when(line):
    return datetime.fromisoformat(line["timestamp"].replace("Z", "+00:00")).timestamp()


def say(text):
    """The text itself if it is harmless, otherwise only its length."""
    one = re.sub(r"\s+", " ", text).strip()
    return one if len(one) <= 45 and PLAIN.fullmatch(one) else f"[private, {len(text)} characters]"


def answer(text):
    m = QUIET.match(re.sub(r"[*_#]", "", text))
    return "[quiet opening]" if m else f"[private, {len(text)} characters]"


def conversation_id(path):
    return "chat-" + hashlib.sha256(os.path.abspath(path).encode()).hexdigest()[:16]


def bucket(minutes):
    """How long the person was away. The number in front keeps the groups in order."""
    for n, (top, name) in enumerate(
        (
            (5, "under 5 min"),
            (50, "5 to 50 min"),
            (60, "50 to 60 min"),
            (90, "60 to 90 min"),
            (360, "90 min to 6 h"),
            (1440, "6 to 24 h"),
        ),
        1,
    ):
        if minutes < top:
            return f"{n}. {name}"
    return "7. over a day"


def age(minutes):
    """How long ago a remembered browser tab last worked."""
    if minutes is None:
        return "5. never used before"
    return (
        "1. under 10 min"
        if minutes < 10
        else "2. 10 to 60 min"
        if minutes < 60
        else "3. 1 to 6 h"
        if minutes < 360
        else "4. over 6 h"
    )


def short(tool):
    """mcp__some-server__search_mail -> search_mail"""
    name = re.sub(r"_mcp$", "", tool.split("__")[-1]) if tool.startswith("mcp__") else tool
    return name if re.fullmatch(r"[a-zA-Z0-9_-]{1,56}", name) else "other_tool"


def why(text):
    return next((name for name, words in FAILED if re.search(words, text, re.I)), "other")


def value(model, u):
    """List-price value of one model call, split the way Sentry shows it."""
    p = PRICE.get(re.sub(r"-\d{8}$", "", model or ""))
    if not p:
        return None
    if (
        p == PRICE["claude-haiku-5-5"]
        and sum(
            u.get(k, 0) or 0
            for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        > 100_000
    ):
        p = tuple(x * 5 for x in p)
    c = u.get("cache_creation") or {}
    h1, m5 = c.get("ephemeral_1h_input_tokens", 0), c.get("ephemeral_5m_input_tokens", 0)
    if not (h1 or m5):
        h1 = u.get("cache_creation_input_tokens", 0) or 0
    fresh, write = (u.get("input_tokens", 0) or 0) * p[0] / 1e6, (m5 * p[1] + h1 * p[2]) / 1e6
    read, out = (
        (u.get("cache_read_input_tokens", 0) or 0) * p[3] / 1e6,
        (u.get("output_tokens", 0) or 0) * p[4] / 1e6,
    )
    return dict(fresh=fresh, write=write, read=read, out=out, total=fresh + write + read + out)


class Chat:
    """One log file = one conversation."""

    def __init__(self, path, person="the person", live=True, window=None):
        self.path, self.person, self.live = path, person, live
        self.window = window
        self.dropping = False
        self.reminded = None
        self.last_context = 0
        self.one_hour = False
        self.tabs = {}  # browser tab number -> when it last worked
        self.cid = conversation_id(path)
        self.pos, self.buf = 0, b""
        self.last_end = None  # end of the previous model call: the memory clock starts here
        self.last_model = None  # every model has its own memory: a change of model starts cold too
        self.turn = None  # open turn
        self.msg = None  # model call being written to the log right now
        self.done = (
            set()
        )  # finished model calls. One answer is written in several pieces, some of them after a tool ran
        self.req = None  # start time of the running model call
        self.tools = {}  # running tool calls
        self.sent, self.unsent = collections.Counter(), 0

    # ---------- reading ----------
    def lines(self, final=False):
        size = os.path.getsize(self.path)
        if size < self.pos:
            self.__init__(self.path, self.person, self.live, self.window)
        if size <= self.pos and not (final and self.buf):
            return
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            while True:
                part = f.read(1024 * 1024)
                if not part and not (final and self.buf):
                    break
                self.pos += len(part)
                self.buf += part or b"\n"
                *full, self.buf = self.buf.split(b"\n")
                if self.dropping and full:
                    full.pop(0)
                    self.dropping = False
                if self.dropping or len(self.buf) > MAX_LINE_BYTES:
                    self.buf, self.dropping = b"", True
                for raw in full:
                    if (
                        len(raw) <= MAX_LINE_BYTES
                        and raw[:1] == b"{"
                        and any(
                            k in raw[:4000] or k in raw[-4000:]
                            for k in (
                                b'"user"',
                                b'"assistant"',
                                b'"api-request"',
                                b'"call-started"',
                                b'"compact_boundary"',
                            )
                        )
                    ):
                        try:
                            yield json.loads(raw)
                        except ValueError:
                            pass

    # ---------- log line -> spans ----------
    def feed(self, d, emit=True):
        kind = d.get("type")
        if d.get("isSidechain") or "timestamp" not in d:
            return
        try:
            t = when(d)
        except (TypeError, ValueError, AttributeError, OverflowError):
            return
        if kind == "api-request":
            if d.get("thread") in (None, "main"):
                self.close_msg(emit)
                self.req = t
        elif kind == "call-started":
            self.tools[d.get("toolUseId")] = dict(name=d.get("name", "tool"), t0=t)
        elif kind == "assistant":
            m = d.get("message") or {}
            if not m.get("usage") or m.get("model") == "<synthetic>":
                return
            if not m.get("id") or m["id"] in self.done:
                return
            if self.msg and self.msg["id"] != m.get("id"):
                self.close_msg(emit)
            if not self.msg and m.get("id") not in self.done:
                self.msg = dict(
                    id=m.get("id"),
                    t0=self.req or (self.turn or {}).get("t") or t,
                    model=m.get("model"),
                    text="",
                    asked=[],
                    u={},
                )
                self.req = None
            if self.msg:
                self.msg.update(t1=t, u=m["usage"], stop=m.get("stop_reason"), seen=time.time())
            for x in m.get("content") or []:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "text" and self.msg:
                    self.msg["text"] = x.get("text", "")
                elif x.get("type") == "tool_use":
                    if self.msg:
                        self.msg["asked"].append(x["name"])
                    k = self.tools.setdefault(x["id"], dict(name=x["name"], t0=t))
                    k["tab"] = next(
                        iter(re.findall(r'"tabId": ?"?([\w-]+)', json.dumps(x.get("input") or {}))), None
                    )
        elif kind == "user":
            c = (d.get("message") or {}).get("content")
            results = (
                [x for x in c if isinstance(x, dict) and x.get("type") == "tool_result"]
                if isinstance(c, list)
                else []
            )
            if results:  # the answer may still go on: its last piece can follow the first tool result
                for x in results:
                    self.close_tool(x, t, emit)
            elif not d.get("isMeta") and not d.get("isCompactSummary"):
                self.close_turn(emit)
                text = (
                    c
                    if isinstance(c, str)
                    else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                )
                text = re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S).strip()
                selected = self.window is None or self.window[0] <= t < self.window[1]
                self.turn = dict(
                    t=t,
                    text=text,
                    human=d.get("turnOrigin", "human") == "human",
                    first=True,
                    last_text="",
                    root=None,
                    usd=0.0,
                    selected=selected,
                )

    def reminder(self, now):
        """At most one local notice per large answer. Never makes a model call."""
        if (
            self.turn is None
            and self.last_end
            and self.last_end != self.reminded
            and self.last_context >= 50_000
            and self.one_hour
            and 50 * 60 <= now - self.last_end < 60 * 60
        ):
            self.reminded = self.last_end
            return f"{self.cid}: about 50 minutes idle. Use the local desk for quick checks."

    def finished(self):
        return bool(self.msg) and self.msg.get("stop") in ("end_turn", "stop_sequence", "max_tokens")

    def idle(self, after=6):
        """Close a finished answer when the log stays quiet."""
        if self.finished() and time.time() - self.msg["seen"] > after:
            self.close_turn(True)

    # ---------- spans ----------
    def common(self, extra=None):
        a = {"gen_ai.conversation.id": self.cid, "gen_ai.agent.name": AGENT}
        a.update(extra or {})
        return a

    def open_turn(self):
        T = self.turn
        if T["root"] is not None:
            return
        gap = max(0, T["t"] - self.last_end) if self.last_end is not None else None
        T["wait"] = gap
        one = re.sub(r"\s+", " ", T["text"]).strip()
        T["name"] = (
            "a machine message"
            if not T["human"]
            else "any news?"
            if len(one) <= 45 and ANY_NEWS.match(one)
            else "another message"
        )
        traces.new_trace()
        T["root"] = traces.start_span(
            T["name"],
            attributes={"sentry.op": "turn", "gen_ai.conversation.id": self.cid},
            parent_span=None,
            active=False,
            start_timestamp=self.last_end if gap else T["t"],
        )
        w = {}
        if gap is not None:
            w = {"human.wait_minutes": round(gap / 60, 2), "human.wait_bucket": bucket(gap / 60)}
        w.update(
            {
                "turn.question": T["name"],
                "turn.started_by": "person" if T["human"] else "machine",
                "sent": "live" if self.live else "later, from the log",
            }
        )
        T["root"].set_attributes(w)
        if gap is not None:
            s = traces.start_span(
                f"{self.person} is away" if T["human"] else "nobody asks",
                attributes={
                    "sentry.op": "human.wait" if T["human"] else "machine.wait",
                    "gen_ai.conversation.id": self.cid,
                    **w,
                },
                parent_span=T["root"],
                active=False,
                start_timestamp=self.last_end,
            )
            s.end(T["t"])
        T["w"] = w
        T["agent"] = traces.start_span(
            f"invoke_agent {AGENT}",
            parent_span=T["root"],
            active=False,
            start_timestamp=T["t"],
            attributes=self.common(
                {
                    "sentry.op": "gen_ai.invoke_agent",
                    "gen_ai.operation.name": "invoke_agent",
                    "question.characters": len(T["text"]),
                    **w,
                    "gen_ai.input.messages": json.dumps(
                        [
                            {
                                "role": "user",
                                "parts": [
                                    {
                                        "type": "text",
                                        "content": say(T["text"])
                                        if T["human"]
                                        else "[a machine woke the agent]",
                                    }
                                ],
                            }
                        ]
                    ),
                }
            ),
        )

    def close_msg(self, emit):
        m, self.msg = self.msg, None
        if not m:
            return
        self.done.add(m["id"])
        u, T = m["u"], self.turn
        new, old, wrote = (
            u.get("input_tokens", 0) or 0,
            u.get("cache_read_input_tokens", 0) or 0,
            u.get("cache_creation_input_tokens", 0) or 0,
        )
        ctx = new + old + wrote
        self.last_context = ctx
        self.one_hour = bool((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens"))
        if emit and T is not None and T["selected"] and ctx:
            self.open_turn()
            v = value(m["model"], u)
            clock = 5 if (u.get("cache_creation") or {}).get("ephemeral_5m_input_tokens") else 60
            cold = bool(T["first"] and T["wait"] is not None and ctx > 20000 and old < 0.5 * ctx)
            reason = (
                ""
                if not cold
                else "came back late"
                if T["wait"] > clock * 60
                else "changed the model"
                if m["model"] != self.last_model
                else "something else"
            )
            a = self.common(
                {
                    "sentry.op": "gen_ai.chat",
                    "gen_ai.operation.name": "chat",
                    "gen_ai.provider.name": "anthropic",
                    "gen_ai.request.model": m["model"],
                    "gen_ai.response.model": m["model"],
                    "gen_ai.usage.input_tokens": ctx,
                    "gen_ai.usage.cache_read.input_tokens": old,
                    "gen_ai.usage.cache_creation.input_tokens": wrote,
                    "gen_ai.usage.output_tokens": u.get("output_tokens", 0) or 0,
                    "gen_ai.usage.total_tokens": ctx + (u.get("output_tokens", 0) or 0),
                    "gen_ai.response.finish_reasons": json.dumps([m.get("stop") or "unknown"]),
                    "turn.first_call": bool(T["first"]),
                    "memory.state": "cold" if cold else "warm",
                    "memory.clock_minutes": clock,
                    "memory.reread": wrote if cold else 0,
                    **({"memory.cold_reason": reason} if cold else {}),
                    "gen_ai.output.messages": json.dumps(
                        [
                            {
                                "role": "assistant",
                                "parts": [
                                    {
                                        "type": "text",
                                        "content": answer(m["text"])
                                        if m["text"]
                                        else f"[calls {', '.join(short(x) for x in m['asked']) or 'nothing'}]",
                                    }
                                ],
                            }
                        ]
                    ),
                }
            )
            if T["first"]:
                a.update(T["w"])
                a["gen_ai.input.messages"] = json.dumps(
                    [
                        {
                            "role": "user",
                            "parts": [
                                {
                                    "type": "text",
                                    "content": say(T["text"]) if T["human"] else "[a machine woke the agent]",
                                }
                            ],
                        }
                    ]
                )
            if v:
                a.update(
                    {
                        "gen_ai.cost.total_tokens": v["total"],
                        "gen_ai.cost.input_tokens": v["fresh"] + v["write"] + v["read"],
                        "gen_ai.cost.output_tokens": v["out"],
                        "gen_ai.cost.cache_read.input_tokens": v["read"],
                        "gen_ai.cost.cache_creation.input_tokens": v["write"],
                        "memory.reread_value_usd": v["write"] if cold else 0.0,
                    }
                )
            s = traces.start_span(
                f"chat {m['model']}",
                attributes=a,
                parent_span=T["agent"],
                active=False,
                start_timestamp=min(m["t0"], m["t1"]),
            )
            s.end(m["t1"])
            self.sent["chat"] += 1
            self.unsent += 1
            if cold:
                self.sent["cold"] += 1
            if T["first"]:
                for s in (T["agent"], T["root"]):
                    s.set_attributes(
                        {
                            "memory.state": "cold" if cold else "warm",
                            "memory.cold": int(cold),
                            "memory.reread": wrote if cold else 0,
                            "memory.reread_value_usd": v["write"] if cold and v else 0.0,
                            **({"memory.cold_reason": reason} if cold else {}),
                        }
                    )
            T["first"] = False
            T["usd"] += v["total"] if v else 0
            T["t1"] = max(T.get("t1", 0), m["t1"])
            if m["text"]:
                T["last_text"] = m["text"]
        self.last_end, self.last_model = m["t1"], m["model"]

    def close_tool(self, x, t, emit):
        k = self.tools.pop(x.get("tool_use_id"), None)
        T = self.turn
        if not k:
            return
        bad = bool(x.get("is_error"))
        z = x.get("content")
        z = z if isinstance(z, str) else " ".join(y.get("text", "") for y in z or [] if isinstance(y, dict))
        tab, about = k.get("tab"), {}
        if tab:
            old = (k["t0"] - self.tabs[tab]) / 60 if tab in self.tabs else None
            about = {
                "tab.browser": "chrome" if "chrome" in k["name"] else "built-in",
                "tab.age_bucket": age(old),
                **({"tab.age_minutes": round(old, 1)} if old is not None else {}),
            }
            if not bad:
                self.tabs[tab] = t
        if not emit or T is None or not T["selected"]:
            return
        self.open_turn()
        name = short(k["name"])
        s = traces.start_span(
            f"execute_tool {name}",
            parent_span=T["agent"],
            active=False,
            start_timestamp=min(k["t0"], t),
            attributes=self.common(
                {
                    "sentry.op": "gen_ai.execute_tool",
                    "gen_ai.operation.name": "execute_tool",
                    "gen_ai.tool.name": name,
                    "tool.result_characters": len(z),
                    **about,
                    **T["w"],
                }
            ),
        )
        s.set_attribute("tool.failed", 1 if bad else 0)
        if bad:
            s.status = "error"
            s.set_attribute("error.type", why(z))
        s.end(t)
        T["t1"] = max(T.get("t1", 0), t)
        self.sent["tool"] += 1
        self.unsent += 1

    def close_turn(self, emit):
        self.close_msg(emit)  # the last model call belongs to this turn, not to the next one
        T, self.turn = self.turn, None
        self.tools.clear()
        if not T or T["root"] is None:
            return
        end = T.get("t1", T["t"])
        T["agent"].set_attribute(
            "gen_ai.output.messages",
            json.dumps(
                [{"role": "assistant", "parts": [{"type": "text", "content": answer(T["last_text"])}]}]
            ),
        )
        T["root"].set_attributes(
            {
                "turn.value_usd": round(T["usd"], 4),
                "answer.seconds": round(end - T["t"], 2),
                "answered.by": AGENT,
            }
        )
        T["agent"].end(end)
        T["root"].end(end)
        self.sent["turn"] += 1
        self.unsent += 3


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logs", nargs="+", help="log folders or files")
    ap.add_argument(
        "--live", action="store_true", help="skip what is already in the logs and follow new lines"
    )
    ap.add_argument("--remind", action="store_true", help="local-only 50-minute notice with --live")
    ap.add_argument(
        "--since", type=float, default=0, help="only send turns newer than this many days (without --live)"
    )
    ap.add_argument("--until", type=float, default=0, help="and older than this many days")
    ap.add_argument("--env", default="live")
    ap.add_argument("--person", default="the person", help="a name for the person, shown in Sentry")
    ap.add_argument("--hours", type=float, default=0, help="stop after this many hours")
    a = ap.parse_args()
    if not os.environ.get("SENTRY_DSN"):
        ap.error("Set SENTRY_DSN to your own project DSN")
    if not a.live and (a.since <= a.until or a.until < 0):
        ap.error("Choose --live or a positive --since DAYS greater than --until")
    if a.remind and not a.live:
        ap.error("--remind requires --live")
    sentry_sdk.init(
        dsn=os.environ.get("SENTRY_DSN"),
        traces_sample_rate=1.0,
        environment=a.env,
        release="doorman@1.0",
        server_name="laptop",
        default_integrations=False,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
    )
    sentry_sdk.get_isolation_scope().set_user({"username": a.person})
    chats, t_start = {}, time.time()

    def files():
        for p in a.logs:
            yield from (
                [p]
                if os.path.isfile(p)
                else glob.glob(os.path.join(p, "*", "*.jsonl")) + glob.glob(os.path.join(p, "*.jsonl"))
            )

    for p in files():
        # Select complete turns by prompt time, even across the import boundary.
        window = None if a.live else (t_start - a.since * 86400, t_start - a.until * 86400)
        c = chats[p] = Chat(p, a.person, a.live, window)
        if a.live:
            if time.time() - os.path.getmtime(p) > 3 * 86400:
                c.pos = os.path.getsize(p)
                continue
            c.pos = max(0, os.path.getsize(p) - 6_000_000)
            for d in c.lines():
                c.feed(d, emit=False)
            if c.finished():  # the last turn is over: it belongs to the past, not to the live part
                c.close_turn(False)
        else:
            for d in c.lines(final=True):
                c.feed(d)
                if c.unsent > 400:  # never outrun the sender
                    sentry_sdk.flush(20)
                    c.unsent = 0
            c.close_turn(emit=True)
            sentry_sdk.flush(20)
    print(
        "read",
        len(chats),
        "log files in",
        round(time.time() - t_start, 1),
        "s",
        dict(sum((c.sent for c in chats.values()), collections.Counter())),
        flush=True,
    )
    while a.live and (not a.hours or time.time() - t_start < a.hours * 3600):
        for p in files():
            if p not in chats:
                chats[p] = Chat(p, a.person, a.live)
        for c in chats.values():
            try:
                for d in c.lines():
                    c.feed(d)
                c.idle()
                if a.remind and (notice := c.reminder(time.time())):
                    print(notice, flush=True)
            except OSError:
                pass
        if int(time.time()) % 600 < 2:
            print(
                time.strftime("%H:%M"),
                dict(sum((c.sent for c in chats.values()), collections.Counter())),
                flush=True,
            )
        time.sleep(2)
    if a.live:
        for c in chats.values():
            c.close_turn(c.finished())
    sentry_sdk.flush(20)


if __name__ == "__main__":
    main()
