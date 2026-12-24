"""Find the holes in a recording before they find you.

    python3 gaps.py data/2026-01-31.jsonl.gz --every 30            one line per symbol
    python3 gaps.py trades.csv --time timestamp --group coin --every 60

Reads .csv and .jsonl, plain or gzipped. Times in seconds, milliseconds, microseconds or ISO 8601 (UTC if no zone is given).
Exits with 1 if anything is wrong, so a cron job can warn you.
"""
import argparse
import csv
import gzip
import json
import sys
from datetime import datetime, timezone


def seconds(value):
    try:
        x = float(value)
    except ValueError:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    while x > 1e11:  # milliseconds, microseconds, nanoseconds
        x /= 1000
    return x


def load(path, time_field, group_field):
    """({group: [times]}, True if the file ends with a damaged block)"""
    out, opener = {}, gzip.open if path.endswith(".gz") else open
    damaged = False
    with opener(path, "rt", encoding="utf-8") as f:
        try:
            for row in csv.DictReader(f) if ".csv" in path else (json.loads(x) for x in f if x.strip()):
                out.setdefault(str(row.get(group_field, "all")), []).append(seconds(row[time_field]))
        except (EOFError, OSError, json.JSONDecodeError):
            damaged = True
    return out, damaged


def inspect(times, every, tolerance=2.0):
    """Holes are pauses longer than tolerance * every. Coverage is the share of the period that is not inside a hole."""
    disorder = sum(b < a for a, b in zip(times, times[1:]))
    t = sorted(times)
    steps = [(b - a, a) for a, b in zip(t, t[1:])]
    holes = [(d, a) for d, a in steps if d > every * tolerance]
    span = t[-1] - t[0]
    return dict(rows=len(t), holes=len(holes), longest=max(holes)[0] if holes else 0.0, longest_at=max(holes)[1] if holes else None,
                coverage=1 - sum(d - every for d, _ in holes) / span if span else 1.0,
                duplicates=sum(d == 0 for d, _ in steps), disorder=disorder)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--every", type=float, required=True, help="expected seconds between two rows")
    p.add_argument("--time", default="t")
    p.add_argument("--group", default="symbol")
    a = p.parse_args()
    data, damaged = load(a.file, a.time, a.group)
    bad = damaged or not data
    if damaged:
        print("the end of the file is damaged: only the rows before it were read")
    if not data:
        print("no rows")
    for name, times in sorted(data.items()):
        r = inspect(times, a.every)
        bad = bad or bool(r["holes"] or r["duplicates"] or r["disorder"])
        where = " (from %s UTC)" % datetime.fromtimestamp(r["longest_at"], timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if r["holes"] else ""
        print("%-12s %7d rows  coverage %6.2f%%  %d holes, longest %.0f s%s  %d duplicates  %d out of order"
              % (name, r["rows"], r["coverage"] * 100, r["holes"], r["longest"], where, r["duplicates"], r["disorder"]))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
