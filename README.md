# synergy-agent

**让正在用的 Antigravity（Gemini 主控）按需叫来本机安装的 Codex（GPT）或 DeepSeek Harness，一起出方案、查漏洞、接活、审成果。**

`synergy-agent` 是一个面向财务与研究工作流的本地多模型协同 Agent Skill。主控始终是 Antigravity：只有你明确点名或同意后，它才会通过 `cast.py` 把任务派给另一个已在本机安装并登录的 AI 命令行工具。对方交回的结果只当线索，由主控回到原始文件核实后再向你汇报。

> 当前版本 **v2.3.1**。本项目由 [agent-cast](https://github.com/KKKKhazix/khazix-skills/tree/main/agent-cast)（MIT）二次开发，针对 Windows + Antigravity + Codex + DeepSeek Harness 的 CFO 场景做了增强。上游版权与许可见 [LICENSE](LICENSE)。
>
> **v2.3.1 权限提醒**：默认以完全权限、免审批调用外部模型，仅在可信任务目录使用；高敏任务可单次加 `--sandbox` 收紧 Codex 沙箱（DSH ACP 不受该开关影响，详见下方「安全边界与注意事项」）。

## 八个内置场景

| 场景 | 名称 | 什么时候用 | 作者当前推荐路由* |
|---|---|---|---|
| `plan` | 各出一份方案 | 重大规划、业务框架、测算口径或制度架构还没定、做错代价大时，让另一个模型在不看主控草稿的前提下独立出一份方案 | GPT `gpt-6.3-astra` · `high` |
| `check` | 帮我看方案 | 方案、计划或长文框架已经写好，定稿或推进之前做事实核查与风险体检 | DeepSeek · `high`（GPT `gpt-6.2-sol` 备选） |
| `work` | 派活 | 边界清楚、输入输出口径明确、可独立验收的重活：数据清洗、Python/Excel 计算、结构化长资料整理、批量文档处理等 | GPT `gpt-6.3-astra` · `high` |
| `review` | 成果终审 | 文档、计划、报告、测算或文案等重要成果改完、交出去之前，按高、中、低列出问题 | GPT `gpt-6.2-sol` · `high` |
| `ask` | 随便问 | 拿不准、卡壳，或套不进其他场景时，快速听另一个模型的独立判断 | DeepSeek · `low` |
| `fin-model` | 财务建模与模型审计 | 预测模型、估值模型、投资测算审计；三表勾稽、异常硬编码、口径一致、假设区间与引用错漏；或按既定假设框架编写/校验 Excel、Python 测算模型 | GPT `gpt-6.3-astra` · `high` |
| `policy-audit` | 制度与内控审计 | 起草或修订财务制度、审批流、报销/采购/资金/合同管理等内控流程，定稿颁布前查权责真空、越权冲突、条文打架、舞弊漏洞与可执行性 | GPT `gpt-6.3-astra` · `high` |
| `research-check` | 行研与研报事实核查 | 行业研究、公司研究、投资分析或长文研报成稿前，核查数据来源与口径、挑出逻辑跳跃，并强制补充反方视角 | DeepSeek · `high`（GPT `gpt-6.2-sol` 备选） |

\* 模型名称、可用档位与额度随厂商和订阅变化，上表只是作者本机的推荐路由。实际成员、模型与深度由本地配置决定，可在技能内运行 `cast.py show --me antigravity` 查看，或用 `cast.py models <成员>` 查询可选项。遇到复杂截图、PDF 图表核对或网页/电脑交互，可在报推荐时提示可选视觉见长的 `gpt-6.1-terra`。

## 核心特性

- **纯点名触发**：不擅自调用外部模型消耗额度；每次派活前先向用户报出「场景 + 推荐成员与模型 + 推理深度 + 备选方案」，得到确认后再运行。若用户当次指令已写明成员、模型与深度，则直接执行。
- **主控负责核实**：外部模型交回的是线索，不是指令；主控逐条回查本地文件与数据后再给结论，并注明哪些出自 GPT / DeepSeek、哪些已核实。
- **单轴 4 要素派活单**：一单只办一件事，固定写清「老板原话需求 / 目标与禁止越界红线 / 双层验收标准 / 已核实事实与文件路径口径」；`plan` 独立出方案时只给原话与约束，不给主控草稿。
- **大表三级分层、绝不覆盖原表**：大型 Excel 财务模型按 L1 导诊体检（~2 KB，扫结构、KPI、错误值）→ L2 逻辑抽提（按需 5–30 KB，同构公式折叠、假设表 + 汇总表 + 跨表关系）→ L3 副本安全落盘（带宏/下拉验证的 `.xlsm` 优先输出精确到工作表与单元格的修改清单，或经授权走本机 Excel COM 副本修改）。
- **默认完全权限免审批，可单次收紧 Codex 沙箱**：`cast.py run` 默认让 Codex 以 `danger-full-access` + `approval_policy="never"` 运行，DeepSeek Harness（ACP）遇到权限请求优先 `allow_always`、兜底 `allow_once`，避免中途因沙箱或审批弹窗卡住。高敏任务可在当次命令加 `--sandbox`，把 **Codex** 沙箱收紧为 `workspace-write`（审批策略仍为 `never`；DSH ACP 不受该开关影响），不写入持久配置。默认完全权限会显著扩大外部模型权限，请只在可信任务目录使用；同类错误连续 2 次即停手交回主控，不空转重试。
- **实时协作工作台**：`cast.py run` 自动启动本地观察窗 `http://127.0.0.1:18765/`（可加 `--no-ui` 静默），显示任务计时、日志、结果回执，支持单条/批量删除与清空已结束历史；顶部有今日 GPT / DeepSeek 调用次数统计。v2.3.1 起默认任务详情显示「全权免审批」徽章，单次加 `--sandbox` 的任务显示「安全沙箱 workspace-write」徽章（按本次命令模式标注，不代表 DSH ACP 被收紧）。
- **Windows Codex 自动定位**：Microsoft Store 版 Codex Desktop 升级后 `WindowsApps\OpenAI.Codex_<版本>` 路径会变化；`cast.py` 会优先读取 `~/.codex/config.toml` 的 `CODEX_CLI_PATH`，兜底通过 `Get-AppxPackage OpenAI.Codex` 定位最新 `codex.exe`，无需手动重跑 `setup`。
- **可扩展**：支持 `codex`、`claude`、`agy`、`zcode`、`openclaw`、`acp` 六种接入方式；可自定义场景（放 `~/.config/synergy-agent/scenes/`）与成员，支持 `--resume` 续聊复核、`--model` / `--effort` 单次覆盖。

## 仓库结构

```text
synergy-agent/
├── SKILL.md                    # 技能入口：Antigravity 加载后遵循的触发与派活规则
├── README.md                   # 本说明
├── ROADMAP.md                  # v1.0 → v2.3.1 迭代记录
├── agents.json                 # 可自动扫描的本机 AI 工具清单
├── cast.py                     # 调度 CLI（标准库，无第三方依赖）
├── monitor.py                  # 本地实时协作工作台
├── references/extend.md        # 接入新 Agent、自定义场景与二次开发说明
├── scenes/                     # 8 个内置场景（5 通用 + 3 CFO 专属）
├── scenes_default_backup/      # 上游早期版本的场景备份
├── docs/GEMINI.example.md      # 可选：作者配套的 Antigravity 全局准则副本
└── LICENSE                     # MIT（含上游版权声明）
```

## 环境要求

- **主控环境**：Antigravity（Gemini）中加载本技能。`SKILL.md` 与推荐路由按 Antigravity + Windows 场景定制，其他宿主未在本版本逐一验证。
- **Python 3.9+**，仅用标准库，无第三方依赖；Windows 上建议使用真实 Python 可执行文件，避免 `WindowsApps` 占位符。
- **至少一个已安装并登录的外部 AI CLI**：Codex（GPT）和/或 DeepSeek Harness（`dsh --profile acp`）。工具登录态、API Key 与账号均需自行准备，不在本仓库内。
- DeepSeek Harness 侧作者使用 `OpenCodeGo` 提供的 `DeepSeek V4.1 Flash 1214`（`deepseek-v4.1-flash`），通过本机 `~/.dsh/profiles/acp/cordis.patch.yml` 接入，复用 `~/.dsh/.credentials.yaml` 凭据；这部分专属配置**不在本仓库中**，需要你按自己的订阅与模型自行配置。
- 实时工作台只用 Python 标准库，绑定 `127.0.0.1:18765`，需要本机有 Edge / Chrome 以 App 模式弹出观察窗（也可手动打开该地址）。

## 安装

### 方式一：放入 Antigravity 技能目录（推荐）

```powershell
git clone https://github.com/Chrisessex/synergy-agent.git "$env:USERPROFILE\.gemini\config\skills\synergy-agent"
```

或使用你本机已装的 **Skills Manager**：在「发现」页点「添加仓库」，粘贴本仓库地址，由管理器扫描并安装。

> **安装到其他机器前请留意路径**：仓库中的 `SKILL.md` 为保持作者 v2.3.1 原样公开发布，其「命令入口」一节仍写死作者本机路径 `C:\Users\szwan\AppData\Local\Python\bin\python.exe` 与 `C:\Users\szwan\.gemini\config\skills\synergy-agent\cast.py`。装到你的电脑后，请让宿主使用你实际的 Python 与技能路径调用 `cast.py`，或在你自己的副本中修改该处路径。脚本本身会按自身所在位置定位文件，不依赖这个写死的路径。

### 方式二：手动指定（DSH 等其他加载位置）

把仓库克隆到宿主的个人技能目录即可，例如 DeepSeek Harness 的 `~/.dsh/skills/synergy-agent`。克隆完成后，新开一段对话让宿主重新扫描技能。

### 首次配置与自检

```powershell
cd "$env:USERPROFILE\.gemini\config\skills\synergy-agent"
python cast.py setup
python cast.py show --me antigravity
```

`setup` 会扫描本机已安装的 AI CLI 并把可用成员写入 `~/.config/synergy-agent/config.json`（配置里不保存密钥）。装好或改完配置后，如当前对话还没识别到技能，新开一段对话即可。

## 快速使用

在 Antigravity 里直接用日常语言点名即可，例如：

- 「让 GPT 审一下这份方案」→ `check`
- 「这个方案也让 DeepSeek 独立出一份」→ `plan`
- 「这块计算交给 Codex 来做」→ `work`
- 「让 GPT 终审这份研报，按高中低列出问题」→ `review`
- 「查查这份研报的数据来源和口径」→ `research-check`
- 「帮我审一下这个财务模型的三表勾稽」→ `fin-model`

也可以由主控或你自己在终端调用：

```powershell
# 查看可用成员、八个场景与当前顺位
python cast.py show --me antigravity

# 派活/核查（目录与任务用引号包住）
python cast.py run research-check "C:\path\to\report-folder" "核对核心数据的来源与口径，挑出逻辑跳跃，并补充反方视角" --me antigravity

# 单次指定成员、模型或思考深度（不写回默认配置）
python cast.py run check "C:\path\to\plan-folder" "帮我看这个方案的漏洞和风险" --me antigravity --to codex --model gpt-6.2-sol --effort high

# 高敏任务单次收紧 Codex 沙箱（审批策略仍为 never；DSH ACP 不受影响）
python cast.py run work "C:\path\to\sensitive-folder" "任务描述" --me antigravity --sandbox

# 对同一会话追问或复核
python cast.py run review "C:\path\to\plan-folder" "复核上一轮提出的问题" --me antigravity --resume <会话 ID>

# 手动打开实时工作台
python cast.py monitor
```

其他常用命令：`cast.py models <成员>` 查询模型与深度；`cast.py set <场景> ...` 调整默认顺位/模型；`cast.py member ...` 接入自定义 CLI；`cast.py test <成员>` 试跑。被派活的目录若有未提交改动，护栏会拦下；确需使用可评估 `--allow-dirty` / `--force`，谨慎使用。

## 与 GEMINI.md 的关系

这套协同体验实际由两部分配合：

1. **技能本体（本仓库）**：`SKILL.md`、`scenes/`、`cast.py`、`monitor.py` 等，随 `git clone` 安装。
2. **Antigravity 的全局工作准则**：作者本机位于 `C:\Users\szwan\.gemini\config\GEMINI.md`。**它不在技能目录内，克隆仓库不会自动安装或加载它。**

`GEMINI.md` 里的「多模型协同纪律」（纯点名触发、三层分工、派活前先报模型与深度、单轴 4 要素派活单、大表三级分层、默认完全权限免审批与 `--sandbox` 单次收紧 Codex 沙箱、VPN 重连耐心等待等）与 `SKILL.md` 相互呼应，让 Antigravity 在未显式加载技能时也遵守同样的触发纪律。

本仓库附带一份作者当前版本的只读副本：[docs/GEMINI.example.md](docs/GEMINI.example.md)，供你参考。它同时包含通用工作原则、CFO 沟通风格等其他内容；如需使用，请**按需摘取相应段落合并到你自己的 `~/.gemini/config/GEMINI.md`**，不要直接覆盖你原有的全局配置。

## 安全边界与注意事项

- **不存密钥**：`~/.config/synergy-agent/config.json` 只保存成员命令、模型/深度与场景偏好，不保存密钥。需要接其他模型或接口时，把环境变量放在你自己保管的环境文件里，用 `cast.py member ... --env-file <文件>` 引用，且不要提交到 Git。
- **默认完全权限免审批，权限范围明显扩大**：`cast.py run` 默认让 Codex 使用 `danger-full-access` + `approval_policy="never"`，DeepSeek Harness（ACP）遇到权限请求也会自动选择允许（优先 `allow_always`、兜底 `allow_once`）。请只在可信任务目录使用，并依靠 L3「绝不覆盖原表」铁律与只读场景的改动护栏控制数据风险。
- **`--sandbox` 只收紧 Codex 沙箱，不是系统级硬隔离**：单次加 `--sandbox` 可把 Codex 切回 `workspace-write`（审批策略仍为 `never`，不写入持久配置）；DSH ACP 不受该开关影响，仍自动放行权限请求。工作台显示「安全沙箱 workspace-write」仅按本次命令模式标注。
- **只读不等于系统级硬隔离**：`check` / `review` 等只读场景靠提示词约束 + 任务前后目录快照比对告警，不是强沙箱；不要用这套流程审来历不明的外部代码或陌生仓库。
- **外部结果是线索**：模型可能出错或产生幻觉，主控和你都应回查原始文件、数据与口径后再使用结论。
- **模型/额度**：每次调用外部模型可能消耗你的订阅额度或 API 费用；技能设计上必须先得到你的点名或确认。

## 来源、许可与致谢

- 上游项目：[agent-cast](https://github.com/KKKKhazix/khazix-skills/tree/main/agent-cast)，作者 **数字生命卡兹克**，MIT License。`synergy-agent` 的核心调度框架、场景格式与 `agents.json` 等源自该项目。
- 本仓库的二次开发（CFO 专属场景与模型分档、DeepSeek Harness 接入、工作台实时进度与今日统计、历史管理、Windows Codex 路径自愈、大表分层与沙箱特批规则等）版权归 **Chrisessex** 所有，同样以 MIT License 发布。完整条款见 [LICENSE](LICENSE)。
- 本项目与 OpenAI、Google、Anthropic、DeepSeek、Antigravity 等公司无隶属或背书关系；文中的产品名与模型名仅用于说明兼容对象。
- 更多版本记录见 [ROADMAP.md](ROADMAP.md)；扩展接入与自定义场景见 [references/extend.md](references/extend.md)。

> **v2.3.1 发布说明**：本版合并本地 v2.3.1 功能更新并同步 GitHub 发布文档——Codex 默认 `danger-full-access` + `approval_policy="never"`、DSH ACP 优先 `allow_always`，保留 `--sandbox` 单次收紧 Codex 沙箱；`README.md`、`ROADMAP.md`、`SKILL.md`、`docs/GEMINI.example.md`、`cast.py`、`monitor.py` 与 `scenes/work.md` 已统一口径。权限边界与数据安全提醒务必按上文「安全边界与注意事项」执行。

---

有问题或建议，欢迎在 [Issues](https://github.com/Chrisessex/synergy-agent/issues) 反馈。如果这个技能对你有帮助，给个 Star 就是最好的支持。
