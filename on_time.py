"""Run a command at an exact moment. Cron starts jobs somewhere inside the minute; this waits for the instant.

    python3 on_time.py 14:30:00 -- python3 job.py                     next 14:30:00 UTC
    python3 on_time.py 16:00:00 --tz America/New_York -- python3 job.py   daylight saving handled (Python 3.9+)
    python3 on_time.py 14:30:00 --max-wait 600 -- python3 job.py      give up if it is more than 10 minutes away

Start it from cron a few minutes early. It prints how late the command really started.
"""
import argparse
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone


def zone(name):
    if name.upper() == "UTC":
        return timezone.utc
    from zoneinfo import ZoneInfo
    return ZoneInfo(name)


def next_moment(clock, tz, now):
    """Unix time of the next hh:mm:ss in tz, strictly after now (Unix time)."""
    h, m, s = (int(x) for x in clock.split(":"))
    today = datetime.fromtimestamp(now, tz).date()
    for days in range(3):
        d = today + timedelta(days=days)
        t = datetime(d.year, d.month, d.day, h, m, s, tzinfo=tz).timestamp()
        if t > now:
            return t


def wait_until(t, clock=time.time, sleep=time.sleep):
    """Sleep in shrinking steps, so that a clock adjusted while waiting is noticed. Returns the delay in seconds."""
    while True:
        left = t - clock()
        if left <= 0:
            return -left
        sleep(min(left, 30) if left > 60 else left / 2 if left > 0.02 else left)


def main():
    if "--" not in sys.argv:
        sys.exit(__doc__)
    cut = sys.argv.index("--")
    p = argparse.ArgumentParser()
    p.add_argument("clock")
    p.add_argument("--tz", default="UTC")
    p.add_argument("--max-wait", type=float, default=86400)
    a, command = p.parse_args(sys.argv[1:cut]), sys.argv[cut + 1:]
    t = next_moment(a.clock, zone(a.tz), time.time())
    if t - time.time() > a.max_wait:
        sys.exit("the next %s is more than %g seconds away" % (a.clock, a.max_wait))
    late = wait_until(t)
    print("starting %.1f ms late" % (late * 1000), flush=True)
    sys.exit(subprocess.call(command))


if __name__ == "__main__":
    main()
