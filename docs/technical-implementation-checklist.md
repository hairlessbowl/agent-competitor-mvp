# 技术实施清单

## 当前 MVP 架构

```text
config.example.json
  ├─ targets: 竞品、别名、关键词
  ├─ capability_taxonomy: 能力标签体系
  ├─ capability_labels: 面向中文报告的能力标签文案
  ├─ live_search_queries: 实时搜索查询
  └─ manual_evidence: 已确认高价值证据，支持 title_zh / summary_zh

agent_intel_mvp.py
  ├─ collect: manual evidence + optional DuckDuckGo search
  ├─ analyze: 竞品匹配、时间窗口、能力标签、置信度
  └─ render: 中文优先 HTML/Markdown 报告、可视化概览、能力矩阵、设计启发

reports/
  ├─ agent-intel-YYYY-MM-DD.html
  └─ agent-intel-YYYY-MM-DD.md
```

## 已完成

- [x] 支持 JSON 配置。
- [x] 支持近七天窗口过滤。
- [x] 支持 5 个通用 Agent 初始竞品。
- [x] 支持人工高价值证据种子。
- [x] 支持可选 live search。
- [x] 支持能力标签自动识别。
- [x] 支持 Markdown 报告生成。
- [x] 支持 HTML 报告生成。
- [x] 支持 HTML 作为默认报告输出。
- [x] 支持中文展示字段 `title_zh` / `summary_zh`。
- [x] 支持中文能力标签。
- [x] 支持轻量可视化：竞品证据分布、能力标签分布、近七天时间线、来源可信度结构。
- [x] 支持日报决策路径：今日判断、Top 3 信号、设计启发、竞品变化前置。
- [x] 支持能力矩阵状态：新增、强化、已有、待确认。
- [x] 支持卡片式人工 Review 队列。
- [x] 支持原始证据默认折叠，降低阅读噪音。
- [x] 修复同一 URL 多条证据被误去重的问题。
- [x] 生成示例报告。

## 立即可运行命令

```bash
cd /Users/alsc/Documents/ai设计提效/agent_competitor_mvp

# 推荐：生成高置信干净版 HTML 报告
python3 agent_intel_mvp.py --today 2026-06-09 --no-live

# 显式生成 HTML 报告
python3 agent_intel_mvp.py --today 2026-06-09 --no-live --format html

# 同时生成 Markdown 和 HTML
python3 agent_intel_mvp.py --today 2026-06-09 --no-live --format both

# 只生成 Markdown
python3 agent_intel_mvp.py --today 2026-06-09 --no-live --format md

# 扩展：打开实时搜索补充候选线索
python3 agent_intel_mvp.py --today 2026-06-09
```

## Agent-Reach 接入计划

### 1. 作为采集工具层

将 Agent-Reach 或其上游工具输出统一转成 `Evidence` schema。

字段要求：

```json
{
  "target": "Cursor",
  "title": "source title",
  "title_zh": "中文报告标题，可选",
  "source": "X / GitHub / RSS / XHS",
  "source_type": "official | social | community | third_party",
  "language": "en | zh",
  "published_at": "YYYY-MM-DD",
  "url": "https://...",
  "summary": "one-paragraph evidence summary",
  "summary_zh": "中文报告摘要，可选",
  "confidence": 0.7
}
```

### 2. 推荐第一批 adapter

- `rss_adapter`: 官方 changelog/blog feed。
- `web_adapter`: 普通网页读取。
- `github_adapter`: release、issue、repo search。
- `x_adapter`: X/Twitter 搜索结果。
- `video_adapter`: YouTube/B站字幕摘要。
- `xhs_adapter`: 小红书笔记搜索和详情。

### 3. Agent-Reach 命令映射

```text
网页/RSS      → Jina Reader / feedparser
GitHub       → gh CLI
X/Twitter    → twitter-cli
Reddit       → rdt-cli
小红书       → xhs-cli
抖音         → douyin MCP
YouTube/B站  → yt-dlp
公众号       → Exa / Camoufox
```

## 分析层升级清单

