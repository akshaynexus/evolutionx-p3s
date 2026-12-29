"""One release at a time inside a private, disposable Cloudflare Container."""

from collections import deque
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from scripts import cdn_bundle

ROOT = Path(__file__).resolve().parent
SERVER = "frs.sourceforge.net"
PIN = (ROOT / "known_hosts").read_text().strip()
SSH = ("ssh -F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=yes "
       "-o ForwardAgent=no -o UserKnownHostsFile=/app/known_hosts "
       "-o GlobalKnownHostsFile=/dev/null -o HostKeyAlgorithms=ssh-ed25519 "
       "-o ConnectTimeout=25 -o ServerAliveInterval=20 -o ServerAliveCountMax=6")


def check_host():
    found = subprocess.run(["ssh-keyscan", "-T", "12", "-t", "ed25519", SERVER],
                           text=True, capture_output=True, timeout=20)
    return PIN in found.stdout.splitlines()


class Job:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = "idle"
        self.tag = None
        self.lines = deque(maxlen=160)
        self.sequence = 0
        self.worker = None
        self.cache = None
        self.completed = set()

    def log(self, line):
        with self.lock:
            self.sequence += 1
            self.lines.append((self.sequence, line[:320]))

    def snapshot(self, after):
        with self.lock:
            return {"state": self.state, "tag": self.tag, "cursor": self.sequence,
                    "lines": [line for n, line in self.lines if n > after]}

    def start(self, action, tag, key):
        # Only tags already approved in this image may be mirrored.
        try:
            variant, _ = cdn_bundle.manifest(tag)
        except (OSError, ValueError):
            return False
        with self.lock:
            if self.state in ("staging", "uploading") or tag in self.completed:
                return False
            if action == "stage" and not key and self.state in ("idle", "verified", "stage-failed"):
                self.tag, self.state = tag, "staging"
                self.lines.clear()
            elif (action == "upload" and self.state == "staged" and self.tag == tag
                  and key.startswith(b"-----BEGIN OPENSSH PRIVATE KEY-----")):
                self.state = "uploading"
            else:
                return False
            self.worker = threading.Thread(target=self.run, args=(action, variant, tag, key), daemon=True)
            self.worker.start()
            return True

    def run(self, action, variant, tag, key):
        outcome = action + "-failed"
        try:
            if action == "stage":
                if not check_host():
                    raise RuntimeError("Unexpected SSH host")
                self.cache = tempfile.TemporaryDirectory()
                parent = Path(self.cache.name) / variant
                parent.mkdir()
                self.execute([sys.executable, "-B", "scripts/cdn_bundle.py", tag, "--output", str(parent / tag)])
                outcome = "staged"
            else:
                self.upload(key, variant, tag)
                outcome = "verified"
        except Exception as exc:
            # Do not include exceptions, keys, process arguments or raw SSH output.
            self.log(action + " failed (" + type(exc).__name__ + ")")
        finally:
            key[:] = b"\0" * len(key)
            if outcome != "staged" and self.cache:
                self.cache.cleanup()
                self.cache = None
            with self.lock:
                self.state = outcome
                if outcome == "verified":
                    self.completed.add(tag)

    def execute(self, args, env=None):
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=env, text=True, errors="replace") as child:
            for line in child.stdout:
                line = line.strip()
                if line.startswith(("=== ", "Receiving ", "Sending ", "Verified ")):
                    self.log(line)
                elif re.fullmatch(r"[0-9,]+B?\s+[0-9]{1,3}%\s+[\d.]+\w*/s\s+[\d:]+.*", line):
                    self.log(line)
                elif line.startswith(("rsync error:", "SourceForge has missing", "ssh:", "Permission denied",
                                      "TimeoutError:", "HTTPError:", "urllib.error.", "ValueError:")):
                    self.log(line)
            if child.wait() != 0:
                self.log("Transfer exited with status " + str(child.returncode))
                raise RuntimeError("Transfer failed")

    def upload(self, key, variant, tag):
        # The key travels in the private request body and ssh-add's stdin only.
        # Keep the agent socket outside the directory rsync is sending.
        with tempfile.TemporaryDirectory() as runtime:
            sock = Path(runtime) / "agent"
            env = dict(PATH=os.environ["PATH"], HOME=os.environ["HOME"], LANG="C.UTF-8",
                       SSH_AUTH_SOCK=str(sock), RSYNC_RSH=SSH)
            agent = subprocess.Popen(["ssh-agent", "-D", "-a", str(sock)], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if sock.exists():
                        break
                    time.sleep(0.025)
                subprocess.run(["ssh-add", "-t", "7200", "-"], env=env, input=key,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=True)
                key[:] = b"\0" * len(key)
                self.execute(["bash", "scripts/sf-transfer.sh", self.cache.name, f"{variant}/{tag}"], env)
            finally:
                agent.terminate()
                try:
                    agent.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    agent.kill()
                    agent.wait()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/ready":
            return self.reply(200, {"ready": True})
        if self.path == "/check":
            return self.reply(200, {"pinned": check_host(), "free": shutil.disk_usage("/tmp").free,
                                    "tags": sorted(p.stem for p in (ROOT / "ota/checksums").glob("*.sha256"))})
        match = re.fullmatch(r"/status/([0-9]{1,7})", self.path)
        if match:
            return self.reply(200, self.server.job.snapshot(int(match[1])))
        self.reply(404, {})

    def do_POST(self):
        match = re.fullmatch(r"/(stage|upload)/(v12\.5-[0-9]{8}-p3s(?:ks)?)", self.path)
        length = self.headers.get("Content-Length", "0")
        if not match or not length.isdigit() or int(length) > 8192:
            return self.reply(400, {})
        key = bytearray(int(length))
        if self.rfile.readinto(key) != len(key) or not self.server.job.start(*match.groups(), key):
            key[:] = b"\0" * len(key)
            return self.reply(409, {})
        self.reply(202, {"accepted": True})


if __name__ == "__main__":
    os.umask(0o077)
    with http.server.ThreadingHTTPServer(("0.0.0.0", 8080), Handler) as server:
        server.job = Job()
        server.serve_forever()
