"""Run after cargo build. Uses an isolated receiver and small host processes only."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import unittest


ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "scripts/ak-progress.sh"


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with self.server.changed:
            self.server.rows.append((self.path, self.headers.get("Authorization"), data))
            self.server.changed.notify_all()
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class ProgressTest(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Receiver)
        self.server.rows = []
        self.server.changed = threading.Condition()
        thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.env = dict(PATH=os.environ["PATH"], HOME=os.environ["HOME"],
                        CARGO_NET_OFFLINE="true", AKCODE_PROGRESS="1",
                        AKCODE_PROGRESS_VERSION="2", AKCODE_PROGRESS_DEBUG="1",
                        T3CODE_PROGRESS_URL=f"http://127.0.0.1:{self.server.server_port}/api/progress",
                        T3CODE_PROGRESS_TOKEN="fixture-token", T3CODE_THREAD_ID="fixture-thread",
                        T3CODE_TERMINAL_ID="fixture-terminal")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def assert_delivery(self, state):
        self.assertTrue(self.server.rows)
        ids = set()
        for path, auth, row in self.server.rows:
            self.assertEqual(path, "/api/progress")
            self.assertEqual(auth, "Bearer fixture-token")
            self.assertEqual(row["threadId"], "fixture-thread")
            self.assertEqual(row["terminalId"], "fixture-terminal")
            self.assertNotIn("private-build-path", json.dumps(row))
            self.assertNotIn("fixture-token", json.dumps(row))
            ids.add(row["id"])
        self.assertEqual(len(ids), 1)
        last = self.server.rows[-1][2]
        self.assertEqual(last["state"], state)
        self.assertEqual(last["lanes"][0]["state"], state)
        return last

    def script(self, *args):
        return subprocess.run(args, env=self.env, cwd=self.work, capture_output=True, timeout=30)

    def test_binary_logs_arguments_and_failure_after_100_percent(self):
        result = self.script(WRAPPER, "Test build", "--", "bash", "-ec", r"""
            [[ $1 == 'two words' && -z $T3CODE_PROGRESS_TOKEN && $AKCODE_PROGRESS == 0 ]]
            printf 'Starting ninja...\n[1/2] private-build-path\n'
            printf '[2/2] finished\n\377\n' >&2
            exit 19
        """, "test", "two words")
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertEqual(result.stdout, b"Starting ninja...\n[1/2] private-build-path\n[2/2] finished\n\xff\n")
        self.assertIn(b"akcode-progress HTTP 200", result.stderr)
        self.assertNotIn(b"fixture-token", result.stderr)
        last = self.assert_delivery("error")
        self.assertEqual((last["current"], last["total"]), (2, 2))
        self.assertNotIn("completed", [r["state"] for _, _, r in self.server.rows])

    def test_redirected_rom_build_automatically_uses_one_reporter(self):
        src = self.work / "src"
        (src / "build").mkdir(parents=True)
        (src / "build/envsetup.sh").write_text("""
            lunch() { :; }
            m() {
                [[ -z ${T3CODE_PROGRESS_TOKEN:-} && $AKCODE_PROGRESS == 0 ]] || return 98
                printf '[100%% 10/10] setup\nStarting ninja...\n[ 50%% 1/2] x\n[100%% 2/2] y\n'
            }
        """)
        self.env.update(EVO_ROOT=str(src), BASE_DIR=str(self.work), EVO_BRANCH="cnb-q2",
                        EVOX_DISABLE_MEM_SCOPE="1", CCACHE_EXEC="/bin/true",
                        CCACHE_DIR=str(self.work / "cache"), JOBS="1")
        result = self.script(ROOT / "scripts/build.sh", "boot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.rstrip().endswith(b"=== Evolution X build complete ==="))
        last = self.assert_delivery("completed")
        self.assertEqual(last["label"], "Evolution X · SM-G998B · cnb-q2")
        self.assertEqual((last["current"], last["total"]), (2, 2))
        self.assertFalse(any(r.get("total") == 10 for _, _, r in self.server.rows))

    def test_recovery_entry_point_reports_preflight_failure_once(self):
        self.env.update(EVO_VARIANT="p3sks", EVO_BRANCH="cnb", BASE_DIR=str(self.work))
        result = self.script(ROOT / "scripts/ultrafox.sh", "build", self.work / "absent")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.assert_delivery("error")["label"], "Ultra Fox · SM-G998N · cnb")

    def test_retry_replaces_failed_job_and_preserves_other_builds(self):
        label = "Ultra Fox · SM-G998B · cnb"
        failed = self.script(WRAPPER, label, "--", "bash", "-c",
                             r"printf 'Starting ninja...\n[9/10] failed\n'; exit 17")
        self.assertEqual(failed.returncode, 17, failed.stderr)
        previous = self.assert_delivery("error")
        self.assertEqual(previous["current"], 9)
        siblings = {}
        for other in ("Ultra Fox · SM-G998N · cnb", "Evolution X · SM-G998B · cnb",
                      "Ultra Fox · SM-G998B · cnb-q2"):
            result = self.script(WRAPPER, other, "--", "true")
            self.assertEqual(result.returncode, 0, result.stderr)
            siblings[other] = self.server.rows[-1][2]["id"]
        self.assertEqual(len(set(siblings.values())), 3)
        self.assertNotIn(previous["id"], siblings.values())

        # Change terminal, PID and working directory, then inspect the start
        # snapshot before letting the retry finish.
        self.env["T3CODE_TERMINAL_ID"] = "new-terminal"
        with subprocess.Popen([WRAPPER, label, "--", "cat"], cwd=ROOT, env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as retry:
            try:
                self.wait_for(lambda row: row.get("terminalId") == "new-terminal"
                              and row.get("detail") == "Preparing build")
                current = {row["id"]: row for _, _, row in self.server.rows}
                self.assertEqual(set(current), {previous["id"], *siblings.values()})
                restarted = current[previous["id"]]
                self.assertEqual(restarted["state"], "indeterminate")
                self.assertNotEqual(restarted["pid"], previous["pid"])
                self.assertEqual(len(restarted["lanes"]), 1)
                self.assertNotEqual(restarted["lanes"][0]["id"], previous["lanes"][0]["id"])
                for item in [restarted, *restarted["lanes"]]:
                    for field in ("current", "total", "percent", "etaSeconds"):
                        self.assertIsNone(item.get(field))
                _, stderr = retry.communicate(timeout=8)
                self.assertEqual(retry.returncode, 0, stderr)
            finally:
                if retry.poll() is None:
                    retry.kill()
        self.assertEqual(self.server.rows[-1][2]["id"], previous["id"])
        self.assertEqual(self.server.rows[-1][2]["state"], "completed")

    def test_retry_id_is_thread_scoped_and_allows_an_explicit_override(self):
        def run_job():
            result = self.script(WRAPPER, "Same label", "--", "true")
            self.assertEqual(result.returncode, 0, result.stderr)
            return self.server.rows[-1][2]["id"]

        original = run_job()
        self.env["T3CODE_THREAD_ID"] = "unrelated"
        self.assertNotEqual(run_job(), original)
        self.env["AKCODE_PROGRESS_BUILD_ID"] = "my-parallel-worker"
        self.assertEqual(run_job(), "my-parallel-worker")

    def test_unavailable_reporter_runs_the_command_once(self):
        self.env.update(AKCODE_PROGRESS_REMOTE_URL="http://192.0.2.1:3773/api/progress")
        result = self.script(WRAPPER, "Test", "--", "bash", "-c", "echo run >> log; exit 23")
        self.assertEqual(result.returncode, 23)
        self.assertEqual((self.work / "log").read_text(), "run\n")
        self.assertEqual(self.server.rows, [])

    def test_disabled_propagates_exit_without_reporting(self):
        self.env["AKCODE_PROGRESS"] = "0"
        result = self.script(WRAPPER, "Test", "--", "bash", "-c", "exit 18")
        self.assertEqual(result.returncode, 18)
        self.assertEqual(self.server.rows, [])

    def wait_for(self, predicate):
        with self.server.changed:
            self.assertTrue(self.server.changed.wait_for(
                lambda: any(predicate(row) for _, _, row in self.server.rows), timeout=8))

    def test_logged_setup_reports_phases_but_no_target_counts(self):
        with subprocess.Popen([WRAPPER, "Test setup", "--", "cat"], env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as worker:
            try:
                for output, detail in (
                    (b"Running product configuration...\n", "Configuring Android"),
                    (b"[100% 1/1] bootstrap blueprint\nRunning globs...\n", "Generating build graph"),
                    (b"[100% 3/3] initializing Make module parser\n"
                     b"[ 99% 133/134] including private-build-path/Android.mk\n",
                     "Reading Android makefiles"),
                ):
                    worker.stdin.write(output)
                    worker.stdin.flush()
                    self.wait_for(lambda row: row.get("detail") == detail
                                  and row["state"] == "indeterminate")
                self.assertTrue(all(row.get("current") is None and row.get("total") is None
                                    for _, _, row in self.server.rows))
                _, stderr = worker.communicate(b"Starting ninja...\n[4/4] done\n", timeout=8)
                self.assertEqual(worker.returncode, 0, stderr)
                last = self.assert_delivery("completed")
                self.assertEqual((last["current"], last["total"]), (4, 4))
            finally:
                if worker.poll() is None:
                    worker.kill()

    def test_rom_ota_packaging_keeps_counts_and_waits_for_exit(self):
        with subprocess.Popen([WRAPPER, "Test OTA", "--", "bash", "-c", "cat; exit 12"],
                              env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as worker:
            try:
                worker.stdin.write(b"=== Evolution X p3s build (test) ===\nStarting ninja...\n"
                                   b"[ 99% 37136/37139] Building target files: private-build-path\n")
                worker.stdin.flush()
                self.wait_for(lambda row: row.get("detail") == "Packaging OTA"
                              and (row.get("current"), row.get("total")) == (37136, 37139))
                worker.communicate(b"[100% 37139/37139] Package Complete: private-build-path\n",
                                   timeout=8)
                self.assertEqual(worker.returncode, 12)
                self.assert_delivery("error")
                self.assertFalse(any(row["state"] == "completed" for _, _, row in self.server.rows))
            finally:
                if worker.poll() is None:
                    worker.kill()

    def test_sourceforge_verification_can_fail_after_a_full_transfer(self):
        with subprocess.Popen([WRAPPER, "SourceForge fixture", "--", "bash", "-c", "cat; exit 12"],
                              env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as worker:
            try:
                worker.stdin.write(b"=== Uploading to SourceForge ===\nprivate-build-path\n"
                                   b"893,517,824B  26%   5.40MB/s    0:07:34\n")
                worker.stdin.flush()
                self.wait_for(lambda row: row.get("percent") == 26
                              and row.get("detail") == "Uploading to SourceForge · 5.40 MiB/s · 7m 34s left"
                              and row.get("rateUnit") == "B/s" and row.get("rate") == 5662310
                              and row.get("etaSeconds") == 454)
                worker.stdin.write(b"3,348,894,702B 100%   3.21MB/s    0:17:24\n"
                                   b"=== Verifying SourceForge files ===\n")
                worker.stdin.flush()
                self.wait_for(lambda row: row.get("detail") == "Verifying SourceForge files"
                              and row["state"] == "indeterminate"
                              and "rate" not in row and "etaSeconds" not in row and "percent" not in row)
                worker.communicate(timeout=8)
                self.assertEqual(worker.returncode, 12)
                self.assert_delivery("error")
                self.assertFalse(any(row["state"] == "completed" for _, _, row in self.server.rows))
            finally:
                if worker.poll() is None:
                    worker.kill()

    def test_live_transfer_rates_survive_a_fixed_percent_and_reset_before_download(self):
        with subprocess.Popen([WRAPPER, "R2 fixture", "--", "cat"], env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
            try:
                worker.stdin.write(b"=== Uploading to Cloudflare R2 ===\n"
                                   b"11B 23% private-build-path/s 0:00:58\n"
                                   b"12B 23% 1.25MiB/s 0:00:28\n")
                worker.stdin.flush()
                self.wait_for(lambda row: row.get("percent") == 23 and row.get("rate") == 1310720
                              and "Uploading to Cloudflare R2" in row.get("detail", ""))
                worker.stdin.write(b"13B 23% 2.50MiB/s 0:00:14\n")
                worker.stdin.flush()
                self.wait_for(lambda row: row.get("percent") == 23 and row.get("rate") == 2621440
                              and row.get("etaSeconds") == 14)
                worker.stdin.write(b"=== Verifying Cloudflare R2 ===\n"
                                   b"=== Downloading from Cloudflare R2 ===\n"
                                   b"2B 2% 4.25MiB/s 0:02:30\n")
                worker.stdin.flush()
                self.wait_for(lambda row: row.get("percent") == 2 and row.get("rate") == 4456448
                              and row["lanes"][0].get("rateUnit") == "B/s"
                              and "Downloading from Cloudflare R2" in row.get("detail", ""))
                worker.communicate(b"=== Checking download checksum ===\n", timeout=8)
                self.assertEqual(worker.returncode, 0)
                self.assert_delivery("completed")
            finally:
                if worker.poll() is None:
                    worker.kill()

    def test_reattaching_to_the_same_worker_keeps_its_lane(self):
        log = self.work / "build.log"
        with log.open("wb") as out, subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=out) as child:
            args = [WRAPPER, "Test reattach", "--follow", log, str(child.pid)]
            try:
                child.stdin.write(b"Starting ninja...\n[1/2] one\n")
                child.stdin.flush()
                for terminal in ("first", "second"):
                    self.env["T3CODE_TERMINAL_ID"] = terminal
                    with subprocess.Popen(args, env=self.env, stderr=subprocess.PIPE) as watcher:
                        try:
                            self.wait_for(lambda row: row.get("terminalId") == terminal
                                          and row.get("current") == 1)
                            if terminal == "first":
                                watcher.terminate()
                                watcher.wait(timeout=3)
                            else:
                                child.stdin.write(b"[2/2] two\n#### build completed successfully ####\n")
                                child.stdin.close()
                                child.wait(timeout=3)
                                _, stderr = watcher.communicate(timeout=8)
                                self.assertEqual(watcher.returncode, 0, stderr)
                        finally:
                            if watcher.poll() is None:
                                watcher.kill()
            finally:
                if child.poll() is None:
                    child.kill()
        rows = [row for _, _, row in self.server.rows]
        self.assertEqual(rows[-1]["state"], "completed")
        self.assertEqual({row["pid"] for row in rows}, {child.pid})
        attempts = {(row["id"], lane["id"]) for row in rows for lane in row.get("lanes", [])}
        self.assertEqual(len(attempts), 1)

    def test_follow_live_counts_pause_resume_and_final_verification(self):
        log = self.work / "build.log"
        with log.open("wb") as out, subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=out) as child:
            with subprocess.Popen([WRAPPER, "Test follow", "--follow", log, str(child.pid)],
                                  env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as watcher:
                try:
                    child.stdin.write(b"TARGET_PRODUCT=twrp_p3s\nStarting ninja...\n[1/3] one\n[2/")
                    child.stdin.flush()
                    self.wait_for(lambda row: row.get("current") == 1)
                    child.send_signal(signal.SIGSTOP)
                    self.wait_for(lambda row: row["state"] == "paused")
                    child.send_signal(signal.SIGCONT)
                    child.stdin.write(b"3] two\n")
                    child.stdin.flush()
                    self.wait_for(lambda row: row.get("current") == 2 and row["state"] == "normal")
                    child.stdin.write(b"[3/3] three\nVerified 10 bytes for SM-G998B. Local files in /out\n")
                    child.stdin.close()
                    child.wait(timeout=3)
                    stdout, stderr = watcher.communicate(timeout=8)
                    self.assertEqual(watcher.returncode, 0, stderr)
                    self.assertEqual(stdout, b"")
                    self.assertEqual(self.assert_delivery("completed")["pid"], child.pid)
                finally:
                    if child.poll() is None:
                        child.kill()
                    if watcher.poll() is None:
                        watcher.kill()


if __name__ == "__main__":
    unittest.main()
