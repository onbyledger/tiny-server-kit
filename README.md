# tiny-server-kit

[![tests](https://github.com/onbyledger/tiny-server-kit/actions/workflows/tests.yml/badge.svg)](https://github.com/onbyledger/tiny-server-kit/actions/workflows/tests.yml)

Three small tools for collecting market data on a cheap server, and [the rules we follow](SMALL_SERVER_RULES.md) to keep one with 1 GB of memory alive.

Each tool is a single file. Copy the one you need.

Python 3.8 or newer, nothing else to install. No API keys, no orders.

| File | What it does |
|---|---|
| `book_recorder.py` | Records how much money is waiting in the order book of Binance futures |
| `gaps.py` | Tells you where a recording has holes, duplicates or rows out of order |
| `on_time.py` | Runs a command at an exact second, in any time zone |

## Record the order book

```
python3 book_recorder.py BTCUSDT ETHUSDT
```

This writes one compressed file per day. On the most traded coins the levels the exchange sends stop before 1% from the price: the wider bands are then `null`, never a number that is too small. It slows down when the exchange asks, stops writing before the disk is full, and loses at most a few minutes if the server dies.

Order book history is hard to find for free. If you might need it one day, start recording now.

## Check what you recorded

```
python3 gaps.py data/2026-01-31.jsonl.gz --every 30
```

It works on any `.csv` or `.jsonl` file with a time column. It exits with an error when something is wrong, so a scheduled job can warn you.

## Run something at the exact second

```
python3 on_time.py 16:00:00 --tz America/New_York -- python3 job.py
```

Cron can start a job a second or more late, and it does not follow another country's daylight saving time. Start this a few minutes early and it waits for the instant. `--tz` needs Python 3.9 or newer (on Windows, also `pip install tzdata`).

## Keep it running

Two crontab lines that cover most problems on a small server:

```
* * * * *    cd ~/kit && flock -n /tmp/book.lock python3 book_recorder.py BTCUSDT >> book.log 2>&1
5 0 * * *    cd ~/kit && python3 gaps.py data/$(date -u -d yesterday +\%F).jsonl.gz --every 30 >> gaps.log 2>&1
```

- `flock -n` allows one copy only. Cron tries every minute, so a crashed recorder restarts by itself.
- In a crontab, `%` must be written `\%`.
- For jobs that should end, put `timeout 20m` in front, so a stuck one does not stay forever.
- More in [Rules for small servers](SMALL_SERVER_RULES.md).

## Tests

```
pip install pytest
pytest
```

*Related: [sealed-ledger](https://github.com/onbyledger/sealed-ledger), a track record built on a server like this one · [backtest-lie-detector](https://github.com/onbyledger/backtest-lie-detector)*
