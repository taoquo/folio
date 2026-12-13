# Known defects in the current document rendering path

Recorded during the M0 baseline freeze. These are **defects, not accepted
behaviour**: listing them here keeps the baseline from silently declaring
today's bugs as correct. A baseline update must never be the way one of these
disappears.

Each entry states what is wrong, the evidence, and what "fixed" would mean.

---

## D1 · English body font is not bundled and resolves from the host

**Status**: RESOLVED — Source Serif 4 (variable, OFL-1.1) is now bundled at
`assets/fonts/SourceSerif4Variable-Roman.ttf` and declared as the first entry of
every English `--serif` stack via `@font-face`. Charter remains in the stack as
a last resort, but no longer carries body text, so English pagination no longer
depends on the host.

**Severity when open**: high — it changed pagination, so it could break the
strict page contracts without any source change.

**Evidence of the original problem**:

- `fc-match Charter` → `/System/Library/Fonts/Supplemental/Charter.ttc` (macOS only)
- `find . -iname "*harter*"` outside `.git` → nothing
- `.github/workflows/drawing-dsl.yml` installed no font packages at all
- `--verify` asserted English documents must embed Charter, so the same gate
  that should protect this depended on it

**Verification after the fix**: all seven English targets embed `Source-Serif-4`
subsets; page counts are unchanged at every target including the exact
contracts (resume 2, one-pager 1).

**Reopened and closed again (2026-12-06)**: the resolution above did not hold on
a machine with other fonts installed. Source Serif 4 has no star and no circled
number, so `resume-en` took `★` and `letter-en` took `① ②` from Hiragino Mincho
ProN; `equity-report` named Source Serif 4 in its chart labels without declaring
its `@font-face`, so they fell to Charter; and a host copy of LXGW WenKai won
over the bundled file because `local()` came first in `src`. Now every English
stack names the bundled LXGW WenKai after Source Serif 4, `equity-report`
declares the face it names, and the bundled file comes first. A render of all
fourteen templates embeds only families from `assets/fonts/`, and no page count
changed. The baseline was re-approved for this on 2026-12-12.

---

## D2 · Committed Chinese demo PDFs embed fonts no stack declares

**Status**: RESOLVED by decision — the four host fallbacks (`Times-Roman`,
`STSongti-SC-Regular`, `Hiragino-Mincho-ProN-Light`, plus the diagram-only
`Verdana`) are now named in `acceptable_substitutes`. Fresh renders of all
seven Chinese targets embed only LXGW WenKai and JetBrains Mono; the
substitutions survive in the older committed demo PDFs, which predate the font
work.

**Severity when open**: medium — the documents rendered correctly, but the font
was unchosen rather than chosen.

**Evidence**:

```
pdffonts assets/demos/demo-agent-ops-longdoc-zh.pdf
  GAAAAA+Times-Roman            ...
  HAAAAA+STSongti-SC-Regular    ...
```

The font gate reports these as sanctioned rather than silent, and still fails on
a font that is not claimed.

**Claimed in**: `references/manifests/fonts-v1.yaml` (`acceptable_substitutes`,
`known_unsanctioned`).

---

## D3 · PDF byte digests are not a determinism signal

**Severity**: medium — it invalidates a check that looks obvious.

**What happens**: rendering the same template in separate processes produces
different PDF bytes every time, while the rendered page is identical. The
difference is inside the zlib-compressed content streams.

**Evidence**:

```
5 fresh renders of long-doc-en:
  4af2ef045af6c945  af8ecbcda4679ca4  30e05a9ed7506397
  669b06c440692929  7be34af426e945d8      (5 distinct digests)

Same two PDFs compared on content:
  raster page sha256  identical
  extracted text sha256  identical
```

**Consequence**: any gate based on PDF bytes would report a regression on every
rebuild and would be ignored within a week. Determinism is therefore judged on
page count, fonts, rasterised page, and extracted text.

**Fixed means**: nothing to fix in the renderer. The defect was in the checking
approach; both `determinism.py` and `document_baseline.py` now compare content
and treat byte digests as forensics only.

---

## D4 · Local interpreter is outside the declared CI matrix

**Status**: RESOLVED — the CI matrix now covers 3.10, 3.12, and 3.14, and the
release gate runs on 3.14. The interpreter producing local baselines is
therefore exercised by CI.

**Severity when open**: low at the time, high had it diverged further.

