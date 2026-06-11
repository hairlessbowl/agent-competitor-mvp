# 通用 Agent 竞品情报日报

- 生成日期：2026-06-09
- 时间窗口：2026-06-02 至 2026-06-09（近 7 天）
- 说明：本报告由 MVP 脚本自动生成；低置信来源需人工复核。

## 今日重点结论
- 近七天抓到 8 条窗口内证据，覆盖：Cursor(3), Devin / Devin Desktop(2), OpenAI Codex(1), Manus(1), Claude / Claude Code(1)。
- 高频能力标签：浏览器/电脑操作, 代码/研发 Agent, 设计/原型生成, 企业治理/权限, 上下文/记忆管理, 多 Agent 协同, 工具生态/插件, 长任务/工作流。
- 设计侧应重点研究“可点选/可框选/可语音补充”的 UI 批注范式，而不是只依赖长 prompt。
- 多 Agent 正在从后台能力变成前台对象，适合设计任务看板、任务分派、并行状态和跨 Agent 上下文管理。
- 浏览器/电脑操控需要显性权限、可见执行轨迹、随时接管和失败恢复，不能只做黑盒自动化。
- 插件、MCP、ACP、custom tools 会让 Agent 产品更像工作台，设计上要处理工具发现、授权和调用日志。
- 长任务应提供阶段计划、进度、证据、产物预览和中途纠偏入口，降低用户等待焦虑。

## 能力矩阵
| 竞品 | 代码/研发 Agent | 浏览器/电脑操作 | 多 Agent 协同 | 长任务/工作流 | 设计/原型生成 | 工具生态/插件 | 企业治理/权限 | 上下文/记忆管理 | 近七天证据数 | 最高置信 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OpenAI Codex | ✓ |  |  | ✓ | ✓ | ✓ |  |  | 1 | 0.95 |
| Claude / Claude Code |  |  |  |  |  |  | ✓ |  | 1 | 0.90 |
| Manus | ✓ | ✓ |  |  | ✓ |  |  |  | 1 | 0.60 |
| Devin / Devin Desktop | ✓ |  | ✓ |  |  | ✓ |  | ✓ | 2 | 0.95 |
| Cursor | ✓ | ✓ | ✓ |  | ✓ | ✓ |  | ✓ | 3 | 0.95 |

