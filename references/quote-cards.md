# Quote cards

One classic line, one card: an ink composition, the line set in the direction it
is read, and a vermilion seal in the corner it ends in. The type is
`quote-card` (引语卡), named like the other layouts (`one-pager`, `changelog`),
and it owns one 1080×1350 page per case file instead of an A4 sheet.

The compile path is case → HTML → Chromium print → PDF / PNG / manifest.
Chromium is the renderer because the card needs `writing-mode: vertical-rl`,
SVG filters and `mix-blend-mode`; the WeasyPrint this repository pins drops all
three. The PDF keeps its type as text and its ink as vectors.

## Quick start

```bash
python3 scripts/folio.py quote-card --list
python3 scripts/folio.py quote-card --case references/fixtures/quote/qianmen-liushui
python3 scripts/folio.py quote-card --case references/fixtures/quote/true-places --dsf 2
python3 scripts/folio.py quote-card --check dist/quote/true-places
python3 scripts/folio.py quote-card --publish assets/quote
python3 scripts/folio.py quote-card --check-published assets/quote/true-places
```

A build needs the browser stack (`requirements-nightly.txt` plus
`python -m playwright install chromium`). `--check` does not: it reads the
manifest and the HTML only. Run `python3 scripts/folio.py doctor` once to
confirm the faces and the native libraries are present.

| Option | Effect |
|---|---|
| `--case DIR` | Build the case in `DIR` (the directory, or its `card.yaml`). |
| `--out DIR` | Output root; default `dist/quote`. One subdirectory per slug. |
| `--theme NAME` | Scheme for this build; same as `FOLIO_THEME`. |
| `--dsf N` | PNG pixel scale; default 1, `2` gives a 2160×2700 review copy. |
| `--check DIR` | Read a built card and run the gates; writes nothing. |
| `--check-published DIR` | Read a tracked card under `assets/quote/`; needs no browser. |
| `--publish DIR` | Build every official case, then write the published set into `DIR`. |
| `--list` | Print the official cases with their language, writing and seal. |

Both verbs exit non-zero on the first failing case: a build reports the case
error it refused, a check reports every gate the built card breaks.

## The case file

One directory per card, holding `card.yaml`:

```yaml
quote: 门前流水自潺潺，急也向前，缓也向前。
source: 《顺心经》· 佚名
title: 门前流水
art: water
writing: vertical
seal: 向前
seed: 27
```

| Field | Required | Meaning |
|---|---|---|
| `quote` | yes | The line. Its script decides the card's language. |
| `source` | yes | Attribution as it should be printed. Write 佚名 when no author is verifiable; never invent one. |
| `title` | no | The card's name. Used in the page title and, on a Latin card, in the seal. |
| `writing` | no | `vertical` (default) or `horizontal`. A Latin line may only be `horizontal`. |
| `art` | no | Ink composition; `water` is the registered kind. |
| `seal` | no | The seal's content. Two characters on a Chinese card; a name on a Latin card. On a Latin card, Chinese characters are refused. |
| `seed` | no | Fixes the ink composition. Default 19. |
| `slug` | no | Output directory name; defaults to the case directory's name. |

The case is validated before anything renders: a missing `quote` or `source`,
an unknown `writing`, or a Latin line set vertically fails as `Q-CASE-01`.

## Language and writing direction

`language_of()` reads the line: any CJK character makes it `zh`, otherwise
`en`. The language selects the type's metrics and whether the Latin face is
embedded at all — a Chinese card never loads it.

`vertical` sets Chinese in columns from the right edge, breaking at
punctuation: one clause per column, and a clause longer than eight characters
is split without losing a character. `horizontal` sets one left-aligned block.
Chinese there breaks at its punctuation, one clause per line, never through the
middle of a clause. Latin breaks at the same marks, then wraps each clause at
its spaces: wrapped as one run, the column cuts a phrase wherever the measure
runs out (`… any map; true / places never are`), which costs the reader the
phrase the card is about. Latin has no column setting, so `writing: vertical`
on a Latin line is a case error.

## Page, type area and fit

The page never turns. `Geometry` holds one row per writing mode; everything
else derives from it:

