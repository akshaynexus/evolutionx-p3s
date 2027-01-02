import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATHS = {
    "app.system": "/system/app/Music/Music.apk",
    "app.product": "/product/priv-app/Feed/Feed.apk",
    "app.ext": "/system_ext/app/Tool/Tool.apk",
    "app.updated": "/data/app/~~abc/app.updated-1/base.apk",
    "app.vendor": "/vendor/app/Radio/Radio.apk",
}


def run(listed, previous=""):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "mod").mkdir()
        (tmp / "list").write_text(listed)
        (tmp / "previous").write_text(previous)
        # Stand in for the installer helpers and Android's package manager.
        cases = "".join(f"{name}) echo package:{path} ;; " for name, path in PATHS.items())
        script = (
            'ui_print() { echo "$1"; }\n'
            'abort() { echo "$1"; exit 1; }\n'
            f'pm() {{ case "$2" in {cases} *) return 1 ;; esac; }}\n'
            f'. "{ROOT}/tools/debloat/customize.sh"\n'
            'echo "REPLACE:$REPLACE"\n'
        )
        env = {**os.environ, "MODPATH": str(tmp / "mod"), "DEBLOAT_LIST": str(tmp / "list"),
               "DEBLOAT_PREVIOUS": str(tmp / "previous")}
        done = subprocess.run(["sh", "-c", script], env=env, capture_output=True, text=True)
        replaced = []
        for line in done.stdout.splitlines():
            if line.startswith("REPLACE:"):
                replaced = line[8:].split()
        return done.returncode, replaced, done.stdout


class DebloatTests(unittest.TestCase):
    def test_maps_each_partition_and_skips_the_rest(self):
        code, replaced, out = run("app.system # comment\r\napp.product\napp.ext\n"
                                  "app.updated\napp.vendor\napp.missing\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(replaced, ["/system/app/Music", "/system/product/priv-app/Feed",
                                    "/system/system_ext/app/Tool"])

    def test_reinstall_keeps_apps_already_hidden(self):
        code, replaced, out = run("app.gone\napp.system\n", "app.gone /product/app/Gone\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(replaced, ["/system/product/app/Gone", "/system/app/Music"])

    def test_nothing_to_remove_fails_the_install(self):
        code, replaced, _ = run("app.missing\n")
        self.assertEqual((code, replaced), (1, []))


if __name__ == "__main__":
    unittest.main()
