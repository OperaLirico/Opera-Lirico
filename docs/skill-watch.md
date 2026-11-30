# Skill 上游巡检记录

基线建立于 2026-11-19。此后每个周一由定时任务追加一行；只有在检测到上游新提交时才写入。

| 日期 | 仓库 | 新 commit | 变化摘要 | 是否已同步 |
|---|---|---|---|---|
| 2026-11-19 | 基线 | 见 `skill-watch.json` | 六个仓库的当前 HEAD 已记录 | — |
| 2026-11-23 | `Leonxlnx/taste-skill` | `6c0b5c78` | 仅 README 增一行赞助者头像，SKILL.md 与 scripts 未变 | 不需要，保持现有 vendored 版本 |
| 2026-11-23 | `JuliusBrussee/caveman` | `b89752f6` | 245 个文件：engine/proxy/packages 与 caveman-compress 的 SKILL.md、compress.py、validate.py，压缩行为有实质改动 | 未同步（本仓库未引入该技能） |
| 2026-11-23 | `vercel-labs/agent-skills` | `5a37a632` | 只改 `skills/web-design-guidelines`：1.0.0→1.1.0，规则改为内置快照（附 SHA-256）；我们采用的三个技能未动 | 不需要 |
| 2026-11-30 | `Leonxlnx/taste-skill` | `952435f6` | 仅 README 增两行赞助商（SerpApi、BrandPush.co）与两个赞助方 SVG；SKILL.md、scripts、references 全未动 | 不需要 |
| 2026-11-30 | `JuliusBrussee/caveman` | `41d4d9af` | 4.2.0→5.1.0：131 个文件，新增 `engine/trim2` 纯 Go 上下文行选择器（含 model.bin）、proxy 多处改造、`benchmarks/trim2-bench`、v5.0.0/v5.1.0 发布说明；`NOTICE`/`LICENSING.md` 新增内嵌第三方组件声明（Apache-2.0 模型 + BSD-3-Clause 的 Go math.Exp） | 未同步（本仓库未引入；若本地装了代理，需按 5.x 重装） |
| 2026-11-30 | `hypit-ai/hypit` | `9b52efd4` | 新增 `packages/noiz-audio`（TTS / Voice Design / Voice Clone）与 `packages/provider-hypihub`；改了 `skills/hypit/references/` 两个文件（`craft/voice-and-performance.md`、`production/audio-clips.md`），技能行为有变化；LICENSE 未改 | 未同步（本仓库未引入） |

本周结论：6 个仓库里 3 个有新提交（taste / caveman / hypit），都不需要往本仓库同步；caveman 升到 5.1.0 并新增内嵌组件的许可声明，值得单独看一眼。

## 巡检范围

1. `Leonxlnx/taste-skill`（MIT，网页设计技能，已入库到 `skills/taste-skill/`）
2. `JuliusBrussee/caveman`（Apache-2.0，token 压缩，装法为本地代理）
3. `greensock/gsap-skills`（MIT，官方动效技能）
4. `hypit-ai/hypit`（NOASSERTION，爆款视频复刻）
5. `openai/skills`（playwright 等 curated 技能，仓库已标 deprecated）
6. `vercel-labs/agent-skills`（`npx skills` CLI，上面的安装命令依赖它）

## 判断口径

- 只改 README / 文档：记录，不必同步。
- 改了 `SKILL.md`：看是否影响我们已引用的方法（提示词触发、检查清单、门槛）。
- 改了 `scripts/` 或 `references/`：影响执行结果，需重跑 `sync.sh` 或重新安装。
- 改了 `LICENSE`：必须重新审阅，尤其 `hypit-ai/hypit` 这类非标准许可。
