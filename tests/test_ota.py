"""Exercise the release scripts without network, real credentials or Android binaries."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.request import Request
from zipfile import ZipFile

from scripts import ota


class OtaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        env = patch.dict(os.environ, HOME=tmp.name, BASE_DIR=tmp.name, EVO_BRANCH="cnb", AKCODE_PROGRESS="0")
        env.start()
        self.addCleanup(env.stop)
        for key in ("EVO_VARIANT", "EVO_ROOT", "OUT_DIR", "OUT_DIR_COMMON_BASE",
                    "ARTIFACTS_DIR", "LUNCH_TARGET"):
            os.environ.pop(key, None)

    def archive(self, variant="p3s", guards=True, extra="", date="20261227"):
        path = self.base / f"EvolutionX-17.0-{date}-{variant}-12.5-Unofficial.zip"
        with ZipFile(path, "w") as z:
            z.writestr("META-INF/com/android/metadata",
                       "pre-device=p3s\nota-type=BLOCK\npost-sdk-level=37\n"
                       "post-timestamp=1798400000\npost-security-patch-level=2026-12-01\n"
                       "ota-property-files=metadata:1:222  \n" + extra)
            script = f'getprop("ro.boot.em.model") == "{ota.MODELS[variant]}" || abort("model");\n'
            if variant == "p3sks":
                script += 'getprop("ro.boot.bootloader") == "G998NKSSCHZA9" || abort("BL");\n'
            write = 'package_extract_file("super_empty.img", "/dev/block/by-name/super");'
            z.writestr("META-INF/com/google/android/updater-script",
                       script + write if guards else write + script)
            for name in ("boot.img", "dtbo.img", "vendor_boot.img", "recovery.img", "vbmeta.img"):
                data = (b"AVB0" + bytes(126) + f"/lineage_{variant}/p3s:17".encode()
                        if name == "vbmeta.img" else (name + variant).encode())
                z.writestr(name, data)
                (self.base / name).write_bytes(data)
            for name in ("META-INF/com/android/otacert", "system.new.dat", "system_ext.new.dat"):
                z.writestr(name, "fixture")
        return path

    def test_verification_checks_modules_before_contacting_any_host(self):
        for variant in ("p3s", "p3sks"):
            path = self.archive(variant)
            for action in ("--verify", "--preflight", "--publish", "--publish-cdn", "--stage-cdn", "--stage-zip"):
                with self.subTest(variant=variant, action=action), \
                        patch.dict(os.environ, EVO_ROOT=str(self.base)), \
                        patch("sys.argv", ["ota.py", str(path), action]), \
                        patch.object(ota, "check_signature") as signature, \
                        patch.object(ota, "check_module_set", side_effect=ValueError("unindexed module")) as check, \
                        patch.object(ota, "r2") as r2:
                    with self.assertRaisesRegex(ValueError, "unindexed module"):
                        ota.main()
                    signature.assert_called_once_with(path, self.base)
                    check.assert_called_once_with(path, self.base)
                    r2.assert_not_called()

    def test_variant_paths_and_sourceforge_staging(self):
        for variant in ("p3s", "p3sks"):
            with self.subTest(variant=variant):
                path = self.archive(variant)
                tag = f"v12.5-20261227-{variant}"
                entry = ota.release(path)
                self.assertEqual(entry["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                for url in [entry["download"], *entry["mirrors"]]:
                    self.assertTrue(url.endswith(f"/{variant}/{tag}/{path.name}"))
                result = subprocess.run([ota.ROOT / "scripts/upload-sourceforge.sh", tag, ".",
                                         "--stage", "staged"], cwd=self.base, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(result.returncode, 0, result.stdout)
                folder = self.base / "staged" / variant / tag
                self.assertEqual(json.loads((folder / f"{variant}.json").read_text()),
                                 {"response": [dict(entry, mirrors=[])]})
                self.assertEqual([f.name for f in folder.glob("*.zip")], [path.name])
                self.assertTrue((folder / "recovery-vbmeta-odin.tar").is_file())
                subprocess.run(["sha256sum", "--check", "--quiet", "SHA256SUMS"], cwd=folder, check=True)

    @unittest.skipUnless(shutil.which("rsync"), "requires rsync for the local mirror")
    def test_sourceforge_checks_received_bytes_before_reporting_success(self):
        archive = self.archive()
        tag = "v12.5-20261227-p3s"
        target = self.base / "mirror" / "p3s" / tag
        target.mkdir(parents=True)
        # Exercise real rsync on local paths. Simulate an empty remote directory
        # after a successful upload, then a retry and a same-size wrong file.
        fake = self.base / "rsync"
        fake.write_text("""#!/bin/bash
