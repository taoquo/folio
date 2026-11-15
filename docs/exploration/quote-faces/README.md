# 卡面字面：打字机体与 Cormorant 的对照

同一批英文卡，只换拉丁字面或排版参数，用来看它们和明朝体、朱印放在一起是什么关系。

| 文件 | 内容 |
|---|---|
| `typewriter-faces.png` | 四种打字机字面的对照 |
| `monospace-vs-cormorant.png` | `font-family: monospace` 与正式字面的对照 |
| `cormorant-weights.png` | Cormorant 可变轴 300–700 八档 |
| `cormorant-leading.png` | 行距 1.06–1.26 |
| `cormorant-tracking.png` | 字距 −.03–+.02 |
| `cormorant-source-line.png` | 出处行：默认、等高数字、小型大写 |
| `cormorant-sizes.png` | 字号上限 150 与更高上限的对照 |
| `cormorant-poster.png` | 230 px 海报字号下的字重与行距 |
| `seal-forms.png` | 英文印章的六种不带字形式 |
| `seal-forms-2.png` | 花叶的大小与字重、线框印 |
| `seal-forms-card.png` | 整张卡上的对照 |
| `seal-type.png` | 把英文刻进印里：五类内容 |
| `seal-type-2.png` | 字号与字距的收敛 |
| `seal-type-card.png` | 整卡对照 |
| `horizontal-setting.png` | 横排的字号与落点：改前 / 改后 |
| `quote-cards-gallery.png` | 三张官方案例 |

表内的对照图是当时的工作渲染，只留 `quote-cards-gallery.png` 与
`horizontal-setting.png` 随仓库跟踪，其余按 `.gitignore` 留在本机；正文的结论不依赖它们。

## 打字机类（`typewriter-faces.png`）

| 位置 | 字面 | 收敛字号 | 行数 |
|---|---|---|---|
| 左上 | American Typewriter（macOS 系统字体，比例宽度） | 131 px | 4 |
| 右上 | Courier New | 120 px | 5 |
| 左下 | PT Mono | 120 px | 5 |
| 右下 | JetBrains Mono | 120 px | 5 |

等宽的三种都被挤成五行，"It is not / down on" 把短语拆在两行；只有比例宽度的
American Typewriter 保住了原来的四行。

## `font-family: monospace`（`monospace-vs-cormorant.png`）

Typora 的 Turing 主题写的是通用族名 `monospace`，不是某一支字面。在这台机器的
Chromium 上它解析成 **Courier**（PDF 里嵌入名 `AAAAAA+Courier`），收敛 120 px、五行。

- 通用族名把字面交给系统：macOS 是 Courier，Windows 是 Consolas，Linux 多数字面落在
  DejaVu Sans Mono。同一份 `card.html` 在三台机器上印出三种卡。
- 行距也不能按打字机去调：1.30 收敛到 109 px，1.40 只有 101 px。

## Cormorant Garamond 的可变轴与度量

- **字重**：300 太淡、600 以上转粗体海报；450–550 是同一档观感，500 与 550 的差别要在
  全尺寸下才看得出来。150 px 下所有字重都收敛到 150 px（字号被宽度卡住，与字重无关）。
  正式卡面据此取 **550**。
- **行距**：1.06–1.18 都保留 150 px；1.22 掉到 145 px，1.26 掉到 140 px。行距是最容易
  换来"呼吸"的一项，也是最先让字号变小的一项。
- **字距**：−.03 到 0 都保持 150 px，+.01 掉到 147，+.02 掉到 144。−.01 是几乎看不出、
  但宽度上仍有余量的位置。
- **出处行**：Cormorant 默认是旧式数字，(1851) 的 1 与 8 会低于基线；`lining-nums` 让数字
  坐在基线上、和正文同高；`all-small-caps` 把出处整行变成小型大写，立刻和引文分层，像书籍
  的署名行。两种可以叠加。
- **字号上限**：150 px 是 `Geometry.quote_max_size`，不是字体的限制。短句在这个上限下被浪费：
  "The rest is silence." 放到 230 px 才用满纸；"I am no bird; and no net ensnares me." 在
  上限 175 时收敛到 168 px。行数多的句子（四行以上）仍然由高度决定，抬上限不起作用。
- **大海报字号下的字重**：230 px 时 350 的细笔最漂亮，550 已经偏重，650 像另一款字体。

正式卡面是 Cormorant Garamond 550 / 行距 1.18 / 字距 −.01 / 上限 150 px。这里只是对照，
不含构建产物。

