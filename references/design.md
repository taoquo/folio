# Design System

## Principles

folio's aesthetic compresses into one sentence: **warm parchment canvas, cinnabar-coral accent, serif carries hierarchy, avoid cool grays and hard shadows**.

This is not a UI framework. It is a constraint system for print, designed to keep pages stable, clear, and readable.

**The ten invariants** (each has a real cost, think before overriding):

1. Page background parchment `#F6F0EA`, never pure white
2. Single accent: cinnabar-coral `#B83D2E`, no second chromatic color
3. All grays warm-toned (yellow-brown undertone), no cool blue-grays
4. One serif per page by default. English and Chinese templates both use serif for headlines and body; utility slots may reuse the same face through `--sans`
5. Serif weight locked at 500, no bold
6. Line-heights: tight headlines 1.1-1.3, dense body 1.4-1.45, reading body 1.5-1.55
7. Letter-spacing: Chinese print body usually 0.3pt; English body 0; tracking only for short labels and overlines
8. Tag backgrounds must be solid hex, never rgba (WeasyPrint renders a double rectangle)
9. Depth via ring shadow or whisper shadow, never hard drop shadows
10. **No italic anywhere**. No `font-style: italic` in any template or demo. No italic @font-face declarations needed

This system is a fusion of Anthropic's visual language and real Chinese / English resume iteration. Details below.

---

## 0. Document Personalities

Folio is one design system, not one layout. Every template keeps the same paper, single accent, serif hierarchy, and warm-neutral discipline; the difference is how the page behaves.

| Template | Personality | Layout behavior | Use | Avoid |
|---|---|---|---|---|
| One-Pager | Executive decision brief | Tight header, strong metric strip, short decision-oriented sections, no decorative cards | Recommendation, launch brief, proposal summary | Long narrative, multiple diagrams, soft marketing copy |
| Letter | Formal correspondence | Larger margins, ceremonial spacing, quiet subject block, paragraph-first rhythm | Formal note, memo, recommendation, statement | Dashboard components, metric rows, heavy callouts |
| Portfolio | Artist / maker portfolio | Bold whitespace, image-first project pages, fewer text blocks, large numerals as pacing | Selected works, case studies, visual artifacts | Dense three-column explanations, too many metrics |
| Long Doc | Small book | Chapter openers, running heads, footnotes / sidenotes, figure captions with editorial voice | White paper, review, technical report | Executive-slide compression, card-heavy sections |
| Equity Report | Financial research brief | Coldest allowed within warm palette: sharp rules, tabular figures, compact charts, reduced radius | Stock memo, valuation note, earnings brief | Soft containers, playful labels, multicolor finance semantics |
| Slides | Talk stage | 16:9 stage scale, one idea per slide, oversized title / numbers, sparse body copy | Keynote, internal presentation, pitch narrative | Document paragraphs, cramped appendix pages |
| Resume | Dense professional record | Two-page strict grid, quantified bullets, no diagrams | Career proof | Visual experiments |
| Changelog | Release narrative | Version-led blocks, compact change lists, summary note | Release notes | Marketing hero pages |

**Rule**: personality may change density, spacing, component shape, and page rhythm. It must not change the system's core identity: no second accent, no cool gray, no synthetic bold, no italic, no heavy shadow.

---

## 1. Color

**Single accent, warm neutrals only, zero cool tones** - this is the core.

### Brand

```css
--color-accent-brand:      #B83D2E;   /* Cinnabar Coral - the only chromatic color. CTAs, accents, section-title left bar. */
--color-accent-brand-tint: #F7E6E1;   /* The wash behind a focal mark or a badge. */
--color-accent-tag:        #F1D2CC;   /* Tag and label background. */
```

**Rule**: cinnabar-coral covers ≤ **5% of document surface area**. More than that is ornament, not restraint.

### Surface

```css
--color-surface-page: #F6F0EA;   /* Page background - warm cream, the emotional foundation */
--color-surface-card: #FBF7F3;   /* Card / lifted container - brighter than parchment */
```

A dark surface is a scheme's business, not a second set of variables on this one: a scheme rebinds these same role names.

**Never**: `#FFFFFF` pure white as page background. `#f8f9fa` / `#f3f4f6` or any cool-gray surface.

### Text

```css
--color-text-primary:   #191514;   /* Primary text - deepest but not pure black, warm brown-charcoal undertone */
--color-text-warm:      #3A312D;   /* Warmer heading tone, table headers */
--color-text-secondary: #5A4A43;   /* Subtext - descriptions, captions */
--color-text-muted:     #756A63;   /* Tertiary - dates, metadata */
```

Four levels: primary > warm > secondary > muted. No fifth level needed.

**Mnemonic**: every gray has a **yellow-brown undertone**. In `rgb()`, warm gray is R ≈ G > B (or R > G > B with small gaps). Cool gray is R < G < B or R = G = B (neutral).

### Border

```css
--color-border-default: #E6DACD;   /* Primary border - section dividers, table headers, card borders */
--color-border-soft:    #E5DBCD;   /* Secondary border - row separators, subtle dividers */
```

### The palette and the roles

Generated by `python3 scripts/build_color_reference.py --design`. The page it
writes, `docs/acceptance/color-system.html`, is the same data with swatches.

**Two layers.** A palette entry is a raw colour, written once. A role is a use, and it points at a palette entry. A template reads a role, never the palette: `color.text.primary` becomes `--color-text-primary` by one rule, so a new role needs one name rather than two.

**Palette** — 23 entries. A number is a position on a lightness ladder: within a family, a higher number is darker, so two names say which colour is darker. `python3 scripts/check_palette_scale.py` enforces it.

