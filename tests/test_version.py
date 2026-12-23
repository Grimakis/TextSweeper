import unittest

from tools.version import version_of


def parse(label):
    return version_of(f'1 CLEAR:VE$="{label}":CLS\r\n'.encode())


class VersionTests(unittest.TestCase):
    def test_start_without_clear(self):
        self.assertEqual(version_of(b'1 VE$="3.0.0-alpha.2":CLS'), parse("3.0.0-alpha.2"))

    def test_prerelease_order(self):
        labels = ["3.0.0-dev.14", "3.0.0-alpha.1", "3.0.0-alpha.10", "3.0.0"]
        versions = [parse(label) for label in labels]
        self.assertEqual(list(map(str, versions)), labels)
        for earlier, later in zip(versions, versions[1:]):
            self.assertLess(earlier.order(), later.order())

    def test_bump_keeps_stage_until_release(self):
        self.assertEqual(str(parse("3.0.0-dev.14").next_build()), "3.0.0-dev.15")
        self.assertEqual(str(parse("3.0.0-alpha.1").next_build()), "3.0.0-alpha.2")
        self.assertEqual(str(parse("3.0.0").next_build()), "3.0.1-dev.1")

    def test_alpha_needs_a_positive_number(self):
        for suffix in ("alpha", "alpha.0", "alpha.01"):
            with self.assertRaises(ValueError):
                parse("3.0.0-" + suffix)
