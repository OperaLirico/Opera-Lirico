# 外部设计 Skills 研究与采用登记

审查日期：2026-12-10。检查 README、目标 Skill 文件、仓库元数据/最近推送信息和可见许可证。只引入互补能力，不安装整包。

| 来源 | 研究对象 | 维护信号 | 许可证 | 决策与用途 |
|---|---|---|---|---|
| [Anthropic Skills](https://github.com/anthropics/skills) | `frontend-design` | 官方示例仓库；最近推送 2026-12-04 | 该 Skill 附 Apache-2.0 | **已安装**到 `.agents/skills/frontend-design/`，保留原文与许可证；用于视觉方向、主题相关性和避免模板化设计，项目专属 Skill 优先级更高。 |
| Anthropic Skills | `webapp-testing` | 同仓库维护，Playwright 测试流程完整 | 该 Skill 附 Apache-2.0 | **暂不安装**：项目已有 Node Playwright smoke，避免第二套 Python Playwright 依赖；后续补截图/浏览器日志时再评估。 |
| [Vercel Agent Skills](https://github.com/vercel-labs/agent-skills) | `web-design-guidelines` | 官方仓库；最近推送 2026-11-20；指南快照固定到上游 commit | GitHub 仓库元数据未声明明确许可证 | **研究采用、不复制安装**；参考可访问性、键盘焦点、表单、动画、媒体、性能审查维度。 |
| [Frontend Codex Skills](https://github.com/ElVaddy-lab/frontend-codex-skills) | reverse-engineer、designer、QA orchestrator | README/依赖清单/Skill 文件已读；1 star，最近推送 2026-09-06 | MIT | **不整体安装**：能力链较大且与本 Skill 重叠，安装/验证脚本偏 PowerShell；吸收证据分级、IA先行、独立验收和风险分层 QA。 |
| [Awesome Claude Design Skills](https://github.com/zhuyansen/awesome-claude-design-skills) | README、目录和许可证 | 目录最近推送 2026-12-09，约 223 个仓库 | 目录本身 CC0-1.0；每个条目许可证不同 | **只作发现目录**，不是一个可安装技能包；候选必须回到原仓库逐一审查。 |

## 实际引入位置
- 项目 Skill：`.agents/skills/operalab-product-design/SKILL.md`
- 信息架构：`.agents/skills/operalab-product-design/references/information-architecture.md`
- 设计系统：`.agents/skills/operalab-product-design/references/design-system.md`
- QA/发布规则：`.agents/skills/operalab-product-design/references/qa-and-change-control.md`
- 改造记录模板：`.agents/skills/operalab-product-design/references/change-record-template.md`
- 上游 Anthropic Skill：`.agents/skills/frontend-design/SKILL.md`
- Apache-2.0 许可证：`.agents/skills/frontend-design/LICENSE.txt`
- 来源版本：`.agents/skills/frontend-design/UPSTREAM.md`

## 安全边界
未执行外部安装脚本、PowerShell 安装器、npm 包或第三方 MCP；未新增服务器、API、付费服务或浏览器依赖。上游 Skill 是指令文件，不代表自动执行外部脚本。Awesome 列表中的项目不继承目录许可证。
