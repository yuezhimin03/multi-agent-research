# multi-agent-research：多 Agent 研究助手

> **个人项目声明**：本项目由 2026 届应届生独立开发，用于学习与求职展示 Agent 工程能力。
> 知识库与评测集均为**虚构示例**（城市、企业、数据均为编造并已标注），评测数字只验证系统机制，
> 不代表真实世界效果，也不是生产系统数据。默认离线运行，无需任何 API Key。

## 架构

```
问题 ─▶ Planner ──产出子任务 DAG──▶ DAGExecutor（拓扑分层 + 线程池并行）
                                      │
        ┌──────────────┬──────────────┤  (同层并行)
   Researcher      Researcher     Researcher     ← 工具注册表调用 BM25 检索
   核心方案         效果与数据       风险与局限        证据写入证据库（去重、编号）
        └──────────────┴──────────────┘
                       ▼
                    Writer（带引用 [n] 成文，n 与证据一一对应）
                       ▼
                    Critic（伪造引用 / 覆盖度 / 无依据数字 / 子任务缺失 / 矛盾方向）
                       │ 发现高严重度问题
                       ▼
                 修订轮次（Writer 修订 → Critic 复审，最多 2 轮，动态扩展 DAG）
```

- **Planner**：把问题分解为 6 节点 DAG（界定范围 → 3 个并行研究子任务 → 成文 → 审查）。
- **DAG 执行器**：DFS 环检测、Kahn 拓扑排序、分层并行（`ThreadPoolExecutor`）、
  节点失败重试（默认 2 次）后标记 failed、其下游自动 skipped、独立分支不受影响。
- **检查点断点续跑**：每个节点完成后把 DAG 状态、证据库、轨迹原子落盘为 JSON
  （临时文件 + `os.replace`）。同 `run_id` 加 `--resume` 恢复，已完成节点不重跑；
  中断时处于 running 的节点恢复为 pending 重跑。有专门测试证明不重跑已完成节点。
- **工具注册表**：`kb_search`（自建 BM25，中文单字+二元组分词、IDF 加权片段选取）、
  `doc_read`、`calculator`（AST 白名单安全求值，拒绝函数调用/属性/名称）、
  `web_fetch`（默认关闭，需显式授予 `network` 权限）。每个工具带权限与超时，
  每次调用记录轨迹（工具、Agent、参数摘要、状态、耗时）。
- **引用管理**：证据库条目含来源 doc_id、片段、相关性分数、所属子任务；
  报告引用 `[n]` 与证据编号一一对应，Critic 校验伪造引用、引用覆盖率、无依据数字。
- **轨迹回放**：每步 Agent 输入/输出摘要按序记录，CLI `replay` 与 Web 页均可回放。
- **LLM 抽象**：默认确定性离线 Mock（保证测试稳定）；可选 DeepSeek（见下）。

## 快速开始（零依赖，Python ≥ 3.10 标准库）

```bash
# Web UI（输入问题、DAG 进度、报告、证据、Critic、轨迹回放、评测）
python3 -m multi_agent_research serve --port 8765   # 打开 http://127.0.0.1:8765

# CLI 研究
python3 -m multi_agent_research research "星桥市智慧交通试点如何改善拥堵，效果和风险是什么？"
# 演示 Critic 检出伪造引用并触发修订轮次
python3 -m multi_agent_research research "明州医疗分诊助手的收益与风险是什么？" --inject-fault fabricated_citation
# 断点续跑：同 run-id 第二次加 --resume
python3 -m multi_agent_research research "澜江物流路径优化能带来什么改善？" --run-id demo1
python3 -m multi_agent_research replay demo1        # 轨迹回放
# 评测
python3 -m multi_agent_research eval --out eval/results.json
# 测试（45 个）
python3 -m unittest discover -s tests -v
# Docker
docker build -t multi-agent-research . && docker run -p 8765:8765 multi-agent-research
```

## DeepSeek 接入（可选）

代码只从环境变量读取密钥，绝不写入代码、日志或文件：

```bash
export DEEPSEEK_API_KEY="你的密钥"        # 不要把真实密钥提交到仓库
export DEEPSEEK_MODEL="deepseek-flash"    # 可选，默认 deepseek-flash
```

`multi_agent_research/llm.py` 的 `DeepSeekLLM` 以 OpenAI 兼容格式调用
`https://api.deepseek.com/chat/completions`；`get_llm(prefer_real=True)` 且环境变量存在时才启用，
否则自动回退离线 Mock。开发期间已通过本地 DeepSeek helper 做过 1 次短调用验证连通性
（模型正常返回）；本机 shell 未注入环境变量时项目仍完整离线运行。

## 评测方法与实际结果

自建评测集：10 个研究问题 × 虚构知识库（10 篇虚构文档），每题标注期望文档与期望关键词。
指标：子任务完成率、引用覆盖率、引用有效率、关键词命中率、期望文档检索率；
另把伪造引用 `[99]` + 无依据数字注入每份干净报告，测 Critic 检出率。实际运行结果
（`eval/results.json`，2026-12-31 本机运行）：

| 指标 | 数值 |
|---|---|
| 评测题数 | 10 |
| 子任务完成率 | 1.0000 |
| 引用覆盖率 | 1.0000 |
| 引用有效率 | 1.0000 |
| 关键词命中率 | 0.8333 |
| 期望文档检索率 | 1.0000 |
| Critic 故障检出率 | 1.0000 |

说明：知识库与问题同源虚构、规模小，指标偏高是预期内的，只证明机制闭环，不证明真实检索质量。

## 目录结构

```
multi_agent_research/
  dag.py          DAG、环检测、拓扑分层、并行执行器（重试/跳过/中断）
  agents.py       Planner / Researcher / Writer / Critic
  orchestrator.py 编排、修订轮次、检查点恢复、轨迹回放
  checkpoint.py   JSON 检查点原子落盘
  knowledge.py    自建 BM25（中文分词、IDF 片段选取）
  tools.py        工具注册表（权限/超时/轨迹）、安全计算器
  evidence.py     证据库与引用校验
  llm.py          离线 Mock + DeepSeek（环境变量）
  evaluate.py     评测指标
  server.py/cli.py 标准库 Web 服务与 CLI
  data/           虚构知识库（10 篇）+ 评测集（10 题）
static/           原生 JS Web 页
tests/            45 个 unittest（DAG/并行/重试/检查点/工具/引用/Critic/评测/端到端/HTTP）
eval/             评测脚本与结果
```

## 局限性

- Planner 分解为模板式（3 个固定研究维度），不是 LLM 动态规划；接入真实 LLM 后可替换。
- Writer 为证据拼装式成文（保证引用真实），生成质量不如大模型自由写作。
- BM25 为词面检索，无向量语义；知识库为 10 篇虚构文档，未接真实数据源（web_fetch 默认关）。
- 检查点为单机 JSON 文件，无分布式调度与多用户隔离；Critic 矛盾检测为规则式，覆盖有限。
