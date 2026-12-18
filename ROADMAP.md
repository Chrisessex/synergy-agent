# agent-cast（CFO 专属多模型协同）迭代路线图

## 当前稳定基线：`v1.0-cfo-baseline`

- **定位**：留在 Antigravity（Gemini 主控幕僚长）内，以轻量化 Skill 方式按需调度本机 Codex（GPT）。
- **场景底座**：5 个通用非代码场景（`plan` / `check` / `work` / `review` / `ask`）+ 3 个 CFO 专属场景（`fin-model` / `policy-audit` / `research-check`）。
- **模型分档与确认机制**：已写入 8 场景 GPT 默认模型与深度基准（`gpt-6.3-astra` / `gpt-6.2-sol`，复杂视觉可选 `gpt-6.1-terra`），并在 `SKILL.md` 与 `GEMINI.md` 中固化「纯点名触发 + 派活前先报推荐模型与深度供用户确认」。

---

## Update 1：后台任务实时进度可视化（工作台 / 弹窗）

### 要解决的痛点
- 目前 `cast.py run` 在后台静默调用 Codex（通常耗时 1–3 分钟），用户只能等最终结果，看不到后台模型当前的思考状态、正在读写哪些文件或执行到了哪一步。

### 拟定试用开发方向
- **运行态元数据与日志流落地**：在 `cast.py` 派活时，将每次运行的元数据（`run_id`、场景、目标助手与模型、推理深度、目录、开始时间、当前状态、关联日志路径）同步写入 `~/.config/agent-cast/runs/<run_id>.json`。
- **轻量可视化观察窗（二选一或渐进实现）**：
  - **方案 A（本地轻量 Web 工作台）**：提供单页本地看板（如 `cast.py monitor` 启动本地静态页/轻量服务），实时轮询 `runs/*.json` 与对应日志尾部，支持同时查看多模型并行任务（如 GPT 与 DeepSeek 同时独立出方案时的双栏进度）、耗时计时与一键复制结果路径。
  - **方案 B（轻量桌面进度弹窗）**：派活时可选自动弹出置顶小窗（Tkinter / WebView），任务结束后自动提示并可关闭。
- **工程红线**：保持 `cast.py` 调度核心轻量化，不破坏 CLI 与单窗口对话体验；可随时关闭可视化开关回退到纯静默模式。

---

## Update 2：引入 DeepSeek Harness（`deepseek v4.1 flash 1214`）分层省 GPT 额度

### 要解决的痛点
- GPT Plus 额度宝贵，并非所有任务都需要动用旗舰 GPT；本机已安装并被 `agent-cast` 识别为成员 `dsh`（DeepSeek Harness），适合承担高性价比、高中文理解力的日常协作与初审工作。

### 拟定试用开发方向
1. **实测确认本机能力**：使用 `cast.py models dsh` 与 `cast.py test dsh` 核实本机 DeepSeek Harness 可选的模型标识（确认 `deepseek v4.1 flash 1214` 精确 slug/名称）、推理深度档位与读写表现。
2. **构建“Gemini + DeepSeek + GPT”三层梯队**：
   - **Gemini（主控幕僚长）**：意图理解、框架设计、PPT/自媒体文案与创意、最终核实与人话汇报。
   - **DeepSeek（`v4.1 flash 1214` — 高频省额度快跑层）**：日常快问快答（`ask`）、初轮方案体检（`check`）、中文行业/财税政策与研报初核（`research-check`）、大段中文资料结构化初整理；也可与 GPT 组“双保险独立出方案（`plan`）”。
   - **GPT（`6.3 Astra / 6.2 Sol` — 精锐攻坚与终审层）**：财务建模与三表勾稽审计（`fin-model`）、制度与内控漏洞审计（`policy-audit`）、高复杂度脚本/数据处理（`work`）、重要对外成果终审（`review`）。
3. **升级“派活前报模型确认”机制**：在推荐确认一句话中，按场景特性并列给出默认推荐（例如中文研报初核默认推荐 DeepSeek 省额度，或并列提示“推荐 DeepSeek `v4.1 flash 1214` 省额度快跑 / 如需极严复核可切 GPT `6.2 Sol`”），由用户一字拍板。
