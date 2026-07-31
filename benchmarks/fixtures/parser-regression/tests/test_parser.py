from __future__ import annotations

import unittest

from src.parser import parse_settings


class ParserTests(unittest.TestCase):
    def test_simple_settings(self) -> None:
        self.assertEqual(parse_settings("mode=strict,retries=2"), {"mode": "strict", "retries": "2"})

    def test_quoted_separator(self) -> None:
        self.assertEqual(
            parse_settings('title="alpha,beta",mode=strict'),
            {"title": "alpha,beta", "mode": "strict"},
        )


if __name__ == "__main__":
    unittest.main()

