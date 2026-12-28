# OperaLab 每日曲库增长与智能中文乐谱建设规范

## V1.8 · 2026-12-28 · 扫描印本与分层试读

从「曲目资料 → 试读中文乐谱」打开 1874 年 Millard 印本。术语与歌词分开切换，定位箭头在页边。第一页四处前奏标记与两段唱词沿用[公开手记](https://operalab.art/study/lagrima/)，第二段延至第二页。手记和 PDF 均固定摘要，变更须重新核对。第 3–4 页只看原谱。另增《女人善变》Boosey 全剧 PDF 第 184–188 页所对应的五页选段，仅展示原谱。在线阅读由 7 版 22 页增至 9 版 31 页。作品清单、外链版本与精编 PDF 有交集，按 `inventory` 去重。现有 78 部作品、96 个乐谱版本、37 部有本站 PDF、16 个全剧卷。完整中文译注公开数仍为零。原始草稿随公开仓库版本化，站点产物排除它们。

- **印本核对**　扫描本有 12 处术语、10 条乐句共 24 个歌词位置。目读转录仅校验文字、锚点和页图一致，不能验证语义或证明独立审校。词表 34 条，7 版待审。按下节导出新册，保留旧册及原始意见，不跨版本套用。用 `python repertoire_study.py --positions --links` 复查，初测九个来源均匹配。运行 `python repertoire_study.py --experiment`，文字型字体提示仍为开发组 4→11/11、验收组 6→28/28，扫描页单列。短符号歧义须逐项查证。
- **IIIF**　[巴伐利亚州立图书馆目录](https://api.digitale-sammlungen.de/iiif/presentation/v2/bsb00148461/manifest)的 10 张图含封面等材料。奥贝尔《Haydée》第八号咏叹调 Schott 9614 对应图 4–8、印刷页 1–5。公版标记、署名、馆藏号及文件摘要见 `data/repertoire.json`。曲名取自法语起句，未推定出版年。逐页核对原图，PDF 内五张 JPEG 的字节与源相同。首轮七份目录中另六份带非商业限制，只核元数据。
- **日更**　复用 `repertoire_study.py --daily --positions`，每日轮查一个 BSB 目录，优先未查标识。比较原记录的标题、权利、画布数与顺序摘要。依据 `iiif.records` 的 status 区分重试、权利待查、版次待查与元数据变动。清单不触发下载或发布。先核对原始目录和印本，确认变化后再更新相应基准。新目录可随现有 BSB 曲目链接或已核实标识进入，不会搜索全馆。回退时还原本次合并并提升站点缓存版本，保留日更和原始校阅意见。
- **下一次验收**　请独立校阅者先查最后一句版本疑点，再按原图核对翻译、缩写和角色。请试读者在自己的手机上打开试读，关掉术语，找到第二页接续处，记录找不到或看不清的具体位置。只统计真实反馈。前端回归覆盖 320 / 390 / 1280 宽度离线册，另在公开构建验证点击、跨页定位、图层开关和返回。没有将交互测试当成教学效果。

## V1.6 · 2026-12-27 · 术语原谱抽查

在仓库外新建校阅文件。常规校阅命令仍可使用。加上 `--term-samples` 才会生成原谱摘图，需要已有 Poppler 的 pdftotext、pdfinfo 和 pdftocairo。

    python repertoire_study.py --review-html /tmp/OperaLab-review-v16.html --term-samples
    node tests/score_review.mjs /tmp/OperaLab-review-v16.html

打开「术语原谱抽查」，先独立阅读原图，再点「查看候选」。同一行的邻近标记可共用一张图。结合完整指示核对修饰词、缩写和语境，不能直接把每个词的释义连起来。例如 Allegro vivace assai 需连读。页码按本站选段计算。内容不清时打开谱源，不将位置或整句意思推断为事实。

沿用日更记录，入选前重新核对文件摘要、词表、页码、坐标与授权，跳过存在版次疑点、年份不明、提取降级或位置歧义的记录。仅抽取已核美国公版且超过 95 年的文字型候选。每份选段最多取日更给出的三个位置，同一词只取第一次，每册上限 48 组。未将长词试验扩展到未验证的短符号。候选的唯一编号包含版本、标记、谱源及摘图摘要。升级渲染工具可能改变摘图字节，应保留原册与意见文件。含抽查意见的 JSON 需用含同一组摘图的校阅册载入。无抽查项的旧意见仍按原版次规则核对。确认依据后再导出，任何选择都不会直接进入公开库。

## V1.5 · 2026-12-26 · 原谱与分角色背词

曲库搜索「饮酒歌」，可按 Alfredo、Violetta、Tutti 练习剧本选段。剧本来源见曲目原文链接，印本中另有分声部及重复。不可据剧本反推谱面坐标。原谱基于现有 Escudier 馆藏选段，源 PDF 第 29–40 页对应印刷 21–32 页，已逐页核对页眉。保留完整本链接和选段散列。用 `pdftocairo -scale-to 2100 -gray -png data/scores/libiamo.pdf /tmp/libiamo` 生成页图后按 1–12 去掉前导零，核实最终散列。原谱模式不接收中文、审核结论或标记坐标。将来加入标记前需重新验证本版文字与角色并单独审核。

7 版 22 页可读，其中 1 版仅原谱。6 版待审。导出校阅册后在 320、390、1280 宽度各核对 92 个可见控件，包含跨页重复。未取得新的专业签核。

### 旧意见与印本疑点

打开新版校阅册的「印本与版本疑点」，可为三处印本拼写和 Schirmer 调性问题分别填写依据、建议或疑问。疑点按 PDF 摘要及问题序号绑定，均可对照两份意见。选「提供依据」必须填说明。保存或比对均不会把作品改成已核实。连同 39 处术语、46 个乐句、32 条词义，本版可记录 121 项，跨页重复只计一次。

V1.4 的六个注释版均未改动。若去掉没有注释、审核或问题的纯原谱后可以逐字节还原旧索引，才允许读入其术语和乐句记录。旧版不能提交新版疑点记录。更换参考资料、印本、译文、问题或定位仍须以当前版本重新审核。导出使用新版本标识，请保留旧文件。校阅册仅保存在本机，不随站点发布。

## V1.4 · 2026-12-25 · 对照两份意见

按下节生成校阅册。两位校阅者各自从空白副本开始，完成后导出 JSON。先用「载入意见」打开第一份，再用「对照另一份意见」选择第二份。按曲名、页码、声部或原文检查分歧、单方记录与共同存疑项。修改本页会清空旧对照结果，须重新对照。对照不会写入本页意见，导出也只包含本页记录。版本不符、重复条目和空白待核对项均拒绝。相同文件不能证明两人独立校阅。最终仍须核查专业依据与权利，工具不会自动授予出版许可或发布。原有浏览器工作流测试页面交互，PDF 坐标仍由实际导出与日更验证。

## V1.3 · 2026-12-24 · 内部校阅

仍通过原有日更处理。6 个读谱版，10 页，39 处术语和 46 个乐句均为草稿。词表从 13 增至 32 条。新增词义参考 [Musicca](https://www.musicca.com/musical-terms)、[Vanderbilt 音乐术语表](https://cdn-dev.vanderbilt.edu/t2-my-dev/wp-content/uploads/sites/290/2012/11/MusicalTerms-Italian.pdf) 和 [Aural Room](https://auralroom.com/abrsm-theory/grade-5/musical-terms)，释义与应用说明须经专业复核。公开索引仍不收录这 6 版的译注。

1. 运行 `python repertoire_study.py --experiment`。使用本地已核对的文件与 Poppler，既不联网也不改数据。参考对照独立于正式内容审批。开发组与另一组都要有收益，且无原有位置退化、无未解释的新增位置才可用于内部提示。首次发现疑点先看对应版本，保留首轮结果，勿以修改答案消除失败。
2. 运行 `python repertoire_study.py --review-html ../OperaLab-review.html`，输出到仓库外新文件。使用原读谱组件，在独立学习面板对照原文、译文与页码。点击「定位原谱」或「接续」。第 435 号作品第 1 页左上角的 p 与 Andante 共享文字坐标，未自动标记。请分开关注演唱与钢琴力度。
3. 每次离开页面前导出 JSON。另一次校阅可载入同版记录，文件摘要不符或已有不同意见时拒绝覆盖。意见文件不提供自动审批，独立审核者仍需复核版本、权利、语义、坐标与引用依据。记录真实审核者和证据并绑定 `review_hash`，再依原流程导出与核验。不要把校阅册或反馈放入站点目录。
4. 安装了项目既有 Playwright 的环境可用 `node tests/score_review.mjs ../OperaLab-review.html` 回放校阅交互。需要指定已有浏览器时设置 `CHROMIUM_PATH`。测试将 HTML 作为离线响应加载，覆盖 320、390 与 1280 像素视口。

## V1.2 历史记录

V1.2 · 2026-12-24 · [REA 交接入口](rea-research-lab/quality.md) · 合入上游 `88bc496` 后，本站 36 份和馆藏 44 份重合 3 份，合计 77 个版本。6 个读谱版只公开原谱，译注仍在审阅。新接手者先看 Git 分支、未合并更改和最近的 `.github/audits/vocal-score-harvest.json`。下列实验记录中的数量对应合并上游 `40ca9cc` 后的实验分支，线上状态另查 Pages 发布记录。

## 当前可复验成果

从曲库勾选「可在线读谱」后，点「读谱」打开原谱。普通入口读取 `data/study/index.json`。审阅模式另有按段选择、学习笔记与原文位置。段落切换会跳到起始页，跨页乐句仍保留本段。点击「副歌」可直接看《家，甜蜜的家》第 2 页。练声曲的歌词开关停用。原有列表、歌曲、歌剧与 PDF 下载入口保留。

本轮新增 [福雷《梦后》](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=368)、[比肖普《家，甜蜜的家》](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=435)、[勃拉姆斯《萨福颂》](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=580) 的本站版本与译注审阅稿。这三版在外部馆藏已有记录。以 `editionId`、页数、题名、作者、目录 URL 和 `sourceSha256` 核对原版。用 `scoreSha256` 校验本站导出文件。核对发行页和谱尾公版声明后去掉 PDF 链接注释，两次 `pdftoppm -scale-to 2100 -png` 输出逐页一致。三版仅记录美国范围。本站 36 份和馆藏 29 份有 3 份重合。不得把再次上线、改名或导出副本宣传为新作。

**待复核**　[亨德尔《让我哭泣》](https://archive.org/details/rinaldo1711lasci00hand) 的 1911 年 Schirmer 版在馆藏说明中写 C 大调，本站文件第 2 页、印刷第 4 页的咏叹调开头有一个降号。保留现有谱面，暂不添调性结论。`editionQuestions` 绑定来源和文件摘要。歌曲中还有 Teneramante、étaint 和 Zeimlich 三处印刷疑词，原样保留。版本问题未清除时即使标记 PASS 也不可放行。歌词续点须按原文顺序匹配。末句重唱用 `repeatAt` 标明从 1 起算的定位点序号。术语通用释义和针对乐谱的 `context` 分开记录。

**每日术语筛查**　原任务在 `study.termCandidates` 中缓存尚无学习版的本地 PDF。页码和左上角坐标仅供校对，匹配词表中至少三个字母的完整词或同一行的词组。每版保存计数和至多三个示例。按词表和文件摘要复用，遇到变更重新提取。每批最多取 30 个未缓存文件，达到 15 秒不再开始下一份，单文件另有超时。失败保留错误类型并重试。没有文本层的谱先核查扫描质量。13 份有候选、5 份无文字、12 份无命中。这些均不进入公开索引或已审核计数。缓存的词表仅用于定位，中文释义需单独审核。

## 范围和顺序

保持歌剧院选拔、比赛、大师班、学院招生、青年计划等原有发现、核验、归档与发布。曲库每天优先查精选缺项，再查去重后的归档，同时发现新作品和作曲家。覆盖咏叹调、整剧管弦总谱及钢琴缩谱、声乐与钢琴谱、艺术歌曲、剧本、歌词、术语及有权使用的学习资料。不能把一幕剧本算作咏叹调，不能把声乐缩谱标作总谱。允许同作不同调、伴奏或出版版本，版本之间独立核验。

沿用现有每日任务和 `scores_only`。歌曲与整剧只走 `collect_vocal_scores.py` 一条采集路径。定向搜索将至多 5 个缺少本地 PDF 的精选曲名和作曲家加入原来的 20 条归档查询，复用同一次请求。第一轮重点是《今夜无人入睡》和《我亲爱的爸爸》。两者维持外链。新命中先查音乐主题、作品和作曲家，再查版本、许可和文件。题名相同的异领域文章不得入库。使用队列的重试时间、运行时间和字节预算限制批量。维护现有机会采集时，独立的 Wikisource 剧本候选作业可并行运行。两条写回路径仅暂存各自文件，遇到主分支变化先变基再重试一次，禁止强推。

沿用 Mutopia、Internet Archive、IMSLP 公开索引和意大利 Wikisource。新馆藏可从机构字段和原始来源发现。Gallica、美国国会图书馆以及其他档案馆先验证条款、访问规则、标识符、版次和权利，再接入现有采集器。不得绕过访问限制。仅有元数据时保留线索或合法外链。

## 作品、版本与权利

- `data/repertoire.json` 的 `volume` 记录整剧版号、幕、场景描述、角色、原文件页码和可得的印刷页码。整剧实际链接复用 `data/vocal_scores.json`。同一版可被多首选段引用。只有两端文件摘要、来源、作品、作者和版次一致时才显示页码。换版或撤下整卷时禁止挪用旧页码。
- 多伦多大学《弄臣》Boosey 钢琴声乐谱中，第三幕《女人善变》选段对应原文件 184–188 页、印刷 174–178 页。另一个实例为 Escudier《茶花女》第一幕饮酒歌，原文件 29–40 页。目录著录页数、数字文件页数和本地选段页数分别记录。只链接这两卷，不复制整卷。
- 逐项核实作品、出版版本、编曲、歌词、译文与数字文件使用条款，保留地区、时间、原始署名和证据。分别判断下载、拆分、修改、托管、印刷和再分发权。美国公版判定不能直接扩展到全球。新增阿布特练声曲的来源为 [Mutopia 2247](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=2247) 和[许可说明](https://www.mutopiaproject.org/legal.html#publicdomain)。原谱页脚声明公版。原文件摘要见目录，导出时去掉链接注释，渲染像素未变。
- `.github/study/annotations.json` 保存内部审阅稿。原文术语保留语言、类别、中文释义、专业语境、歧义和参考。现有词汇参考为通用辞书，仍需音乐专业复核。初期目标 200–300 条，按实际出现频率扩充速度、力度、表情、节奏、演奏、声乐、缩写和舞台指示，逐步覆盖意德法语。复用已核定词条，避免反复机器翻译。
- 歌词按角色、段落和完整语义乐句切分，逐句保留原文、直译、情境意译、词汇语法与情绪背景。诗体省略和跨行倒装需复核，重唱、合唱分角色。不得把中文字逐个绑定音符。IPA 须有独立依据。坐标格式是 `[本版页码, 横坐标, 纵坐标]`，页从 1 起，左上原点，坐标是页宽和页高的千分数。跨行、跨页沿用同一乐句的多个点。
- 使用现有 Poppler 提取文字边框并渲染独立谱页。中文放在独立面板，指示箭头只占页边。原谱、术语、歌词、IPA、学习笔记可分别控制，缺内容则停用。按需加载并校验 PNG 摘要，支持翻页和 100%–300% 缩放，失败时保留原始谱源和 PDF 入口。原始文件不写入任何中文层。

## 从审阅稿到验收

在仓库根执行。日常用现有 Python 环境。完整校验需要 Poppler，浏览器测试复用 Playwright、Chromium 和 axe-core。

```sh
python -m unittest discover -s tests -p 'test_repertoire*.py' -v
python -m unittest discover -s tests -p 'test_vocal_scores.py' -v
python repertoire_study.py --positions --links
python research/learning_segments.py .github/study/annotations.json /tmp/score-cards.csv
python research/learning_segments.py .github/study/home.srt /tmp/english-cards.csv --duration-ms 36000
python -m http.server 4173 --bind 127.0.0.1
# 在另一个终端执行
node scripts/responsive-smoke.mjs http://127.0.0.1:4173
```

用本机 `http://127.0.0.1:4173/index.html?study=review` 勾选「可在线读谱」，从列表进入六个学习版本。普通入口只读 `data/study/index.json`。审阅稿不进入公开索引，仓库本身是公开的，内部路径不得写入敏感信息或未获授权的资料。

1. 运行 `pdftotext -bbox` 对照实际谱面，核实角色、页码、术语与歌词。对许可已明确的本地版本可用 `pdftoppm -scale-to 2100 -png data/scores/an-die-musik.pdf /tmp/an-die-musik` 复查渲染。核对现有图片、外链、文件哈希、移动端排版和读屏标签。自动 OCR 仅产生候选。
2. 审核者独立查看原始谱页和翻译。只有核对完权利、版本、语义与定位后，在对应版本添加 `review` 对象，填写 `result`、`reviewer`、`evidence` 和 `sha256`。摘要取当次命令输出中对应的 `holds[].reviewHash`。记录须可追溯，字段齐全本身不证明复核已发生。只接受 PASS。改页、改译文、改词条或改依据后重审。
3. 执行 `python repertoire_study.py --export --positions --links`，检查公开索引差异，跑全套门禁后按项目分支流程发布。正式发布需另存工作流链接、部署提交和线上复查结果。撤回一版时移除该版审核结论并重新导出。无授权时立即移除托管副本和预览图，保留合法链接。不得回退其他正常更新。
4. 每日原采集命令后执行 `python repertoire_study.py --daily --positions`。仅更新现有审计文件的 `study` 和任务摘要，未建立基线的增量为 null。同一 UTC 日已完成批次不重复抓取，已发布量与草稿量分开。每周复查候选质量、失效来源、同名误报与跨版本测试。每月检查新增资料的收益、授权变化、积压和重复流程。计数分开记录新增作品、整剧版本、有效谱源、已补 PDF、术语、歌词、来源域及异常。首次发现某域仍需独立核实才能称为可靠来源。普通学生页面不展示运维指标。
5. 远期依次验证扫描件定位、授权打印、IPA、语言与作品分析，再试音域、数字谱和伴奏。现阶段沿用 Poppler、pypdf 和本地 Tesseract。PyMuPDF、PDF.js、PaddleOCR、homr、Audiveris、music21、OpenSheetMusicDisplay 与 Verovio 保留候选。须先核实许可证、维护、安全、兼容、成本与真实收益。不得先安装再论证。


## Daily collection and release

The existing Daily source refresh workflow runs at 06:15 UTC. The optional
`scores_only` input runs the same checks and deployment without refreshing
audition feeds or libretto scenes. The separate libretto queue never supplies
score records. Repeated successful collection on the same UTC date is a no-op.

`collect_vocal_scores.py` compares the archive against the catalogue and rotates
through 20 archive rows per targeted search batch. It reads public metadata
from the Internet Archive and the Mutopia voice catalogue. IMSLP index hits
are leads only. Singers can see the edition and its original library. Large
opera scores stay on the library server. Automated additions are external
links with no redistribution permission implied.

The collector uses Poppler utilities to inspect PDF structure, text and
staff-like lines on sample pages. For scanned library scores it checks
the published file size and digest, collection, title and composer. Entire
operas also require evidence for scope, length and an ending. Mutopia scores
must match the edition ID and public-domain statements in the catalogue
and score. Additional lyric evidence is required before automatically
attaching a score to an existing archive text. Translated titles can be
paired manually after checking the original words, edition and work number.
These checks do not certify every note or guarantee there is no missing
inner page. A scene linked to an opera does not count as a standalone score.

The public link catalogue lives in `data/vocal_scores.json`. The daily audit
in `.github/audits/vocal-score-harvest.json` tracks coverage, cursors,
rejected matches, checks and holds. The job summary shows the counts.
Older links enter the recheck rotation after 14 days. Three failures on
different days put a file on hold, with a retry after one week. A different
digest is held for review immediately. Check the replacement score and
its source before moving such an item back. Unavailable sources leave the
last working catalogue intact. Verified local PDF excerpts remain in
`data/repertoire.json` and `data/scores/` with independent file tests.

## 版本直达和异议复查 · 2026-12-27

从曲目详情打开「在线读谱」，在核验过的页面点「复制本页链接」。不包含查询参数、内部草稿或校阅意见。遇到换版或页码越界时回曲库选谱，不能自动换用另一本。原 PDF、谱源及下载入口仍独立可用。

内审册对照两份意见后，优先列意见不同，再列相同但尚需依据或有疑问的项，最后列仅一份意见的项。点击「定位原谱」按版本、类型和记录编号打开该项在文件中的第一页，放大并定位对应标记。点「返回原条目」回到词表、版本疑点或原谱摘图。修改后重新对照。重复导入同一文件、记录相同、共同存疑都不能证明独立签核。离线校阅册只读嵌入内容。

通用比较函数在 `research/review-pairs.js`，只比较两组已经过项目校验的记录。其他应用可按文件摘要固定该版本，在适配层自行判定资料版本、完整性、等价关系与待核条件。复验用 `node tests/score_review.mjs "$OUT/book.html"`，不提交生成的校阅册。回退时一起恢复读取器及 `repertoire_study.py` 中的离线适配，保留已导出的原始意见。
