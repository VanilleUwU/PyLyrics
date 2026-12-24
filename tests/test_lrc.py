import unittest

from pylyrics.lyrics import LyricLine, parse_lrc


class LrcTests(unittest.TestCase):
    def test_multiple_times_share_text_and_sort(self):
        self.assertEqual(parse_lrc('[00:12.123][00:01.5] marker'),
                         [LyricLine(1.5, 'marker'), LyricLine(12.123, 'marker')])

    def test_text_metadata_and_empty_lines(self):
        self.assertEqual(parse_lrc('[ar:dummy]\n[00:02.03] [test]\n[00:03]'),
                         [LyricLine(2.03, '[test]'), LyricLine(3, '')])
