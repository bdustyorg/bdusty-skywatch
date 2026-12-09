#!/usr/bin/python3
"""978 MHz UAT logger: RTL-SDR Blog V4 -> dump978 -> timestamped daily gzip files.

Runs   rtl_sdr -d SERIAL -f 978000000 -s 2083334 -g GAIN - | dump978
and writes each decoded frame as one line:

    <unix time, ms precision> <dump978 frame>      e.g.  1795760124.312 -00a66ef1...;rs=2;

to  OUTDIR/uat-YYYY-MM-DD.txt.gz  (local date, like the SBS archive). Lines starting
with '-' are aircraft (downlink) frames, '+' are ground uplinks (FIS-B / TIS-B).
Decode later with:  zcat uat-DATE.txt.gz | cut -d' ' -f2 | dump978/uat2text

Uses a locally built RTL-SDR Blog driver (rtl-sdr-blog/build/src) because the
dongle is a Blog V4, and a locally built dump978. Neither is vendored; build them
next to this file (see the README, "UAT logger"). Stdlib only. Restarts the pipeline if it dies. A heartbeat
line "# alive <time> frames=<n>" is written every 10 minutes so empty files still
prove the logger was running.
"""
import argparse
import datetime
import gzip
import os
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RTL_SDR = os.path.join(HERE, "rtl-sdr-blog/build/src/rtl_sdr")
DUMP978 = os.path.join(HERE, "dump978/dump978")


class DailyGzip:
    def __init__(self, outdir):
        os.makedirs(outdir, exist_ok=True)
        self.outdir = outdir
        self.day = None
        self.fh = None
        self.lock = threading.Lock()

    def write(self, line):
        with self.lock:
            day = datetime.date.today().isoformat()
            if day != self.day:
                if self.fh:
                    self.fh.close()
                self.day = day
                self.fh = gzip.open(os.path.join(self.outdir, f"uat-{day}.txt.gz"), "at")
            self.fh.write(line + "\n")
            self.fh.flush()

    def close(self):
        with self.lock:
            if self.fh:
                self.fh.close()


def run_once(args, out, counter):
    rtl = subprocess.Popen(
        [RTL_SDR, "-d", args.serial, "-f", "978000000", "-s", "2083334", "-g", str(args.gain), "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    dec = subprocess.Popen([DUMP978], stdin=rtl.stdout, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, text=True)
    rtl.stdout.close()
    try:
        for line in dec.stdout:
            line = line.strip()
            if line:
                out.write(f"{time.time():.3f} {line}")
                counter[0] += 1
    finally:
        for p in (dec, rtl):
            if p.poll() is None:
                p.terminate()
        for p in (dec, rtl):
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--serial", required=True, help="RTL dongle USB serial (Blog V4), as set with rtl_eeprom")
    ap.add_argument("--gain", default="49.6")
    ap.add_argument("--outdir", default="uat-data", help="directory for the daily files (kept out of the repo)")
    args = ap.parse_args()

    out = DailyGzip(args.outdir)
    counter = [0]
    stop = threading.Event()

    def heartbeat():
        while not stop.wait(600):
            out.write(f"# alive {time.time():.0f} frames={counter[0]}")

    def on_signal(signum, frame):
        stop.set()
        out.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    threading.Thread(target=heartbeat, daemon=True).start()
    out.write(f"# start {time.time():.0f} serial={args.serial} gain={args.gain}")
    while not stop.is_set():
        run_once(args, out, counter)
        if not stop.is_set():
            out.write(f"# pipeline exited {time.time():.0f}, restarting in 10 s")
            time.sleep(10)


if __name__ == "__main__":
    main()
