"""Small synchronous client for one headless runner process (used for fight replays)."""
import json
import queue
import subprocess
import threading

from first_fight import read_output
from paths import NO_WINDOW, unthrottle
import os
from setup_headless import DOTNET, OUTPUT, ROOT

if os.environ.get("SPIRE_RUNNER") == "exp":
    OUTPUT = ROOT / ".headless-exp/src/Sts2Headless/bin/Debug/net10.0"


class Engine:
    def __init__(self):
        self.child = subprocess.Popen([DOTNET, OUTPUT / "Sts2Headless.dll"], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                      encoding="utf-8", bufsize=1, **NO_WINDOW)
        unthrottle(self.child.pid)
        self.messages = queue.Queue()
        threading.Thread(target=read_output, args=(self.child.stdout, self.messages), daemon=True).start()
        self.ready = self.read()

    def read(self, timeout=60):
        while True:
            line = self.messages.get(timeout=timeout)
            if line is None:
                raise RuntimeError("runner closed")
            try:
                return json.loads(line)
            except ValueError:
                continue

    def send(self, request):
        self.child.stdin.write(json.dumps(request) + "\n")
        self.child.stdin.flush()
        return self.read()

    def close(self):
        try:
            self.child.stdin.close()
            self.child.wait(timeout=2)
        except Exception:
            self.child.kill()