| | `vertical` | `horizontal` |
|---|---|---|
| Page | 1080×1350 | 1080×1350 |
| Type area (x, y, w, h) | 0, 176, 940, 770 | 104, 240, 836, 620 |
| Largest type | 96 px | zh 84 px · en 104 px |
| Measure | columns | zh full width; en 639 px (0.765 of the area) |
| Tracking / leading | 0.12 em / 1.0 | zh 0.04 em · 1.45; en −0.01 em · 1.18 |
| Seal corner | lower left | lower right |

Two numbers decide how a horizontal card reads. The **measure** is the width
the line is allowed: a Latin line set across the whole area has no air at
either end, so it sets in a column 0.765 of the area wide. The **ceiling** is
the largest size the language may take, and it is deliberately below what the
page could hold: a block set at the page's bound is a poster, and the point of
the card is that the reader finds the line.

A vertical card computes its column size from the glyph count. A horizontal
card is settled by the browser: the build renders once, the browser searches
down from the ceiling until the block fits the measure and the area height,
the build writes that size into `card.html`, reloads, measures the block's
height, places it, reloads again and re-measures, so the stored HTML is the
page that was printed. The block is placed at
`(900 − height) / 2` from the top — centred on the paper above the ink, never
above the area's top — so a couplet of two lines floats to its optical place
and a tall Latin block is top-aligned. Hanging a short block from the top
margin leaves a void under the line; centring it in the area reads low once the
seal and the source take the bottom.

## The seal

Every card ends with a vermilion seal in the corner its line ends in: the lower
left for columns read right to left, the lower right for a block read across.
84 px square, inset 96 px from the sealed edge and from the bottom. The source
line takes the opposite corner, so the two marks balance each other.

The seal carries type, in the reader's own script:

- **Chinese card** — two characters, stacked. The case may name them with
  `seal:`; otherwise they are the last two characters of the line.
- **Latin card** — the card's own name, in tracked capitals inside the same
  mark. `title`, or `seal:` when the case names it, set over one or two lines
  and sized to the 84 px mark. A translated word would turn the seal into a
  logo, and a Chinese character on an English card is the wrong script; the
  name keeps the mark a seal.

