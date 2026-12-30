"""Exercise the CDN keyring integration without accessing a real vault or account."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import os
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from scripts import cdn_access as cdn, ota


class CdnAccessTests(unittest.TestCase):
    def setUp(self):
        self.saved = {"account": "a" * 32, "worker": "mock-worker-secret",
                      "r2": "mock-key-id\nmock-secret-access-key"}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.real_environment = patch.dict(os.environ, {"PATH": "/usr/bin", "HOME": directory.name}, clear=True)
        self.real_environment.start()
        self.addCleanup(self.real_environment.stop)
        self.run = patch.object(subprocess, "run", side_effect=self.secret_tool)
        self.command = self.run.start()
        self.addCleanup(self.run.stop)

    def secret_tool(self, args, *, input, capture_output, text, timeout):
        self.assertEqual(args[0], "secret-tool")
        group = args[-1]
        self.assertEqual(args[-4:], ["service", cdn.SERVICE, "usage", group])
        self.assertTrue(capture_output and text)
        if args[1] == "store":
            self.assertTrue(input)
            self.assertNotIn(input, " ".join(args))
            self.saved[group] = input
            return subprocess.CompletedProcess(args, 0)
        self.assertEqual(args[1], "lookup")
        self.assertIsNone(input)
        return subprocess.CompletedProcess(args, int(group not in self.saved), self.saved.get(group, ""))

    def test_save_and_status_keep_values_off_command_lines_and_output(self):
        out = io.StringIO()
        with redirect_stdout(out), patch.object(sys, "stdin", io.StringIO("new-id\nnew-secret\n")):
            cdn.store("r2")
            with patch.object(sys, "argv", ["cdn_access.py", "status"]):
                cdn.main()
        self.assertEqual(self.saved["r2"], "new-id\nnew-secret")
        self.assertIn("AWS_SECRET_ACCESS_KEY available", out.getvalue())
        for value in "\n".join(self.saved.values()).splitlines():
            self.assertNotIn(value, out.getvalue())
            for invocation in self.command.call_args_list:
                self.assertNotIn(value, " ".join(invocation.args[0]))

    def test_reject_malformed_or_incomplete_entries_before_writing(self):
        for group, values in (("account", ["abc"]), ("r2", ["key"]), ("r2", ["", "secret"]),
                              ("worker", ["two\nlines"]), ("worker", ["non printable"])):
            with self.assertRaises(ValueError):
                cdn.keyring(group, values)
        self.command.assert_not_called()
        self.saved.pop("worker")
        with self.assertRaisesRegex(RuntimeError, "Missing or locked worker"):
            cdn.deploy()
        self.assertTrue(all(call.args[0][0] == "secret-tool" for call in self.command.call_args_list))

    def test_systemd_rotation_is_atomic_and_keeps_plaintext_off_disk(self):
        calls = []

        def fake(group, action, data):
            calls.append((group, action))
            return bytes(byte ^ 0xa5 for byte in data)

        path = cdn.encrypted_path("r2")
        with patch.object(cdn, "systemd_creds", side_effect=fake):
            out = io.StringIO()
            with redirect_stdout(out), patch.object(sys, "stdin", io.StringIO("mock-id\nmock-secret\n")):
                cdn.store("r2", systemd=True)
            self.assertNotIn("mock-", out.getvalue())
            self.assertTrue(path.is_relative_to(Path.home()))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            protected = path.read_bytes()
            self.assertNotIn(b"mock-", protected)
            self.assertEqual(cdn.keyring("r2")["AWS_SECRET_ACCESS_KEY"], "mock-secret")
            with patch.object(cdn, "systemd_creds", side_effect=[b"encrypted", b"mismatch"]):
                with self.assertRaisesRegex(RuntimeError, "Previous entry retained"):
                    cdn.save_encrypted("r2", ["new-key", "new-secret"])
            self.assertEqual(path.read_bytes(), protected)
            self.assertEqual(calls[:2], [("r2", "encrypt"), ("r2", "decrypt")])
            self.command.assert_not_called()

    def test_systemd_has_no_prompt_or_credential_arguments(self):
        self.command.side_effect = None
        self.command.return_value = subprocess.CompletedProcess([], 0, b"output")
        for action, required in (("encrypt", "--with-key=host"), ("decrypt", "--refuse-null")):
            self.assertEqual(cdn.systemd_creds("r2", action, b"input"), b"output")
            cmd = self.command.call_args.args[0]
            self.assertEqual(cmd[0], "systemd-creds")
            self.assertIn("--no-ask-password", cmd)
            self.assertIn(required, cmd)
            self.assertNotIn("input", " ".join(cmd))
            self.assertEqual(self.command.call_args.kwargs["input"], b"input")
        self.command.return_value = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"mock-secret")
        with self.assertRaises(RuntimeError) as failed:
            cdn.systemd_creds("r2", "decrypt", b"input")
        self.assertNotIn("mock-secret", str(failed.exception))

    def test_deploy_only_loads_the_worker_entry_and_account(self):
        os.environ.update(AWS_SECRET_ACCESS_KEY="unrelated", AKCODE_PROGRESS_TOKEN="unrelated")
        get = cdn.credentials
        with patch.object(cdn, "credentials", return_value=get("worker")) as read:
            self.command.side_effect = None
            self.command.return_value = subprocess.CompletedProcess([], 9)
            self.assertEqual(cdn.deploy(), 9)
            read.assert_called_once_with("worker")
        command = self.command.call_args
        self.assertEqual(command.args[0], ["wrangler", "deploy", "--config", "ota/wrangler.jsonc"])
        env = command.kwargs["env"]
        self.assertEqual(env["CLOUDFLARE_API_TOKEN"], self.saved["worker"])
        self.assertEqual(env["CLOUDFLARE_ACCOUNT_ID"], self.saved["account"])
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", env)
        self.assertNotIn("AKCODE_PROGRESS_TOKEN", env)
        self.assertNotIn(self.saved["worker"], str(command.args))

    def test_statistics_hash_is_salted_and_rejects_invalid_input(self):
        value = "test password with spaces and unicode \N{LOCK}"
        a = cdn.statistics_hash(value)
        b = cdn.statistics_hash(value)
        self.assertRegex(a, r"^scrypt\$16384\$8\$5\$[a-f0-9]{32}\$[a-f0-9]{64}$")
        self.assertNotEqual(a, b)
        for bad in ("", "   ", "multi\nline", "a" * 257, "\0", "\N{LOCK}" * 129):
            with self.assertRaises(ValueError):
                cdn.statistics_hash(bad)

    def test_rotation_only_passes_verifier_via_stdin_and_hides_diagnostics(self):
        password = "a long test password"
        os.environ.update(AWS_SECRET_ACCESS_KEY="unrelated", AKCODE_PROGRESS_TOKEN="unrelated")
        self.command.side_effect = None
        self.command.return_value = subprocess.CompletedProcess([], 0)
        out = io.StringIO()
        with patch.object(cdn, "keyring", return_value={"CLOUDFLARE_ACCOUNT_ID": "a" * 32}) as lookup, \
                redirect_stdout(out), patch.object(sys, "stdin", io.StringIO(password + "\n")):
            cdn.rotate_statistics_password(wrangler_login=True)
            lookup.assert_called_once_with("account")
        cmd = self.command.call_args
        self.assertEqual(cmd.args[0][:4], ["wrangler", "secret", "put", "STATS_PASSWORD_HASH"])
        self.assertTrue(cmd.kwargs["capture_output"])
        self.assertNotIn(password, str(cmd))
        self.assertNotIn("unrelated", str(cmd))
        verifier = cmd.kwargs["input"].decode()
        self.assertTrue(verifier.startswith("scrypt$"))
        self.assertNotIn(verifier, out.getvalue())
        self.assertNotIn(password, out.getvalue())
        self.command.return_value = subprocess.CompletedProcess([], 1, stderr=verifier.encode())
        with patch.object(cdn, "credentials", return_value={"CLOUDFLARE_API_TOKEN": "test"}), \
                patch.object(sys, "stdin", io.StringIO(password)), self.assertRaises(RuntimeError) as failed:
            cdn.rotate_statistics_password()
        self.assertNotIn(verifier, str(failed.exception))

    def test_publisher_uses_only_the_r2_pair_and_preserves_the_normal_boto_path(self):
        boto3 = Mock()
        with patch.dict(sys.modules, {"boto3": boto3, "botocore": Mock(), "botocore.config": Mock()}):
            os.environ.update(EVO_CDN_KEYRING="1", CLOUDFLARE_ACCOUNT_ID="b" * 32)
            ota.r2()
            options = boto3.client.call_args.kwargs
            self.assertEqual(options["endpoint_url"], "https://" + self.saved["account"] + ".r2.cloudflarestorage.com")
            self.assertEqual(options["aws_access_key_id"], "mock-key-id")
            self.assertEqual(options["aws_secret_access_key"], "mock-secret-access-key")
            self.assertEqual([call.args[0][-1] for call in self.command.call_args_list], ["account", "r2"])
            self.assertNotIn("AWS_SECRET_ACCESS_KEY", os.environ)
            self.saved.pop("r2")
            with self.assertRaisesRegex(RuntimeError, "Missing or locked r2"):
                ota.r2()
            self.command.reset_mock()
            del os.environ["EVO_CDN_KEYRING"]
            ota.r2()
            self.assertNotIn("aws_access_key_id", boto3.client.call_args.kwargs)
            self.command.assert_not_called()
