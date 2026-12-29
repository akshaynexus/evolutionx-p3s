"""Failure guards and a real copy-on-write mount test for both cnb products."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class KoreanReuse(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.tree = base / "android source"
        self.tree.mkdir()
        self.primary = base / "fast out"
        self.secondary = base / "fast out-p3sks"
        self.primary.mkdir()
        (self.tree / "out").symlink_to(self.primary)
        self.scripts = base / "scripts"
        self.scripts.mkdir()
        self.env = dict(PATH=os.defpath, HOME=tmp.name, EVO_ROOT=str(self.tree),
                        EVO_VARIANT="p3sks", AKCODE_PROGRESS="0")
        for name in ("branch-config.sh", "build-korean.sh", "release.sh"):
            shutil.copyfile(ROOT / "scripts" / name, self.scripts / name)
        for name in ("apply-patches.sh", "fetch-and-extract-blobs.sh", "ota.py"):
            stub = self.scripts / name
            stub.write_text("#!/bin/bash\nexit 0\n")
            stub.chmod(0o755)
        (self.scripts / "build.sh").write_text("""#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/branch-config.sh"
[[ "$OUT_DIR" == out && "$MODEL" == SM-G998N && "$1" == all ]]
test -e "$EVOX_PRIMARY_OUT_RO/target/product/p3s/old.img"
test ! -e out/target/product/p3s/old.img
for name in kernel vendor device; do test ! -e "out/soong/.intermediates/$name"; done
test -s out/.siso_fs_state
test -s out/.module_paths/files.db
test -s out/host/tool
mkdir -p "$OUT_PROD" out/soong/.temp
printf 'generated' >out/soong/.temp/gen
python3 -c 'import os; os.rename("out/soong/.temp/gen","out/soong/.intermediates/packages/gen")'
printf '+N' >>out/soong/.intermediates/frameworks/data
printf '%s' '{"response":[{"filename":"EvolutionX-17.0-20261229-p3sks-12.5-Unofficial.zip"}]}' >"$OUT_PROD/p3s.json"
""")
        self.data = Path("soong/.intermediates/frameworks/data")
        for path in (self.data, "host/tool", ".siso_fs_state", ".siso_deps",
                     ".siso_lock", ".lock", ".module_paths/files.db", "target/product/p3s/old.img",
                     *("soong/.intermediates/" + d + "/data"
                       for d in ("device", "vendor", "kernel", "packages"))):
            dst = self.primary / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(b"common")
        self.previous = self.primary / "target/product/p3s/previous_build_config.mk"
        self.previous.write_text("PREVIOUS_BUILD_CONFIG := lineage_p3s-userdebug\n")

    def command(self, *args, **env):
        return subprocess.run(["bash", self.scripts / args[0], *args[1:]], cwd=self.scripts,
                              env={**self.env, **env}, text=True, capture_output=True)

    def test_requires_private_mount_and_exact_variant(self):
        self.secondary.mkdir()
        (self.secondary / ".evox-variant").write_text("p3sks\n")
        for env in (dict(OUT_DIR="out"), dict(OUT_DIR="out", EVOX_PRIMARY_OUT_RO="/tmp"),
                    dict(EVO_VARIANT="p3s", OUT_DIR=str(self.secondary))):
            self.assertNotEqual(self.command("branch-config.sh", **env).returncode, 0)
        self.assertNotEqual(self.command("build-korean.sh", EVO_BRANCH="cnb-q2").returncode, 0)
        self.assertNotEqual(self.command("build-korean.sh", EVO_VARIANT="p3s").returncode, 0)
        (self.secondary / ".evox-variant").write_text("p3sks\np3s\n")
        self.assertNotEqual(self.command("branch-config.sh").returncode, 0)

    def test_existing_tree_and_aliases_are_preserved(self):
        self.secondary.mkdir()
        (self.secondary / "work").write_text("local")
        self.assertNotEqual(self.command("build-korean.sh", "all").returncode, 0)
        self.assertEqual((self.secondary / "work").read_text(), "local")
        (self.tree / "out-p3sks").symlink_to(self.primary)
        self.assertNotEqual(self.command("build-korean.sh", "all").returncode, 0)
        self.assertFalse((self.primary / ".evox-variant").exists())

    def test_busy_or_wrong_product_refuses_seeding(self):
        # Stub bwrap in this test so the preflight runs on hosts without it.
        tool = self.scripts / "bwrap"
        tool.write_text("#!/bin/bash\nexit 5\n")
        tool.chmod(0o755)
        env = dict(PATH=str(self.scripts) + ":" + os.defpath)
        for lock in (".lock", ".siso_lock"):
            with (self.primary / lock).open() as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                self.assertNotEqual(self.command("build-korean.sh", **env).returncode, 0)
                self.assertFalse(self.secondary.exists())
        self.previous.write_text("PREVIOUS_BUILD_CONFIG := lineage_p3sks-userdebug\n")
        self.assertNotEqual(self.command("build-korean.sh", **env).returncode, 0)
        self.assertFalse(self.secondary.exists())

    def test_reflink_failure_leaves_no_output(self):
        for name in ("cp", "bwrap"):
            tool = self.scripts / name
            tool.write_text("#!/bin/bash\nexit 15\n")
            tool.chmod(0o755)
        run = self.command("build-korean.sh", PATH=str(self.scripts) + ":" + os.defpath)
        self.assertEqual(run.returncode, 15, run.stderr)
        self.assertFalse(self.secondary.exists())
        self.assertFalse(list(self.secondary.parent.glob("*.seed.*")))

    def test_real_release_reuses_independent_copy(self):
        if not shutil.which("bwrap") or subprocess.run(
                ["bwrap", "--ro-bind", "/", "/", "--", "true"], capture_output=True).returncode:
            self.skipTest("bubblewrap not available")
        if subprocess.run(["cp", "--reflink=always", self.primary / self.data,
                           self.tree / "probe"], capture_output=True).returncode:
            self.skipTest("set TMPDIR to a filesystem supporting reflinks")
        for i, env in enumerate((dict(EVOX_REUSE_P3S="1"), {}), start=1):
            run = self.command("release.sh", "build", "p3sks", **env)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertEqual((self.secondary / self.data).read_bytes(), b"common" + b"+N" * i)
            self.assertEqual((self.primary / self.data).read_bytes(), b"common")
            self.assertFalse((self.secondary / self.data).samefile(self.primary / self.data))
            self.assertTrue((self.tree / "out").samefile(self.primary))
            self.assertFalse((self.primary / "target/product/p3s/p3s.json").exists())
            entry = json.loads((self.secondary / "target/product/p3s/p3s.json").read_text())
            self.assertIn("-p3sks-", entry["response"][0]["filename"])


if __name__ == "__main__":
    unittest.main()
