# Bytes in Disguise

See the dashboard: <https://mishrakushal.github.io/bytes-in-disguise/>

Any medium with states that you can tell apart can store a file. This project stores files in 36 of them, such as bird song, chess games, knitting patterns and sudoku grids. Every method gives back every byte, up to the file sizes under [Limits](#limits).

A benchmark compares the methods. Its rules were fixed before the official run. `dashboard/index.html` shows the results and a small example of each method. The page draws some of the text files, such as the calendar and the chess game, and keeps the raw file below the drawing. The dashboard is one file, and you can open it without a server or a network connection.

## Results

| Medium | Methods | Balanced winner | Score |
|---|---|---|---|
| Sound | 3 | Multi-tone modem | 74.6 |
| Video | 4 | Pixel-grid video | 85.8 |
| Image | 5 | Pixel-grid PNG | 91.3 |
| Text | 7 | Emoji | 89.2 |
| Games | 5 | Card decks | 83.3 |
| Physical | 5 | Bead strings | 93.3 |
| Structured files | 7 | 3D mesh | 81.7 |

The score is 45% density, 45% survival after damage and 10% speed. The damage tests depend on the medium, so do not compare scores between media.

Density decided almost everything, because 537 of 540 damage tests passed. The three failures are all from the typography method: a copy as plain text removes its data. The "Most creative" award is a person's choice, and nobody has made it yet.

## Run it

You need [uv](https://docs.astral.sh/uv/) and `ffmpeg`. The official run used ffmpeg 9.1.

```bash
uv sync
uv run cds list
uv run cds encode chess_games samples/jingle_bells.txt games.pgn
uv run cds decode chess_games games.pgn copy.txt
uv run cds roundtrip samples/jingle_bells.txt
```

`roundtrip` encodes and decodes a file with every method and compares the bytes. To test only some methods, add their names after the file.

## How it works

Every method uses the same frame: the length of the data, the first 8 bytes of its SHA-256 checksum, and the data. It then adds error correction. A decoder reads only the carrier (the file that holds the data). It returns the original bytes or raises `DecodeError`.

Seventeen of the methods try to look like ordinary files. Before the data goes into the carrier, it is mixed with a fixed public sequence, so zeros and repeated text leave no visible pattern. This is not encryption. Anyone with this code can read the data.

Each method is one module in `src/cds/methods/` with an `encode` and a `decode` function.

## Run the benchmark

[`bench/BENCHMARK.md`](bench/BENCHMARK.md) has the full rules.

```bash
uv run python -m bench.run
uv run python -m bench.score
```

The first command stops if a file in `bench/` or `src/` has uncommitted changes. It writes `results/raw.json`, and the second command turns that file into `results/results.json`.

To rebuild the dashboard:

```bash
uv run python -m dashboard.examples
uv run python -m dashboard.trace
uv run python -m dashboard.build
```

The first command makes the example files. The second one finds the symbols that hold each letter of "Jingle". The third one writes `dashboard/index.html`. A push to `main` puts that file on GitHub Pages.

The text of the dashboard also holds the full lyrics, in invisible characters after its words. To read them, copy the whole page, paste it into `page.txt`, and run this command:

```bash
uv run cds decode zero_width page.txt song.txt
```

To run the checks:

```bash
uv run pytest -n auto
uv run ruff check
uv run ruff format --check
uv run mypy src bench dashboard
```

## Limits

The error correction was tuned against the same types of damage that the benchmark uses, with different random seeds. A survival score of 100 means that a method passed these tests at this strength. It says nothing about other damage. Speeds come from one computer.

Nobody listened to the sounds or watched the videos in motion. No real phone, scanner, loom or needle was used.

Most of the 17 hidden methods do not hide well. One AI agent looked at them without knowing the methods, next to 17 similar files without data. At first look it called 9 of the 17 carriers suspicious, and 15 after a closer look. For the harmless files, the numbers were 1 and 3. Only the bookshelf and the sudoku book looked ordinary both times.

The benchmark stops at 100 KB. Seven methods cannot store files much larger than that:

| Method | Largest file, about |
|---|---|
| Sudoku book | 168 KB |
| Calendar (ICS) | 185 KB |
| Rubik's Cube | 280 KB |
| Recipe book, source code | 344 KB |
| File metadata | 368 KB |
| GPX track | 495 KB |

These seven stop with an error when you encode a larger file. The pixel-grid PNG gives no error. It encodes a file of 990 KB, but the decoder then refuses the picture because it is too large. A file of 900 KB works. No other method was tested above 100 KB.

If another program adds a file to a folder of pictures, such as `.DS_Store` on a Mac, the decoder stops with an error. Delete the extra file and decode again.

Some methods have limits of their own:

- The modem sounds like a hiss, and the MIDI file has no tune. For 100 KB of data, the melody is about 50 MB and the bird song about 32 MB. All chirps start on a constant 56 ms grid.
- The pixel-grid, colour and Morse videos flicker fast. The Christmas lights have far more bulbs than a real house.
- If you lose a whole sheet of QR codes or barcodes, the set cannot be repaired.
- For 100 KB, the bookshelf needs 71 pictures. If one is missing or has a new name, the decoder cannot read the ones after it.
- The landscape looks like a poster with a faint grain, not like a photograph.
- The word story and the zero-width text are sentences with no connection between them. All recipes share one structure, and the source code uses eight templates.
- The typography method uses one-letter tags that are not in the HTML standard.
- The chess games are legal but random. The sudoku grids are already solved.
- Without their legends, the weaving and origami files look like lists of hexadecimal numbers. The origami rule makes each crossing fold flat, but it does not prove that the whole sheet folds.
- The GPX digits are smaller than a GPS receiver can measure. The weather log has more decimals than a real station.
- The calendar file is very large, and it survives only small changes to its times.
- The file metadata method makes empty files with strange owners and permissions.

## Credits

The sample text is "Jingle Bells" by James Lord Pierpont, published in 1857 and in the public domain. The copy comes from [Wikisource](https://en.wikisource.org/wiki/Jingle_Bells).

The dashboard typeface is Schibsted Grotesk, under the SIL Open Font License. The license is in [`dashboard/font-OFL.txt`](dashboard/font-OFL.txt).

The dashboard icons are from [Lucide](https://lucide.dev), under the ISC License. The license is in [`dashboard/icons/LICENSE`](dashboard/icons/LICENSE).
