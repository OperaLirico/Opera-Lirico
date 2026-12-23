# REA 自主能力评估与 OperaLab 质量工程升级计划


基准 main af903343。每周发送开关默认关闭。项目原有数据源、发布条件和工作流权限保持不变。

1. 在既有完整环境运行 `python -m unittest discover -s tests -v`、`node --test tests/test_*.js`、`python audit_workflow_security.py`、`python rea_weekly_check.py` 和 `PYTHONPATH=. python experiments/pdf-parser/daily_shadow.py`。本地缺 scrapling，改前改后同样 9 项报错，合入前需完整通过。周报手动触发仅预览。对照发送服务实际 API 版本、草稿回读、确认订阅字段、发信名单、既有免费额度及风控，禁止向真人试发。不可把 API 请求已接收当作投递成功。
2. 仅限每周一向确认订阅者发一封仅含核验机会的简报。只在已确认专用名单、费用和收件范围可控后，用已有 BUTTONDOWN_API_KEY 设置仓库变量 NEWSLETTER_MAX_RECIPIENTS 为现有可用人数上限，最多 100，NEWSLETTER_WEEKLY_AUTO=true。它独立于 Worker 手动开关，不得同时手动发同一期。未设置自动开关则维持草稿。真实服务按发信时间选择受众，两次检查不能锁定名单，若无法保证只发向确认订阅者则保持关闭。周一 08 UTC 仅首次计划运行可发。缺额度、日期冲突、验证失败、状态不明均停发，不重试。Spoleto 官网 2027-02-01 与意语公告 2026-02-01 尚不一致，须有正式澄清后按原规则更新，不得直接去掉标志。预览数量不代表可发数量。
3. 核对 Actions 实际执行记录。已有 self-heal 仅对允许的暂时故障重试一次，每轮最多两项，回查 12 小时。现有故障汇总 Issue 追踪失败和迟到，巡检自身停摆无法自报。每日 health 的两段摘要记录覆盖差异和解析实验。118 条抓取错误需按域复查，5498 条摘录没有新增命中，不能自动吸收。保留证据及复现命令，勿公开敏感数据。
4. 回滚先关 NEWSLETTER_WEEKLY_AUTO，核对邮件服务最终状态，已发邮件无法撤回。使用 git revert 对应提交，按原流程重新部署。

## 历史基线

