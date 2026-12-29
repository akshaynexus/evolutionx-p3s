"""Exercise private relay state transitions with no network, SSH agent or real key."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("sf_relay", ROOT / "tools/sourceforge-relay/relay.py")
relay = module_from_spec(spec)
spec.loader.exec_module(relay)
GLOBAL = "v12.5-20261229-p3s"
KOREA = "v12.5-20261229-p3sks"


def fixture():
    # Satisfy the format guard, without creating a real credential.
    return bytearray(b"-" * 5 + b"BEGIN OPENSSH " + b"PRIVATE KEY" + b"-" * 5 + b"\nfixture-only")


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.job = relay.Job()
        self.addCleanup(self.finish)
        self.host = self.enterContext(patch.object(relay, "check_host", return_value=True))
        self.execute = self.enterContext(patch.object(self.job, "execute"))
        self.upload = self.enterContext(patch.object(self.job, "upload"))

    def finish(self):
        if self.job.worker:
            self.job.worker.join(5)
            self.assertFalse(self.job.worker.is_alive())
        if self.job.cache:
            self.job.cache.cleanup()

    def run_job(self, action, tag, state, payload=None):
        key = bytearray() if payload is None else payload
        self.assertTrue(self.job.start(action, tag, key))
        self.job.worker.join(5)
        self.assertFalse(self.job.worker.is_alive())
        self.assertEqual(self.job.snapshot(0)["state"], state)
        self.assertEqual(key, bytes(len(key)))

    def test_rejects_unpinned_tag_unstaged_upload_and_wrong_variant(self):
        for tag in ("../" + GLOBAL, GLOBAL + "/kernelsu-next", "v12.5-20010101-p3s"):
            self.assertFalse(self.job.start("stage", tag, bytearray()))
        self.assertFalse(self.job.start("upload", GLOBAL, fixture()))
        self.assertFalse(self.job.start("stage", GLOBAL, fixture()))
        self.host.assert_not_called()
        self.run_job("stage", GLOBAL, "staged")
        self.assertFalse(self.job.start("upload", KOREA, fixture()))
        self.assertFalse(self.job.start("upload", GLOBAL, bytearray(b"invalid")))
        self.assertFalse(self.job.start("stage", KOREA, bytearray()))
        self.upload.assert_not_called()

    def test_one_release_at_a_time_and_no_replay_after_verification(self):
        gate = threading.Event()
        self.execute.side_effect = lambda args: gate.wait(5)
        self.assertTrue(self.job.start("stage", GLOBAL, bytearray()))
        try:
            self.assertFalse(self.job.start("stage", KOREA, bytearray()))
            self.assertFalse(self.job.start("upload", GLOBAL, fixture()))
        finally:
            gate.set()
        self.job.worker.join(5)
        staged = Path(self.job.cache.name)
        self.assertEqual(self.execute.call_args.args[0][-1], str(staged / "p3s" / GLOBAL))
        self.run_job("upload", GLOBAL, "verified", fixture())
        self.assertFalse(staged.exists())
        for action in ("stage", "upload"):
            self.assertFalse(self.job.start(action, GLOBAL, bytearray() if action == "stage" else fixture()))
        self.run_job("stage", KOREA, "staged")
        self.run_job("upload", KOREA, "verified", fixture())
        self.assertEqual(self.job.completed, {GLOBAL, KOREA})
        self.assertEqual(self.upload.call_count, 2)

    def test_foreign_server_prevents_staging_and_failure_clears_sensitive_data(self):
        self.host.return_value = False
        self.run_job("stage", KOREA, "stage-failed")
        self.execute.assert_not_called()
        self.host.return_value = True
        self.run_job("stage", KOREA, "staged")
        directory = Path(self.job.cache.name)
        self.upload.side_effect = RuntimeError("fixture-only")
        self.run_job("upload", KOREA, "upload-failed", fixture())
        self.assertFalse(directory.exists())
        self.assertNotIn("fixture-only", str(self.job.snapshot(0)))
        self.assertFalse(self.job.start("upload", KOREA, fixture()))
        self.assertEqual(self.job.completed, set())
        cursor = self.job.snapshot(0)["cursor"]
        self.assertEqual(self.job.snapshot(cursor)["lines"], [])
