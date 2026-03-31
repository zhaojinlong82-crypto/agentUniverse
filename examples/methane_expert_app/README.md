# methane_expert_app

这是一个面向设施级甲烷排放场景的多智能体问答应用。当前实现以 PEER 工作流为执行骨架，但角色设计已扩展为论文可用的领域化多智能体体系：

- `methane_peer_agent`：总编排入口，对应 Router / Orchestration Agent
- `methane_sql_planning_agent`：SQL Planning Agent，负责事实查询计划
- `methane_sql_execution_agent`：SQL Execution Agent，负责 SQL 证据执行
- `methane_evidence_fusion_agent`：Evidence Fusion Agent，负责整合事实证据
- `methane_review_uncertainty_agent`：Review & Uncertainty Agent，负责质量与不确定性审查
- `methane_graph_relation_agent`：Graph Relation Agent，作为 Neo4j / 关系推理扩展角色
- `methane_action_recommendation_agent`：Action Recommendation Agent，作为治理/核查建议扩展角色

说明：
- 当前可运行主链路为 `Router -> SQL Planning -> SQL Execution -> Evidence Fusion -> Review`
- `Graph Relation Agent` 与 `Action Recommendation Agent` 已注册为系统角色骨架，供后续双引擎与行动建议扩展使用

此外已加入“显式问题路由”：
- 在进入 PEER 前，主 Agent 会先把问题映射到 `question_type`
- 同时映射到 `engine_mode`：`sql_only / graph_only / hybrid`
- 当前支持：`inventory_filtering / trend_analysis / threshold_ranking / spatial_filter / spatial_nearby / explanation_traceability / action_support / conflict_uncertainty`
- 路由结果会注入规划阶段，减少 SQL 字段幻觉
- 每次路由会写入结构化日志：`intelligence/test/.route_logs/route_audit.jsonl`

可用下面脚本统计路由分布：

```bash
/opt/anaconda3/envs/au311/bin/python /Users/ayan/实验室数据/复现多Agent框架/agentUniverse-master/examples/methane_expert_app/intelligence/test/analyze_route_logs.py
```

## 运行

```bash
/opt/anaconda3/envs/au311/bin/python /Users/ayan/实验室数据/复现多Agent框架/agentUniverse-master/examples/methane_expert_app/intelligence/test/run_methane_peer_agent.py
```

## 前端演示页

1. 启动服务端：

```bash
/opt/anaconda3/envs/au311/bin/python /Users/ayan/实验室数据/复现多Agent框架/agentUniverse-master/examples/methane_expert_app/bootstrap/intelligence/server_application.py
```

2. 浏览器打开：

```text
http://127.0.0.1:8888/
```

说明：前端页面会调用 `/service_run`，固定使用 `service_id = methane_peer_service`。
当前服务端已将同步调用超时设置为 120 秒（避免 PEER 链路较长时出现 504）。

## 双库扩展

Neo4j 双库路由初始方案见：

- [DUAL_ENGINE_ROUTING_PLAN.md](/Users/ayan/实验室数据/复现多Agent框架/agentUniverse-master/examples/methane_expert_app/DUAL_ENGINE_ROUTING_PLAN.md)

## 当前能力（初始版）

- 面向你当前数据库（`core.emission_record / facility / facility_year`）
- 优先覆盖：
  - 清单筛选与阈值排名
  - 趋势与对比（按年份、州/县）
- 解释溯源（口径、限制、证据）
- 已接入轻量 RL 策略层，用于优化路由与工具调用，并记录轨迹到 `intelligence/test/.rl_logs/`
- 已接入会话记忆：`global_conversation_memory`（sqlite 持久化）
- 执行阶段支持工具选择日志：可看到子任务命中 `list/info/query` 的过程

## 已知限制

- 当前数据库无 `city` 字段，空间粒度先用 `county` 近似
- 执行器当前已支持 `list/info/query` 三工具动态选择；后续新增表时，可通过环境变量 `METHANE_INFO_TABLES_DEFAULT` 扩展 `info` 默认表清单（逗号分隔）