- [ ] 增加 LLM analyzer，把原文转成结构化事件。
- [ ] 增加去重：URL hash + 标题相似度 + 事件相似度。
- [ ] 增加两层分析：便宜模型/规则粗筛，强模型精读。
- [ ] 增加多源交叉验证：同一事件多个来源时提升置信度。
- [ ] 增加事件类型：新能力、交互范式、价格/商业化、生态、治理、安全。
- [ ] 增加影响评估：对设计、产品、技术、业务的启发。
- [ ] 增加“需要人工复核”的队列。
- [ ] 增加人工 Review 字段：分数、动作、判断理由、我的观点、下一步动作。
- [ ] 增加偏好学习：根据历史人工评分更新筛选规则或提示词。

## 存储层升级清单

第一版可以用文件：

- `data/raw/` 原始采集结果。
- `data/evidence.jsonl` 标准化证据。
- `data/events.jsonl` 结构化事件。
- `data/reviews.jsonl` 人工反馈和评分。
- `data/preferences.json` 个人/团队偏好。
- `reports/` 生成报告。

第二版建议 SQLite：

- `sources`
- `evidence`
- `events`
- `competitors`
- `capability_snapshots`
- `reviews`
- `preferences`
- `reports`

## 人工反馈 schema 建议

```json
{
  "evidence_id": "sha1-url-prefix",
  "reviewed_at": "2026-06-09T10:35:00+08:00",
  "human_score": 8,
  "action": "keep | ignore | follow_up | knowledge_base | design_topic",
  "reason": "为什么这条信息有价值或无价值",
  "my_take": "我理解了什么、不同意什么、延伸出什么判断",
  "next_action": "要不要做竞品拆解/方案发散/内部分享",
  "dimensions": {
    "relevance": 9,
    "novelty": 7,
    "credibility": 8,
    "actionability": 8,
    "reuse_value": 7
  }
}
```

## 推荐处理链路

```text
固定信源 10-20 个
→ 采集 100-200 条原始信号
→ 第一层粗筛：规则/MiniMax/DeepSeek，保留 10 条
→ 第二层精读：Claude/Gemini/OpenAI，生成 HTML 报告
→ 人工 Review：每条 0-10 分 + 原因
→ 反馈入库：reviews.jsonl
→ 定期更新 prompt/rules
```

## 一手巡检升级清单

后续用 Playwright 单独做，不放进 Agent-Reach。

- [ ] 抓 homepage、pricing、docs、changelog。
- [ ] 保存 full page screenshot。
- [ ] 提取 visible text。
- [ ] 提取 DOM outline。
- [ ] 提取 accessibility tree。
- [ ] 提取 computed styles 摘要。
- [ ] 自动点击 navbar、CTA、tab、FAQ、pricing toggle。
- [ ] 记录状态变化和截图 diff。

## 流程/范式反向工程升级清单

- [ ] 定义标准任务：注册、创建项目、运行第一个任务、升级付费、导出结果。
- [ ] 记录状态节点：URL、截图、DOM、动作、结果、失败原因。
- [ ] 生成 flow graph。
- [ ] 输出 `FLOW.md`。
- [ ] 输出设计范式总结：权限、等待、失败恢复、接管、协作、审计。

## 合规与风控

- 使用专用小号接入小红书、X、抖音等平台。
- 控制频率，避免批量深翻。
- 不绕过付费墙、验证码、权限系统。
- 对社媒来源做置信度降级。
- 报告保留来源链接，避免无证据结论。

## 一周内建议迭代顺序

1. 把 `manual_evidence` 拆成独立 `data/evidence.seed.json`。
2. 增加 `data/evidence.jsonl` 和 `data/reviews.jsonl` 输出。
3. 接入 RSS/GitHub 两个最稳定 adapter。
4. 做第一层粗筛，先把候选压缩到 Top 10。
5. 接入 Agent-Reach 的 X/Twitter 和小红书能力。
6. 增加 LLM 结构化提取和人工 Review 表单。
7. 把报告固定推送到飞书/钉钉或 Notion。