**Evidence**: `references/manifests/render-env-v1.json` records
`python.version = 3.14.5` against `ci_matrix = ["3.10", "3.12", "3.14"]`.

---

## D5 · The stabilizer is not part of the build path

**Severity**: medium — two sources of truth for page fitting.

**What happens**: `stabilize.py` tightens section gap, line height, font size,
and page margins to satisfy a page budget, writing to `dist/stabilized/`.
`build.py` never reads `references/stabilizer_profiles.json` and never runs the
solver. The two are documented as "intentionally independent".

**Evidence**: `references/stabilizer_profiles.json` has exactly one consumer,
`scripts/stabilize.py`. `build.py` does not reference it.

**Consequence**: a document can pass `--verify` while the stabilizer would have
changed it, and the solver's decisions never appear in a build artifact.

**Fixed means**: solver decisions become observable `LayoutDecision` records on
the build path, or the stabilizer's output becomes an explicit build input.

**Scheduled**: M5-6 in the internal document-engine implementation plan, which
is not part of the shipped tree.

---

## D6 · Diagram templates resolved a Latin-only stack on every host

**Status**: RESOLVED (2026-12-13) — a diagram template declares the bundled
Source Serif 4 and JetBrains Mono and names them on its SVG text, so a render
resolves inside `assets/fonts/` on every host. A fresh render of all fourteen
templates embeds Source Serif 4 and JetBrains Mono only.

**Severity when open**: low on the machine that built them, high on any other —
the same template set a different font on every host.

**What happened**: the mono text named the bundled JetBrains Mono without the
template declaring the file, and every label carried `font-family="inherit"`.
WeasyPrint reads the family of SVG text from the presentation attribute alone:
a CSS rule does not reach it and `inherit` is not a family, so the labels fell
to the host's default sans and the mono text to whatever the host had. The
diagrams are embedded into documents, so the substitution propagated into any
document that hosted them.

**Evidence**: `pdffonts` on any `diagram-*.pdf` reported `Verdana` /
`Verdana-Bold` on macOS. The first release-gate run on Linux failed
`build.py --verify` on all fourteen diagram targets with `DejaVu-Sans`,
`DejaVu-Sans-Bold`, `DejaVu-Sans-Mono` and `DejaVu-Sans-Mono-Bold`.

**Fixed means**: the same resolution as D1 — a declared, present font. Verdana
stays in `acceptable_substitutes.diagram` for the artifacts built before this.

**Tracked in**: `references/manifests/fonts-v1.yaml`
(`fallback_chains.diagram_serif`, `acceptable_substitutes.diagram`).

---

## D7 · An embedded font name is not the same on every machine

**Status**: RESOLVED — the document baseline compares font families, not the
names a PDF happens to carry.

**Severity when open**: medium — the nightly reported a font difference on every
target, so a real font change could hide inside the noise.

**What happens**: a PDF names a subset, not a face. WeasyPrint writes
`GULCQG+LXGW-WenKai-Medium`, where the six letters digest the font description
the text engine built on the machine that rendered it, and a variable font is
named by the instance it was set at. Two machines that render the same page from
the same file can therefore report different names.

**Evidence**: the nightly run of 2026-10-14 reported `fonts` as changed on all
fourteen targets while `pages` matched everywhere, and four English previews
were pixel-identical to the approved baseline.

**Fixed means**: `font_family()` in `document_baseline.py` reduces a name to its
family and the comparison is on the sorted set of families. A host face that
appears is still reported, by name. `determinism.py` compares renders made on
one machine, where the names agree, and is unchanged.

---

## D8 · A raster is not the same on every operating system

**Status**: handled — the baseline records the platform that approved it, and
compares the first-page raster and the extracted text only there.

**Severity when open**: medium — the nightly failed on every run.

**What happens**: the same template rendered on macOS and on the Linux runner
produces different first-page rasters and, for some targets, different laid-out
text. Page count agreed everywhere.

**Evidence**: the nightly runs of 2026-10-13 and 2026-10-14 reported
`preview_sha256` as changed on ten of fourteen targets, including the Chinese
targets whose approved render embeds only bundled fonts. The four English
targets set in a single bundled family were pixel-identical.

**Fixed means**: `compare_baseline()` in `document_baseline.py` compares `pages`
and `fonts` everywhere, and `preview_sha256` and `text_sha256` only when the
recorded platform matches. A baseline that does not record its platform is
rejected until it is re-captured.
