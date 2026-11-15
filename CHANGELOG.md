# Changelog

Release highlights for the Folio design system and its Drawing DSL. Each entry links to the
full bilingual release notes. Historical notes live in `docs/releases/`; the note for the
current release stays at the repository root so packaging and release tooling can find it.

## Unreleased - quote cards

One classic line per card, drawn in ink and closed by a seal. A new layout type beside the
document templates.

- Added the `quote-card` layout: one case file per card, one 1080×1350 page, compiled through Chromium because the pinned WeasyPrint drops vertical writing, SVG filters and blend modes.
- Made the vermilion seal a constraint rather than a decoration: 84 px in the corner the line ends in -- the lower left for columns read right to left, the lower right for a block read across -- cinnabar under every scheme, emitted unconditionally and gated by `Q-SEAL-*`. The source line takes the corner the seal leaves free, so a vertical card closes bottom-left over a bottom-right attribution.
- Made writing direction a case field: `vertical` columns or a `horizontal` block on the same page, with the type area, type fit and seal corner from one geometry table.
- Set a horizontal card to its language: Chinese breaks at its punctuation, Latin breaks at the same marks and wraps each clause at its spaces, each carries its own tracking, leading, measure and ceiling, and the Latin face is embedded only where it is used.
- Kept a horizontal block from reading as a poster: each language has a ceiling below the page's bound (Chinese 84 px, Latin 104 px), the Latin line sets in a column at 0.765 of the type area, and the settled block is placed on the paper above the ink instead of centred in its area or hung from the margin.
- Gave the card its own two faces, both shipped in `assets/fonts/`: 汇文明朝体 for Chinese and Cormorant Garamond for Latin, set at weight 550 on its variable axis so its stems carry the Mincho's ink, with each card's seal set in its own face. A build now refuses a missing face instead of letting the browser substitute one, and the faces are named into the `@font-face` descriptors, where a `var()` is dropped without a warning.
- Set a Latin card's seal in Latin: English has no characters to give the mark, and a translated word turns it into a logo, so the seal carries the card's own name -- its title, or `seal:` when the case names it -- in tracked capitals sized to the 84 px mark.
- Added three official cases -- `qianmen-liushui` (vertical), `chunjiang-chaoshui` (horizontal Chinese) and `true-places` (horizontal English) -- and a nightly job that builds and checks every card.
- Published the three official cards under `assets/quote/` and gave both homepages a Quote Cards section: the tracked copy carries the PDF and a 720 px WebP, with a manifest cut down to those two files, and `--check-published` holds it to its digests and to the case it came from without a browser.

## Unreleased - the web reading page

A static reading-page scenario built from the same engine, and the checks that
hold it.

- Added the web reading-page scenario: a series index and module pages built from `series.json` and `.frag.html`, with the `W-*` static rules and the `V-*` measured rules.
- Figures are composed for the band they are shown in. The host names a stage, only `STAGE_AWARE` families accept one, and the page carries one plate per width class. See ADR 0009.
- Made an uncomposed band a gate failure instead of a silent fallback to the authored 960 plate, which delivered 3.4px type in a phone column.
- Hardened the web checker: Chinese sources are measured, template values are read in every declaration, hex colours are scanned by brace depth, and V-FIG-12 judges every figure against its own plate.
- Made catalog PDFs reproducible by pinning `SOURCE_DATE_EPOCH` during export, so a rebuild no longer rewrites all twenty-three PDF digests.

## V6.1 - 2026-08

Twenty-three generator-backed diagram types on a bounded, schema-enforced canvas.

- Added Heatmap as the twenty-third generator-backed diagram type.
- Turned canvas height into a bounded knob: 400-720 for charts, 480-800 for notations, step 4.
- Aligned JSON contracts with the compiler and validated every registered contract in the CLI.
- Added orphan-text and homepage miniature parity gates to the build checks and CI.
- Threaded theme and variant through the host manifest and review paths.

Full notes: [RELEASE_NOTES_V6.1.md](RELEASE_NOTES_V6.1.md)

## V6.0 - 2026-08

Twenty-two generator-backed diagram types close the Drawing DSL program.

- Completed the twenty-two-type generator catalog: Pyramid, Org Chart, Loop Flywheel, Scatter, Gantt.
- Added deterministic semantic routing with eight patterns, confidence bands, and a readable trace.
- Added the folio / dark / terminal theme profiles, resolved from semantic roles and contrast-gated.
- Added render-layer output knobs for size, detail, audience, and variant.
- Added Mermaid and draw.io import plus CSV / TSV chart normalization with a fidelity ledger.

Full notes: [docs/releases/RELEASE_NOTES_V6.0.md](docs/releases/RELEASE_NOTES_V6.0.md)

## V4.3 - 2026-08

Three production notation grammars complete the seventeen-type registry.

- Added a coordinate-free Sequence grammar with bounded participants and stable ids.
- Migrated UML Class into the shared compiler, scene, profile, host, catalog, and artifact pipeline.
- Added the ER grammar with bounded entities, fields, and relationships.

Full notes: [docs/releases/RELEASE_NOTES_V4.3.md](docs/releases/RELEASE_NOTES_V4.3.md)

## V4.2 - 2026-08

Safe tabular authoring and bounded semantic detail for production data visualizations.

- Added deterministic local CSV / TSV import with explicit encoding, delimiter, and mapping contracts.
- Added fail-closed protection against remote resources, formula-like cells, and oversized inputs.

Full notes: [docs/releases/RELEASE_NOTES_V4.2.md](docs/releases/RELEASE_NOTES_V4.2.md)

## V4.1 - 2026-08

Verified, accessible diagram embedding for documents and presentation decks.

- Added A4, Letter, responsive HTML, and 16:9 slide host contracts with bounded safe areas.
- Added atomic HTML and PPTX embedding through named slots with content-addressed artifacts.

Full notes: [docs/releases/RELEASE_NOTES_V4.1.md](docs/releases/RELEASE_NOTES_V4.1.md)

## V4.0 - 2026-08

Authoritative contracts and a deterministic developer workflow for all fourteen diagrams.

- Added one authoritative authoring schema and a maintained minimal example per diagram type.
- Added registry-derived list and init commands plus compiler-backed validation with stable exit codes.
- Added atomic single rendering and deterministic, collision-safe batch rendering.

Full notes: [docs/releases/RELEASE_NOTES_V4.0.md](docs/releases/RELEASE_NOTES_V4.0.md)

## V3.4 - 2026-08

A deterministic, audited, and release-gated baseline for the fourteen-type drawing platform.

- Added fast and full CI gates for tests, catalog validation, visual comparison, and packaging.
- Added an approved fourteen-type visual baseline locking reading order, dimensions, and digests.

Full notes: [docs/releases/RELEASE_NOTES_V3.4.md](docs/releases/RELEASE_NOTES_V3.4.md)
