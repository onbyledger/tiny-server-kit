import gzip
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

import book_recorder as B
import gaps as G
import on_time as T

BOOK = dict(T=1767225600000, bids=[["99.95", "10"], ["99.0", "10"], ["97.0", "1"]], asks=[["100.05", "10"], ["100.6", "5"]])


def test_book_summary():
    r = B.summarise("X", BOOK)
    assert r["mid"] == 100
    assert r["bids"] == {"10": 1000, "25": 1000, "50": 1000, "100": 1990, "200": 1990}
    assert r["asks"]["50"] == 1000 and r["asks"]["100"] is None  # the levels stop at 60 bp: unknown, not small
    assert B.summarise("X", dict(BOOK, bids=[])) is None


def test_recorder_survives_a_power_cut(tmp_path):
    rows = [dict(B.summarise("X", BOOK), t=BOOK["T"] + i * 30000) for i in range(4)]
    assert B.append(rows[:2], tmp_path) and B.append(rows[2:], tmp_path)
    f = tmp_path / "2026-01-01.jsonl.gz"
    assert B.read(f) == rows
    f.write_bytes(f.read_bytes()[:-12])
    assert B.read(f)[:2] == rows[:2]
    data, damaged = G.load(str(f), "t", "symbol")
    assert damaged and len(data["X"]) >= 2


def test_recorder_stops_before_the_disk_is_full(tmp_path):
    assert not B.append([B.summarise("X", BOOK)], tmp_path, free=10)
    assert not list(tmp_path.iterdir())


def test_a_slowdown_keeps_what_was_already_read(monkeypatch):
    def fetch(symbol):
        if symbol == "B":
            raise B.SlowDown(900)
        return BOOK, 0
    monkeypatch.setattr(B, "fetch", fetch)
    rows = []
    with pytest.raises(B.SlowDown):
        B.snapshot(["A", "B", "C"], rows)
    assert [r["symbol"] for r in rows] == ["A"]


def test_gaps():
    r = G.inspect([0, 30, 60, 60, 300, 330], 30)
    assert (r["holes"], r["longest"], r["longest_at"], r["duplicates"], r["disorder"]) == (1, 240, 60, 1, 0)
    assert r["coverage"] == pytest.approx(1 - 210 / 330)
    assert G.inspect([0, 60, 30], 30)["disorder"] == 1
    assert G.inspect([5], 30)["coverage"] == 1


def test_time_formats():
    t = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    assert all(G.seconds(x) == t for x in ("2026-01-01T00:00:00Z", "2026-01-01 00:00:00", t, t * 1e3, t * 1e6))


def test_gaps_command(tmp_path):
    f = tmp_path / "x.csv.gz"
    script = str(Path(G.__file__))
    f.write_bytes(gzip.compress(b"timestamp,coin\n0,A\n60,A\n120,A\n"))
    run = [sys.executable, script, str(f), "--time", "timestamp", "--group", "coin", "--every", "60"]
    assert subprocess.call(run) == 0
    f.write_bytes(gzip.compress(b"timestamp,coin\n0,A\n60,A\n900,A\n"))
    assert subprocess.call(run) == 1


def test_next_moment():
    now = datetime(2026, 1, 1, 14, 30, tzinfo=timezone.utc).timestamp()
    assert T.next_moment("14:30:01", timezone.utc, now) == now + 1
    assert T.next_moment("14:30:00", timezone.utc, now) == now + 86400


def test_daylight_saving():
    pytest.importorskip("zoneinfo")
    try:
        ny = T.zone("America/New_York")
    except Exception:
        pytest.skip("no time zone database on this machine")
    hour = lambda month: datetime.fromtimestamp(T.next_moment("16:00:00", ny, datetime(2026, month, 1, tzinfo=timezone.utc).timestamp()), timezone.utc).hour  # noqa: E731
    assert (hour(1), hour(7)) == (21, 20)


def test_wait_never_starts_early():
    now = [0.0]

    def sleep(s):
        now[0] += s
    assert 0 <= T.wait_until(100, lambda: now[0], sleep) < 0.001 and now[0] >= 100