| name | value | roles using it |
|---|---|---|
| `amber-100` | `#F6EBD9` | 1 |
| `amber-600` | `#906327` | 3 |
| `cinnabar-100` | `#F7E6E1` | 2 |
| `cinnabar-200` | `#F1D2CC` | 1 |
| `cinnabar-500` | `#C97A63` | 0 |
| `cinnabar-600` | `#B83D2E` | 3 |
| `cinnabar-800` | `#7E241C` | 2 |
| `ink` | `#191514` | 5 |
| `ivory` | `#FBF7F3` | 1 |
| `parchment` | `#F6F0EA` | 1 |
| `sage-600` | `#4A6B52` | 1 |
| `sand` | `#E6DACD` | 1 |
| `slate-600` | `#5A6B7A` | 2 |
| `warm-200` | `#E5DBCD` | 1 |
| `warm-250` | `#D7CBC2` | 1 |
| `warm-300` | `#e3baa9` | 1 |
| `warm-350` | `#B9ACA3` | 1 |
| `warm-500` | `#8B8078` | 2 |
| `warm-600` | `#756A63` | 2 |
| `warm-650` | `#74665F` | 1 |
| `warm-700` | `#5A4A43` | 4 |
| `warm-800` | `#4B3E39` | 2 |
| `warm-850` | `#3A312D` | 4 |

**Roles** — 42 semantic uses.

*画布与容器* — 页面、卡片；一个文档的底色层次

| role | CSS variable | value | from | used by |
|---|---|---|---|---|
| `color.surface.card` | `--color-surface-card` | `#FBF7F3` | `ivory` | 14 |
| `color.surface.page` | `--color-surface-page` | `#F6F0EA` | `parchment` | 28 |

*文字层级* — 正文、次级、弱化；层级靠明度而不是字号

| role | CSS variable | value | from | used by |
|---|---|---|---|---|
| `color.text.muted` | `--color-text-muted` | `#756A63` | `warm-600` | 28 |
| `color.text.primary` | `--color-text-primary` | `#191514` | `ink` | 28 |
| `color.text.secondary` | `--color-text-secondary` | `#5A4A43` | `warm-700` | 28 |
| `color.text.warm` | `--color-text-warm` | `#3A312D` | `warm-850` | 14 |

*分隔与描边* — 卡片边框、表格线、题头下的细线

| role | CSS variable | value | from | used by |
|---|---|---|---|---|
| `color.border.default` | `--color-border-default` | `#E6DACD` | `sand` | 14 |
| `color.border.soft` | `--color-border-soft` | `#E5DBCD` | `warm-200` | 12 |
| `color.border.warm` | `--color-border-warm` | `#e3baa9` | `warm-300` | 1 |

*品牌强调* — 唯一的彩色。设计系统只允许一个

| role | CSS variable | value | from | used by |
|---|---|---|---|---|
| `color.accent.brand` | `--color-accent-brand` | `#B83D2E` | `cinnabar-600` | 14 |
| `color.accent.brand-tint` | `--color-accent-brand-tint` | `#F7E6E1` | `cinnabar-100` | 2 |
| `color.accent.tag` | `--color-accent-tag` | `#F1D2CC` | `cinnabar-200` | 10 |

*状态语义* — 值意味着什么；必须与文字同时出现

| role | CSS variable | value | from | used by |
|---|---|---|---|---|
| `color.status.caution` | `--color-status-caution` | `#906327` | `amber-600` | 2 |
| `color.status.caution-tint` | `--color-status-caution-tint` | `#F6EBD9` | `amber-100` | 2 |
| `color.status.negative` | `--color-status-negative` | `#5A6B7A` | `slate-600` | 2 |
| `color.status.positive` | `--color-status-positive` | `#B83D2E` | `cinnabar-600` | 2 |

*内容语义* — 文档含义用色；同一含义全站同色，跨 scheme 固定

| role | CSS variable | value | from | used by |
|---|---|---|---|---|
| `color.semantic.attention` | `--color-semantic-attention` | `#906327` | `amber-600` | **none** |
| `color.semantic.attention-strong` | `--color-semantic-attention-strong` | `#906327` | `amber-600` | **none** |
| `color.semantic.change` | `--color-semantic-change` | `#5A4A43` | `warm-700` | **none** |
| `color.semantic.change-strong` | `--color-semantic-change-strong` | `#3A312D` | `warm-850` | **none** |
| `color.semantic.component` | `--color-semantic-component` | `#4B3E39` | `warm-800` | **none** |
| `color.semantic.component-strong` | `--color-semantic-component-strong` | `#191514` | `ink` | **none** |
| `color.semantic.delivered` | `--color-semantic-delivered` | `#B83D2E` | `cinnabar-600` | **none** |
| `color.semantic.delivered-strong` | `--color-semantic-delivered-strong` | `#7E241C` | `cinnabar-800` | **none** |
| `color.semantic.enhance` | `--color-semantic-enhance` | `#7E241C` | `cinnabar-800` | **none** |
| `color.semantic.enhance-strong` | `--color-semantic-enhance-strong` | `#191514` | `ink` | **none** |
| `color.semantic.info` | `--color-semantic-info` | `#5A6B7A` | `slate-600` | **none** |
| `color.semantic.info-strong` | `--color-semantic-info-strong` | `#3A312D` | `warm-850` | **none** |
| `color.semantic.input` | `--color-semantic-input` | `#8B8078` | `warm-500` | **none** |
| `color.semantic.input-strong` | `--color-semantic-input-strong` | `#4B3E39` | `warm-800` | **none** |
| `color.semantic.passed` | `--color-semantic-passed` | `#4A6B52` | `sage-600` | **none** |
| `color.semantic.passed-strong` | `--color-semantic-passed-strong` | `#3A312D` | `warm-850` | **none** |
| `color.semantic.pending` | `--color-semantic-pending` | `#756A63` | `warm-600` | **none** |
| `color.semantic.pending-strong` | `--color-semantic-pending-strong` | `#5A4A43` | `warm-700` | **none** |
| `color.semantic.risk` | `--color-semantic-risk` | `#191514` | `ink` | **none** |
| `color.semantic.risk-strong` | `--color-semantic-risk-strong` | `#191514` | `ink` | **none** |