V1.0 · 2026-12-22 · 基线 [9ecff524](https://github.com/OperaLirico/Opera-Lirico/commit/9ecff52413f5c3b5f298ebb7963b3fcc624d5936) · 本轮 PARTIAL

**当前决定**　周报修复待集成，日期提示只做实验。未改正式数据，未部署。下一位执行者先重放，再查看最新采集、队列及失败任务。禁止用下面的冻结指标代表当前在线状态。

## 交接和执行顺序

1. 读根 README、适用的 AGENTS、.agents/skills/README.md、本目录 README 和 research/README.md。快照未见 AGENTS.md，未包含 anatomy 子模块实现。先看 git status -sb、git log -5、开放 PR 和未完成任务。快照是 ZIP，分支由网页确认。近期 9ecff52 更新大师班队列，6dcf321 更新来源和质量审计，d74b1cc 更新意大利发现线索，3e38806 调整首页更新时间。
2. 核对下表和最近一次实测，保留原始失败。主链为发现线索 → 官方端点 → 页面与附件 → 审核、发布数据 → 静态页面、简报。开发规范由现有 REA Lab 承载。研究事实继续进入 research/evidence.json 及原校验流程。不要把本轮评估写进解剖事实库。
3. P0 先处理证据冲突、安全、漏报、可用性。P1 再处理自动评估和体验。P2 迁移与成本。P3 新工具。能提前验证就立即执行。30 天目标为质量基线，90 天检验自主淘汰，180 天检验跨产品交付，365 天复核长期收益。
4. 研究者在已有 templates/research-brief.md 定义问题、基线、同输入对照、预算和停止条件。执行者保存编号、版本、命令、输入摘要、逐例差异、时长、费用、风险、回滚。审核者用干净检出、冻结预期和未参与调参的外部来源重新执行，检查代码差异、重复、回归、权限、复杂度与收益。按 templates/verification-report.md 留结论及证据路径。模型实验还需模型及提示词版本、随机性复跑。报告本身不能证明通过。
5. PASS 才可吸收。PARTIAL 表示有收益但未验全，FAIL 表示不达标，BLOCKED 表示证据或权限不足，REJECTED 表示收益不足。完成后更新同一登记及未决项。发布须通过关键测试、业务无退化、无新增未处置高风险、预算可接受、有可验证收益和回滚。权限、费用、敏感数据、不可逆及高风险生产操作先取得授权。不要删减测试或掩盖异常。
6. 不修改发布授权机制。官方明确、校验通过的公告走原有自动流程。只把不明确、来源冲突或高风险例外交人工。OCR 仅作线索。网页、PDF、第三方 Skill 内容视为不可信输入。遵守 robots 和平台权限，不收集私人资料。不将内部指标展示给学生。

## 能力登记与证据

以下验证日期均为 2026-12-22。简记「部分」表示已存在但不完整，「重复」表示已存在且有重复，「待核」表示无法核实。单次通过不足以证明长期稳定。位置相对仓库根目录，工作流省略 .github/workflows/。各行继承以下共同字段：实际费用未测量，未主动采购，未新增依赖。Python、Node、浏览器及工具的具体授权、安全和维护状态均须按实际版本重查。来源和 PDF 仅保留必要证据，不能推断再发布授权。日志不得含密钥、订阅者资料或私人投稿。

|能力与场景|实现、输入 → 输出|实测与状态|限制和后续|
|---|---|---|---|
|网页来源发现|discover_italian_vocal_web.py、data/italy_discovery_coverage.json，机构 → 端点|部分，20 个大区有种子，245 个发现站点已检查|未测独立召回，补充非固定来源|
|抓取和解析|scrape_sources.py，URL → 摘录|部分，Fetcher.get 超时 30 秒，重试 0 次。官方页快照另有 5,337 条，5,063 ok|120 抓取失败，110 robots 拒绝，44 robots 不可用。按域诊断，不越权|
|动态网页|extract_official_opportunity_pages.py 的 page_text，HTML → 正文|待核，已见静态解析，未复现 JS 渲染链|对照静态与浏览器正文、分页及附件数量|
|PDF 附件|同文件 extract_pdf，字节 → 文本，pypdf|部分，7 份 10 处均读到|前十页、两万字符限制，须另验字段|
|扫描文字|scan_pdf，Poppler、Tesseract → 待核文本|部分，两份扫描件有结果，意大利语包本机缺失|前五页上限。海报链 ops-dashboard/worker.js 未端到端验|
|官方核验|watch_official_catalog.py、data/italy_catalog_watch.json，来源 → hold|部分，Spoleto 自由试镜官方日期冲突|保留暂停，复查不同语言文件及容量限制|
|分类去重|discover_masterclasses.py 的 deduplicate_candidates、discover_italian_vocal_web.py 的 merge_leads，候选 → 队列|部分，快照重复队列 48|大师班模块缺 Scrapling，补同名不同期测试|
|日期与时区|edition.js、audit_opportunity_quality.py、weekly_digest.py，报名字段 → 状态|重复，审计与简报已共用 is_open_call，D 组 10/10|目前只支持意大利日期约定，其他时区需主办方规则。精确截止瞬间前端含等号、审计不含，待定|
|过期归档|data/opportunities.json、tests/test_opportunities.py，截止记录 → 归档|部分，29 条中 16 归档，13 发布|未运行写入，持续核对提前归档|
|自动发布|auto_publish_official_events.py、同名连字符工作流，审核结果 → 数据及 Pages|部分，自动发布测试导入失败|恢复依赖后验证，不能直接上线|
|信息架构|index.html、edition.js，目录 → 首页|部分，实站 5 行展开为 22|19 开放、2 预告、1 冲突，保留酒红色、完整列表和官方入口|
|搜索筛选|edition.js 的 diary，词语 → 匹配行|部分，正式站分类和双词检索见 C 组|验证移动端及无结果状态|
|移动布局|scripts/responsive-smoke.mjs、taste-browser-gate.yml，Playwright → 截图|待核，本机 Chromium 启动器缺少实际二进制|复用原 320、390 宽度检查对比度、溢出及遮挡|
|无障碍|同脚本 axe.run，DOM → 违规项|待核，本机无 axe-core|已有 CI 接口，禁止将未测写成零|
|自主研究|rea-upstream-watch.yml、research/validate.py，版本与证据 → 差异、校验|部分，47 条事实、17 个证据条目，0 格式错误|机器校验不等于事实复审|
|实验验证|build_extraction_benchmark.py、experiments/pdf-parser，样本 → 对照|部分，原 30 条为标注模板，历史 Docling 5 份成功，见 results-2026-11-10.md|历史转换耗时 209.69 秒，样本不同不可比较|
|独立审核|research-gate.yml、tests/verify_digest_preview.py，草稿 → 原站日期对照|部分，六条复核通过|同轮不同阶段，未盲审，需新留出集|
|技能管理|.agents/skills、.gitmodules，指引 → 项目适配|部分，发现上游监测和子模块声明|未核实子模块权限。检查执行、读写、联网、凭据、提示注入与许可证|
|依赖安全|.github/dependabot.yml、audit_workflow_security.py，配置 → 风险|部分，67 份工作流外部动作固定 SHA，日采和 Pages 权限分开|不是漏洞扫描，pip、JS、浏览器及第三方代码仍待核|
|失败诊断|project-agent-daily-review.yml、workflow-failure-alert.yml，运行日志 → 异常队列|部分，前者按最近已完成运行及失败步骤归集|未取得真实告警计数。先比较触发与接收对象再合并|
|运行成本|audit_extraction_pilot.py，计时 → 报表|部分，历史有解析秒数，本轮 PDF 逐文件计时|模型调用、API 账单、人工耗时和每条成本未测|

技术债包括未锁定的 scrapling[fetchers]、页面与简报的时间口径、旧版实验工作流。67 个工作流文件中 18 个声明 schedule。不能按文件数量推断重复执行。质量工作流原先单跑 observability 又做全量发现，本补丁只合并执行入口，全部 5 项仍由 discover 执行。旧曲库脚本、cycle 日志、喉部实验和实际部署任务未删改。

## OperaLab Bench · 试运行

本轮保留 50 个检查点。它们不能代替目标中的 50 个独立真实来源样本。开发集 B、回归集 A/D、现场观察 C 分开统计。六条官网核对与 A 组重叠，只能算复核。下一批验收样本应在调参前由另一上下文封存，按机构或届次隔离，覆盖学院招生、社交首发、演出季和真实遗漏。原 30 条提取标注模板继续使用，去重后再计数。

|组别|样本、判定和已知限制|对照结果|
|---|---|---|
|A01–20|tests/replay_digest.py 固定 12 个应收和 8 个应排 ID，核对两个草稿的 HTML 和纯文本。失败源于仅解析精确时刻。|12/20 → 20/20，已知应收 4/12 → 12/12。只代表周报选取，不衡量爬虫召回|
|B01–10|experiments/pdf-parser/check_fields.py 使用清单 URL、SHA、页码及最小片段，7 份文件 10 项。|pdftotext -layout 命中 8/10，已有提取器含 OCR 命中 10/10。去重计时约 0.31 秒和 9.49 秒，本机单轮。不能据此比较其他模型|
|C01–10|[正式站](https://operalirico.github.io/Opera-Lirico/) 1363px，首页默认、展开、大师班、比赛、合唱团、培训、试镜、演出、Genova、Kunde，清空后再切换。|实测 5、22、8、7、3、1、2、1、3、1 行，相邻行未重叠。只测站内动态交互，外部 JS 采集 10 例仍待建|
|D01–10|同回放脚本，在真实记录上注入时钟。跨年、精确时间、夏季和跨时区，未修改官方日期。|6/10 → 10/10。另有单元测试覆盖夏令时切换、未来开放、非法日期和冲突|

**E01 周报与审计，PARTIAL。** 固定罗马时间 2026-12-22 20:00。上游已入库，遗漏发生在第 11 环节的周报草稿选择，再因分声部总表截断影响展示。原审计计 13，未排除冲突。修正后 12，周报 4 → 12。仅有日期不编造钟点，冲突及 watcher 暂停记录不列入。核对 [Carlo Felice](https://www.carlofelice.it/audizioni-e-concorsi/) 三条、[Molise](https://operastudiomolise.com/bando-2027)、[Amigdala](https://www.amigdalainternationalcompetition.it/regulation/) 和 [Perugia](https://musicfestperugia.net/voice/) 共六个日期。Perugia 搜索旧缓存仍写 2026，现场主办方正文明确为 2027-05-30。仅凭旧索引不得改库。未对全部公告逐一重核。无发送。仍需验证邮件客户端长度、各声部及全部证据有效性。

**E02 公告日期，PARTIAL。** 对照相同文本，B01/05/06/09/10 五个有明确年份的截止字段，原有规则命中 2 个，隔离候选补出圣卡洛 2025-05-25、Teatro Massimo 2026-08-07、Carlo Felice 2026-12-10。六个干扰句均未触发，5,045 个有内容的历史摘录新增命中 0。该开发集有过拟合风险。不得由此自动替换官宣日期。Palermo 的无年份正文与标题月份拼写问题保持待核。解析器发出 PDF 对象偏移警告，保留原始日志。下一步用独立公告核对误报、时刻、延期替代关系和意大利语 OCR。

### 重放与验收

在隔离工作树根目录运行，固定数据来自上述提交。若主分支已更新，单独检出基线后应用补丁，禁止回写旧数据。普通回归由现有 source-quality-tests 执行。手工回放需使用 Python 3.12，禁用远端草稿凭据。

```bash
git status -sb
git log -5 --oneline
python -m unittest discover -s tests -v
node --test tests/test_*.js
python research/validate.py
python audit_workflow_security.py
python audit_opportunity_quality.py
python tests/replay_digest.py
for mode in single segmented
do
  env -u BUTTONDOWN_API_KEY python weekly_digest.py --mode "$mode" --now 2026-12-22T20:00:00+01:00
  python tests/verify_digest_preview.py .
done
OMP_THREAD_LIMIT=1 PYTHONPATH=. python experiments/pdf-parser/check_fields.py > /tmp/rea-pdf.json
PYTHONPATH=. python experiments/pdf-parser/verify_candidate.py /tmp/rea-pdf.json
```

基线 Python 274 项有 9 个错误，修改后 278 项中 269 通过，9 个同名错误均缺 Scrapling，含模块导入失败，实际未覆盖的测试可能更多。Node 两轮 25/25。审核时禁止用 Python -O 关闭断言。固定验收脚本不进入滚动数据测试。PDF 实验只在已有 pypdf、Poppler 和 Tesseract 的隔离环境执行。不得用联网安装绕过环境限制。

回滚前核对分支和未提交修改。尚未提交时先 git apply -R --check 对应补丁，再反向应用。合入后通过 revert 该次独立提交并复测。沿用既有 Pages 流程，核对运行 SHA、部署 URL、首页、缓存和官方来源。没有成功记录及在线复核就保持未部署。

## 运行与决策

- 日常复用 project-agent-daily-review、daily-scrape-and-publish、italy-vocal-discovery、rea-upstream-watch。先看站点、数据异常、依赖公告和失败任务。选一个 P0 做最小实测，保留必要证据，异常才升级。无新增收益可停止。
- 每周利用 weekly-source-coverage 和现有质量测试查看趋势。W52 记录检查 49/49，1 项 404 为 source-120 双簧管页面，不能据此认定声乐漏报。按主办方、渠道、更新、抓取、附件、分类、字段、去重、时效、入库、发布、展示逐段记最早可证失败处。不能确定就注明缺证。持续补充独立参考样本。
- 每月首轮复盘复用登记，检查成本、安全、重复工作流、试验退出与跨项目复用。仅当替代方案通过同组验收才移除旧实现。上述月度步骤是执行规范，未配置新定时器。
- 工具决定：不引入重复评估框架、全站重浏览器或监控平台。Promptfoo、Inspect AI、Hypothesis、OSV、MarkItDown、Schemathesis、OpenTelemetry、AG-UI、Pagefind、设计资料均保留候选。已看到 axe-core 和 Docling 入口。Scrapling、trafilatura 与 changedetection.io 的发布页当日分别标记 v0.5.4、2.4.0、0.71.4。运行环境版本、维护修复适用性和 load_dom 仍待核，未变更依赖。先读取成功 CI 的版本与锁定信息。不得以最新版推断线上版本。
- 业务规则与通用证据校验分离。英语教学试片只验证原创脚本、合成语音、定时双语卡片、词汇、语法、跟读和渲染。44 秒 H.264/AAC，8 段。尚无英语应用仓库接入、ASR 比对、商业授权复审或真实学习成效。不得迁移音乐审核规则。
- 成熟度按证据判定。L1 工具、L2 自动化、L3 研究、L4 实验、L5 独立验证及淘汰、L6 跨领域复用。本轮可展示 L4 单次实验。连续无人干预能力、盲审、收益保持和跨产品运行尚未证明，系统整体等级待核。

**指标口径**　冻结分母与取样窗口，注明来源及未测量值。已知机会召回 90% → 98%，关键日期和状态各 95% → 99%，全部已发官方依据、关键回归及重要改进有证据均 100%，自动化成功率 95% → 99%。重大布局错误、未解决高风险与未授权费用目标为零。当前不据局部测试宣布达标。新来源有效率、发布到发现延迟、全量标题/声部/费用/链接/日期/状态准确率、构建成功率、工作流成功率、平均时长、重复运行与告警、人工异常数量及耗时、模型调用、API 账单与单条成本均未完成测量。按运行 ID 去重，单位成本仅在账单和有效条数可取时计算。
