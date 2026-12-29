"""Exercise the CDN keyring integration without accessing a real vault or account."""
from contextlib import redirect_stdout
import io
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
        self.real_environment = patch.dict(os.environ, {"PATH": "/usr/bin", "HOME": "/tmp"}, clear=True)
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
