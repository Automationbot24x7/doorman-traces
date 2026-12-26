"""Recompute the public numbers. Standard library only, no API key or network."""

from collections import Counter
from json import loads
from pathlib import Path
from statistics import mean, median

DATA = Path(__file__).resolve().parents[1] / "docs" / "data"


def read(name):
    return loads((DATA / f"{name}.json").read_text(encoding="utf8"))


def check(condition, label):
    if not condition:
        raise ValueError(label)


def book():
    rows = read("timings")
    check(len(rows) == 80, "Unexpected number of trials")
    check(Counter(r["round"] for r in rows) == {1: 54, 2: 26}, "Unexpected rounds")
    for ttl, expected in [(60, (22, 28, 60.13, 60.18)), (5, (14, 16, 5.14, 5.17))]:
        group = [r for r in rows if r["ttl"] == ttl]
        warm = [r for r in group if r["read"] > 0]
        cold = [r for r in group if r["read"] == 0]
        check(all(r["read"] > r["write"] + r["fresh"] for r in warm), "Ambiguous warm state")
        observed = len(warm), len(cold), max(r["wait"] for r in warm), min(r["wait"] for r in cold)
        check(observed == expected, "Timing boundary changed")
        print(f"{ttl:2} min setting: {len(warm)} warm, {len(cold)} cold")
        for label, part in [("warm", warm), ("cold", cold)]:
            print(
                f"  {label} medians: {median(r['write'] for r in part):,} writes, "
                f"{median(r['ms'] for r in part):,} ms API time"
            )
        print("  Last warm and first cold (estimated min):", *observed[2:])
    for plan, expected in [(60.10, 34), (60.15, 53744)]:
        pair = [r for r in rows if r["ttl"] == 60 and r["planned"] == plan]
        values = [r["write"] for r in pair]
        check(len(pair) == 2 and mean(values) == expected, "Unexpected pair")
        print(f"  {plan:.2f} planned min: {values} -> {mean(values):,} writes")


def replay():
    # Only the scored categories are public. Re-grading the strings would need
    # private excerpts, the original snapshots and the per-case match rules.
    rows = read("replay")
    check(len(rows) == len({r["case"] for r in rows}) == 83, "Unexpected case count")
    check(Counter(r["split"] for r in rows) == {"practice": 59, "fresh": 24}, "Split changed")
    update = [r for r in rows if r["truth"] == "update"]
    quiet = [r for r in rows if r["truth"] == "quiet"]
    check((len(update), len(quiet)) == (60, 23), "Unexpected labels")
    print("Visible update clues across 60 update cases")
    for method, expected in [("first", 11), ("source", 51), ("ranked", 52), ("expanded", 59)]:
        scores = Counter(r[method] for r in update)
        check(scores["top"] + scores["listed"] == expected, method + " total")
        print(f"  {method}: {expected}/60, {dict(scores)}")
    for method in ("first", "expanded"):
        grades = Counter(r[method] for r in quiet)
        print(f"  {method}, on 23 quiet cases: {dict(grades)}")
    check(sum(r["expanded"] == "flagged" for r in quiet) == 15, "Quiet cases")
    print(
        "Median replay seconds (first agent, sorter):",
        *(median(r[k] for r in rows) for k in ("firstSeconds", "sortSeconds")),
    )
    other = [r for r in update if r["split"] == "fresh"]
    check(
        len(other) == 16
        and all(r["source"] == "listed" and r["expanded"] in ("top", "listed") for r in other),
        "Other cases",
    )
    print("  Outside development, both source order and wider excerpts have 16/16 visible clues.")


def session():
    rows = read("session")
    turns = [r for r in rows if r["kind"] == "result"]
    check([r["status"] for r in turns] == ["priority", "unchanged", "incomplete", "priority"], "Outcomes")
    check(len({r["trace"] for r in turns}) == 4, "Trace count")
    check(sum(r["kind"] == "tool" for r in rows) == 8, "Tool count")
    check(sum(bool(r.get("failed")) for r in rows) == 1, "Failed tool count")
    check([r["usage"]["calls"] for r in turns] == [1, 0, 0, 1], "Model calls")
    amounts = [r["usage"]["input"] + r["usage"]["output"] for r in turns]
    check(amounts == [568, 0, 0, 542], "Token reconciliation")
    print(f"Recorded demo: 4 traces, 8 tools, 2 model calls, {sum(amounts):,} tokens")
    for r, amount in zip(turns, amounts, strict=True):
        print(f"  {r['mode']:9} {r['elapsed']:.3f}s {amount:3} tokens {r['trace']}")


if __name__ == "__main__":
    book()
    replay()
    session()