## 英文卡的印章

印章本来由句子里取两个字（「向前」「真境」）。英文句子没有汉字可落，塞一个英文词又成了
商标，所以先试了不带字的形式。

### 第一轮：用形（`seal-forms*.png`）

| 形式 | 做法 |
|---|---|
| `empty` | 只有朱色印身与内框 |
| `fleuron` | Cormorant 自带的 U+2766 ❦（花叶，Aldine 收尾叶） |
| `asterism` | U+2042 ⁂，排印里的三星号 |
| `initial` / `initials` | 作者缩写 M、H/M，叠成两行 |
| `mat` | 双线框，中心留白 |
| `outline` | 不实心，只用朱线勾框，内嵌花叶 |

- 只有实心印身保得住右下角的分量。线框印在整张卡上看会退成一根红线，压角的作用没了。
- ❦ 在 84 px 里 44–52 px 最稳，再小像一颗点，再大顶到边框；字重 350 的细笔比 550 更像刻的。
- ⁂ 最"排印"，不像私印，像出版社标记——而 printer's device 正是西方书籍收尾的记号。
- 首字母读起来像 logo，和"印章不是商标"的初衷冲突。
- 空印与双线框缺一个落点，整块红显得没写完。

这一轮被否了：形状再讲究，也只是把红块填满，和句子没有关系，越看越像装饰。印章的分量本来
来自"字"。

### 第二轮：用字（`seal-type*.png`）

| 内容 | 排法 |
|---|---|
| 句尾两词 | NEVER / ARE，两行大写，字距 .08em |
| 卡名 | TRUE / PLACES，两行，字距 .22em |
| 年份 | 1851，旧式数字，26 px |
| 出处 | MOBY-DICK / 1851，8.5 px + 12.5 px |
| FINIS | 单行，书籍传统的收尾词 |

- 84 px 里字号 12–18 px，在卡上是宽度 1%–1.6%：正常距离看不清字，只看到"刻过的印"；
  凑近才读出来——这正好是印的行为。
- 两行结构比单行更像印，节奏与中文的两字印一致。
- 1851 在整张卡上最干净，一枚年号印；TRUE / PLACES 像姓名印，内容来自卡自己的 `title`。
- MOBY-DICK / 1851 字太小，印面发灰；朱文（红字红框）太轻，压不住角。

取的是卡名印：英文卡的 `seal_lines()` 取 `title`（案例写了 `seal:` 就用它），拆成两行
大写，字号按 84 px 印面收敛；中文卡仍是句末两字。拆行按"哪种拆法排得更大"来选，
行数相等才取齐整的那一刀——最长的行决定字号。8 px 是阅读下限，名字长到排不下就报
`Q-CASE-01` 让人另取短名，不会把字缩成一团灰。`quote-cards-gallery.png` 是三张官方案例
的合影。

## 横排的字号与落点（`horizontal-setting.png`）

横排第一版把字块贴着 96 px 的水面线往上排，字号上限给到 150 px：英文 150 px 四行，
中文 100 px 两行。整张卡看下来，字成了海报，而且短句因为贴着水面上沿，字块下面没有
空气、上面一大片空白，整张纸往下沉。

这一版分三件事改：

| 项 | 改前 | 改后 |
|---|---|---|
| 中文上限 | 100 px（宽度卡住） | 84 px |
| 英文上限 | 150 px（宽度卡住） | 104 px |
| 英文栏宽 | 836 px（整个字号区） | 639 px（字号区 0.765） |
| 落点 | 贴水面线上沿，底部固定 860 | 按量出的高度落在 `(900 − 高度) / 2` |

- **上限**与**栏宽**一起决定了观感。英文 150 px 时四行撑满整幅；收到 104 px、栏宽 639 px
  之后是一列书页，右边留白归纸面。
- 字号一降，浏览器在整句上做平衡换行就会把短语切断（`… any map; true / places never
  are`）。所以英文和中文一样在标点处断句，每一句再按词换行；104 px、639 px 下
  `It is not down / on any map; / true places / never are.` 才是干净的断法。
- 落点不是居中：短的两行中文居中会显得低（印章和出处都在下半张）。改成按字块高度在水面
  之上的纸面上居中，上限顶到字号区顶端，两行句子上浮、四行英文自然贴顶。
- 中文 84 px 与竖排卡的 86 px 是同一档；中英两张横排放进三张合影里，字面重量才是一套。

`horizontal-setting.png` 是改前改后的四张对照：中文 100 → 84、英文 150 → 104。
