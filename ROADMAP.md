# synergy-agent（CFO 专属多模型协同）迭代路线图

## 当前正式版本：`v2.3.1`（`main` 分支）

- **稳定回退基线**：`v2.2`、`v2.3`
- **定位**：留在 Antigravity（Gemini 主控幕僚长）内，以轻量化 Skill 方式按需调度本机 Codex（GPT）与 DeepSeek Harness（OpenCodeGo `DeepSeek V4.1 Flash 1214`）。
- **场景底座**：5 个通用非代码场景（`plan` / `check` / `work` / `review` / `ask`）+ 3 个 CFO 专属场景（`fin-model` / `policy-audit` / `research-check`）。
- **模型分档与确认机制**：已写入三层分工路由（DeepSeek 省额度快跑 + GPT 精锐把关，复杂视觉可选 `gpt-6.1-terra`），并在 `SKILL.md` 与 `GEMINI.md` 中固化「纯点名触发 + 派活前先报推荐成员/模型与深度供用户确认」。

---

## v2.3.1 调整：Codex / DSH 默认完全权限免审批

- **Codex 免审批与完全权限**：`cast.py` 在 `call_codex()` 中默认传入 `-c sandbox_mode="danger-full-access"` 与 `-c approval_policy="never"`，避免非交互 `codex exec` 因沙箱或审批弹窗卡住报错；**不修改用户桌面端 `~/.codex/config.toml`**。
- **DSH ACP 优先永久放行**：`call_acp()` 处理 `session/request_permission` 时优先选择 `allow_always`，再兜底 `allow_once`。
- **保留兼容 `--full-access` 与可选收紧开关 `--sandbox`**：`--full-access` 仍被接受但不再需要显式传入，默认即完全权限；高敏任务如需临时收紧，可在当次命令传 `--sandbox`，将 **Codex** 沙箱切回 `workspace-write`（`approval_policy` 仍为 `never`，不写入持久配置）。DSH ACP 不受 `--sandbox` 影响，仍自动放行权限请求；工作台详情徽章同步更新为 `全权免审批` / `安全沙箱 workspace-write`（后者按本次命令模式标注）。

---

## v2.3 增强：CFO 大表三级分层、单轴 4 要素派活单、双档沙箱与工作台今日统计

- **大表三级分层与绝不覆盖原表铁律**：在 `scenes/work.md`、`scenes/fin-model.md`、`SKILL.md`、`GEMINI.md` 中固化 L1 导诊体检（~2KB）→ L2 逻辑抽提（5–30KB，同构公式折叠 / 假设+汇总+跨表拓扑）→ L3 副本安全落盘（带宏 `.xlsm` 优先修改清单或授权后走本机 Excel COM 副本修改）。
- **单轴 4 要素派活单**：升级派活单与 `BRIEF.md` 为「老板原话需求 / 目标与禁止越界红线 / 双层验收标准 / 已核实事实与文件路径口径」四格结构，专治跑偏与越界修改。
- **双档沙箱逐次特批（`--full-access`）+ 失败 2 次熔断**：`cast.py` 默认保持安全沙箱 `workspace-write`，新增单次生效的 `--full-access` 开关（仅经用户点头同意用于本机 Excel/PowerPoint COM 等重活，绝不写入持久配置）；同时约定同类错误连续 2 次即停手交回主控。
- **工作台今日统计与全权标记**：`monitor.py` 顶部新增「今日调用统计」胶囊（分别统计今日 GPT 与 DeepSeek 调用次数），并在详情页对开启 `--full-access` 的任务展示醒目 `全权模式 full-access` 徽章。
- **显式真实 Python 与跨对话隔离**：`SKILL.md` 命令入口固定指向 `C:\Users\szwan\AppData\Local\Python\bin\python.exe`；`GEMINI.md` 新增高价模型另开空白对话 + `≤3KB` 纯文本摘要规则。

---

## v2.2 增强：工作台历史管理 + VPN 重连耐心等待规则

- **工作台删除与一键清空**：`monitor.py` 新增单条删除（`×`）、勾选批量删除（`批量选择`）与一键清空已结束历史（`一键清空历史`），安全保护进行中的任务（`409` 拒绝删除），且仅清理临时目录内对应的 `cast-*.log`。
- **VPN 重连耐心等待规则**：针对本机 VPN 偶发 `Reconnecting... 1/5` 至 `5/5` 的正常抖动，在 `SKILL.md` 与 `GEMINI.md` 固化禁误杀规则，并在工作台实时日志提示条中给出黄色安抚提示。

---

## v2.1 修复：Windows Codex 桌面端自动升级免维护自愈

- **解决痛点**：Microsoft Store 版 Codex Desktop 每次自动更新后会变更 `WindowsApps\OpenAI.Codex_<版本号>` 路径，导致旧配置失效。
- **自动自愈机制**：`cast.py` 新增 `_resolve_windows_codex_exe()`，在 `call()` 与 `setup()` 时优先读取 `~/.codex/config.toml` 的 `CODEX_CLI_PATH`，并兜底通过 `Get-AppxPackage OpenAI.Codex` 自动定位最新 `codex.exe` 并静默回写 `config.json`，从此无需用户或助手手动重跑 `setup` 或修改 Skill。

---

## Update 1：后台任务实时进度可视化（工作台 / 弹窗）— ✅ 已正式合入 `main`（`v2.0`）

### 已落地实现
- **`cast.py` 运行态追踪**：每次 `cast.py run` 自动向 `~/.config/synergy-agent/runs/<run_id>.json` 写入运行元数据（状态、PID、场景、成员、模型、深度、开始时间、任务摘要、日志路径），并在结束/报错/触发护栏时实时回写（最多保留最新 50 条）。
- **`monitor.py` 本地实时协作工作台**：绑定 `127.0.0.1:18765`（无外部依赖，纯 Python 标准库），派活时自动以 Edge/Chrome App 模式弹出紧凑观察窗（已打开则不重复弹窗），每 1 秒实时刷新任务计时、日志控制台输出和结果回执摘要；支持 `cast.py monitor` 随时手动唤起，或 `--no-ui` 静默模式。

---

## Update 2：引入 DeepSeek Harness（OpenCodeGo `deepseek-v4.1-flash` / V4.1 Flash 1214）分层省额度 — ✅ 已正式合入 `main`（`v2.0`）

### 已落地实现
1. **打通本机 `dsh --profile acp` 的 OpenCodeGo 模型通道**：在 `~/.dsh/profiles/acp/cordis.patch.yml` 接入 `opencodego`（`DeepSeek V4.1 Flash 1214`，`deepseek-v4.1-flash`），复用 `~/.dsh/.credentials.yaml` 现有凭据并通过 `cast.py test dsh` 读写实测。
2. **三层分工路由已写入配置**：
   - **DeepSeek 优先（`dsh → codex`）**：`ask`（`low`）、`check`（`high`）、`research-check`（`high`），省 GPT Plus 额度且快跑中文审阅。
   - **GPT 优先（`codex → dsh`）**：`fin-model`（`6.3-astra high`）、`policy-audit`（`6.3-astra high`）、`work`（`6.3-astra high`）、`plan`（`6.3-astra high`）、`review`（`6.2-sol high`），精锐把关复杂建模与内控终审。
3. **升级规则文档**：同步更新 `SKILL.md` 与 `GEMINI.md`，派活前推荐模型时会兼顾 DeepSeek 省额度方案与 GPT 精锐方案供用户一字拍板。
