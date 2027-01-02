from importlib import util
from pathlib import Path
import unittest

spec = util.spec_from_file_location(
    "prepare_ril_blob", Path(__file__).parents[1] / "scripts/prepare-ril-blob.py")
ril = util.module_from_spec(spec)
spec.loader.exec_module(ril)


class RilBlobTest(unittest.TestCase):
    def blob(self, copies):
        return b"".join(b"\0" + bytes.fromhex(old) * count
                        for (old, _, _), count in zip(ril.EDITS, copies))

    def test_edits_keep_size_and_replace_every_match(self):
        data = self.blob((1, 3))
        patched = ril.edit(data)
        self.assertEqual(len(patched), len(data))
        for old, new, count in ril.EDITS:
            self.assertEqual(patched.count(bytes.fromhex(old)), 0)
            self.assertEqual(patched.count(bytes.fromhex(new)), count)

    def test_refuses_an_unexpected_blob(self):
        with self.assertRaises(SystemExit):
            ril.edit(self.blob((1, 2)))


if __name__ == "__main__":
    unittest.main()