**Contrast**, measured against both surfaces a document uses:

| purpose | ratio | minimum | result |
|---|---|---|---|
| 正文 / 画布 | 16.03:1 | 4.5:1 | pass |
| 正文 / 卡片 | 17.00:1 | 4.5:1 | pass |
| 次级文字 / 画布 | 7.44:1 | 4.5:1 | pass |
| 弱化文字 / 画布 | 4.64:1 | 4.5:1 | pass |
| 暖文字 / 画布 | 11.21:1 | 4.5:1 | pass |
| 强调 / 画布 | 4.96:1 | 4.5:1 | pass |
| 反白 / 强调块 | 4.96:1 | 3.0:1 | pass |
| 警告 / 画布 | 4.64:1 | 4.5:1 | pass |
| 负向 / 画布 | 4.86:1 | 4.5:1 | pass |
| 细线 / 画布 | 1.22:1 | 1.2:1 | pass |
| 语义 交付 / 画布 | 8.61:1 | 4.5:1 | pass |
| 语义 信息 / 画布 | 11.21:1 | 4.5:1 | pass |
| 语义 构件 / 画布 | 16.03:1 | 4.5:1 | pass |
| 语义 通过 / 画布 | 11.21:1 | 4.5:1 | pass |
| 语义 注意 / 画布 | 4.64:1 | 4.5:1 | pass |
| 语义 增强 / 画布 | 16.03:1 | 4.5:1 | pass |
| 语义 风险 / 画布 | 16.03:1 | 4.5:1 | pass |
| 语义 变更 / 画布 | 11.21:1 | 4.5:1 | pass |
| 语义 输入 / 画布 | 9.07:1 | 4.5:1 | pass |
| 语义 待办 / 画布 | 7.44:1 | 4.5:1 | pass |

**Chart series follow the scheme.** The drawing theme's six series tokens read `color.series.*`, so a scheme reaches a chart's series the way it reaches its canvas. A line chart strokes positions 1, 2 and 6 at 1.6px and those carry a 3:1 non-text minimum; 3, 4 and 5 are fills behind a labelled key. The drawing theme holds eighteen tokens, thirteen of them shared with this one, and `docs/exploration/drawing-series-bridge.md` records how they were joined.


### Status

Colour that says what a value means. Declared in the theme profile, never in a
template.

```css
--color-status-positive:     #B83D2E;   /* a gain. The brand red, deliberately */
--color-status-caution:      #906327;   /* something to watch */
--color-status-negative:     #5A6B7A;   /* a loss, or a limit */
--color-status-caution-tint: #F6EBD9;   /* background behind a caution word */
```

Only caution carries a tint today. A context that is neither good nor bad is
plain text, so no informative role exists.

**Rules:**

- A status colour is used together with a word. Colour alone is not an
  accessible signal, and a greyscale print loses it entirely.
- `positive` is the brand red because a Chinese financial reader reads red as a
  gain. That is a deliberate departure from the Western convention, which is why
  the meaning lives in a profile instead of being implied by a template literal.
- A genre may remap a status value. The word stays the same.

### Data

There is no chart palette in the document theme, and that is deliberate.

A fourteen-role `data` domain lived here -- categorical, sequential and
diverging. It reached no reader: a document template draws its chart inline, and
a standalone diagram reads the drawing theme. Fourteen roles resolved, were
projected, and painted nothing.

What the drawing theme has instead is six series tokens, and those *are* read --
by the `folio` profile, from `color.series.*`. That is the difference between the
domain that was removed and the roles that replaced it: the removed one had no
reader, and these have one.

### Chart series follow the scheme

A chart's series colours are six drawing-theme tokens, `series_1` … `series_6`,
named for the donut because it paints all six in order. A bar chart takes 1-3 and
a line chart 1, 2 and 6.

The `folio` drawing theme reads them from `color.series.*`, so a document colour
scheme reaches a chart's series the way it reaches its canvas. `dark` and
`terminal` carry them as aliases of the tokens they replace, because the drawing
swap keys by colour value: a pair that shares a value in the source must share one
in every target, or one of the two silently loses its meaning.
`python3 scripts/check_theme_schemes.py` rejects a scheme that breaks that.

**The obligation is not the same for all six.** A line chart strokes 1, 2 and 6 at
1.6px, so those carry a non-text contrast minimum of 3:1 against the canvas.
Positions 3, 4 and 5 are fills that always ship beside a labelled key, which is
what lets the classic scheme's 1.96:1 and 1.41:1 ship; the label carries the
meaning, not the contrast. A scheme may improve them.

The drawing theme's remaining tokens -- `label`, `muted_stroke`, and the neutral
ramp used for structure -- stay literal. They are tuned for diagram-scale
legibility, and `label` is deliberately not the document's muted text.