## 竞品能力卡片
### OpenAI Codex
- **Codex 从代码 Agent 扩展到多角色工作流**（OpenAI，2026-06-02，置信度 高）
  - 信号：OpenAI 发布面向不同角色的 Codex 插件、可托管交互网站/应用的 Sites，以及可在产物上精准标注修改的 annotations。信号是：Codex 正从“写代码”扩展到产品、设计、运营等跨职能知识工作。
  - 标签：代码/研发 Agent, 长任务/工作流, 设计/原型生成, 工具生态/插件
  - 证据：[https://openai.com/index/codex-for-every-role-tool-workflow/](https://openai.com/index/codex-for-every-role-tool-workflow/)
- 历史基线/补充证据：
  - Codex 近期基线：远程控制与 Computer Use 能力（2026-05-29）：[https://help.openai.com/en/articles/6825453-chatgpt-release-notes](https://help.openai.com/en/articles/6825453-chatgpt-release-notes)

### Claude / Claude Code
- **Claude 强化企业角色与管理权限**（Claude Help Center，2026-06-02，置信度 高）
  - 信号：Anthropic 扩展了企业自定义角色，成员可以在不是 owner 的情况下访问账单或隐私管理能力。这不是 Agent 自主性的直接升级，但说明企业级 Agent 产品正在补治理、权限和管理体验。
  - 标签：企业治理/权限
  - 证据：[https://support.claude.com/en/articles/12138966-release-notes](https://support.claude.com/en/articles/12138966-release-notes)
- 历史基线/补充证据：
  - Claude Computer Use 基线：可操作屏幕、文件与开发工具（2026-03-23）：[https://support.claude.com/en/articles/12138966-release-notes](https://support.claude.com/en/articles/12138966-release-notes)

### Manus
- **Manus 六月状态：第三方称其仍在扩展研究、浏览器和 API 能力**（StackBuilt，2026-06-05，置信度 中低）
  - 信号：第三方更新称 Manus 仍处于活跃状态，能力包括 Wide Research、Browser Operator、公开 API、团队计划和集成。由于不是官方来源，应作为线索处理，需要继续找官方或一手体验交叉验证。
  - 标签：代码/研发 Agent, 浏览器/电脑操作, 设计/原型生成
  - 证据：[https://stackbuilt.co/blog/manus-ai-agent-current-status-2026](https://stackbuilt.co/blog/manus-ai-agent-current-status-2026)
- 历史基线/补充证据：
  - Manus 基线：区分轻量 Chat Mode 与自主 Agent Mode（2026-03-16）：[https://help.manus.im/en/articles/11711128-what-are-the-differences-between-chat-mode-and-agent-mode](https://help.manus.im/en/articles/11711128-what-are-the-differences-between-chat-mode-and-agent-mode)

### Devin / Devin Desktop
- **Devin Desktop：从结对编程转向 Agent 管理台**（Cognition，2026-06-02，置信度 高）
  - 信号：Cognition 发布 Devin Desktop，定位为 Windsurf 的下一代形态。核心信号是从“和一个 Agent 结对编程”转向“管理多个本地/云端 Agent”，并通过 Agent Command Center 和 Spaces 共享上下文。
  - 标签：多 Agent 协同, 上下文/记忆管理
  - 视觉证据：![Devin Desktop 发布封面](../assets/media/devin-desktop-cognition-cover.jpg)
    - 说明：官方发布图用于标记 Devin 从结对编程产品转向本地/云端 Agent 管理工作台的定位变化。
    - 来源：[https://cognition.ai/blog/introducing-devin-desktop](https://cognition.ai/blog/introducing-devin-desktop)
  - 证据：[https://cognition.ai/blog/introducing-devin-desktop](https://cognition.ai/blog/introducing-devin-desktop)
- **Windsurf 更名 Devin Desktop，并接入多种 Agent 协议**（Devin，2026-06-02，置信度 高）
  - 信号：Devin Desktop 支持 Agent Client Protocol，Codex、Claude Agent、OpenCode 和内部 Agent 可以进入同一工作台；同时发布 Devin Local，强调本地 Agent、token 效率提升和 subagent 支持。
  - 标签：代码/研发 Agent, 多 Agent 协同, 工具生态/插件
  - 视觉证据：![Windsurf 更名 Devin Desktop](../assets/media/devin-desktop-cover.jpg)
    - 说明：官方封面用于确认品牌与产品形态变化，后续需要补充实际 Agent Command Center 界面截图。
    - 来源：[https://devin.ai/blog/windsurf-is-now-devin-desktop](https://devin.ai/blog/windsurf-is-now-devin-desktop)
  - 证据：[https://devin.ai/blog/windsurf-is-now-devin-desktop](https://devin.ai/blog/windsurf-is-now-devin-desktop)

### Cursor
- **Cursor SDK 增加自定义工具、自动审查与嵌套子 Agent**（Cursor Changelog，2026-06-04，置信度 高）
  - 信号：Cursor SDK 增加 custom tools、本地 tool call 自动审查、JSONL/custom stores，以及可任意深度嵌套的 subagents。信号是：Agent 编排正在产品化，权限门、状态持久化和工具审查会成为体验重点。
  - 标签：代码/研发 Agent, 多 Agent 协同, 工具生态/插件, 上下文/记忆管理
  - 证据：[https://cursor.com/changelog](https://cursor.com/changelog)
- **Cursor Canvas 支持 Design Mode，并展示上下文使用报告**（Cursor Changelog，2026-06-04，置信度 高）
  - 信号：Cursor 将 Design Mode 带入 canvas，并增加交互式上下文使用报告，解释 tokens 被系统提示、工具、规则、skills 等部分如何消耗。它提供了一个可视化调试 Agent 行为的界面。
  - 标签：设计/原型生成, 工具生态/插件, 上下文/记忆管理
  - 证据：[https://cursor.com/changelog](https://cursor.com/changelog)
- **Cursor Design Mode 支持多选 UI 元素与语音输入**（Cursor Changelog，2026-06-05，置信度 高）
  - 信号：Cursor 浏览器中的 Design Mode 已支持同时选择多个 UI 元素，并可在 Agent 运行时用语音补充意图。Agent 能看到所选元素、代码、周边布局和视觉关系，这对设计团队的“指哪改哪”交互很有参考价值。
  - 标签：代码/研发 Agent, 浏览器/电脑操作, 设计/原型生成
  - 视觉证据：![多选 UI 元素](../assets/media/cursor-design-mode-multiselect.jpg)
    - 说明：官方演示显示用户可在浏览器里同时选择多个界面元素，让 Agent 基于元素关系和周边布局执行修改。
    - 来源：[https://cursor.com/changelog/design-mode-improvements#multi-select-elements](https://cursor.com/changelog/design-mode-improvements#multi-select-elements)
  - 视觉证据：![运行中语音补充意图](../assets/media/cursor-design-mode-voice.jpg)
    - 说明：官方演示显示麦克风入口在 Agent 运行时仍可用，用户可以边看执行边追加下一步修改意图。
    - 来源：[https://cursor.com/changelog/design-mode-improvements#voice-input](https://cursor.com/changelog/design-mode-improvements#voice-input)
  - 证据：[https://cursor.com/changelog/design-mode-improvements](https://cursor.com/changelog/design-mode-improvements)

## 可借鉴交互范式
1. 设计侧应重点研究“可点选/可框选/可语音补充”的 UI 批注范式，而不是只依赖长 prompt。
2. 多 Agent 正在从后台能力变成前台对象，适合设计任务看板、任务分派、并行状态和跨 Agent 上下文管理。
3. 浏览器/电脑操控需要显性权限、可见执行轨迹、随时接管和失败恢复，不能只做黑盒自动化。
4. 插件、MCP、ACP、custom tools 会让 Agent 产品更像工作台，设计上要处理工具发现、授权和调用日志。
5. 长任务应提供阶段计划、进度、证据、产物预览和中途纠偏入口，降低用户等待焦虑。
6. 团队版 Agent 需要角色、权限、审计和敏感操作边界，设计团队要把治理体验前置考虑。
7. 上下文不应隐藏在模型内部，需要可视化来源、占用、共享范围和清理机制。

## 值得继续跟进的问题
- Cursor 的 Design Mode 是否能迁移到我方设计/Agent 协同：框选元素、语音补充、视觉上下文如何落到具体任务？
- Devin Desktop 的 Agent Command Center 是否意味着“管理多个 Agent”会成为下一代 IDE/工作台主界面？
- Codex Sites/annotations 是否会把 Agent 从代码交付推进到可交互产品原型交付？
- Manus 的 Wide Research/Browser Operator 需要更多一手验证，尤其是权限、可控性、失败恢复体验。

## 人工 Review 模板
| 证据 | 人工分数(0-10) | 动作 | 判断理由 | 下一步 |
| --- | --- | --- | --- | --- |
| Cursor / Cursor SDK 增加自定义工具、自动审查与嵌套子 Agent |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| Devin / Devin Desktop / Devin Desktop：从结对编程转向 Agent 管理台 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| Devin / Devin Desktop / Windsurf 更名 Devin Desktop，并接入多种 Agent 协议 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| OpenAI Codex / Codex 从代码 Agent 扩展到多角色工作流 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| Manus / Manus 六月状态：第三方称其仍在扩展研究、浏览器和 API 能力 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| Cursor / Cursor Canvas 支持 Design Mode，并展示上下文使用报告 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| Cursor / Cursor Design Mode 支持多选 UI 元素与语音输入 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |
| Claude / Claude Code / Claude 强化企业角色与管理权限 |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |

## 原始证据列表
- [窗口内] Cursor｜Cursor SDK 增加自定义工具、自动审查与嵌套子 Agent｜官方｜2026-06-04｜score=18.55｜[link](https://cursor.com/changelog)
- [窗口内] Devin / Devin Desktop｜Devin Desktop：从结对编程转向 Agent 管理台｜官方｜2026-06-02｜score=18.45｜[link](https://cognition.ai/blog/introducing-devin-desktop)
- [窗口内] Devin / Devin Desktop｜Windsurf 更名 Devin Desktop，并接入多种 Agent 协议｜官方｜2026-06-02｜score=18.25｜[link](https://devin.ai/blog/windsurf-is-now-devin-desktop)
- [窗口内] OpenAI Codex｜Codex 从代码 Agent 扩展到多角色工作流｜官方｜2026-06-02｜score=16.05｜[link](https://openai.com/index/codex-for-every-role-tool-workflow/)
- [窗口内] Manus｜Manus 六月状态：第三方称其仍在扩展研究、浏览器和 API 能力｜第三方｜2026-06-05｜score=13.7｜[link](https://stackbuilt.co/blog/manus-ai-agent-current-status-2026)
- [窗口内] Cursor｜Cursor Canvas 支持 Design Mode，并展示上下文使用报告｜官方｜2026-06-04｜score=13.25｜[link](https://cursor.com/changelog)
- [窗口内] Cursor｜Cursor Design Mode 支持多选 UI 元素与语音输入｜官方｜2026-06-05｜score=12.25｜[link](https://cursor.com/changelog/design-mode-improvements)
- [窗口内] Claude / Claude Code｜Claude 强化企业角色与管理权限｜官方｜2026-06-02｜score=7.0｜[link](https://support.claude.com/en/articles/12138966-release-notes)
- [基线/待确认] Claude / Claude Code｜Claude Computer Use 基线：可操作屏幕、文件与开发工具｜官方｜2026-03-23｜score=13.15｜[link](https://support.claude.com/en/articles/12138966-release-notes)
- [基线/待确认] Manus｜Manus 基线：区分轻量 Chat Mode 与自主 Agent Mode｜官方｜2026-03-16｜score=11.65｜[link](https://help.manus.im/en/articles/11711128-what-are-the-differences-between-chat-mode-and-agent-mode)
- [基线/待确认] OpenAI Codex｜Codex 近期基线：远程控制与 Computer Use 能力｜官方｜2026-05-29｜score=11.6｜[link](https://help.openai.com/en/articles/6825453-chatgpt-release-notes)
