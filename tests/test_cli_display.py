"""Offline CLI and rendering regression tests using synthetic markers only."""
import contextlib
import io
import signal
import sys
import types
import unittest
from unittest.mock import patch, call, Mock

# Allow source-only tests on machines without the native D-Bus binding.
try:
    import dbus
except ImportError:
    dbus = types.ModuleType("dbus")
    dbus.SessionBus = lambda: None
    sys.modules["dbus"] = dbus

from pylyrics import cli, display, media
from pylyrics.lyrics import LyricLine


BUS = "org.mpris.MediaPlayer2.fixture"
LINES = [LyricLine(0, "marker A"), LyricLine(2, "marker B")]


def now(position=0, title="fixture", playing=True):
    return media.NowPlaying(title, "dummy", "", 4_000_000,
                            int(position * 1_000_000), "Fixture", playing)


class OfflineCliTests(unittest.TestCase):
    def setUp(self):
        for target in ("requests.sessions.Session.request", "socket.socket",
                       "socket.create_connection", "pylyrics.media._get_bus"):
            blocker = patch(target, side_effect=AssertionError("unexpected external access"))
            blocker.start()
            self.addCleanup(blocker.stop)

    def test_help(self):
        with patch.object(sys, "argv", ["pylyrics", "--help"]), contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as raised:
                cli.main()
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("--list-players", out.getvalue())

    def test_sigint_while_waiting_for_player(self):
        def interrupt(_delay):
            signal.raise_signal(signal.SIGINT)

        with patch.object(sys, "argv", ["pylyrics"]), \
                patch.object(cli, "get_now_playing", return_value=None), \
                patch.object(cli.time, "sleep", side_effect=interrupt), \
                patch.object(cli, "fetch_lyrics") as fetch, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                cli.main()
        self.assertEqual(raised.exception.code, 0)
        fetch.assert_not_called()

    def test_list_players(self):
        with patch.object(sys, "argv", ["pylyrics", "--list-players"]), patch.object(cli, "list_players", return_value=[BUS]), contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main()
        self.assertIn(BUS, out.getvalue())

    def test_media_discovery_and_selection_with_fake_bus(self):
        bus = Mock()
        bus.list_names.return_value = ["other.bus", BUS]
        properties = Mock()
        properties.Get.side_effect = lambda interface, key: {
            "Metadata": {"xesam:title": "fixture", "xesam:artist": ["dummy"],
                         "mpris:length": 4_000_000},
            "PlaybackStatus": "Playing",
            "Position": 2_000_000,
        }[key]
        with patch.object(media, "_get_bus", return_value=bus), patch.object(dbus, "Interface", return_value=properties, create=True):
            self.assertEqual(media.list_players(), [BUS])
            self.assertEqual(media.get_now_playing(BUS), now(position=2))
            self.assertEqual(media.get_now_playing(), now(position=2))
        bus.get_object.assert_called_with(BUS, media.MPRIS_PATH)

    def test_cli_selected_player_pipe_reaches_display(self):
        with patch.object(sys, "argv", ["pylyrics", "--player", BUS, "--pipe"]), patch.object(cli, "get_now_playing", side_effect=[now(), KeyboardInterrupt]) as poll, patch.object(cli, "fetch_lyrics", return_value=LINES), patch.object(cli, "display_pipe") as pipe:
            with self.assertRaises(SystemExit) as raised:
                cli.main()
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(poll.call_args_list, [call(BUS), call(BUS)])
        pipe.assert_called_once_with(LINES, now(), BUS)

    def test_sigint_stops_pipe_without_starting_another_track_lookup(self):
        def interrupt(_delay):
            signal.raise_signal(signal.SIGINT)

        with patch.object(sys, "argv", ["pylyrics", "--pipe"]), \
                patch.object(cli, "get_now_playing", side_effect=[now(), AssertionError("restarted after Ctrl+C")]), \
                patch.object(cli, "fetch_lyrics", return_value=LINES) as fetch, \
                patch.object(display, "get_now_playing", return_value=now()), \
                patch.object(display.time, "sleep", side_effect=interrupt), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as raised:
                cli.main()
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(out.getvalue(), "marker A\n")
        fetch.assert_called_once()

    def test_pipe_selection_and_changed_lines(self):
        with patch.object(display, "get_now_playing", side_effect=[now(), now(1), now(1, playing=False), now(2), now(title="next")]) as poll, patch.object(display.time, "sleep"), contextlib.redirect_stdout(io.StringIO()) as out:
            display.display_pipe(LINES, now(), BUS)
        self.assertEqual(out.getvalue(), "marker A\nmarker B\n")
        self.assertEqual(poll.call_args_list, [call(BUS)] * 5)

    def test_intro_has_no_active_cue(self):
        cues = [LyricLine(2, "marker A"), LyricLine(5, "marker B")]
        self.assertEqual(display._find_active_line([], 0), -1)
        self.assertEqual(display._find_active_line(cues, 1.99), -1)
        self.assertEqual(display._find_active_line(cues, 2), 0)
        frame = display._build_frame(cues, -1, now(), 80, 24)
        self.assertFalse(any(display._BG_BLUE in row for row in frame))

    def test_pipe_waits_for_first_cue_after_seek_back(self):
        cues = [LyricLine(2, "marker A"), LyricLine(5, "marker B")]
        positions = [0, 1, 2, 4, 5, 0, 2]
        frames = [now(pos) for pos in positions] + [now(title="next")]
        output = io.StringIO()
        snapshots = []
        with patch.object(display, "get_now_playing", side_effect=frames), \
                patch.object(display.time, "sleep", side_effect=lambda _: snapshots.append(output.getvalue())), \
                contextlib.redirect_stdout(output):
            display.display_pipe(cues, now(), BUS)
        self.assertEqual(snapshots, ["", "", "marker A\n", "marker A\n",
                                    "marker A\nmarker B\n", "marker A\nmarker B\n",
                                    "marker A\nmarker B\nmarker A\n"])

    def test_interactive_clock_advances_and_restores_same_cue_after_reconnect(self):
        # Exercise the actual interactive loop without a terminal, media bus or HTTP.
        output = io.StringIO()
        updates = []

        def playback():
            for sample in [now(), now(.5), now(1), None, now(1)]:
                start = output.tell()
                yield sample
                updates.append(output.getvalue()[start:])
            raise KeyboardInterrupt

        with patch.object(display, "get_now_playing", side_effect=playback()), \
                patch.object(display.time, "sleep"), \
                patch.object(display, "_term_size", return_value=(80, 24)), \
                patch.object(display.sys, "stdin", Mock(fileno=lambda: 0)), \
                patch.object(display.termios, "tcgetattr", side_effect=display.termios.error()), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(KeyboardInterrupt):
                display.display_lyrics(LINES, now(), BUS)
        self.assertIn("0:00 / 0:04", updates[0])
        self.assertEqual(updates[1], "")  # same second, no redundant output
        self.assertIn("0:01 / 0:04", updates[2])
        self.assertNotIn("marker A", updates[2])  # only the header changed
        self.assertIn("No media player detected.", updates[3])
        self.assertIn("marker A", updates[4])

    def test_frame_and_diff(self):
        self.assertEqual(display._find_active_line(LINES, 1.99), 0)
        self.assertEqual(display._find_active_line(LINES, 2), 1)
        frame = display._build_frame(LINES, 1, now(2), 80, 24)
        self.assertEqual(len(frame), 24)
        self.assertTrue(any("marker B" in row and display._BG_BLUE in row for row in frame))
        self.assertIn("0:02 / 0:04", frame[0])
        out = io.StringIO()
        display._write_diff(out, [], frame)
        self.assertIn(display._SYNC_START, out.getvalue())
        out = io.StringIO()
        display._write_diff(out, frame, frame)
        self.assertEqual(out.getvalue(), "")

    def test_no_player_status(self):
        frame = display._build_status("No media player detected.", None, 80, 24)
        self.assertEqual(len(frame), 24)
        self.assertTrue(any("No media player detected." in row for row in frame))