The break goes where the mark sets the name largest, since the longest line
sets the size; even halves break a tie (a person's hand). `Moby Dick` sets at
20 px, `True Places` at 13 px, `Rest Is Silence` at 11 px. The floor is 8 px —
below it the mark holds a smear rather than type — so a name that will not fit
a line of nine letters is refused at load with `Q-CASE-01` and told to name a
shorter `seal:`. At 13 px the letters are 1.2% of the card's width: unreadable
across a room, legible at arm's length, which is what a seal does.

The seal is emitted unconditionally; there is no case without one. Its colour
is 朱砂 `#B83D2E` under every theme, because a seal is pigment on paper rather
than a UI accent. `--check` fails a card whose seal leaves its corner, falls
under 64 px, drifts from the contract box, is not cinnabar, or is missing
(`Q-SEAL-01`…`Q-SEAL-05`).

## Ink and theme

The composition is drawn, not sourced: hand-set centrelines, strokes whose
weight varies along the line, a displacement filter that breaks the edge, and a
fractal-noise paper tile. `seed` fixes it, so the same case always draws the
same ink.

`FOLIO_THEME` (or `--theme`) selects a scheme. Paper, card and the ink ramp
follow it; the mineral pigments (花青 for water, 朱砂 for the seal) do not.

## Fonts

The card's two faces ship with the project, in `assets/fonts/`:

| Face | File | Use |
|---|---|---|
| 汇文明朝体 (Huiwen Mincho) | `HuiwenMincho-Regular.ttf` | Chinese type and the Chinese seal |
| Cormorant Garamond | `CormorantGaramond-Variable.ttf` | Latin type and the Latin seal, on its `wght` axis at 550 |

Nothing is downloaded at build time. `require_faces()` runs before rendering
and raises when a file is missing, because Chromium would otherwise substitute
a system face silently — the card still builds, still looks plausible, and is
the wrong typeface. The `@font-face` descriptors name the family literally:
`var()` in a descriptor is dropped without a warning.

The packaging script leaves both files out of `dist/folio.zip`, which is capped
well below their combined size; a card is built from a checkout. Their licences
are recorded in `third_party/`.

## Outputs

`dist/quote/<slug>/` holds five files:

| File | Notes |
|---|---|
| `card.html` | The printed page, including the settled type size on a horizontal card |
| `card.pdf` | 1080×1350, type as text, ink as vector, fonts subset and embedded |
| `card.png` | Screenshot at `--dsf` (default 1; 2 gives 2160×2700) |
| `card.webp` | The same page 720 px wide, quality 84, for a screen |
| `manifest.json` | `folio.quote-card/1`: case echo and case digest, page and web preview, type box and settled size, theme, seal text/mode/lines/box, sha256 digests of the other four |

`--check` re-reads the manifest and compares it with the files, so a card that
was edited after its build fails `Q-FILE-02`, and one whose case changed since
fails `Q-CASE-03`. Rebuilds are byte-identical for the HTML, the PNG and the
WebP; the PDF differs each time because Chromium stamps `/CreationDate` and
`/ModDate`.

The PNG is the page at print scale, and the paper's grain is noise: no
lossless codec likes noise, so one card costs megabytes that no screen asks
for. A page draws a card about 380 px wide, so the build also writes a 720 px
WebP -- twice the drawn width, about 100 KB.

### The published set

`assets/quote/<slug>/` is the tracked copy the homepages read: `card.pdf`,
`card.webp` and a manifest cut down to the two files that travel. `card.html`
stays behind because it names the faces by absolute file URI, so it is one
machine's build product rather than an artifact; the PNG stays behind because
it is the print-scale page.

```bash
python3 scripts/folio.py quote-card --publish assets/quote
python3 scripts/folio.py quote-card --check-published assets/quote/<slug>
```

`--check-published` needs no browser: it holds the published manifest to the
same seal, page and type-box contracts, compares the two artifacts with their
digests, and compares the case digest with the case in this checkout. The
suite runs it over every published card (`tests.test_quote_card`), so a case
edited without republishing fails the fast gate rather than the site.

A manifest names its case by its place in the repository
(`references/fixtures/quote/<slug>/card.yaml`), never by an absolute path: a
published record has to be checkable from any checkout, and one that named the
machine it was built on passed its gate only there.

## Verification

```bash
python3 scripts/folio.py quote-card --check dist/quote/<slug>
python3 -m unittest tests.test_quote_card
ruff check scripts/quote_card.py tests/test_quote_card.py
```

The gate ids: `Q-CARD-01` (no manifest), `Q-PAGE-01/02` (page and writing
mode), `Q-PAGE-03` (web preview size), `Q-SEAL-01`…`05`, `Q-TYPE-01`…`04`
(line and source present, type box inside its area, Latin sets horizontally),
`Q-ART-01` (unknown ink), `Q-FILE-01/02/03` (missing, altered, or unrecorded
artifact) and `Q-CASE-02/03` (case missing, or the card is behind its case).

## Official cases

| Case | Language | Writing | Seal | Shows |
|---|---|---|---|---|
| `qianmen-liushui` | Chinese | vertical | 向前 (characters) | The default path: columns from the right, seal lower left |
| `chunjiang-chaoshui` | Chinese | horizontal | 春江 (named) | A Chinese couplet read across; seal lower right |
| `true-places` | English | horizontal | TRUE PLACES (card name) | Latin type, its own metrics and face, a type seal |

Rebuild all three with:

```bash
for case in references/fixtures/quote/*/; do
  python3 scripts/folio.py quote-card --case "$case"
  python3 scripts/folio.py quote-card --check "dist/quote/$(basename "$case")"
done
```

## Adding a case

1. Make `references/fixtures/quote/<slug>/card.yaml`, copying the closest
   official case.
2. Use a verifiable line and name the real source; 佚名 only when no author can
   be verified.
3. Choose `writing`: columns for Chinese unless the line reads better across;
   Latin is always `horizontal`.
4. On a Chinese card, leave `seal` out to take the line's last two characters,
   or name the two you want. On a Latin card, the seal takes `title`; add
   `seal:` only when a different name belongs in the mark.
5. Build with `--dsf 2` for a reviewable PNG, then run `--check`.
6. If the case joins the official set, publish it with
   `--publish assets/quote`, add it to the table above, the list in `README.md`
   and the section on both homepages.