**Literal colours in a diagram template** follow a scheme through
`references/theme/template-literal-ledger.json`, which records what each one
*means*: a role path, which every scheme defines, or `palette:<name>` for a colour
no scheme defines, such as a chart's up-candle green. Recoding them against roles
rather than palette entry names is what lets them follow a scheme at all --
`warm-700` exists in one profile and nowhere else.

### Where colour is decided

`references/profiles/theme/` owns it, one file per scheme. Templates read the
variables the projection derives; they do not state values of their own beyond the
copy in `:root` that lets a template render standalone, which
`python3 scripts/build.py --sync` keeps equal to the scheme.

A scheme is selected by name and by nothing else:

```bash
FOLIO_THEME=folio-slate-v1 python3 scripts/build.py
FOLIO_THEME=folio-slate-v1 python3 scripts/build_static_theme.py
```

Unset, the profile marked `default` is used, and that is the one this project
builds with: every artifact in the repository is the default scheme. The other
profiles are examples to decide from; choosing belongs to the adopter, and nothing
selects them unless `FOLIO_THEME` names one. Adding a scheme is adding a file, and
`python3 scripts/check_theme_schemes.py` holds every one of them to the same bar --
the roles a template reads, contrast on both surfaces, the lightness ladder,
whether every palette entry can be reached, and whether the drawing theme's swap
stays a function. `color_sources.py check` compares the four sources of colour for
a name that has drifted apart, and `build_scheme_comparison.py` renders them side
by side. The gallery the two homepages carry is shown in
`docs/acceptance/homepage-schemes-en.png` and
`docs/acceptance/homepage-schemes-zh.png`; the same one-pager in each scheme is
`docs/acceptance/theme-schemes-preview.png`.

The drawing theme (`scripts/drawing/theme/folio.py`) is a separate eighteen-token
swap unit: every token must have a counterpart in the dark and terminal themes, and
a test asserts the count. Its six series tokens read `color.series.*`, which is how
a scheme reaches a chart's series.

### Translucent -> Solid conversion (TAGS MUST BE SOLID)

**Why**: WeasyPrint's alpha compositing for padding vs glyph areas produces a visible double rectangle on zoom. See `production.md` Part 4 Pitfall #1.

Cinnabar Coral `#B83D2E` over parchment `#F6F0EA`:

| rgba alpha | Solid hex |
|---|---|
| 0.08 | `#F7E6E1` |
| 0.14 | `#F1D2CC` |
| **0.18** | **`#F1D2CC`** ← default tag |
| 0.22 | `#EBC7C0` |
| 0.30 | `#E2B3A8` |

---

## 2. Typography

### Stacks

```css
/* Single serif per page. --sans always equals var(--serif). */

/* English */
font-family: Charter, Georgia, Palatino,
             "Times New Roman", serif;

/* Chinese */
font-family: "LXGW WenKai",
             "Source Han Serif SC", "Noto Serif CJK SC",
             "Songti SC", "STSong",
             Georgia, serif;

/* Mono, with CJK fallback for comments and labels */
font-family: "JetBrains Mono", "SF Mono", "Fira Code",
             Consolas, Monaco,
             "LXGW WenKai", "Source Han Serif SC",
             monospace;
```

Any font-family that may render Chinese must include a CJK fallback, including `@page` footer text, `pre`, `code`, and SVG labels. A pure mono stack can render missing glyph boxes in WeasyPrint.

### Size scale (pt for print A4, px for screen)

**Print:**

| Role | Size | Weight | Line-height | Use |
|---|---|---|---|---|
| Display | 36pt | 500 | 1.10 | Cover title, one-pager hero |
| H1 Section | 22pt | 500 | 1.20 | Chapter titles |
| H2 | 16pt | 500 | 1.25 | Subsection |
| H3 | 13pt | 500 | 1.30 | Item titles |
| Body Lead | 11pt | 400 | 1.55 | Intro paragraphs |
| Body | 10pt | 400 | 1.55 | Reading body |
| Body Dense | 9.2pt | 400 | 1.42 | Dense body (resume, one-pager) |
| Caption | 9pt | 400 | 1.45 | Notes, figure captions |
| Label | 9pt | 600 | 1.35 | Small labels, corner tags |
| Tiny | 9pt | 400 | 1.40 | Footer, minor metadata |

**Screen (px)** ≈ pt × 1.33 (9pt ≈ 12px, 18pt ≈ 24px).
**Minimum floor**: web text >= 12px, PDF text >= 9pt.

### Weight

- **Serif body**: 400 (Regular font file)
- **Serif headings**: 500 (Medium weight file, real bold, not synthetic)
- **Sans body**: 400 default
- **Sans labels / small titles**: 500 or 600
- **Forbidden**: 900 black, 100 thin

**Design principle**: Serif uses only two weights (400/500), no synthetic bold (600/700), maintaining restrained typography.

- `strong { font-weight: 500 }` in long-doc templates locks bold to the real Medium face, preventing browsers from synthesizing 700
- **Web only**: the Chinese stack should expose a real `400` face and a real `500` face instead of relying on synthetic bold

### Line-height

Print documents are **tighter** than English web body. English web typically runs 1.6-1.75; in print at pt sizes that feels loose and floats.

| Tier | Value | Use |
|---|---|---|
| Tight headline | 1.10-1.30 | Display, H1, H2 |
| Dense body | 1.40-1.45 | Resume, one-pager, dense information |
| Reading body | 1.50-1.55 | Long-doc chapters, letters |
| Label / caption | 1.30-1.40 | Small labels, multi-line metadata |

