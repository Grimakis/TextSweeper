import subprocess
import sys
import unittest
from pathlib import Path

from tools.hex_to_data import hex_to_data


class HexToDataTests(unittest.TestCase):
    def test_documented_commented_input(self):
        self.assertEqual(
            hex_to_data("21 C0 FC ; LXI H, FCC0H\n01 40 01 ; LXI B, 320D\n7E ; MOV A,M"),
            {"data_statement": "DATA 33,192,252,1,64,1,126", "byte_count": 7},
        )

    def test_comment_only_input(self):
        self.assertIsNone(hex_to_data("  ; comment\n"))

    def test_rejects_invalid_bytes(self):
        for token in ("100", "0x21", "F!", "21,22", "GG"):
            with self.subTest(token=token):
                with self.assertRaisesRegex(ValueError, "Invalid hex byte"):
                    hex_to_data(f"21 {token}")

    def test_cli_rejects_invalid_stdin_without_partial_output(self):
        script = Path(__file__).resolve().parents[1] / "tools" / "hex_to_data.py"
        result = subprocess.run(
            [sys.executable, str(script)],
            input="21 100",
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Invalid hex byte '100'", result.stderr)
