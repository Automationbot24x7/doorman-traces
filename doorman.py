"""Doorman checks named sources and quotes their text in a local status digest.

Source fetching belongs to the program. The model can assign only one of nine
labels to each candidate. The application decides whether a check was complete.
Private text is never used as a span name, tool argument or model transcript.
"""

import hashlib
import html
import json
import math
import os
import re
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import sentry_sdk
from sentry_sdk import traces

from watch import (  # the watcher's rule: only phrases like "any news?" leave this computer as text
    bucket,
    conversation_id,
)
from watch import say as harmless

NAME = "doorman"
MODEL = os.environ.get("DOORMAN_MODEL", "qwen3.5-4b")
URL = os.environ.get("DOORMAN_URL", "http://127.0.0.1:8093/v1")
HOME = os.environ.get("DOORMAN_HOME", os.path.expanduser("~/.doorman"))

ABOUT = "The person upstairs, R, enters online contests and waits for their results. R also runs a few small websites."
KINDS = {  # letter: (name, weight, what the model is told)
    "A": (
        "result",
        1.0,
        "a contest names its winners, finalists or shortlist, or an organiser says when results come or moves a date",
    ),
    "B": (
        "personal",
        1.0,
        "an organiser, customer or reader writes to R personally, asks something, answers R, sends a prize or a task",
    ),
    "C": (
        "trouble",
        0.95,
        "something of R's own is broken, failed, unpaid, blocked or was opened by a stranger",
    ),
    "D": (
        "your work",
        0.9,
        "R's own entry, project or application was accepted, finished, published, featured or reached a milestone",
    ),
    "E": ("new contest", 0.85, "a contest or award that pays cash and can still be entered"),
    "F": ("advert", 0.0, "newsletter, discount, product news, tips, invitation sent to everybody"),
    "G": ("chatter", 0.0, "posts, likes and comments of other people, other people's projects"),
    "H": ("leftovers", 0.0, "menus, buttons, code, file names, search text, broken sentences"),
    "I": ("routine", 0.0, "sign-in notice, code, receipt, terms, weekly report, new user of a website"),
}
EXAMPLES = """And the winners are... - Spring Code Jam. We are thrilled to announce = A
Replying to @tom: the winners will be announced next week! = A
Hi R, one question about your entry before we judge it = B
[r/shop] Run failed: tests - main = C
Your training run has finished. The model is ready = D
Write one prompt and win. $10,000 prize pool, open until March 9 = E
2025 Winter Hackathon | $25,000 | Jan 5 - Feb 1 | online = E
Student Hack Night | $0 | Jan 5 - 6 = G
Last chance: 50% off all plans this weekend = F
5 lessons from our best customers = F
@anna: congrats to everyone, what a great event! = G
I built a tiny game for the hackathon, try it here = G
Log in | Join a hackathon | Resources | Help = H
New login from a different IP address = I
New user registration on your site = I"""
UP, TOP, LIST, WIDTH = (
    0.7,
    3,
    12,
    300,
)  # score a letter needs to go up, how many may go up, how many titles are listed


# ---------- 1. the last page ----------
def rows(log, start=0):
    with open(log, "rb") as f:
        f.seek(start)
        if start:
            f.readline()
        for raw in f:
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if isinstance(d, dict) and not d.get("isSidechain"):
                yield d


