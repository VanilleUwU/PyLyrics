# PyLyrics

A Linux terminal utility for displaying timestamped text in sync with playback.
PyLyrics observes the currently playing track through MPRIS2 over the D-Bus
session bus; it does not play audio itself.

## Features

- Live terminal display with highlighting, scrolling and playback progress.
- Plain-text output for shell pipelines using `--pipe`.
- MPRIS2 player discovery and selection.
- LRC parsing, including repeated timestamps for the same line.

## Requirements

- Linux with Python 3.10 or newer and an active desktop D-Bus session.
- A running media player that implements MPRIS2 and exposes track metadata and playback position.
- An ANSI-capable terminal for the interactive display.
- Python dependencies `dbus-python` and `requests` (installed by pip).
- Internet access for the existing LRCLIB lookup integration.

On Debian/Ubuntu, a source build of `dbus-python` may require native development
packages such as:

```sh
sudo apt install python3-venv python3-dev build-essential pkg-config libdbus-1-dev libglib2.0-dev
```

## Installation

From a local checkout, create an isolated Python environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
pylyrics --help
```

## Command-line interface

| Command | Purpose |
| --- | --- |
| `pylyrics --help` | List command-line options without querying a player. |
| `pylyrics --list-players` | List detected MPRIS2 bus names. |
| `pylyrics` | Start the interactive terminal display. |
| `pylyrics --player <bus-name>` | Select a player using its full MPRIS2 bus name. |
| `pylyrics --pipe` | Emit changed timestamped text lines rather than the interactive view. |

Press Ctrl+C to stop the program.

## Privacy and limitations

During live use, PyLyrics sends track title and artist, and, when available,
album and duration, to the external LRCLIB API for matching. Use the integration
only with text you have permission to access. The project does not include
lyrics, media files, or licenses to third-party content.

Not all players expose accurate positions or metadata, and lookup results may
be unavailable or mismatched. A live session is not an offline mode; timed
text lookup requires the external service. Player selection in pipe mode
currently has a limitation: subsequent playback polling uses automatic player
selection, so results may not follow the requested player when multiple
players are active. Windows and macOS support is not established.

## Development

The code follows a standard `src/` Python package layout:

- [CLI](src/pylyrics/cli.py): command-line entry point.
- [Media](src/pylyrics/media.py): MPRIS2 playback state.
- [Lyrics](src/pylyrics/lyrics.py): LRC parser and lookup integration.
- [Display](src/pylyrics/display.py): terminal rendering and timing.
- [Tests](tests/): offline regression tests.

After installing the package, run the tests:

```sh
python -m unittest discover -s tests -v
```

The parser can also be exercised locally without starting a player or contacting
any website. This uses synthetic markers, not song lyrics:

```python
from pylyrics.lyrics import parse_lrc

lines = parse_lrc("[00:01.50][00:03.00] marker A\n[00:02.00] marker B")
assert [line.time_s for line in lines] == [1.5, 2.0, 3.0]
```

Include offline tests for changes. Mock the media bus and HTTP requests when
testing integrations, and do not commit real lyrics, music, or private player
metadata.

## License

[Apache License 2.0](LICENSE).
