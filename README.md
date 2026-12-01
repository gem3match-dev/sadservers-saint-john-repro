# Saint John, reproduced locally

SadServers runs a scenario called **"Saint John": what is writing to this log file?** — something
appends to a log continuously, filling the disk, and the task is to find the writer and stop it
without deleting the file. Success is measured by one thing: the file's size stops changing.

I started it on their platform. The VM came up and the terminal opened, but the terminal is an
xterm.js canvas and I could not type into it with the tooling I had. So I did not solve it.

This repo is the same problem rebuilt locally, including the part where my first attempt failed.

## What the trap is

Killing the process that is writing the file produces a **passing check and a broken machine**,
because a supervisor restarts it:

```
kill the writer while its supervisor is alive
-> respawned in under four seconds
-> a checker that samples the file size right after the kill reports success
-> the disk fills again minutes later
```

That is not a hypothetical. My first run failed exactly there: the handle lookup used a tool that
returned nothing, so the kill loop had no target, the supervisor stopped, the writer kept writing, and
the verification said `still growing`. The second run passed by stopping the supervisor first.

## Run it

```
python3 saint_john_repro.py            # the fix, with verification
python3 saint_john_repro.py --naive    # kill the writer only, and watch it come back
```

No dependencies. It writes its own writer and supervisor into a temp directory, so nothing on your
machine is touched. On Linux it walks `/proc` to find the writer; on Windows it uses PowerShell.
Either way the output names which it used.

A passing run looks like:

```
1. is it really growing     290 -> 451 bytes   growing=True
2. who is writing           ['2312', '14848']
4. stop it properly         supervisor stopped, killed writer 14848
5. verify                   497 -> 497 bytes over 6 s, file exists=True
                            PASS
```

## Why this shape rather than the real scenario

Same commands, same reasoning, and the output can be published — a solved SadServers scenario cannot
be written up publicly without their permission, and this can.

## What this does not show

- Not a solved SadServers VM. It is a local reproduction of the same failure mode.
- Not a survey of supervision mechanisms. It covers the one that defeats a naive kill; systemd unit
  restarts, cron `@reboot`, and a container `restart: always` behave the same way and are not
  exercised here.
- The 2-second respawn interval is arbitrary, chosen to be fast enough to see in a short run.

## Why it might matter to someone building agent evaluation

An agent asked to fix that machine will kill the process it can see and report success. The report
will be true — the process did die — and the system will still be broken. Catching that needs a
checker that samples over time rather than once, and a record of the failure rather than a summary of
the fix.

---

Written by Chengjiao Long — longjiao1986@vip.qq.com