**Forbidden**:
- 1.60+ - loose feel, web rhythm, not print
- 1.00-1.05 - lines collide except at extreme display sizes

### Letter-spacing

- Body text: **English 0; Chinese print body usually 0.3pt**
- Chinese body text with LXGW WenKai may tighten slightly only when a specific template needs it; do not assume 0 tracking as the default
- Chinese lede text (14–22pt) with LXGW WenKai: **0.02–0.05em** to open up large-body paragraphs without making them float; EN lede: **0**
- Chinese display text (24pt+): **0.2–1pt** optical spacing for visual breathing room at large sizes; scale with font size
- English headings may use subtle optical tightening when needed; keep it localized, never inherited by body copy
- Small labels (< 10pt): +0.2 to +0.5pt for readability
- All-caps overlines: +0.5 to +1pt mandatory
- **Slide-specific**: print tracking x0.5 at slide scale. Eyebrow max 3px (not 8px), display titles -0.5pt. Large type at 40pt+ will look scattered at print tracking values

---

## 3. Spacing

### Base unit: 4pt (4px on screen)

| Tier | Value | Use |
|---|---|---|
| xs | 2-3pt | Inline adjacent elements |
| sm | 4-5pt | Tag padding, dense layout |
| md | 8-10pt | Component interior |
| lg | 16-20pt | Between components / card padding |
| xl | 24-32pt | Section-title margins |
| 2xl | 40-60pt | Between major sections |
| 3xl | 80-120pt | Between chapters (long docs) |

### Page margins (A4)

| Document | Top | Right | Bottom | Left |
|---|---|---|---|---|
| Resume (dense) | 11mm | 13mm | 11mm | 13mm |
| One-Pager | 15mm | 18mm | 15mm | 18mm |
| Long Doc | 20mm | 22mm | 22mm | 22mm |
| Letter | 25mm | 25mm | 25mm | 25mm |
| Portfolio | 12mm | 15mm | 12mm | 15mm |

**Rule**: denser = smaller margins, more formal (letter) = larger margins.

### Slide-scale spacing

Print uses mm/pt; slides (screen) use px. The scale relationships differ:

```css
--slide-pad: 80px;   /* slide four-side padding baseline */
```

**Key rules**:
- Slide padding-top: 72-80px (print is 96-120px; slides are more compact)
- Slide letter-spacing = print value / 2 (8px tracking "falls apart" on screen; halve it)
- Macro scale (font size, padding): multiply print pt values by ~1.6
- Micro scale (letter-spacing, border, radius): multiply by ~0.6

---

## 4. Components

### Cards / Containers

```css
.card {
  background: var(--color-surface-card);
  border: 0.5pt solid var(--color-border-default);
  border-radius: 8pt;
  padding: 16pt 20pt;
}

.card-featured {
  border-radius: 16pt;
  box-shadow: 0 4pt 24pt rgba(0,0,0,0.05);   /* whisper shadow */
}
```

Radius scale: 4pt -> 6pt -> 8pt (default) -> 12pt -> 16pt -> 24pt -> 32pt (hero containers).

### Buttons

```css
/* Primary - brand-colored */
.btn-primary {
  background: var(--color-accent-brand);
  color: var(--color-surface-card);
  padding: 8pt 16pt;
  border-radius: 8pt;
  box-shadow: 0 0 0 1pt var(--color-accent-brand);   /* ring shadow */
}

/* Secondary - card surface with a sand ring */
.btn-secondary {
  background: var(--color-surface-card);
  color: var(--color-text-warm);
  padding: 8pt 16pt;
  border-radius: 8pt;
  box-shadow: 0 0 0 1pt var(--color-border-default);
}
```

### Tags

Three tiers from weak to strong visual weight:

**Lightest solid** (for a badge on an already-tinted surface):
```css
.tag {
  background: var(--color-accent-brand-tint);   /* #F7E6E1 */
  color: var(--color-accent-brand);
  font-size: 9pt;
  font-weight: 600;
  padding: 1pt 5pt;
  border-radius: 2pt;
  letter-spacing: 0.4pt;
  text-transform: uppercase;
}
```

**Standard solid** (the default the templates use):
```css
.tag {
  background: var(--color-accent-tag);   /* #F1D2CC */
  color: var(--color-accent-brand);
  padding: 1pt 6pt;
  border-radius: 4pt;
}
```

**Gradient brush** (only when "hand-painted" feel is required - use sparingly):
```css
.tag {
  background: linear-gradient(to right, #E2B3A8, #F1D2CC 70%, #F7E6E1);
  color: var(--color-accent-brand);
  padding: 1pt 5pt;
  border-radius: 2pt;
}
```

**Philosophy**: tint depth should be one step lighter than what decoration wants. Prefer pale over saturated. In iteration, "gradient brush" often steals focus - lightest solid wins most of the time.

**Never**: `background: rgba(201, 100, 66, 0.18)` - WeasyPrint double-rectangle bug.

### Lists

```css
ul, ol {
  padding-left: 16pt;
  line-height: 1.55;
}
ul li::marker { color: var(--color-accent-brand); }
```

Editorial bookish variant - **en-dash instead of bullet**:

```css
ul.dash { list-style: none; padding-left: 0; }
ul.dash li { padding-left: 14pt; }
ul.dash li::before {
  content: "\2013";
  color: var(--color-accent-brand);
}
```

### Quote

```css
.quote {
  border-left: 2pt solid var(--color-accent-brand);
  padding: 4pt 0 4pt 14pt;
  color: var(--color-text-secondary);
  line-height: 1.55;
}
```

### Code

