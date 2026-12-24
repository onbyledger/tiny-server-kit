# Rules for small servers

What we learned running dozens of scheduled jobs on a free server with 2 slow CPUs and 1 GB of memory. The numbers come from that machine. Yours will differ, but the order of the problems is probably the same.

## 1. Memory runs out first

Not the disk, and usually not the CPU. When our server felt slow, the processor was almost idle and the disk was 23% full. It had 1 GB of memory and no swap.

- **Look before you add anything.** Run `free -m` and read the `available` column, not `free`.
- **Add swap.** It will not make things fast, but one bad moment no longer kills your programs.

```
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-swap.conf && sudo sysctl --system
```

## 2. Read files one line at a time

The same sum over the same 7 MB file of 100,000 rows:

| | Memory | Time |
|---|---|---|
| `rows = [json.loads(x) for x in f]`, then sum | 66 MB | 8.8 s |
| `sum(json.loads(x)["price"] for x in f)` | 10 MB | 6.1 s |

An empty Python program already takes 9 MB, so the second version costs almost nothing. The first one took nine times the size of the file.

## 3. Do the heavy work somewhere else

The server collects. Your computer analyses. Our server does not even have pandas installed: the recorders use only the standard library.

Keep on the server only what must run while your computer is off.

## 4. Scheduled job or permanent program?

| Use cron when | Use a permanent program when |
|---|---|
| it runs every few minutes or less often | it must react within seconds |
| it can start from zero each time | it keeps a connection open |

Starting an empty Python took 0.4 seconds on our busy server. Every minute is fine. Every second is not.

We had a program that checked for messages every two minutes from cron, so replies took up to two minutes. As a permanent program that waits for messages, it answers in less than a second.

For permanent programs, let systemd restart them and cap their memory:

```
[Service]
ExecStart=/usr/bin/python3 -u /home/you/job.py
Restart=always
RestartSec=20
MemoryMax=150M
```

## 5. One copy, with a time limit

```
*/10 * * * * flock -n /tmp/job.lock timeout 5m python3 /home/you/job.py >> /home/you/job.log 2>&1
```

- `flock -n`: if the last run is still going, this one gives up. Without it, slow jobs pile up until the server dies.
- `timeout 5m`: a stuck job ends by itself.
- `>> job.log 2>&1`: errors go where you can read them.

## 6. Do not start everything at minute zero

Everybody writes `0 * * * *`, so all the jobs wake up together. Spread them: minute 7, 19, 42.

If one job must be punctual, start it a few minutes early and let it wait ([on_time.py](on_time.py)). Then give it priority over the others:

```
sudo renice -n -10 -p <process id>
```

One of our jobs was up to 3 seconds late at the start of the minute. Starting early, with a higher priority, it was never more than 0.014 seconds late in our test.

## 7. Count threads, not only memory

One night our server refused to start any program. Memory was fine. Two programs were losing one thread at every reconnection, and after weeks they had about 800 each. The limit for the user was 3,452.

```
ps -eo nlwp,rss,etime,args --sort=-nlwp | head     # threads, memory in KB, age, program
grep "can't fork" /var/log/syslog
```

If a number only ever goes up, it is a leak. When you close a connection, make sure the thread that was feeding it ends too.

## 8. Alive does not mean working

A program can stay open for days on a connection that sends nothing. Remember when the last message arrived, and exit if it was too long ago. The restart will fix it.

```python
if time.time() - last_message > 180:
    os._exit(1)      # systemd or cron starts a fresh one
```

## 9. Write less, and write safely

- **Write in blocks**, every few minutes, not at every row.
- **Compress** as you go. Text shrinks a lot.
- **Append** to one file per day. If something breaks, you lose a piece and not the whole history.
- **Replace state files in one move**, so a crash never leaves half a file:

```python
with open("state.tmp", "w") as f:
    json.dump(state, f)
os.replace("state.tmp", "state.json")
```

- **Stop before the disk is full.** Check `shutil.disk_usage` and keep 2 GB free.
- **Limit the system logs.** Ours had grown to 912 MB. Set `SystemMaxUse=150M` in `/etc/systemd/journald.conf`, then `sudo systemctl restart systemd-journald`.

## 10. Before you touch anything

```
crontab -l > crontab_backup_$(date +%F).txt
```

- Save a copy of the file you are about to change. Compare after: only your lines should differ.
- Set the server clock to UTC. Daylight saving will bite you twice a year otherwise.
- Do not test a recorder by running it on the real data folder.

## If you read only one line

Measure memory, read line by line, one copy at a time, always with a time limit.
