"""Re-run one book trial. Dry run by default.

A live trial sends the supplied text to the authenticated Claude Code CLI
twice in one session (an opening request and a follow-up). This uses your
account quota and may incur charges. Use only text you can send to the model.
"""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path


def value(usage):
    """Haiku 5.5 list value at the experiment's rates."""
    c = usage.get("cache_creation") or {}
    a = usage.get("input_tokens", 0)
    b = usage.get("cache_read_input_tokens", 0)
    m5 = c.get("ephemeral_5m_input_tokens", 0)
    h1 = c.get("ephemeral_1h_input_tokens", 0)
    out = usage.get("output_tokens", 0)
    if m5 + h1 != usage.get("cache_creation_input_tokens", 0):
        raise ValueError("Missing write duration breakdown")
    multiple = 5 if a + b + m5 + h1 > 100_000 else 1
    return round((a * 0.1 + b * 0.01 + m5 * 0.125 + h1 * 0.2 + out * 0.5) * multiple / 1e6, 6)


def invoke(exe, prompt, options, clock, folder):
    started = time.time()
    result = subprocess.run(
        [exe, "-p", "--output-format", "json", *options],
        input=prompt,
        text=True,
        encoding="utf8",
        cwd=folder,
        env={**os.environ, "CLAUDE_CODE_PROMPT_CACHE_TTL": clock},
        capture_output=True,
        timeout=180,
        check=False,
    )
    end = time.time()
    if result.returncode:
        raise RuntimeError("CLI run failed. Check your account, quota and supported flags.")
    d = json.loads(result.stdout)
    if d.get("is_error") or not d.get("usage") or not d.get("duration_api_ms"):
        raise RuntimeError("No usable usage data in CLI result")
    models = list(d.get("modelUsage") or {})
    if not any(m.startswith("claude-haiku-5-5") for m in models):
        raise RuntimeError("Expected Haiku 5.5. A different model needs its own test and prices.")
    u = d["usage"]
    ms = d["duration_api_ms"]
    # Keep the projection numeric. No model text goes to the output file.
    return dict(
        asked=started,
        start=max(started, end - ms / 1000),
        end=end,
        api_ms=ms,
        new=u.get("input_tokens", 0),
        read=u.get("cache_read_input_tokens", 0),
        wrote=u.get("cache_creation_input_tokens", 0),
        out=u.get("output_tokens", 0),
        usd=value(u),
        err="",
        durations=u.get("cache_creation") or {},
    )


def one(exe, text, clock, minutes, folder):
    session = str(uuid.uuid4())
    rules = (
        f"Conversation {session}. You keep a book in mind for the person. "
        "When asked for news, say in one short sentence whether anything changed since the last message."
    )
    args = [
        "--model",
        "haiku",
        "--system-prompt",
        rules,
        "--tools",
        "",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--setting-sources",
        "",
    ]
    a = invoke(
        exe,
        "Here is the book.\n\n" + text + "\n\nKeep it in mind. Reply with the single word: ready.",
        args + ["--session-id", session],
        clock,
        folder,
    )
    if not a["durations"].get(f"ephemeral_{clock}_input_tokens"):
        raise RuntimeError("Requested cache setting not observed. Stopping before follow-up.")
    time.sleep(max(0, a["end"] + 60 * minutes - time.time()))
    b = invoke(exe, "any news?", args + ["--resume", session], clock, folder)
    b["wait"] = round((b["start"] - a["end"]) / 60, 2)
    return dict(id=session[:8], clock=clock, plan=minutes, open=a, late=b)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("text", type=Path, help="Your UTF-8 input file")
    ap.add_argument("--ttl", choices=["5m", "1h"], required=True)
    ap.add_argument("--minutes", type=float, required=True, help="Decimal minutes")
    ap.add_argument("--out", type=Path, default=Path("trials.jsonl"))
    ap.add_argument("--live", action="store_true", help="Actually use your account and send the text")
    a = ap.parse_args()
    if not 0 < a.minutes <= 180:
        ap.error("Use a wait between 0 and 180 minutes")
    if a.text.resolve() == a.out.resolve():
        ap.error("Choose a separate log file")
    text = a.text.read_text(encoding="utf8")
    if not text.strip():
        ap.error("Provide a non-empty text file")
    print(f"One conversation, {len(text):,} characters, {a.ttl} cache, {a.minutes:.2f} minute wait.")
    if not a.live:
        print("Dry run. No requests made. --live uses your quota and may incur charges.")
        return
    exe = shutil.which("claude")
    if not exe:
        ap.error("Install and authenticate the CLI first")
    with tempfile.TemporaryDirectory() as folder:
        row = one(exe, text, a.ttl, a.minutes, folder)
    with a.out.open("a", encoding="utf8") as stream:
        stream.write(json.dumps(row) + "\n")
    print(f"Follow-up: {row['late']['read']:,} cache reads, {row['late']['wrote']:,} writes.")


if __name__ == "__main__":
    main()
