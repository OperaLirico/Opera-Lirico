# OperaLab AI 工具与 Skill 审查

审查日期：2026-12-11。目标是找到能推进官方机会发现、PDF 证据提取或质量审查的新增能力，并在不弱化人工核验门槛的前提下试用。

## 已有能力（不重复引入）

- `.agents/skills/operalab-product-design/`、`skills/official-source-verification/`、`skills/pdf-bando-extraction/` 已覆盖产品体验、官方证据、PDF 页码溯源和人工复核要求。
- 项目已有 Node Playwright 响应式门禁。
- Docling 2.148.0 已在隔离目录对 5 份官方 PDF 做过试验：5/5 转换成功、61 页有文本溯源，总耗时约 210 秒。该样本不代表字段准确率，且未证明扫描件 OCR 能力；报告明确禁止生产写入。见 `experiments/pdf-parser/results-2026-11-10.md`。

## 候选评估

| 候选 | 一手资料与许可 | 与 OperaLab 的匹配 | 决策 |
|---|---|---|---|
| Cisco AI Defense Skill Scanner 2.3.3 | [官方仓库](https://github.com/cisco-ai-defense/skill-scanner)、[2.3.3 发布说明](https://github.com/cisco-ai-defense/skill-scanner/releases/tag/2.3.3)；Apache-2.0。上游自称 best-effort；其规则-only 基准在冻结测试集上报告高危检出率 7.7%、误报率 4.0%。 | 可辅助审查外部 Skill，但静态模式覆盖有限；推荐配置使用 LLM judge，且包安装元数据带入 LiteLLM、多家模型 SDK、ONNX Runtime 等依赖。 | **暂不安装。** 已在 `work/` 隔离环境试装后中止；没有安装完成、没有运行扫描、没有调用模型或提供凭据。完整依赖面不适合只做一次本地 Skill 静态扫描。 |
| NVIDIA SkillSpector | [官方仓库](https://github.com/NVIDIA/skillspector)；Apache-2.0；提供静态分析和可选 LLM 语义检查。 | 目标吻合，但与上述扫描器一样增加独立工具链；尚未找到能替代项目人工审查的证据。 | **暂不安装。** 后续若外部 Skill 引入频率增加，再以隔离工具评估，并记录固定版本和误报。 |
| Anthropic `webapp-testing` Skill | [官方 Skill](https://github.com/anthropics/skills/tree/main/skills/webapp-testing)；该 Skill 带 Apache-2.0 许可证。 | 浏览器行为与截图流程相关，但项目已有 Node Playwright 门禁。上游 `with_server.py` 通过 `shell=True` 启动命令并终止 shell 进程；上游存在子进程残留 [问题 #2317](https://github.com/anthropics/skills/issues/2317) 与端口就绪误判 [问题 #2339](https://github.com/anthropics/skills/issues/2339)。 | **不原样引入。** 不采用该服务器脚本；只保留“先看浏览器现状/DOM，再操作”的通用检查思路，具体执行继续使用项目脚本与人工管理的本地 HTTP 服务。 |
| Agent Skills `skills-ref` | [官方规范](https://agentskills.io/specification)、[参考工具说明](https://github.com/skills-repos/agentskills/tree/main/skills-ref)。 | 可校验 Agent Skill frontmatter，但上游明确称参考 CLI 仅用于演示、不用于生产。 | **不接入 CI。** 新内部 Skill 遵循公开规范字段，并以项目内审查替代新增校验依赖。 |

## 本次实际采用

- 新增 `.agents/skills/ai-tool-intake/SKILL.md`：要求先核对项目已有能力，再查看上游固定版本、许可、安装脚本、依赖、数据流和权限；默认做无凭据的本地隔离试验；扫描结果只作为线索；不得把发现线索自动变成已核验机会。
- 在 `.agents/skills/README.md` 登记触发方式和本次评估记录。
- 没有新增生产依赖、MCP、远端模型服务、API key 或 Agent 自动执行入口。临时试装环境已从 `work/` 清除。

## 证据边界与后续

- 本次没有运行任何外部 Skill 安全扫描器；因此没有“扫描干净”结论。
- Skill Scanner 的检出率和误报率是上游自报的特定基准结果，不应外推到 OperaLab 当前 Skill 集。
- AI 的日期、资格、费用、地点等输出仍只是待核线索，须由官方来源证据支持并通过项目既有发布门槛。
- 若未来要在 CI 自动扫描 Skill，先比较精简静态规则、商业/云端分析的数据流和可维护性，再独立评审 CI 权限与固定 SHA。

