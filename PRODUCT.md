<!-- impeccable:product-schema 1 -->

# Creative data storage

Facts marked (inferred) come from the code and the plan. The owner did not state them.

## Platform

web

## Stack

One self-contained HTML file, built by `dashboard/build.py` from a template and the benchmark results. No framework and no network requests.

## Users

People who find the page on the owner's website and are curious about unusual ways to store data (inferred). The owner also uses it to choose the "Most creative" award.

## Product Purpose

The page shows 36 lossless ways to store a file in another medium, and the results of a benchmark whose rules were fixed first. It works when a reader understands one method by looking at it and can find any score (inferred).

## Positioning

Every example on the page is a real carrier that decodes to the same text, and every number comes from one recorded benchmark run.

## Operating Context

The page works as a private Claude artifact, on GitHub Pages, and opened from disk.

## Capabilities and Constraints

- Official winners for each medium and metric. There is no winner across media.
- Weight sliders for exploration. The official scores stay visible.
- A viewer that marks where the data is in 17 carriers that try to look ordinary.
- The "Most creative" award stays "not chosen yet" until the owner writes a name in `awards.json`.

## Evidence on Hand

- `results/results.json` and `results/raw.json`: the official run.
- `dashboard/blind_check.json`: the opinion of one AI agent. It is not a score.
- There are no user tests, no tests with real phones or scanners, and nobody listened to the sounds. Do not claim any of these.

## Product Principles

- The carriers are the subject. The page around them stays quiet.
- Every number can be traced to the results file.
- Weak points are stated next to the result.

## Accessibility & Inclusion

Text contrast is at least 4.5:1 in both themes. Colour is never the only signal. Videos that flicker fast do not start on their own, and reduced motion is respected.