set -eu
remote=fixture@frs.sourceforge.net:/home/frs/project/fixture/
last=${!#}
[[ $last == "$remote"* ]]
if [[ $last == "$remote" && ${DROP_UPLOAD:-} == 1 ]]; then exit 0; fi
dest="$BASE_DIR/mirror/${last#"$remote"}"
[[ "$dest" != *:* ]]
exec "$LOCAL_RSYNC" "${@:1:$#-1}" "$dest"
""")
        fake.chmod(0o755)
        env = dict(os.environ, PATH=f"{self.base}:{os.environ['PATH']}", AKCODE_PROGRESS="0",
                   SF_USER="fixture", SF_PROJ="fixture", RSYNC_RSH="/bin/false",
                   LOCAL_RSYNC=shutil.which("rsync"))
        subprocess.run([ota.ROOT / "scripts/upload-sourceforge.sh", tag, ".", "--stage", "files"],
                       cwd=self.base, env=env, capture_output=True, check=True)
        command = ["bash", ota.ROOT / "scripts/sf-transfer.sh", "files", f"p3s/{tag}"]

        def run(**overrides):
            return subprocess.run(command, cwd=self.base, env={**env, **overrides},
                                  capture_output=True, text=True)

        staged = self.base / "files" / "p3s" / tag
        hidden = staged / ".unrelated"
        hidden.write_text("leave this local")
        self.assertEqual(run().returncode, 65)
        hidden.unlink()
        self.assertEqual(run(SF_PROJ="../other").returncode, 64)
        self.assertEqual(run(SF_USER="-oTest").returncode, 64)
        missing = run(DROP_UPLOAD="1")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("missing or different", missing.stderr)
        self.assertNotIn("https://sourceforge.net/", missing.stdout)
        uploaded = run()
        self.assertEqual(uploaded.returncode, 0, uploaded.stderr)
        self.assertIn(f"https://sourceforge.net/projects/fixture/files/p3s/{tag}/", uploaded.stdout)
        self.assertEqual((target / archive.name).read_bytes(), archive.read_bytes())
        self.assertEqual(run().returncode, 0)
        bad = target / "boot.img"
        replacement = b"x" * bad.stat().st_size
        bad.write_bytes(replacement)
        changed = run()
        self.assertNotEqual(changed.returncode, 0)
        self.assertIn("boot.img", changed.stderr)
        self.assertEqual(bad.read_bytes(), replacement)

    def test_paired_build_verifies_each_ssd_output(self):
        scripts = self.base / "scripts"
        scripts.mkdir()
        for name in ("release.sh", "branch-config.sh"):
            shutil.copy(ota.ROOT / "scripts" / name, scripts)
        checkout = self.base / "evox-cnb"
        checkout.mkdir()
        fast = self.base / "ssd"
        (fast / "evox-out").mkdir(parents=True)
        (checkout / "out").symlink_to(fast / "evox-out")
        for name in ("apply-patches.sh", "fetch-and-extract-blobs.sh", "build.sh", "ota.py"):
            cmd = scripts / name
            cmd.write_text('#!/bin/bash\nset -eu\nsource "$BASE_DIR/scripts/branch-config.sh"\n'
                           'echo "$EVO_VARIANT ${0##*/} $resolved_output $*" >> "$BASE_DIR/calls"\n')
            cmd.chmod(0o755)
        for variant, directory in (("p3s", "evox-out"), ("p3sks", "evox-out-p3sks")):
            product = fast / directory / "target/product/p3s"
            product.mkdir(parents=True)
            entry = ota.release(self.archive(variant))
            (product / "p3s.json").write_text(json.dumps({"response": [entry]}))
        subprocess.run([scripts / "release.sh", "build", "both"], check=True, capture_output=True)
        calls = (self.base / "calls").read_text().splitlines()
        self.assertEqual([line for line in calls if " build.sh " in line], [
            f"p3s build.sh {fast}/evox-out all", f"p3sks build.sh {fast}/evox-out-p3sks all"])
        checks = [line for line in calls if " ota.py " in line]
        self.assertEqual(len(checks), 2)
        for call, directory in zip(checks, ("evox-out", "evox-out-p3sks")):
            self.assertEqual(Path(call.split()[3]).resolve().parent,
                             fast / directory / "target/product/p3s")
        self.assertTrue(all(line.endswith("--verify --check-images") for line in checks))

    def test_pair_release_checks_both_models_before_uploading(self):
        scripts = self.base / "scripts"
        scripts.mkdir()
        for name in ("release.sh", "branch-config.sh"):
            shutil.copy(ota.ROOT / "scripts" / name, scripts)
        shutil.copy(ota.ROOT / "scripts/ak-progress.sh", scripts)
        for name in ("ota.py", "upload-sourceforge.sh"):
            cmd = scripts / name
            cmd.write_text('#!/bin/bash\necho "$EVO_VARIANT $OUT_DIR $0 $*" >> "$BASE_DIR/calls"\n')
            cmd.chmod(0o755)
        for variant, output in [("p3s", "out"), ("p3sks", "out-p3sks")]:
            product = self.base / "evox-cnb" / output / "target/product/p3s"
            product.mkdir(parents=True)
            path = self.archive(variant)
            metadata = product / "p3s.json"
            metadata.write_text(json.dumps({"response": [ota.release(path)]}))
        command = [scripts / "release.sh", "publish", "both"]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.base / "calls"
        lines = calls.read_text().splitlines()
        self.assertEqual(len(lines), 8)
        self.assertTrue(all("--preflight" in entry for entry in lines[:2]))
        self.assertTrue(all("--publish-cdn" in entry for entry in lines[2:4]))
        self.assertIn("v12.5-20261227-p3s ", lines[4])
        self.assertTrue(lines[5].endswith("--publish"))
        self.assertIn("v12.5-20261227-p3sks ", lines[6])
        self.assertTrue(lines[7].startswith("p3sks out-p3sks "))
        calls.write_text("")
        subprocess.run([scripts / "release.sh", "cdn", "both"], capture_output=True, check=True)
        self.assertEqual(calls.read_text().count("--publish-cdn"), 2)
        self.assertNotIn("upload-sourceforge", calls.read_text())
        calls.write_text("")
        metadata.write_text(json.dumps({"response": [ota.release(self.archive("p3s"))]}))
        result = subprocess.run(command, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("upload-sourceforge", calls.read_text())
        self.assertNotIn("--publish", calls.read_text())

    def test_reject_wrong_branch_and_cross_flashing(self):
        with patch.dict(os.environ, EVO_BRANCH="cnb-q2"):
            with self.assertRaises(ValueError):
                ota.release(self.archive())
        with patch.dict(os.environ, EVO_VARIANT="p3s"):
            with self.assertRaises(ValueError):
                ota.release(self.archive("p3sks"))
        for variant in ("p3s", "p3sks"):
            with self.assertRaises(ValueError):
                ota.release(self.archive(variant, guards=False))
        for prop in ("pre-build=old", "ota-downgrade=yes", "ota-wipe=yes", "pre-device=p3sks"):
            with self.assertRaises(ValueError):
                ota.release(self.archive(extra=prop))
        with self.assertRaisesRegex(ValueError, "legacy"):
            ota.release(self.archive(date="20261226"))
        path = self.archive("p3sks")
        other = self.archive()
        with self.assertRaisesRegex(ValueError, "differs"):
            ota.check_images(path)
        path.replace(other)
        with self.assertRaisesRegex(ValueError, "assertions"):
            ota.release(other)

    def test_no_rollback_or_zip_replacement(self):
        old = ota.release(self.archive())
        for changes in ({"timestamp": 1}, {"os_patch_level": "2026-11-01"},
                        {"sha256": "bb" * 32}, {"sha256": "cc" * 32, "timestamp": old["timestamp"] + 1}):
            with self.assertRaises(ValueError):
                ota.validate_successor(old, {**old, **changes})
        ota.validate_successor(old, old)

    @patch("scripts.ota.urlopen")
    @patch("scripts.ota.upload_bundle")
    @patch("scripts.ota.check_remote")
    def test_publication_order_and_conditional_write(self, remote, upload, fetch):
        path = self.archive("p3sks")
        entry = ota.release(path)
        client = Mock()
        client.exceptions.NoSuchKey = KeyError
        client.get_object.side_effect = KeyError
        notes = "20261227\nTest notes"
        with self.assertRaises(ValueError):
            ota.publish(client, path, entry, "20261226\nWrong release")
        remote.side_effect = IOError("missing fallback")
        with self.assertRaises(IOError):
            ota.publish(client, path, entry, notes)
        upload.assert_not_called()
        remote.side_effect = [None] * 9 + [IOError("missing primary")]
        with self.assertRaises(IOError):
            ota.publish(client, path, entry, notes)
        client.put_object.assert_not_called()
        remote.side_effect = None
        url = ota.BASE + "/builds/p3sks.json"
        expected = dict(entry, cdn_files=True)
        reply = io.BytesIO(json.dumps({"response": [expected]}).encode())
        reply.url = url
        fetch.return_value = reply
        ota.publish(client, path, entry, notes)
        put = client.put_object.call_args.kwargs
        self.assertEqual(put["IfNoneMatch"], "*")
        self.assertEqual(put["Key"], "builds/p3sks.json")
        self.assertEqual(json.loads(put["Body"])["changelog"], notes)
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, url)
        self.assertEqual(request.get_header("User-agent"), ota.AGENT)

    def test_head_only_rejects_untrusted_redirects_and_size_mismatch(self):
        path = self.archive()
        entry = ota.release(path)
        expected = str(path.stat().st_size)
        request = Request(entry["mirrors"][0], method="HEAD")
        handler = ota.HeadOnly()
        redirect = handler.redirect_request(request, None, 302, "", {},
                                            "https://mirror.dl.sourceforge.net/project/file.zip")
        self.assertEqual(redirect.get_method(), "HEAD")
        for url in ["http://mirror.sourceforge.net/a", "https://sourceforge.net.other.host/a",
                    "https://user@mirror.sourceforge.net/a", "https://example.org/"]:
            with self.assertRaises(ValueError):
                handler.redirect_request(request, None, 302, "", {}, url)
        with self.assertRaises(ValueError):
            handler.redirect_request(Request(entry["download"], method="HEAD"),
                                     None, 302, "", {}, entry["mirrors"][0])
        with patch("scripts.ota.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.headers = {"Content-Length": expected, "Accept-Ranges": "bytes"}
            response.status = 200
            response.url = entry["download"]
            ota.check_remote(entry["download"], path)
            self.assertEqual(opener.return_value.open.call_args.args[0].get_method(), "HEAD")
            response.read.assert_not_called()
            response.headers["Content-Length"] = "1"
            with self.assertRaises(ValueError):
                ota.check_remote(entry["download"], path)

    def test_bundle_rejects_unreviewed_changes_before_writing(self):
        path = self.archive()
        entry = dict(ota.release(path), mirrors=[])
        client = Mock()
        client.exceptions.NoSuchKey = KeyError
        client.get_object.side_effect = KeyError
        pin = self.base / "ota/checksums/v12.5-20261227-p3s.sha256"
        pin.parent.mkdir(parents=True)
        pin.write_text("wrong checksum")
        with patch.object(ota, "ROOT", self.base), self.assertRaisesRegex(ValueError, "reviewed"):
            ota.publish(client, path, entry, "20261227\nChangelog", cdn_only=True)
        client.create_multipart_upload.assert_not_called()
        client.put_object.assert_not_called()

    def test_bundle_retry_keeps_existing_mirrors_and_preserves_exact_bytes(self):
        path = self.archive()
        entry = ota.release(path)
        current = dict(entry, cdn_files=True)
        client = Mock()
        client.get_object.return_value = {"ETag": "old", "Body": io.BytesIO(
            json.dumps({"response": [current]}).encode())}
        with patch("scripts.ota.upload_bundle") as upload, patch("scripts.ota.check_remote") as heads, \
                patch("scripts.ota.promote_feed") as promote:
            ota.publish(client, path, dict(entry, mirrors=[]), "20261227\nChanges", cdn_only=True)
            self.assertEqual(promote.call_args.args[3], current)
            self.assertEqual(promote.call_args.args[2], {"IfMatch": "old"})
            self.assertEqual(len(upload.call_args.args[2]), 9)
            self.assertEqual(heads.call_count, 9)
            self.assertTrue(all(call.args[0].startswith(ota.BASE + "/") for call in heads.call_args_list))
        first = self.base / "first"
        second = self.base / "second"
        ota.stage_files(path, entry, first)
        for image in ota.IMAGES:
            os.utime(path.parent / image, (100, 100))
        ota.stage_files(path, current, second)
        self.assertEqual((first / "SHA256SUMS").read_bytes(), (second / "SHA256SUMS").read_bytes())
        with self.assertRaises(FileExistsError):
            ota.stage_files(path, entry, second)

    def test_bundle_preflights_all_names_and_retries_only_missing_files(self):
        paths = [self.base / name for name in ("first", "other")]
        for p in paths:
            p.write_bytes(p.name.encode())
        files = {p: ota.file_hash(p) for p in paths}
        with patch("scripts.ota.upload_file") as upload, patch("scripts.ota.needs_upload") as needs:
            needs.side_effect = [True, ValueError("conflict")]
            with self.assertRaisesRegex(ValueError, "conflict"):
                ota.upload_bundle(Mock(), "prefix/", files)
            upload.assert_not_called()
            needs.side_effect = [False, True, False, False]
            ota.upload_bundle(Mock(), "prefix/", files)
            upload.assert_called_once()
            self.assertEqual(upload.call_args.args[1:4], (paths[1], "prefix/other", files[paths[1]]))
            self.assertEqual(upload.call_args.args[-1].total, paths[1].stat().st_size)
            needs.side_effect = [False, False, True]
            with self.assertRaisesRegex(ValueError, "Missing R2 object"):
                ota.upload_bundle(Mock(), "prefix/", files)

    @patch("scripts.ota.PART", 8)
    @patch.dict(os.environ, EVO_R2_WORKERS="2")
    def test_upload_checks_exact_body_and_preserves_multipart_order(self):
        data = bytes(range(47))
        path = self.base / "boot.img"
        path.write_bytes(data)
        client = Mock()
        client.create_multipart_upload.return_value = {"UploadId": "test"}
        uploaded = {}

        def send(PartNumber, Body, **kwargs):
            uploaded[PartNumber] = Body.read()
            return {"ETag": f"part{PartNumber}"}

        client.upload_part.side_effect = send
        meter = ota.TransferMeter(len(data))
        ota.upload_file(client, path, path.name, ota.file_hash(path), meter)
        result = client.complete_multipart_upload.call_args.kwargs
        self.assertEqual(result["IfNoneMatch"], "*")
        self.assertEqual(result["MultipartUpload"]["Parts"],
                         [dict(PartNumber=n, ETag=f"part{n}") for n in range(1, 7)])
        self.assertEqual(b"".join(uploaded[n] for n in sorted(uploaded)), data)
        self.assertEqual(meter.done, len(data))
        client.abort_multipart_upload.assert_not_called()

    @patch("scripts.ota.PART", 8)
    def test_changed_files_cannot_complete_under_reviewed_sha256(self):
        path = self.base / "boot.img"
        for length in (4, 20):
            path.write_bytes(b"A" * length)
            pin = ota.file_hash(path)
            path.write_bytes(b"B" * length)
            client = Mock()
            client.create_multipart_upload.return_value = {"UploadId": "fixture"}
            with self.assertRaisesRegex(ValueError, "changed"):
                ota.upload_file(client, path, path.name, pin, ota.TransferMeter(length))
            client.put_object.assert_not_called()
            client.complete_multipart_upload.assert_not_called()
            self.assertEqual(client.abort_multipart_upload.call_count, int(length >= ota.PART))

    def test_multipart_failure_aborts_upload(self):
        path = self.archive()
        entry = ota.release(path)
        client = Mock()
        class Missing(Exception):
            response = {"ResponseMetadata": {"HTTPStatusCode": 404}}
        client.exceptions.ClientError = Missing
        client.head_object.side_effect = Missing()
        client.create_multipart_upload.return_value = {"UploadId": "test"}
        client.upload_part.side_effect = IOError("offline")
        with self.assertRaises(IOError):
            ota.upload_zip(client, path, entry)
        client.abort_multipart_upload.assert_called_once()
        client.complete_multipart_upload.assert_not_called()
        client.put_object.assert_not_called()


if __name__ == "__main__":
    unittest.main()
