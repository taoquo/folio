# 排版引擎审查的一手测量（2026-12-06）

这里保存 `docs/audits/2026-12-06-typesetting-engine-review.md` 引用的一手测量。
每个脚本只读仓库，不写仓库；需要产物时写到 `/tmp`。

基线：`7fbb71f`（`main`）。环境：macOS、`.venv-weasy/bin/python`（3.14）、
WeasyPrint 68.1、Chromium（Playwright）。

## 脚本与结果

| 脚本 | 测什么 | 怎么跑 | 本次结果 |
|---|---|---|---|
| `ir_fallback.py` | 14 个 showcase fixture 里 IR 无法建模的块 | `.venv-weasy/bin/python docs/exploration/typesetting-engine-review/ir_fallback.py` | 全部 0 error；10 个 `DOC-FALLBACK.EXCESSIVE`；英文 long-doc 45/45、equity-report 32/32、resume 63/73 |
| `theme_checks.py` | 命名主题后丢失的 profile；换主题后的图表色 | 同上 | 49 → 46 个变量，丢 `--folio-body-size` / `-leading` / `-align`；`#C97A63` 不变，`#B83D2E` → `#2F5D46`（forest）/ `#1F4E8C`（slate） |
| `web_probe.py` | 阅读页在 320 / 360 / 375 / 844 的横向溢出与图示交付字号 | 先 `scripts/build_web.py --series references/fixtures/web/attention --out /tmp/folio-web`，再对 `/tmp/folio-web/attention/attention/index.html` 运行 | 320px scrollWidth 354 / clientWidth 320；最小图示字号 5.83 / 6.67 / 6.98 / 7.00 px |
| `pptx_audit.py` | 幻灯片的文字框溢出、越界、重叠（估算） | 同上；需要先 `scripts/build.py slides slides-en` | 两份各 9 页，0 溢出、0 越界、0 重叠 |
| `quote_contrast.py` | 引语卡墨色阶梯对纸色与卡色的对比度 | 同上 | `ink-3` 4.86:1，`ink-4` 2.52:1，`ink-5` 1.53:1 |
| `weasyprint_properties.py` | WeasyPrint 68.1 注册了哪些排版属性 | 同上 | 不支持 `line-break` / `text-wrap` / `text-spacing-trim` / `hanging-punctuation` / `unicode-bidi` |
| `missing-fields.yaml` | 删掉两个键的 one-pager fixture | `.venv-weasy/bin/python scripts/document_build.py build --fixture docs/exploration/typesetting-engine-review/missing-fields.yaml --out /tmp/folio-missing` | 基线 `7fbb71f`：退出码 0，`unfilled 2 (a language mismatch, not a defect)`；PDF 里印着 `{{One-line subtitle or the single sharpest claim.}}`。P0-1 修复后复测：退出码 1，`ERROR: 2 unfilled placeholder(s)` 并逐个列出槽位，不写 PDF |

## 限制

- `pptx_audit.py` 是估算，不是渲染。Charter 未随仓库分发，英文卡用固定字宽表度量；
  没有字体文件时行高取 1.2 em。封面标题框的溢出结论只依赖行高与行数，不依赖字宽表。
- `web_probe.py` 只在桌面 Chromium 的视口模拟下跑过，没有真实设备，也没有 iOS Safari。
- `weasyprint_properties.py` 报告"注册了"，不等于"渲染正确"；`target-counter` 与
  `float: footnote` 仍需渲染验证。
- 引语卡 PDF 的 `pdfinfo` / `pdffonts` 结果与模板 CSS 普查不在脚本里，见报告附录 A。