```css
.code-block {
  background: var(--color-surface-card);
  border: 0.5pt solid var(--color-border-default);
  border-radius: 6pt;
  padding: 10pt 14pt;
  font-family: var(--mono);
  font-size: 9pt;
  line-height: 1.5;
}
```

### Section Title

```css
.section-title {
  font-family: var(--serif);
  font-size: 14pt;
  font-weight: 500;
  color: var(--color-text-primary);
  margin: 24pt 0 10pt 0;
  border-left: 2.5pt solid var(--color-accent-brand);
  border-radius: 1.5pt;
  padding-left: 8pt;
}
```

### Table (folio-table)

Unified table component across all templates. Base class applies to bare `<table>` or `.folio-table`.

```css
table, .folio-table {
  width: 100%; border-collapse: collapse;
  font-size: 9.5pt; margin: 12pt 0; break-inside: avoid;
}
table th, .folio-table th {
  text-align: left; font-weight: 500; color: var(--color-text-warm);
  padding: 6pt 8pt; border-bottom: 1pt solid var(--color-border-default);
}
table td, .folio-table td {
  padding: 5pt 8pt; border-bottom: 0.3pt solid var(--color-border-soft);
  vertical-align: top;
}
```

**Variants** (combine freely on the same element):

| Class | Purpose |
|---|---|
| `.compact` | 8pt font, tighter padding. For data-dense tables in resume/one-pager. |
| `.financial` | Right-align all columns except the first, enable `tabular-nums`. For revenue, pricing, metrics. |
| `.striped` | Alternating `var(--color-surface-card)` background on even rows. Improves scanability for wide tables. |

**Total row**: add `.total` to the final `<tr>` for a bold summary row with a `1pt` brand top border.

```html
<table class="folio-table financial striped">
  <thead><tr><th>Category</th><th>Q1</th><th>Q2</th></tr></thead>
  <tbody>
    <tr><td>Revenue</td><td>$12.4M</td><td>$14.1M</td></tr>
    <tr class="total"><td>Total</td><td>$12.4M</td><td>$14.1M</td></tr>
  </tbody>
</table>
```

### Metric

Key numbers side-by-side (one-pager header, resume top, portfolio cover):

```css
.metrics { display: flex; gap: 24pt; }
.metric  { flex: 1; display: flex; align-items: baseline; gap: 6pt; }
.metric-value {
  font-family: var(--serif);
  font-size: 16pt;
  font-weight: 500;
  color: var(--color-accent-brand);
  font-variant-numeric: tabular-nums;   /* align digits in columns */
}
.metric-label { font-size: 9pt; color: var(--color-text-secondary); }
```

### Section Header (`.folio-section-header`)

Lightweight section opener for content slides. Has an eyebrow and a horizontal rule.

```css
.folio-section-header {
  margin-bottom: 36px;
}
.folio-section-header .eyebrow {
  display: flex;
  align-items: center;             /* dot is geometric, center beats baseline */
  gap: 8px;
  font-family: var(--sans);
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: var(--color-text-muted);
  margin-bottom: 14px;
}
.folio-section-header .eyebrow::before {
  content: "";
  display: inline-block;
  width: 6px; height: 6px;
  border-radius: 50%;
  background: var(--color-accent-brand);
  flex-shrink: 0;
}
.folio-section-header .rule {
  height: 1px;
  background: var(--color-border-warm);
  margin-bottom: 36px;             /* gap below rule >= 36px (>= 2x the gap above) */
}
.folio-section-header h1 {
  font-family: var(--serif);
  font-size: 38px;
  font-weight: 500;
  line-height: 1.1;
  color: var(--color-text-primary);
}
```

**Spacing rule**: eyebrow to rule: 14px; rule to H1: **≥ 36px** (the gap below must be at least double the gap above, creating a visual anchor).

### Code Card (`.folio-code-card`)

For displaying pseudocode or code snippets in slides. More structured than a plain code block.

```css
.folio-code-card {
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-default);
  border-radius: 8px;
  padding: 20px 24px;
  overflow: hidden;
}
.folio-code-card pre {
  font-family: var(--mono);
  font-size: 13px;                 /* 14px for larger slides */
  line-height: 1.55;
  color: var(--color-text-primary);
  margin: 0;
  white-space: pre;
}
/* Syntax colors: existing tokens only, no new colors */
.folio-code-card .k { color: var(--color-accent-brand); }    /* keyword / string */
.folio-code-card .c { color: var(--color-text-muted); }    /* comment */

/* Optional line numbers: 1px left divider */
.folio-code-card.numbered {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 0 16px;
}
.folio-code-card .line-nums {
  font-family: var(--mono);
  font-size: 13px;
  line-height: 1.55;
  color: var(--color-text-muted);
  text-align: right;
  border-right: 1px solid var(--color-border-soft);
  padding-right: 12px;
  user-select: none;
}
```

**Content philosophy**: use pseudocode style. Comments should outnumber code lines. The reader sees logic, not syntax.

---

## 5. Depth & Shadow

**Core rule**: do not use traditional hard shadows. Depth comes from three sources:

### 1. Ring shadow (border-like)

For **button** hover/focus states.

```css
/* Button default */
box-shadow: 0 0 0 1pt var(--color-border-warm);

/* Button hover/active */
box-shadow: 0 0 0 1pt var(--color-text-warm);
```

**Do not use for card hover**: ring shadow is a border replacement. Layering it over an existing border creates three-layer visual stacking (border + ring + offset), which feels digital, not paper-like.

### 2. Whisper shadow (barely visible lift)

For **card hover** and **featured card** elevation.

