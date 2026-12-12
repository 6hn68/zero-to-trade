import contextlib
import io
import unittest

from tradekit import cli, load, quote


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCliErrors(unittest.TestCase):
    def test_missing_file_is_one_line_error(self):
        code, _, err = run(["match", "nope.json", "also-nope.json"])
        self.assertEqual(code, 2)
        self.assertIn("error: no such file: nope.json", err)
        self.assertNotIn("Traceback", err)

    def test_negative_quote_rejected(self):
        code, _, err = run(["quote", "--exw", "-5", "--qty", "10"])
        self.assertEqual(code, 2)
        self.assertIn("must not be negative", err)

    def test_size_command_ok(self):
        code, out, _ = run(["size", "12R22.5"])
        self.assertEqual(code, 0)
        self.assertIn("315/80R22.5", out)

    def test_counter_qty_must_be_positive(self):
        with self.assertRaises(ValueError):
            quote.counter(135, "CIF", 104, 0)

    def test_load_unit_kg_must_be_positive(self):
        with self.assertRaises(ValueError):
            load.plan("315/80R22.5", "40HQ", unit_kg=0)


if __name__ == "__main__":
    unittest.main()
