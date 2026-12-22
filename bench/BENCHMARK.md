# Benchmark rules

These rules were written before any official result existed. `bench/spec.py` holds the same
rules as constants, and `bench/damage.py` holds the damage tests. `bench/run.py` stops if any
file in `bench/` or `src/` has uncommitted changes. It stores the commit hash in the results.

## Payloads

1 KB is 1,000 bytes. Each method stores 1, 10 and 100 KB of random bytes, plain text, JSON and
zeros. All payloads come from fixed seeds. A method is eligible only if it restores all 12
payloads exactly. Only the random payloads are scored, because random data cannot be compressed.

## Scores

| Metric | Weight | Score, limited to 0..100 |
|---|---|---|
| Density | 45% | `100 * (1 - log10(ratio) / 3)` |
| Survival | 45% | `100 * tests passed / 15` (5 tests x 3 sizes) |
| Speed | 10% | `100 * log10(bytes_per_second / 1000) / 4` |

- `ratio` is the carrier size divided by the payload size. The carrier size is the sum of the
  bytes in all carrier files. Previews that decoding does not need are not written.
- `bytes_per_second` is the payload size divided by the sum of the median encode time and the
  median decode time. There are 5 trials. Each trial runs alone, after a small warm-up in the
  same process. The dashboard also shows the two times separately.
- Each metric is averaged over the 3 sizes and raised to at least 1. The balanced score is the
  weighted geometric mean of the three metrics.
- Scores that are equal at one decimal are a tie, and all tied methods are shown.
- There is no balanced winner across media, because each medium has different damage tests.

## Damage tests

Each test starts from an undamaged carrier with random data. The decoder gets only the damaged
carrier. A decode that takes more than 300 seconds is a failure. A decoder that returns wrong
data, instead of an error, is recorded as `wrong` and also counts as a failure. If an encoder
fails, the method is not eligible. If the damage code itself fails, there is no official result.

The error correction of the methods was tuned against these same damage types, with development
seeds that differ from the official seed. A high survival score therefore means that a method
handles these tests. It does not predict how the method handles other damage.

If a test changes nothing in a carrier (for example, lowercase on a file without letters), it is
a normal test and it still counts. A test that cannot be applied makes survival not comparable,
and the method then gets no balanced score. No such pair exists: every test applies to every
method in its medium.

| Medium | Tests |
|---|---|
| Sound | MP3 at 128 kbps. AAC at 96 kbps. Resample to 22.05 kHz and back. White noise 20 dB below the mean signal power. The first 0.5 seconds are cut. |
| Video | H.264 CRF 23. H.264 CRF 28 at half size. VP9 CRF 32. Conversion to 24 frames per second. 1% of the frames are removed and the gap is closed. |
| Image | JPEG quality 75. Resize to 50%. Gaussian noise, sigma 8. Contrast reduced by 15%. 2% cropped from each edge. |
| Text | Copy as plain text. Unicode NFKC. Lowercase. Whitespace re-wrapped at 80 columns. One block of 1% of the characters is deleted. |
| Games, physical | 5% of the units have one symbol changed. 5% of the units are removed. 5% are duplicated. 5% are swapped with a neighbour. The last 5% are cut off. |
| Structured files | Re-saved with a standard parser. 1% of the records removed. Records shuffled. Numbers rounded by one decimal digit. Names and comments removed. |

Details:

- Sound: after MP3 or AAC, the test converts the file back to WAV with the original format. A
  sound carrier must use at least 32 kHz, so that the 22.05 kHz test really removes something.
- Video: a video carrier must run at 30 frames per second, so that the 24 fps test is real.
- Image: the test damages every image in the folder.
- "Copy as plain text" keeps the visible text of an HTML page. For all files it also removes
  control characters and spaces at line ends.
- "Re-wrapped" joins the lines of each paragraph and breaks them at 80 columns. A blank line
  separates paragraphs.
- At least one unit, record or frame is always damaged.
- Each file in `bench/adapters/` defines the unit, the symbol, the parser and the rounding step
  of one method.
- "Rounded by one decimal digit" applies to measured quantities, such as times, positions and
  readings. A number loses its last printed digit. An integer is rounded to a multiple of 10,
  and minutes to a multiple of 10 minutes. It does not apply to codes, such as a MIDI note
  number or a face index.
- "Names and comments removed" replaces free text (titles, descriptions, comments, file names)
  with nothing, or with a neutral numbered name where the format needs one.