```css
/* Card hover - mimics paper lifting slightly */
.card {
  transition: box-shadow 0.2s;
}
.card:hover {
  box-shadow: 0 4pt 24pt rgba(0, 0, 0, 0.05);
}

/* Featured card default state */
.featured-card {
  box-shadow: 0 4pt 24pt rgba(0, 0, 0, 0.05);
}
```

**Why whisper, not ring**: paper elevation is depth change, not outline change. Whisper shadow is singular, soft, outline-free, matching the paper-like tone.

### 3. Section-level light/dark alternation

Long docs alternate parchment `#F6F0EA` and `#191514` dark sections. This section-level light change creates the strongest contrast.

**Forbidden**: `box-shadow: 0 2px 8px rgba(0,0,0,0.3)` and relatives.

---

## 6. Print & Pagination

### break-inside protection

```css
.card, .metric, .project-item, .quote, .code-block, figure, .callout {
  break-inside: avoid;
}
```

### Force break

```css
.page-break { break-before: page; }
```

### Page background extending past margins

```css
@page {
  size: A4;
  margin: 20mm 22mm;
  background: #F6F0EA;   /* extends past margin area, prevents printed white edges */
}
```

---

## 7. Quick decisions

When you're not sure "what should I use":

| Need | Use |
|---|---|
| Big headline | serif 500, size by level, line-height 1.10-1.30 |
| Reading body (EN) | serif 400, 9.5-10pt, line-height 1.55 |
| Reading body (CN) | serif 400 (LXGW WenKai), 9.5-10pt, line-height 1.55 |
| Emphasize a number | `color: var(--color-accent-brand)`, no bold |
| Divide two sections | 2.5pt brand left bar, or 0.5pt warm-gray dotted |
| Quote someone | 2pt brand left border + `--color-text-secondary` text |
| Show code | card-surface background + 0.5pt border + 6pt radius + mono |
| Primary vs secondary button | Primary = brand fill + card-surface text; Secondary = card surface + sand ring |
| Highlight one card in a list | `border: 0.5pt solid var(--color-accent-brand)` or `border-left: 3pt solid var(--color-accent-brand)` |
| Start a chapter | serif heading + 2.5pt brand left bar |
| Cover page | Display-size heading + right-aligned author/date + heavy whitespace |
| Data card | card-surface background + 8pt radius + serif big number + sans small label |

Not on this table -> return to first principles: **serif carries authority, sans carries utility, warm gray carries rhythm, cinnabar-coral carries focus**.

---

## 8. Deck Recipe (long deck rules)

For decks longer than 20 slides, the following rules apply. Each came from real production work.

| Rule | Content |
|------|---------|
| R1 | Slide container fixed at 1920×1080, scaled externally. No dynamic vh/vw units |
| R2 | Slide titles use Display (64px), not H1 (30px). H1 is a print hierarchy level |
| R4 | Slide letter-spacing = print value / 2. 8px tracking "falls apart" on screen |
| R5 | Section header: gap below rule ≥ 36px (at least 2x the gap above) |
| R6 | Eyebrow dot uses `align-items: center`, not baseline (dot is geometric, not text) |
| R7 | Slide padding-top 72-80px (print is 96-120px; slides are more compact) |
| R8 | Images use `object-fit: contain` + flex centering. Never stretch or crop |
| R9 | Use `.folio-slide-footer` for page number and deck mark, absolutely positioned to bottom |
| R10 | Code uses pseudocode style: more comment lines than code lines. Show logic, not syntax |

---

## 9. Horizontal Funnel / Progress Bar Pattern

No dedicated `funnel.html` diagram prototype exists. When generating a horizontal bar chart with external percentage labels (conversion funnel, progress tracker, ranked list), use a three-column grid so the label column is fixed-width and never drifts with bar length.

```css
.funnel-row {
  display: grid;
  grid-template-columns: 80pt 1fr 40pt;  /* label | track | external % */
  align-items: center;
  gap: 8pt;
  margin: 4pt 0;
}
.funnel-track {
  position: relative;
  height: 18pt;
  background: var(--color-border-soft);
  border-radius: 2pt;
}
.funnel-fill {
  position: absolute;
  inset: 0 auto 0 0;
  background: var(--color-accent-brand);
  border-radius: 2pt;
}
.funnel-pct {
  font-variant-numeric: tabular-nums;
  text-align: right;
  color: var(--color-text-muted);
  font-size: 9pt;
}
```

Example row (77.8% fill):

```html
<div class="funnel-row">
  <span>Stage Name</span>
  <div class="funnel-track">
    <div class="funnel-fill" style="width:77.8%"></div>
  </div>
  <span class="funnel-pct">77.8%</span>
</div>
```

Key rules:

- Use the three-column grid, not flex. The third column is always 40pt wide; the percentage never moves regardless of bar length.
- Color: single `--color-accent-brand` fill only. No color gradients or per-row hues. Vary opacity (e.g. `opacity: 0.7`) if a visual ranking is needed, not hue.
- Inline labels inside the bar (count, name) go in an absolutely positioned child inside `.funnel-track`, not in the grid's third column.

---

## 10. Image Aspect Ratios and Cropping

Use this table when placing images in any Folio template. The ratios are defaults, not constraints; adjust by one step if the source image differs significantly.

