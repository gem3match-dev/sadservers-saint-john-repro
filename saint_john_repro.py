#!/usr/bin/env python3
"""Reproduce the SadServers "Saint John" scenario locally.

The scenario: a program appends to /var/log/bad.log continuously and fills the disk.
It is no longer needed. Find it, stop it, do not delete the log file. Success is
measured the way SadServers measures it: the file's size stops changing.

    python3 saint_john_repro.py            # correct fix, with verification
    python3 saint_john_repro.py --naive    # kill the writer only; watch it come back

Why this exists: the real scenario runs on a VM whose terminal could not be typed into
from the machine I had. Same commands, same reasoning, checkable output.

The interesting part is not "kill the process". It is that killing the process that is
writing produces a passing check and a broken machine, because a supervisor restarts it.
"""

import os
import platform
import signal
import subprocess
import sys
import tempfile
import time

BASE = tempfile.mkdtemp(prefix="saintjohn_")
LOG = os.path.join(BASE, "bad.log")
WRITER = os.path.join(BASE, "writer.py")
SUP = os.path.join(BASE, "supervisor.py")
PY = sys.executable
NAIVE = "--naive" in sys.argv

WRITER_SRC = """import sys, time
path = sys.argv[1]
with open(path, "a", buffering=1) as fh:
    n = 0
    while True:
        n += 1
        fh.write("heartbeat %d %s\\n" % (n, time.strftime("%H:%M:%S")))
        time.sleep(0.4)
"""

SUP_SRC = """import subprocess, sys, time
py, w, log = sys.argv[1], sys.argv[2], sys.argv[3]
while True:
    subprocess.call([py, w, log])
    time.sleep(2)          # the supervisor: this is what defeats a naive kill
"""


def say(title):
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def size():
    return os.path.getsize(LOG) if os.path.exists(LOG) else 0


def writers():
    """PIDs whose command line mentions writer.py - portable, no lsof needed."""
    out = []
    if platform.system() == "Windows":
        cmd = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
               "Where-Object { $_.CommandLine -like '*writer.py*' } | "
               "ForEach-Object { $_.ProcessId }")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True)
        out = [l.strip() for l in r.stdout.split() if l.strip().isdigit()]
    else:
        # on Linux, walk /proc: the cheapest portable answer without lsof
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open("/proc/%s/cmdline" % pid, "rb") as fh:
                    if b"writer.py" in fh.read():
                        out.append(pid)
            except OSError:
                continue
    return out


def kill(pid):
    try:
        if platform.system() == "Windows":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                           capture_output=True)
        else:
            os.kill(int(pid), signal.SIGTERM)
        return True
    except Exception:
        return False


with open(WRITER, "w") as f:
    f.write(WRITER_SRC)
with open(SUP, "w") as f:
    f.write(SUP_SRC)

say("setup")
sup = subprocess.Popen([PY, SUP, PY, WRITER, LOG],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("  log     : %s" % LOG)
print("  supervisor pid: %d  (restarts the writer every 2 s)" % sup.pid)
time.sleep(5)

say("1. is it really growing")
a, b = size(), (time.sleep(3) or size())
print("  %d -> %d bytes   growing=%s" % (a, b, b > a))

say("2. who is writing")
found = writers()
print("  writers: %s" % (found or "none"))
print("  (identified by command line, on %s)" % platform.system())

say("3. the trap")
if NAIVE:
    if found:
        kill(found[0])
        print("  killed writer %s while the supervisor still ran" % found[0])
        time.sleep(4)
        again = writers()
        print("  writers now: %s  <- respawned" % again)
    print()
    print("  Killing the writer alone is not a fix. A checker that samples the file")
    print("  size immediately after the kill would report success.")
else:
    print("  Skipping the naive kill (run with --naive to see it). The point:")
    print("  killing the writer alone leaves the supervisor to restart it in ~2 s,")
    print("  so the size check passes briefly and then fails.")

say("4. stop it properly: supervisor first, then writers")
try:
    sup.terminate()
    sup.wait(timeout=6)
    print("  supervisor stopped")
except Exception as e:
    print("  supervisor stop: %s" % e)
for pid in writers():
    print("  killed writer %s" % pid if kill(pid) else "  could not kill %s" % pid)

say("5. verify the way the scenario does")
time.sleep(2)
x = size()
time.sleep(6)
y = size()
print("  %d -> %d bytes over 6 s, file exists=%s" % (x, y, os.path.exists(LOG)))
print()
print("  PASS" if x == y and os.path.exists(LOG)
      else "  FAIL - %s" % ("still growing" if y > x else "file gone"))