def last_page(log, tail=6_000_000):
    """The last answer in the agent's log, when it was given, and the last recorded input size (a proxy, never a guaranteed saving)."""
    page = dict(t=0.0, context=0, clock=60, model="")
    for d in rows(log, max(0, os.path.getsize(log) - tail)):
        m = d.get("message") or {}
        u = m.get("usage")
        if d.get("type") != "assistant" or not u or not d.get("timestamp") or m.get("model") == "<synthetic>":
            continue
        page["t"] = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        page["context"] = sum(
            u.get(k, 0) or 0
            for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        page["clock"] = 5 if (u.get("cache_creation") or {}).get("ephemeral_5m_input_tokens") else 60
        page["model"] = m.get("model", "")
    return page


# ---------- 2. the places ----------
def page_letters(url):
    """A web page as letters: one per paragraph."""
    if urlsplit(url).scheme != "https":
        raise ValueError("Use https for pages")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (doorman)"})
    with urllib.request.urlopen(req, timeout=8) as response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000 or response.status != 200 or urlsplit(response.url).scheme != "https":
            raise ValueError("Incomplete page")
        z = raw.decode("utf8", "replace")
    z = re.sub(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>", " ", z)
    z = re.sub(r"(?i)</(p|div|li|h\d|tr|section|article|td|a)>|<br\s*/?>", "\n", z)
    out, buf = [], ""
    for line in html.unescape(re.sub(r"(?s)<[^>]+>", " ", z)).split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if line and len(buf) + len(line) > 300:
            out.append(buf)
            buf = line
        elif line:
            buf = (buf + " " + line).strip()
    letters = [x for x in out + [buf] if x]
    if not letters:
        raise ValueError("No readable page content")
    return letters


def read_lines(path):
    """Local UTF-8 feed exported by the user. One item per line."""
    with Path(path).expanduser().open("rb") as f:
        raw = f.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Feed too large")
    return [x.strip() for x in raw.decode("utf-8-sig").splitlines() if x.strip()]


def places(config):
    """Only explicit sources from a user-owned config. No model-generated commands."""
    result = {}
    for kind, fetch in (("pages", page_letters), ("files", read_lines)):
        for name, target in config.get(kind, {}).items():
            if not re.fullmatch(r"[a-zA-Z0-9 _-]{1,32}", name) or name in result:
                raise ValueError("Invalid or duplicate source label")
            result[name] = lambda target=target, fetch=fetch: fetch(target)
    return result


# ---------- 3. read before? ----------
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
WORD = re.compile(rf"{MONTH}\.? \d{{1,2}}\b|\b\d{{1,2}} {MONTH}\b|[^\W\d_]+")


def runs(text):
    """All runs of four words as small numbers, and whether a date is in them.
    Counters are left out ("850 people joined" is no news), dates are kept (a moved deadline is)."""
    w = WORD.findall(re.sub(r"https?://\S+", " ", text.lower()))
    for i in range(max(1, len(w) - 3)):
        r = " ".join(w[i : i + 4])
        yield hashlib.blake2b(r.encode(), digest_size=12).hexdigest(), any(c.isdigit() for c in r)


class Book:
    """What the big agent has read and what the doorman has shown. Only the small numbers, never the text."""

    def __init__(self, path=None):
        self.seen, self.path = set(), path
        if path and os.path.exists(path):
            self.seen = set(json.loads(Path(path).read_text(encoding="utf8")))

    def learn(self, text):
        self.seen.update(h for h, _ in runs(text))

    def read_log(self, log):
        """Everything in the big agent's log: what its tools brought and what it answered."""
        for d in rows(log):
            c = (d.get("message") or {}).get("content")
            for x in c if isinstance(c, list) else []:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "text":
                    self.learn(x.get("text", ""))
                elif x.get("type") == "tool_result":
                    z = x.get("content")
                    self.learn(
                        z
                        if isinstance(z, str)
                        else " ".join(y.get("text", "") for y in z or [] if isinstance(y, dict))
                    )

    def knows(self, letter):
        r = list(runs(letter))
        return not any(dated and h not in self.seen for h, dated in r) and sum(
            h in self.seen for h, _ in r
        ) >= 0.6 * len(r)

    def save(self, shown):
        """Remember what was shown at the door (the log already remembers the rest)."""
        mine = Book(self.path)
        for s in shown:
            mine.learn(s)
        folder = Path(self.path).parent
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as f:
            json.dump(sorted(mine.seen), f)
        os.replace(f.name, self.path)


def machine_text(s):
    """Leftovers of tools and web pages: brackets, code, error lines. Never a letter."""
    z = re.sub(r"\s", "", s)
    return sum(c in '{}[]"\\<>=_;|' for c in z) > 0.09 * max(1, len(z)) and " | $" not in s


# ---------- 4. sort ----------
def sorter(about=ABOUT):
    """The one instruction the small model ever gets."""
    kinds = "\n".join(f"{k} = {name}: {what}" for k, (name, _, what) in KINDS.items())
    return (
        f"You are the doorman of a building and sort the post. {about}\nKinds of letters:\n{kinds}\n\nExamples:\n{EXAMPLES}\n\n"
        "Give every letter one kind. Answer with one line per letter: its number and its kind."
    )


def chat(rules, question, answers, grammar, usage):
    """One traced call to the small model. Returns its text and how sure it was of every token."""
    parsed = urlsplit(URL)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Model endpoint must be local")
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content": rules}, {"role": "user", "content": question}],
        "temperature": 0.0,
        "max_tokens": answers * 6 + 10,
        "logprobs": True,
        "top_logprobs": 20,
        "grammar": grammar,
        "cache_prompt": True,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    with sentry_sdk.start_span(
        name=f"chat {MODEL}",
        attributes={
            "sentry.op": "gen_ai.chat",
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": "llama.cpp",
            "gen_ai.request.model": MODEL,
            "gen_ai.agent.name": NAME,
            "gen_ai.input.messages": say(
                "user", f"[sort {answers} {'letter' if answers == 1 else 'letters'}]"
            ),
        },
    ) as s:
        req = urllib.request.Request(
            f"{URL}/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )

        class LocalOnly(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                raise ValueError("Model endpoint redirected")

        local = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly())
        with local.open(req, timeout=35) as response:
            d = json.load(response)
        u, c = d["usage"], d["choices"][0]
        usage["calls"] += 1
        usage["input"] += u["prompt_tokens"]
        usage["output"] += u["completion_tokens"]
        s.set_attributes(
            {
                "gen_ai.response.model": MODEL,
                "gen_ai.usage.input_tokens": u["prompt_tokens"],
                "gen_ai.usage.output_tokens": u["completion_tokens"],
                "gen_ai.usage.cache_read.input_tokens": (u.get("prompt_tokens_details") or {}).get(
                    "cached_tokens", 0
                ),
                "gen_ai.usage.total_tokens": u["prompt_tokens"] + u["completion_tokens"],
                "gen_ai.cost.total_tokens": 0.0,
                "gen_ai.output.messages": say(
                    "assistant", f"[{answers} category {'code' if answers == 1 else 'codes'}]"
                ),
            }
        )
        return c["message"]["content"], (c.get("logprobs") or {}).get("content") or []


def sort(rules, letters, usage, chunk=20):
    """One kind and one score per letter."""
    out = []
    for a in range(0, len(letters), chunk):
        part = letters[a : a + chunk]
        grammar = (
            "root ::= "
            + " ".join(f'"{n}: " k "\\n"' for n in range(1, len(part) + 1))
            + f"\nk ::= [{''.join(KINDS)}]"
        )
        pile = "\n".join(f"{n}: {re.sub(r'\s+', ' ', s)[:300]}" for n, s in enumerate(part, 1))
        text, sure = chat(rules, f"The pile:\n{pile}\n\nSort it.", len(part), grammar, usage)
        kinds = dict(re.findall(r"(\d+): ([A-Z])", text))
        if set(kinds) != {str(i) for i in range(1, len(part) + 1)} or any(
            k not in KINDS for k in kinds.values()
        ):
            raise ValueError("Incomplete sort")
        sure = [t for t in sure if t["token"].strip(" :\n") in KINDS]
        for n in range(1, len(part) + 1):
            k = kinds[str(n)]
            p = {k: 1.0}
            if len(sure) == len(part):
                p = {}
                for t in sure[n - 1]["top_logprobs"]:
                    c = t["token"].strip(" :\n")
                    if c in KINDS:
                        p[c] = p.get(c, 0) + math.exp(t["logprob"])
            if not p:
                p = {k: 1.0}
            out.append((k, sum(KINDS[c][1] * v for c, v in p.items()) / (sum(p.values()) or 1)))
    return out


# ---------- 5. hand over ----------
def hand_over(letters, sorted_):
    """(letters that go up, titles for the list), best first"""
    order = sorted(range(len(letters)), key=lambda n: -sorted_[n][1])
    up = [n for n in order if sorted_[n][1] >= UP][:TOP]
    return [(KINDS[sorted_[n][0]][0], letters[n]) for n in up], [
        (KINDS[sorted_[n][0]][0], letters[n]) for n in order if n not in up
    ]


# ---------- one question, one trace ----------
def trace(dsn, environment="at-the-door"):
    sentry_sdk.init(
        dsn=dsn or "",
        traces_sample_rate=1.0,
        environment=environment,
        release="doorman@2.1",
        server_name="laptop",
        default_integrations=False,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
    )


def say(role, text):
    return json.dumps([{"role": role, "parts": [{"type": "text", "content": text}]}])


def tool(name, fn, **about):
    """One traced tool call. A place that cannot be reached is an error in Sentry and is told to the person, never a silent "nothing new"."""
    a = {
        "sentry.op": "gen_ai.execute_tool",
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.tool.name": name,
        "gen_ai.agent.name": NAME,
        **about,
    }
    with sentry_sdk.start_span(name=f"execute_tool {name}", attributes=a) as s:
        try:
            r = fn()
            s.set_attributes({"letters": len(r) if isinstance(r, list) else 0, "tool.failed": 0})
            return r
        except Exception as e:
            s.status = "error"
            s.set_attributes({"error.type": type(e).__name__, "tool.failed": 1})
            return e


def check_sources(look, knows):
    """Return candidates plus explicit accounting for everything we skipped."""
    seen, known, skipped = 0, 0, 0
    closed, pile = [], {}
    for i, (name, fetch) in enumerate(look.items(), 1):
        got = tool("look", fetch, **{"source.index": i})
        if isinstance(got, Exception):
            closed.append(name)
            continue
        seen += len(got)
        for item in got:
            if not item.strip() or machine_text(item):
                skipped += 1
            elif knows(item):
                known += 1
            else:
                pile[item] = None
    return dict(
        seen=seen,
        known=known,
        skipped=skipped,
        closed=closed,
        pile=list(pile)[:60],
        overflow=max(0, len(pile) - 60),
    )


def excerpts(result):
    """The same 300-character view for every displayed candidate."""
    return result["up"] + result["rest"][:LIST]


def outcome(r):
    if r["partial"]:
        return "incomplete"
    if r["up"]:
        return "priority"
    return "review" if r["rest"] else "unchanged"


def at_the_door(question, page, look, knows, rules, conversation, done=None, **about):
    """One trace. Only the candidate count and the number of labels reach Sentry."""
    now = time.time()
    wait_min = max(0, (now - page["t"]) / 60) if page.get("t") else 0
    wait = (
        {"human.wait_minutes": round(wait_min, 2), "human.wait_bucket": bucket(wait_min)} if wait_min else {}
    )
    usage = dict(input=0, output=0, calls=0)
    with sentry_sdk.isolation_scope():
        # In SDK 3.1.0 these manual spans read from the current scope at end().
        # isolation_scope() forks both scopes and restores them on exit.
        sentry_sdk.get_current_scope().set_conversation_id(conversation)
        traces.new_trace()
        meta = {
            "answered.by": NAME,
            "memory.reread": 0,
            "memory.previous_input": page["context"],
            "gen_ai.conversation.id": conversation,
            **wait,
            **about,
        }
        with traces.start_span(
            "any news?",
            parent_span=None,
            start_timestamp=page["t"] if wait else now,
            attributes={"sentry.op": "turn", "turn.question": "any news?", **meta},
        ) as root:
            if wait:
                traces.start_span(
                    "time away",
                    parent_span=root,
                    active=False,
                    start_timestamp=page["t"],
                    attributes={"sentry.op": "human.wait", **wait},
                ).end(now)
            with traces.start_span(
                "invoke_agent doorman",
                attributes={
                    "sentry.op": "gen_ai.invoke_agent",
                    "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": NAME,
                    "gen_ai.input.messages": say("user", harmless(question)),
                    **meta,
                },
            ) as agent:
                r = check_sources(look, knows)
                failed = False
                try:
                    scores = sort(rules, r["pile"], usage)
                    up, rest = hand_over(r["pile"], scores)
                except Exception as exc:
                    # Keep the original evidence available even when the model is down.
                    failed = True
                    agent.set_attribute("sort.error", type(exc).__name__)
                    up, rest = [], [("unranked", item) for item in r["pile"]]
                omitted = max(0, len(rest) - LIST) + r["overflow"]
                r.update(
                    up=up,
                    rest=rest,
                    usage=usage,
                    omitted=omitted,
                    sources=len(look),
                    sort_failed=failed,
                    partial=bool(failed or r["closed"] or not look or omitted or r["skipped"]),
                    trace=root.trace_id,
                )
                r["status"] = outcome(r)
                r["seconds"] = time.time() - now
                notes = {
                    "check.outcome": r["status"],
                    "check.complete": not r["partial"],
                    "places.total": len(look),
                    "places.closed": len(r["closed"]),
                    "letters.seen": r["seen"],
                    "letters.new": len(r["pile"]),
                    "letters.up": len(up),
                    "letters.shown": len(excerpts(r)),
                    "letters.omitted": omitted,
                    "letters.unreadable": r["skipped"],
                    "letters.known": r["known"],
                    "model.calls": usage["calls"],
                    "answer.seconds": round(r["seconds"], 3),
                    "turn.value_usd": 0.0,
                }
                if r["partial"]:
                    agent.status = "error"
                    root.status = "error"
                failures = len(r["closed"])
                summary = (
                    f"{r['status']} | {len(up)} priority, {len(excerpts(r))} displayed, "
                    f"{failures} failed {'source' if failures == 1 else 'sources'}"
                )
                agent.set_attributes({"gen_ai.output.messages": say("assistant", summary), **notes})
                root.set_attributes({**notes, **(done(r) if done else {})})
    return r


def words(r):
    """The actual text shown to the user. Incomplete checks never say all clear."""
    lines = []
    if r["partial"]:
        lines.append("Check incomplete.")
        if not r["sources"]:
            lines.append("No sources configured.")
        if r["closed"]:
            lines.append("Could not check " + ", ".join(r["closed"]) + ".")
        if r["sort_failed"]:
            lines.append("Local sorter unavailable. Showing unranked items.")
        if r["skipped"]:
            lines.append(f"{r['skipped']} unreadable items skipped.")
        if r["omitted"]:
            lines.append(f"{r['omitted']} more items need review.")
    elif r["status"] == "unchanged":
        lines.append("No changes detected in the checked sources.")
    elif r["up"]:
        lines.append(f"{len(r['up'])} to read first.")
    else:
        lines.append("New items to review. None marked as priority.")
    for n, (label, item) in enumerate(excerpts(r), 1):
        if n == len(r["up"]) + 1:
            lines.append("Other items")
        excerpt = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", item[:WIDTH])
        lines.append(f"  {n}. [{label}] {excerpt}" + ("..." if len(item) > WIDTH else ""))
    lines.append(f"{r['seen']} items checked in {r['seconds']:.2f}s.")
    return "\n".join(lines)


def answer(question, log, config, page=None):
    page = page or last_page(log)
    cid = conversation_id(log)
    book = Book(os.path.join(HOME, cid + ".json"))
    book.read_log(log)
    r = at_the_door(question, page, places(config), book.knows, sorter(config.get("about", ABOUT)), cid)
    # Never mark an unshown item as read or silently discard a failed check.
    if not r["partial"]:
        book.save([x[:WIDTH] for _, x in excerpts(r)])
    return words(r) + '\nFor the main agent, ask "Check for news in depth."'
