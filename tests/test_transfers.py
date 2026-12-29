"""Test AK Code byte accounting and relay staging without real downloads."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import cdn_bundle, transfers


class TransferTests(unittest.TestCase):
    def test_seek_retry_and_parallel_updates_count_each_byte_once(self):
        log = io.StringIO()
        meter = transfers.TransferMeter(600, initial=100)
        with redirect_stderr(log), transfers.UploadBody(bytes(100), meter, "part") as stream:
            stream.read(77)
            stream.seek(0)
            stream.read(4)
            self.assertEqual(meter.done, 177)
            stream.read()
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda i: meter.update(i, 100), [0, 1, 1, 2, 3]))
        self.assertEqual(meter.done, 600)
        self.assertIn("600B  100%", log.getvalue())
        self.assertIn("0:00:00", log.getvalue())
        with self.assertRaisesRegex(ValueError, "exceeded"):
            meter.update(4, 1)

    def test_rate_changes_while_the_percentage_is_unchanged(self):
        output = io.StringIO()
        with patch("scripts.transfers.time.monotonic", side_effect=[0, 1, 2, 16]), redirect_stderr(output):
            meter = transfers.TransferMeter(1024 * 1024 * 1024)
            meter.update("a", 1024 * 1024)
            meter.update("a", 3 * 1024 * 1024)
            meter.update("b", 1024)
        self.assertEqual(output.getvalue().count("  0%"), 3)
        self.assertIn("1.00MiB/s", output.getvalue())
        self.assertIn("1.50MiB/s", output.getvalue())
        self.assertIn("73B/s", output.getvalue())

    def test_relay_requires_a_new_directory_before_contacting_cdn(self):
        tag = "v12.5-20261229-p3s"
        with tempfile.TemporaryDirectory() as existing, patch.object(cdn_bundle, "metadata") as remote:
            for args in ([], ["--output", existing]):
                with patch.object(sys, "argv", ["cdn_bundle.py", tag, *args]), \
                        redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    cdn_bundle.main()
            remote.assert_not_called()
        for v in ("p3s", "p3sks"):
            variant, hashes = cdn_bundle.manifest("v12.5-20261229-" + v)
            self.assertEqual((variant, len(hashes)), (v, 9))
            self.assertIn(v + ".json", hashes)
        for invalid in ("../p3s", "v12.5-20261229-p3s/kernelsu-next", "v12.5-20261340-p3s"):
            with self.assertRaises(ValueError):
                cdn_bundle.manifest(invalid)

    def test_relay_verifies_ordered_ranges_before_publishing_a_directory(self):
        tag = "v12.5-20261229-p3s"
        data = b"ordered multi-part fixture"
        sums = {"boot.img": hashlib.sha256(data).hexdigest()}
        damaged = False

        def block(url, size, etag, offset, meter):
            result = data[offset:offset + 4]
            meter.update((url, offset), len(result))
            return bytes(len(result)) if damaged else result

        with tempfile.TemporaryDirectory() as tmp, patch.object(cdn_bundle, "manifest", return_value=("p3s", sums)), \
                patch.object(cdn_bundle, "metadata", return_value=(len(data), "etag")), \
                patch.object(cdn_bundle, "read_block", side_effect=block), patch.object(cdn_bundle, "BLOCK", 4), \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            dest = Path(tmp) / "complete"
            with patch.object(sys, "argv", ["cdn_bundle.py", tag, "--output", str(dest)]):
                damaged = True
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    cdn_bundle.main()
                self.assertEqual(list(Path(tmp).iterdir()), [])
                damaged = False
                cdn_bundle.main()
                self.assertEqual((dest / "boot.img").read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
