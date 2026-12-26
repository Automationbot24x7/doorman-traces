"""Visibility proxy used for the replay. The examples and tests are fictional.

Private text, per-case expressions and full outputs are deliberately absent
from the repository. Only labels and timings are in docs/data/replay.json.
"""

import re


def grade(pattern, priority, rest, first_width=300, list_width=300, limit=12, error=False):
    """A None pattern means an expected quiet case. Only score visible text."""
    if error:
        return "error"
    if pattern is None:
        return "flagged" if priority else "quiet"
    key = re.compile(pattern, re.IGNORECASE)
    if any(key.search(z[:first_width]) for z in priority):
        return "top"
    if any(key.search(z[:list_width]) for z in rest[:limit]):
        return "listed"
    return "miss"


def compare(pattern, first, raw, priority, rest):
    """Return the four scores, keeping the ordering fixed across width changes.

    first is the list of first-agent lines marked new ([] or [line]), or
    None on failure. raw is the unique candidate list in source order.
    priority and rest are the sorted lists before display truncation.
    """
    return {
        "first": grade(pattern, first or [], [], first_width=None, error=first is None),
        "source": "unranked" if pattern is None else grade(pattern, [], raw, limit=15),
        "ranked": grade(pattern, priority, rest, first_width=260, list_width=70),
        "expanded": grade(pattern, priority, rest),
    }


if __name__ == "__main__":
    story = (
        "The Lantern Jam organisers have just posted the final list on the event page. You are shortlisted."
    )
    print(compare("shortlisted", [], [story], [], [story]))