| Context | Preferred ratio | Notes |
|---|---|---|
| Hero full-bleed (slides / cover) | 16:9 | One image fills the slide; use `object-fit: cover` |
| Main document image (long-doc / portfolio spread) | 4:3 or 16:10 | Standard editorial proportion |
| Side-by-side grid (two images per row) | 3:2 | Even weight, comfortable scanning |
| Magazine inset (text wraps around) | 3:2 or 3:4 | Portrait works when the subject is a person |
| Square thumbnail (icon grid, avatar, logo) | 1:1 | Enforced with `aspect-ratio: 1/1` |
| Slide image grid (26vh fixed-height row) | Fixed height, free width | Grid items share a row height; clip width to fit |

**Cropping rule**: always `object-position: top center`. Crop from the bottom first, then from the sides. Never crop from the top; heads, titles, and focal points live there.

```css
.frame-img,
figure img,
.hero-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: top center;
}
```

Apply this rule to any `<img>` placed inside a fixed-size container. For `object-fit: contain` (slides, logos), `object-position` has no visible effect; omit it.

---

## 11. Quote cards

A quote card is one line, one ink composition, and one seal. It is a share
card, not a page of a document: one 1080×1350 page, no header, no footer, no
page number. The type is `quote-card` (引语卡); the case file is
`references/fixtures/quote/<slug>/card.yaml`.

**Composition.** The page never turns; the line may run either way. Chinese
sets vertically by default, right to left, broken at the line's own
punctuation — one column per clause. The inset is the page's only other
structure: type against the right edge, ink in the lower right, the seal in the
corner the line ends in, the source in the corner it leaves, paper everywhere
else. Nothing is centred in its box: a horizontal block sits on the paper above
the ink, not in the middle of its area, because a block centred in the area
reads low once the seal and the source take the bottom of the card. The empty
area is the design, not leftover space.

**Two writing modes, one composition rule.** `writing: vertical` (the default)
is the column setting; `writing: horizontal` is a case field, not a second type.
A horizontal card keeps the page and hangs one left-aligned block on the paper
above the ink, because that is the only setting a Latin line has and the
setting a Chinese couplet may ask for. Chinese breaks at its
punctuation — one clause per line, never a line through the middle of one —
and a Latin line breaks at the same marks, then wraps each clause at its
spaces: a column that wraps the whole sentence wherever the measure runs out
cuts phrases in half. Each language carries its own tracking, leading, measure
and ceiling, and the Latin face is embedded only for the card that uses it. The
ceiling matters as much as the measure: a block set at the page's bound is a
poster, and the reader should find the line rather than be told it. The page,
the type area, the type fit, the source position and the seal corner all come
from one geometry table, so a case names the mode and every rule follows it;
the gate checks the page and the corner against the mode the manifest declares.

**Type.** The card has its own two faces, both in `assets/fonts/` and both part
of the project, so a card never waits on a download: 汇文明朝体 (Huiwen Mincho)
for Chinese and Cormorant Garamond for Latin. Both are printed faces with a real
thick-to-hairline stroke, which is the modulation the card's ink is already
doing; a text face at this size goes flat. Cormorant is the Latin revival
closest to a Ming's pen — a Garamond cut from calligraphy, with the same abrupt
turn into a hairline — and it is set on its weight axis at 550, where its stems
carry the ink the Mincho has; at the face's own light end the Latin reads paler
than the Chinese beside it. Chinese is tracked open and led loose, Latin tight
and close, and the seal set in the card's own face -- the Mincho's two characters
on a Chinese card, Cormorant's capitals on a Latin one -- so the mark belongs to
the page. A face is named literally: a descriptor written with
`var()` is dropped without a warning, and the page then renders in whatever
system face happens to share the name — it builds, it looks plausible, and it
is the wrong typeface. The build refuses a missing face for the same
reason: the browser would substitute one silently.

**Ink.** The compositions are drawn, not sourced: hand-set centrelines,
strokes whose weight varies along the line, a displacement filter that breaks
the edge, and a fractal-noise paper. Colour is the theme's paper, its ink black
and a five-step ramp between them, one fixed mineral tone (花青) for water or
foliage, and 朱砂 for the seal. No second palette.

**The seal is an invariant.** Every card carries a vermilion seal in the corner
its line ends in: the lower left when the line runs down in columns read right
to left, the lower right when it runs across from the left. Use it on every
card; there is no variant without it.

| Property | Value | Why |
|---|---|---|
| Position | 96 px inset from the sealed edge and from the bottom | It closes the page where the reading ends, and leaves the opposite corner to the source; an inset edge reads as placed, a corner-touching block reads as a sticker |
| Size | 84 px square, floor 64 px | Large enough to be a mark, small enough to stay secondary to the line |
| Colour | 朱砂 `#B83D2E`, fixed across schemes | A seal is pigment on paper, not a UI accent; the paper and ink black follow the scheme, the pigments do not |
| Content | two characters on a Chinese card, the card's name on a Latin one | Two characters stacked read as one word in the reader's script; a Latin line has no characters to give and a translated word would read as a logo, so an English card sets its own name in tracked capitals inside the same mark |
| Edge | displacement filter, 2–3 px | A stamped edge; a crisp rectangle reads as a UI badge |

Avoid: a seal in the corner the line does not end in, a seal under 64 px, a
second seal on one card, a decorative red block that is not the seal, or a seal
recoloured to match a non-red scheme.

**Verification.** `scripts/quote_card.py --check` reads the built card and its
manifest: the seal element, its measured box against the contract, its colour
against the cinnabar pigment, the page size against the writing mode the
manifest declares, the measured type box against the type area, and the
digests of `card.pdf` and `card.png`. `Q-PAGE-01`/`Q-PAGE-02`,
`Q-SEAL-01` through `Q-SEAL-05` and `Q-TYPE-01` through `Q-TYPE-04` are
failures, not warnings.
