#!/usr/bin/env python3
"""Measure a built reading page at several viewport widths.

Build a series into a scratch directory first, then probe a module page:

    .venv-weasy/bin/python scripts/build_web.py \
        --series references/fixtures/web/attention --out /tmp/folio-web
    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/web_probe.py \
        /tmp/folio-web/attention/attention/index.html

For each width it prints the document's scrollWidth against its clientWidth
(a value above clientWidth is horizontal overflow) and, for every visible SVG
plate, the smallest text size as it is delivered: the `font-size` attribute
times the scale the plate is rendered at. Needs Playwright with Chromium.
"""

from __future__ import annotations

import sys
from pathlib import Path

WIDTHS = (320, 360, 375, 844)

JS = """() => {
  const de = document.documentElement;
  const out = {sw: de.scrollWidth, cw: de.clientWidth, plates: []};
  for (const svg of document.querySelectorAll('svg')) {
    const rect = svg.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    const vb = svg.viewBox && svg.viewBox.baseVal;
    const scale = vb && vb.width ? rect.width / vb.width : 1;
    let min = Infinity;
    for (const t of svg.querySelectorAll('text')) {
      const fs = parseFloat(t.getAttribute('font-size') || getComputedStyle(t).fontSize);
      if (fs < min) min = fs;
    }
    out.plates.push({
      plate: svg.getAttribute('data-folio-plate') || '',
      stage: svg.getAttribute('data-folio-stage') || '',
      width: Math.round(rect.width),
      scale: +scale.toFixed(3),
      minAttr: min === Infinity ? null : min,
      delivered: min === Infinity ? null : +(min * scale).toFixed(2),
    });
  }
  return out;
}"""


def main(argv: list[str]) -> int:
    if not argv:
        print("ERROR: pass one or more built page paths")
        return 2
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for page_path in argv:
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": width, "height": 800})
                page.goto(Path(page_path).resolve().as_uri())
                page.evaluate("() => document.fonts.ready")
                result = page.evaluate(JS)
                flag = "OVERFLOW" if result["sw"] > result["cw"] else "ok"
                print(f"{Path(page_path).parent.name} @{width}: scrollWidth {result['sw']} "
                      f"clientWidth {result['cw']} {flag}")
                for plate in result["plates"]:
                    print(f"    {plate['plate']:8s} stage {plate['stage']:8s} "
                          f"{plate['width']:4d}px scale {plate['scale']:.3f} "
                          f"min attr {plate['minAttr']} delivered {plate['delivered']}px")
                page.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
