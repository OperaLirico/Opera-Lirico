# 音乐学院招生与 Audition 样板记录

## 摘要
- 日期：2026-12-11
- 分支 / PR / commit：`pilot/admissions-and-audition-samples` / #235 / 由 PR head 记录
- 页面与用户任务：音乐学院近期考试与招生；开放 Audition 和比赛检索
- 状态：未部署

## 现状与证据
- 问题：招生抓取快照的 `generated_at` 是后台读取时间，不是院校内容更新时间；目前招生 JSON 未提供发布方更新时间。内容更新时间只接受明确的 `content_updated_at` 字段，不回退到含义不明确的时间字段。部分考试日期还来自已过期的 ISO 翻译字段。Audition 依据展开项曾显示核验时分。
- 证据来源：代码、数据、桌面与移动端真实浏览器截图。
- 未知或推断：未找到可用于全体院校的官方内容更新时间；界面明确说明未统一注明，不用抓取时间替代。

## 信息架构
- 页面目的：先帮助学生比较即将考试/截止的院校项目，并快速进入官方招生页；Audition 先按关键词、项目类型和声部缩小范围。
- 内容顺序：Audition 先显示截止时间最近的已核验项目；招生先显示近期考试日期，其次报名截止日期，过期日期与未知资料随后呈现。
- 分组与筛选：沿用院校课程层级、申请人群与有日期筛选；Audition 保留项目类型、声部和自然语言关键词。
- 主要动作：查看官方公告、在线申请、下载官方简章；招生卡片提供院校官方招生入口。
- 空/错误状态：保留既有明确空状态；未知截止日期继续标为未公布。

## 实施
- 修改文件：`app.js`、`index.html`、`assets/opportunity-discovery.css`、`scripts/responsive-smoke.mjs`、`.github/workflows/taste-browser-gate.yml`、相关测试与本记录。
- 保留的业务逻辑：只显示已核验的官方机会；官方申请与 PDF 入口；声部/年龄/费用未知值不作为不匹配；检查时刻不冒充内容更新。
- 数据结构变化：无。
- 新依赖与成本：无；Playwright 临时安装用于本地 QA，未写入项目依赖。

## 验证
- 桌面截图：Codex 输出 `operalab-admissions-desktop.png`、`operalab-audition-desktop.png`（1440 × 1100）。
- 手机截图：Codex 输出 `operalab-admissions-mobile.png`、`operalab-audition-mobile.png`（390 × 844）。
- 视口：1440、1024、768、390、320px；招生与 Audition 另保存桌面/手机截图。
- Playwright / 单元测试：响应式 smoke 通过，5 页 × 5 视口，含 6 个已有交互、招生官方入口检查及自然语言搜索识别；`tests.test_opportunities` 与 `tests.test_expired_admission_snippets` 共 20 项通过；`node --check app.js` 通过；`scripts/operalab-design-audit.mjs --check` 通过。
- 控制台 / 网络：页面未捕获 JavaScript 运行时错误；未进行第三方链接全量可达性检查。
- 可访问性 / 键盘：静态语义与视口检查通过；本轮未进行完整键盘/读屏审计。
- 结果：PASS（上述范围）。

## 发布与回滚
- 是否允许部署：否；等待 PR 审查与 CI。
- 部署证据：无；未合并、未部署。
- 回滚提交 / PR：PR 未创建；必要时关闭本 PR 或以 revert 恢复提交。
