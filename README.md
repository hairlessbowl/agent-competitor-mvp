# Agent Competitor MVP

通用 Agent 竞品情报工作台的 MVP 原型与报告生成脚本。当前目标用户是国内设计团队和产品团队：英文优先采集，中文优先呈现，帮助团队每天快速判断 Agent 竞品变化、设计启发和后续行动。

## 当前内容

- `agent_intel_mvp.py`：可配置的竞品情报报告生成脚本。
- `config.example.json`：示例信源、竞品、标签和人工证据配置。
- `reports/`：已生成的 HTML / Markdown 示例日报。
- `prototypes/`：产品原型 HTML。
- `docs/`：MVP 产品方案、技术实施清单、参考思路沉淀。

## 快速运行

```bash
python3 agent_intel_mvp.py --today 2026-06-09 --no-live --format both
```

生成结果会写入：

- `reports/agent-intel-2026-06-09.html`
- `reports/agent-intel-2026-06-09.md`

## 原型预览

直接用浏览器打开：

```bash
open prototypes/agent-intel-product-prototype.html
```

## MVP 思路

产品闭环为：

1. 配置偏好：竞品、信源、能力标签、语言优先级、分析偏好。
2. 多源采集：官方来源、GitHub、X/社区、小红书/公众号等。
3. 低成本粗筛：去重、噪声过滤、可信度初判、Top 10 排序。
4. 深度分析：能力变化、流程范式、设计启发、待复核点。
5. 日报输出：中文优先、证据可追溯、适合 5 分钟进入判断。
6. 人工 Review：打分、取舍、沉淀、下一步动作。
7. 反馈进化：评分样本反哺偏好和排序规则。

