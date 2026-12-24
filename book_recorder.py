"""Record how much money is waiting in the order book, day after day. Binance futures, public data, no key, no orders.

    python3 book_recorder.py BTCUSDT ETHUSDT            one snapshot every 30 seconds, forever
    python3 book_recorder.py BTCUSDT --every 60 --out data

One gzip file per UTC day, one JSON row per symbol and snapshot:
    {"t": exchange time in ms, "symbol": ..., "mid": ..., "bids": {"10": usd, ...}, "asks": {...}}
"10" means the dollars resting within 10 basis points (0.10%) of the mid price. A band that the 1000 levels
sent by the exchange do not reach is null, not a number that is too small.
"""
import argparse
import gzip
import json
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://fapi.binance.com/fapi/v1/depth?limit=1000&symbol="
BANDS = (10, 25, 50, 100, 200)
MAX_WEIGHT = 1500            # the exchange allows 2400 per minute: stay well below
MIN_FREE_DISK = 2 * 1024 ** 3


class SlowDown(Exception):
    """The exchange asked us to wait."""

    def __init__(self, seconds):
        super().__init__("waiting %d seconds" % seconds)
        self.seconds = seconds


def side(levels, mid):
    """Dollars within each band, or None where the levels end before the band does."""
    points = [(abs(float(p) / mid - 1) * 1e4, float(p) * float(q)) for p, q in levels]
    reach = points[-1][0]
    return {str(b): round(sum(usd for bp, usd in points if bp <= b + 1e-6)) if reach >= b else None for b in BANDS}


def summarise(symbol, book):
    if not book.get("bids") or not book.get("asks"):
        return None
    mid = (float(book["bids"][0][0]) + float(book["asks"][0][0])) / 2
    return dict(t=book["T"], symbol=symbol, mid=float("%.10g" % mid), bids=side(book["bids"], mid), asks=side(book["asks"], mid))


def fetch(symbol):
    """(book, request weight used in the last minute)"""
    try:
        with urllib.request.urlopen(URL + symbol, timeout=10) as r:
            return json.loads(r.read().decode()), int(r.headers.get("X-MBX-USED-WEIGHT-1M") or 0)
    except urllib.error.HTTPError as e:
        if e.code in (418, 429):
            raise SlowDown(max(900, int(e.headers.get("Retry-After") or 0)))
        raise


def append(rows, folder, free=None):
    """Each write is a complete gzip block, so a power cut can only damage the last one. False if the disk is almost full."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if (shutil.disk_usage(str(folder)).free if free is None else free) < MIN_FREE_DISK:
        return False
    by_day = {}
    for r in rows:
        by_day.setdefault(time.strftime("%Y-%m-%d", time.gmtime(r["t"] / 1000)), []).append(r)
    for day, group in by_day.items():
        with open(str(folder / (day + ".jsonl.gz")), "ab") as f:
            f.write(gzip.compress("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in group).encode()))
    return True


def read(path):
    """All the complete rows of a day, even if the last block is damaged."""
    rows = []
    try:
        with gzip.open(str(path), "rt") as f:
            for line in f:
                rows.append(json.loads(line))
    except (EOFError, OSError, ValueError):
        pass
    return rows


def say(*what):
    print(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), *what, flush=True)


def snapshot(symbols, rows):
    """Adds to rows as it goes: a slowdown halfway does not lose what was already read."""
    for s in symbols:
        try:
            book, weight = fetch(s)
            row = summarise(s, book)
            if row:
                rows.append(row)
            if weight > MAX_WEIGHT:
                return say("close to the rate limit: skipping the rest of this snapshot")
        except SlowDown:
            raise
        except Exception as e:  # one bad symbol must not stop the others
            say(s, type(e).__name__, e)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("symbols", nargs="+")
    p.add_argument("--every", type=int, default=30)
    p.add_argument("--out", default="data")
    a = p.parse_args()
    rows, last_write = [], time.time()
    say("recording", *a.symbols)
    try:
        while True:
            time.sleep(a.every - time.time() % a.every)
            wait = 0
            try:
                snapshot(a.symbols, rows)
            except SlowDown as e:
                say(e)
                wait = e.seconds
            if rows and (wait or time.time() - last_write > 300):
                if not append(rows, a.out):
                    say("disk almost full: not writing")
                rows, last_write = [], time.time()
            time.sleep(wait)
    except KeyboardInterrupt:
        pass
    finally:
        if rows:
            append(rows, a.out)


if __name__ == "__main__":
    main()
