"""Optional UserPromptSubmit hook. Handles only exact, short status questions.

Keep the config in your own home directory, outside a cloned repository.
Ask "Check for news in depth" to pass through. Emits no block on local errors.
"""

import json
import os
import re
import sys
import time
from pathlib import Path

STATUS = re.compile(
    r"(?:hi |hey |so |ok )?(?:any news|news|any updates?|updates?|any results|"
    r"any winners(?: yet)?|anything new|what's new)[?!. ]*",
    re.I,
)


def eligible(text, page, minimum=50_000, now=None):
    now = time.time() if now is None else now
    return (
        len(text) <= 45
        and bool(STATUS.fullmatch(text))
        and page["t"] > 0
        and page["context"] >= minimum
        and now - page["t"] >= page["clock"] * 60
    )


def main():
    data = json.load(sys.stdin)
    text = " ".join((data.get("prompt") or "").split())
    log = data.get("transcript_path")
    if not log or not STATUS.fullmatch(text) or len(text) > 45 or not Path(log).is_file():
        return
    folder = Path(os.environ.get("DOORMAN_HOME", "~/.doorman")).expanduser()
    config_path = folder / "config.json"
    if not config_path.is_file():
        return
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    # Only registered working folders. Never pick a config from the current project.
    if not data.get("cwd") or Path(data["cwd"]).resolve() not in {
        Path(p).expanduser().resolve() for p in config.get("projects", [])
    }:
        return
    import doorman

    page = doorman.last_page(log)
    if not eligible(text, page, config.get("min_tokens", 50_000)):
        return
    if not doorman.places(config):
        return
    doorman.trace(os.environ.get("SENTRY_DSN"))
    try:
        reason = doorman.answer(text, log, config, page=page)
    finally:
        doorman.sentry_sdk.flush(5)
    print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Doorman unavailable ({type(exc).__name__}). Passing through.", file=sys.stderr)
        sys.exit(1)
