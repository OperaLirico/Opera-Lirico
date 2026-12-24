# OperaLab 声乐学习与歌剧试镜

**[打开 OperaLab 网站](https://operalirico.github.io/Opera-Lirico/)**　手机和电脑都可以用，无需下载。首页的报名日历按意大利当地时间显示截止日期。

- 查演出与进修机会　[歌剧试镜和声乐比赛](https://operalirico.github.io/Opera-Lirico/calls/) · [声乐大师班](https://operalirico.github.io/Opera-Lirico/courses/) · [意大利音乐学院招生](https://operalirico.github.io/Opera-Lirico/schools/)
- 备课与练歌　[咏叹调、艺术歌曲和全剧乐谱](https://operalirico.github.io/Opera-Lirico/music/) · [《偷洒一滴泪》读谱手记](https://operalirico.github.io/Opera-Lirico/study/lagrima/) · [歌唱发声解剖](https://operalirico.github.io/Opera-Lirico/voice-anatomy.html)

## 数据来源与更新

OperaLab. 是一个可添加到手机主屏幕的歌剧与古典声乐专业信息平台。它每天用 Scrapling 查看一批剧院/比赛来源（目前 40+ 个，每天自动从已收页面里再发现新的招募页）和 52 所音乐学院入学考试页面（覆盖 AFAM 名单的大部分，且每天自动从维基数据的官方站点记录里继续追加）：前者给页面状态与招募摘录，后者给报名期限、考试日期、入学要求、页面要点与官方 PDF 链接。曲目板块每日从意大利 Wikisource 收集歌剧剧本场景候选，先进入独立审核队列；只有确认独立唱段、声部、作品信息和来源/版权后，才进入公开曲库。公开曲库继续提供已审核作品的歌词原文、中文大意与乐谱来源链接。顶部的“正在报名”只列出通过发布校验的项目；网页摘录不代表项目仍在招募。

剧院/比赛来源不是写死的清单：每天抓取时会把页面里指向别家 audizioni/bando 的站外链接挑出来，先实抓验证（能不能打开、是否确实在招人），再把通过的收进 `data/sources_extra.json`（跟着仓库一起提交），每轮最多新增 8 条、复检 12 条；分享按钮、报名表、招聘乘务/后台人员和舞蹈/征文比赛会被排除。长期打不开的条目累计 4 次失败后自动移除。

## REA 工程交接

[每日曲库增长与智能中文乐谱建设规范](docs/repertoire-score-viewer-implementation.md)包含采集、权利、审核、读谱、测试与回滚。后台统计沿用 `.github/audits/vocal-score-harvest.json`。

先读[自主能力评估与 OperaLab 质量工程升级计划](docs/rea-research-lab/quality.md)，再按[研究实验室](docs/rea-research-lab/README.md)的证据和验收模板继续。当前机会发布以 `auto_publish_official_events.py`、`edition.js` 和对应测试为准。主办方证据和必要校验通过后可按既有规则自动发布。线索、OCR 待核和来源冲突不得直接转成开放报名。

## 目录

- `index.html`、`app.js`、`styles.css`、`extra.css` — 静态站点，直接放进浏览器就能用；`service-worker.js` 缓存外壳文件，数据文件走网络优先。
- `scrape_sources.py` — 手选的剧院/比赛来源，抓正文里的招募要点。
- `grow_sources.py` — 从已收页面再发现新的招募来源，并轮转复检。
- `run_conservatori.py` / `scrape_conservatori.py` — 音乐学院入学考试采集（重试、超时后可沿用上次成功快照）。
- `grow_conservatori.py` — 从维基数据里找还没收的国立音乐学院官网，验证招生页可读后写入 `data/conservatori_extra.json`，次日进入抓取清单。
- `collect_repertoire_candidates.py` — 每日轮换收集意大利 Wikisource 歌剧剧本场景，保存到 `data/repertoire_candidates.json`；这是候选池，不会被前端加载，也不会自动发布为咏叹调。
- `update_repertoire.py`、`update_arias.py`、`prune_repertoire.py` — 旧曲库导入/场景采集脚本，保留作历史参考；正式每日任务使用候选池采集脚本。
- `data/*.json` — 抓取结果与曲目库，由每日工作流生成。

## 几点说明

- 学院页面抓不到属于常见情况：都灵、热那亚两台服务器对自动化访问经常直接超时，卡片会显示“本次未连通，显示上一次成功读取的内容”。
- 来源清单会自己长大，但不会无限膨胀：新条目必须是能打开且确实在招人的页面；过期通知页会在连续四次失败后自动退出。
- 曲库提供已核准的站内 PDF、数字馆藏文件链接和 IMSLP 作品页。不同版次及国家/地区的版权状态可能不同，下载前请查看来源页标注。
- 音乐学院清单不是写死的：每轮从维基数据补齐尚未收录的院校（每轮最多 6 所，先验证招生页确实能读出内容才收录）；只摘录各校官网公开的招生页面：报名期限与考试日期保留原文表述，完整的分专业曲目要求通常在校方 PDF 里，卡片会直接给出官方文件链接。
- 歌剧剧本页面是整场/场景文本，不能直接等同于一首独立咏叹调；候选必须人工确认唱段边界、声部和版权后才能公开展示。
- 网页结构变化、PDF 或第三方报名表可能无法自动读取；每条来源都保留官网链接供核对。


## 曲谱、译意与版本核查

- [《偷洒一滴泪》读谱手记](study/lagrima/index.html) 与 [一页版 PDF](study/lagrima/opera-lab-lagrima.pdf)
- [采集、版本与技能的长期核查规范](docs/rea-research-lab/edition-review.md)
- [本次样张与馆藏证据](docs/rea-research-lab/release-2026-12-23.md)

## 产品方向与发布边界

- [双核心服务与周末 Beta 发布准备](docs/product/two-core-services-weekend-release-2026-11-28.md) — 意大利音乐学院申请服务、歌者职业机会入口、共用可信信息系统、当前能力边界与发布前核验清单。

## Design research

- [OperaLab design system research specification](docs/design/operalab-design-system-2026-11-24.md) — REA-led reference study, original design direction, information architecture, and phased implementation plan.

## REA 工程交接

[自主能力评估、OperaLab Bench 与发布门槛](docs/rea-research-lab/quality-plan.md)
