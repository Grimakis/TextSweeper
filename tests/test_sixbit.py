import unittest

from tools.sixbit import decode, encode


class SixBitTests(unittest.TestCase):
    def test_basic_string_lengths(self):
        # 191 input bytes occupy exactly 255 characters, the ROM limit.
        for size in range(192):
            with self.subTest(size=size):
                data = bytes((149 * i + size) % 256 for i in range(size))
                text = encode(data)
                self.assertTrue(all('#' <= ch <= 'b' for ch in text))
                self.assertEqual(len(text) * 3 // 4, size)
                self.assertEqual(decode(text), data)

    def test_group_order(self):
        # Leading short group, then high pairs 01, 10 and 11 in one header.
        self.assertEqual(encode(bytes([0, 64, 128, 192])), '##>###')

    def test_invalid_symbols_or_missing_payload(self):
        for text in ('#', '#####', '"#', '#c'):
            with self.assertRaises(ValueError):
                decode(text)
