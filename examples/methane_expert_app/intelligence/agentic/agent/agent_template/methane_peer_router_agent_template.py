# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import json
import re
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Dict, List

from agentuniverse.agent.input_object import InputObject
from agentuniverse.agent.memory.memory import Memory
from agentuniverse.agent.template.peer_agent_template import PeerAgentTemplate
from agentuniverse.agent.work_pattern.peer_work_pattern import PeerWorkPattern
from agentuniverse.base.util.logging.logging_util import LOGGER
from agentuniverse.database.sqldb_wrapper_manager import SQLDBWrapperManager
from methane_expert_app.intelligence.rl import get_policy_manager


@dataclass
class RouteResult:
    route_code: str
    question_type: str
    engine_mode: str
    reason: str
    sql_hint: str
    downstream_roles: list[str]


class MethanePeerRouterAgentTemplate(PeerAgentTemplate):
    """PEER entry agent with explicit question-type routing for methane domain."""
    _SCHEMA_CACHE: ClassVar[Dict[str, Dict[str, List[str]]]] = {}
    _PENDING_SCOPE_CLARIFICATIONS: ClassVar[Dict[str, Dict[str, str]]] = {}
    _FACILITY_SCOPE_KEYWORDS: ClassVar[tuple[str, ...]] = (
        "设施", "工厂", "排放源", "点源", "企业", "装置", "facility", "plant", "emitter",
    )
    _MULTI_YEAR_KEYWORDS: ClassVar[tuple[str, ...]] = (
        "趋势", "变化", "历年", "多年", "近年", "近年来", "近五年", "近10年", "近十年",
        "时间序列", "每年", "逐年", "同比", "环比", "trend",
    )
    _SOURCE_SCOPE_KEYWORDS: ClassVar[Dict[str, tuple[str, ...]]] = {
        "ONSHORE_OIL_GAS_PROD": (
            "开采", "上游", "油井", "井场", "产区", "盆地", "油气田", "采油", "采气", "onshore", "生产区",
        ),
        "GATHERING_BOOSTING": (
            "集输", "增压", "井口到处理厂", "井口到处理", "处理厂前", "gathering", "boosting", "收集系统", "中游前段",
        ),
        "TRANSMISSION_PIPELINES": (
            "输气", "长输", "州际管道", "主干管网", "干线管道", "transmission", "管网运输", "输送途中",
        ),
        "LDC_DIRECT_EMISSIONS": (
            "ldc", "配气", "城市燃气", "居民天然气", "燃气管网", "城市管网", "本地配送", "分销", "入户",
        ),
    }
    _ROUTE_LIBRARY: ClassVar[Dict[str, Dict[str, str]]] = {
        "Q12_CONFLICT_UNCERTAINTY": {
            "question_type": "conflict_uncertainty",
            "engine_mode": "hybrid",
            "sql_hint": "先给出当前库内统计事实，再标注不确定性来源与待补充数据项。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "graph_relation",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q11_MONITORING_VALIDATION": {
            "question_type": "monitoring_validation",
            "engine_mode": "hybrid",
            "sql_hint": "先找高排放对象与位置，再输出建议核查对象清单与原因。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "graph_relation",
                "evidence_fusion",
                "review_uncertainty",
                "action_recommendation",
            ],
        },
        "Q10_ACTION_PRIORITIZATION": {
            "question_type": "action_support",
            "engine_mode": "hybrid",
            "sql_hint": "先统计高排放对象，再给出可执行优先级依据（排放量、波动、覆盖范围）。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "graph_relation",
                "evidence_fusion",
                "review_uncertainty",
                "action_recommendation",
            ],
        },
        "Q9_MISSING_ANOMALY_EXPLANATION": {
            "question_type": "missing_anomaly_explanation",
            "engine_mode": "hybrid",
            "sql_hint": "先查询时间序列与字段覆盖，再定位异常年份与缺失模式。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "graph_relation",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q8_RESULT_TRACEABILITY": {
            "question_type": "explanation_traceability",
            "engine_mode": "hybrid",
            "sql_hint": "先查询字段和样例，再查询目标值；最终输出过滤条件、单位、年份、可能缺失原因。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "graph_relation",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q7_SPATIAL_NEARBY": {
            "question_type": "spatial_nearby",
            "engine_mode": "graph_only",
            "sql_hint": "若仅有 county/state 字段，先给出行政区近似；若后续接入 geom，使用 ST_DWithin。",
            "downstream_roles": [
                "router",
                "graph_relation",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q6_SPATIAL_LOCATION": {
            "question_type": "spatial_filter",
            "engine_mode": "sql_only",
            "sql_hint": "优先使用 state/county 筛选；若问题包含年份和CH4，追加 reporting_year 与 gas 过滤。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q5_REGION_TYPE_COMPARISON": {
            "question_type": "comparison_analysis",
            "engine_mode": "sql_only",
            "sql_hint": "按对比维度分组（如盆地/类型/县州）并汇总 CH4 排放，输出差异。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q4_TIME_TREND": {
            "question_type": "trend_analysis",
            "engine_mode": "sql_only",
            "sql_hint": "按 reporting_year 聚合 CH4 排放并排序，必要时按 state/county 分组；输出多年的序列结果用于趋势判断。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q3_THRESHOLD_RANKING": {
            "question_type": "threshold_ranking",
            "engine_mode": "sql_only",
            "sql_hint": "按对象(state/county/facility)聚合 SUM(value)，结合 LIMIT 或 HAVING。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q2_TYPE_FILTER": {
            "question_type": "type_filtering",
            "engine_mode": "sql_only",
            "sql_hint": "先识别设施类型字段（若存在），再按类型过滤并统计 CH4 排放。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
        "Q1_REGION_TIME_FILTER": {
            "question_type": "inventory_filtering",
            "engine_mode": "sql_only",
            "sql_hint": "按年份、区域、类型过滤，并返回清单/聚合结果。",
            "downstream_roles": [
                "router",
                "sql_planning",
                "sql_execution",
                "evidence_fusion",
                "review_uncertainty",
            ],
        },
    }

    def customized_execute(
        self,
        input_object: InputObject,
        agent_input: dict,
        memory: Memory,
        peer_work_pattern: PeerWorkPattern,
        **kwargs
    ) -> dict:
        session_id = input_object.get_data("session_id", "")
        raw_question = input_object.get_data("input", "")
        reminder = self._maybe_build_pending_scope_reminder(session_id=session_id, question=raw_question)
        if reminder:
            LOGGER.info(f"[SCOPE_CLARIFICATION_REMINDER] session_id={session_id} question={raw_question}")
            return {"clarification_output": reminder, "result": []}

        resolved_question = self._resolve_pending_scope_followup(session_id=session_id, question=raw_question)
        if resolved_question:
            LOGGER.info(
                f"[SCOPE_CLARIFICATION_RESOLVED] session_id={session_id} "
                f"followup={raw_question} rewritten={resolved_question}"
            )
            input_object.add_data("input", resolved_question)
            input_object.add_data("clarification_resolved_from", raw_question)

        question = input_object.get_data("input", "")
        question = self._apply_latest_year_default(question)
        input_object.add_data("input", question)
        clarification = self._maybe_build_scope_clarification(question)
        if clarification:
            self._remember_pending_scope(session_id=session_id, question=question)
            LOGGER.info(f"[SCOPE_CLARIFICATION] question={question} clarification={clarification}")
            return {"clarification_output": clarification, "result": []}

        self._clear_pending_scope(session_id)
        self.build_expert_framework(input_object)
        route = self._classify_question(question)
        policy_manager = get_policy_manager()
        route_decision = policy_manager.choose_route(
            question=question,
            default_route_code=route.route_code,
            candidate_route_codes=self._route_catalog(),
            input_data=input_object.to_dict(),
        )
        route = self._route_from_code(
            route_decision.selected_action,
            fallback=route,
            reason=route.reason if route_decision.selected_action == route.route_code else (
                f"RL策略根据历史反馈将路由从 {route.route_code} 调整为 {route_decision.selected_action}"
            ),
        )
        input_object.add_data("rl_route_decision", route_decision.to_dict())
        self._emit_route_audit(input_object=input_object, route=route, route_decision=route_decision.to_dict())
        input_object.add_data("route_code", route.route_code)
        input_object.add_data("question_type", route.question_type)
        input_object.add_data("engine_mode", route.engine_mode)
        input_object.add_data("downstream_roles", route.downstream_roles)
        input_object.add_data("route_reason", route.reason)
        input_object.add_data("route_sql_hint", self._augment_sql_hint(question, route.sql_hint))
        schema_columns = self._load_schema_columns()
        input_object.add_data("schema_context", self._format_schema_context(schema_columns))
        work_pattern_result = peer_work_pattern.invoke(input_object, agent_input)
        route_reward = policy_manager.record_route_outcome(
            decision=route_decision,
            work_pattern_result=work_pattern_result,
            input_data=input_object.to_dict(),
        )
        LOGGER.info(
            f"[RL_ROUTE_FEEDBACK] decision_id={route_decision.decision_id}, "
            f"selected={route_decision.selected_action}, reward={route_reward:.3f}"
        )
        return work_pattern_result

    def parse_result(self, agent_result: dict) -> dict:
        clarification = (agent_result or {}).get("clarification_output")
        if clarification:
            return {"output": clarification}
        return super().parse_result(agent_result)

    def _load_schema_columns(self) -> Dict[str, List[str]]:
        cache_key = "methane_pg"
        if cache_key in self._SCHEMA_CACHE:
            return self._SCHEMA_CACHE[cache_key]
        try:
            wrapper = SQLDBWrapperManager().get_instance_obj("methane_pg")
            if wrapper is None:
                return {}
            db = wrapper.sql_database
            schema = (wrapper.db_wrapper_configer.sql_database_args or {}).get("schema")
            table_names = list(db.get_usable_table_names())
            table_columns: Dict[str, List[str]] = {}
            for table_name in table_names:
                cols = db._inspector.get_columns(table_name, schema=schema)
                table_columns[table_name] = [str(c.get("name")) for c in cols if c.get("name")]
            self._SCHEMA_CACHE[cache_key] = table_columns
            LOGGER.info(f"[SCHEMA_AUDIT] loaded_schema_tables={list(table_columns.keys())}")
            return table_columns
        except Exception as e:
            LOGGER.warn(f"[SCHEMA_AUDIT] failed_to_load_schema: {e}")
            return {}

    @staticmethod
    def _format_schema_context(schema_columns: Dict[str, List[str]]) -> str:
        if not schema_columns:
            return "schema_context unavailable"
        lines = []
        for table_name in sorted(schema_columns.keys()):
            col_str = ", ".join(schema_columns[table_name])
            lines.append(f"- core.{table_name}: {col_str}")
        return "\n".join(lines)

    def _classify_question(self, question: str) -> RouteResult:
        q = question.lower().strip()

        def has(*patterns: str) -> bool:
            return any(re.search(p, q, re.IGNORECASE) for p in patterns)

        if has(r"冲突", r"不一致", r"遥感", r"核查", r"差异"):
            return self._build_route("Q12_CONFLICT_UNCERTAINTY", "检测到多源冲突/不确定性关键词")
        if has(r"监测", r"识别", r"实地", r"遥感核查", r"进一步核查"):
            return self._build_route("Q11_MONITORING_VALIDATION", "检测到监测与核查支持关键词")
        if has(r"优先", r"排查", r"治理", r"投入", r"建议", r"行动"):
            return self._build_route("Q10_ACTION_PRIORITIZATION", "检测到行动建议关键词")
        if has(r"缺失", r"异常", r"突然", r"升高", r"为何", r"为什么没有数据"):
            return self._build_route("Q9_MISSING_ANOMALY_EXPLANATION", "检测到缺失与异常解释关键词")
        if has(r"来源", r"口径", r"单位", r"筛选条件", r"应用了哪些条件"):
            return self._build_route("Q8_RESULT_TRACEABILITY", "检测到结果来源说明关键词")
        if has(r"周边", r"\d+\s*公里", r"附近", r"半径", r"缓冲区"):
            return self._build_route("Q7_SPATIAL_NEARBY", "检测到空间邻近关键词")
        if has(r"位于", r"区域内", r"某县", r"某州", r"盆地", r"保护区", r"范围内"):
            return self._build_route("Q6_SPATIAL_LOCATION", "检测到空间范围判断关键词")
        if has(r"对比", r"差异", r"哪一类", r"相比", r"之间"):
            return self._build_route("Q5_REGION_TYPE_COMPARISON", "检测到区域或类型对比关键词")
        if has(r"趋势", r"变化", r"近\s*\d+\s*年", r"上升", r"下降", r"同比", r"环比"):
            return self._build_route("Q4_TIME_TREND", "检测到时间变化/趋势关键词")
        if has(r"前\s*\d+", r"top\s*\d+", r"超过", r"高于", r"阈值", r"最高", r"最低", r"排名"):
            return self._build_route("Q3_THRESHOLD_RANKING", "检测到阈值或排名关键词")
        if has(
            r"压缩站", r"处理厂", r"集输站", r"油井", r"类型", r"分类",
            r"开采", r"onshore", r"gathering", r"boosting", r"输气",
            r"transmission", r"ldc", r"配气", r"本地配送", r"天然气分销"
        ):
            return self._build_route("Q2_TYPE_FILTER", "检测到设施类型筛选关键词")
        if has(r"\d{4}", r"德州", r"texas", r"permian", r"清单", r"有哪些", r"名单"):
            return self._build_route("Q1_REGION_TIME_FILTER", "检测到区域+时间筛选或清单关键词")
        return self._build_route("Q1_REGION_TIME_FILTER", "默认归入清单筛选类问题")

    @classmethod
    def _build_route(cls, route_code: str, reason: str) -> RouteResult:
        route_meta = cls._ROUTE_LIBRARY[route_code]
        return RouteResult(
            route_code=route_code,
            question_type=route_meta["question_type"],
            engine_mode=route_meta["engine_mode"],
            reason=reason,
            sql_hint=route_meta["sql_hint"],
            downstream_roles=route_meta["downstream_roles"],
        )

    @classmethod
    def _route_catalog(cls) -> List[str]:
        return list(cls._ROUTE_LIBRARY.keys())

    @classmethod
    def _route_from_code(
        cls,
        route_code: str,
        fallback: RouteResult,
        reason: str | None = None,
    ) -> RouteResult:
        if route_code not in cls._ROUTE_LIBRARY:
            return fallback
        route_meta = cls._ROUTE_LIBRARY[route_code]
        return RouteResult(
            route_code=route_code,
            question_type=route_meta["question_type"],
            engine_mode=route_meta["engine_mode"],
            reason=reason or fallback.reason,
            sql_hint=route_meta["sql_hint"],
            downstream_roles=route_meta["downstream_roles"],
        )

    def _emit_route_audit(
        self,
        input_object: InputObject,
        route: RouteResult,
        route_decision: dict | None = None,
    ) -> None:
        payload = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "session_id": input_object.get_data("session_id", ""),
            "trace_id": input_object.get_data("trace_id", ""),
            "route_code": route.route_code,
            "question_type": route.question_type,
            "engine_mode": route.engine_mode,
            "route_reason": route.reason,
            "route_sql_hint": route.sql_hint,
            "downstream_roles": route.downstream_roles,
            "question": input_object.get_data("input", ""),
            "policy_source": (route_decision or {}).get("policy_source", "rule"),
            "policy_selected_action": (route_decision or {}).get("selected_action", route.route_code),
            "policy_default_action": (route_decision or {}).get("default_action", route.route_code),
            "policy_context_key": (route_decision or {}).get("context_key", ""),
            "policy_decision_id": (route_decision or {}).get("decision_id", ""),
        }
        LOGGER.info(f"[ROUTE_AUDIT]{json.dumps(payload, ensure_ascii=False)}")
        log_dir = Path(__file__).resolve().parents[4] / "intelligence" / "test" / ".route_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "route_audit.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")

    @staticmethod
    def _augment_sql_hint(question: str, base_hint: str) -> str:
        q = (question or "").lower()
        extra_hints: list[str] = []

        def has(*patterns: str) -> bool:
            return any(re.search(p, q, re.IGNORECASE) for p in patterns)

        if has(
            r"开采", r"上游", r"油井", r"井场", r"产区", r"盆地",
            r"油气田", r"采油", r"采气", r"onshore", r"生产区"
        ):
            extra_hints.append(
                "若用户用“开采区/产区/井场/上游泄漏”等口语表达，优先映射到 core.methane_system_year "
                "且 source_type = 'ONSHORE_OIL_GAS_PROD'，按 basin 汇总。"
            )

        if has(
            r"集输", r"增压", r"井口到处理厂", r"井口到处理", r"处理厂前",
            r"gathering", r"boosting", r"收集系统", r"中游前段"
        ):
            extra_hints.append(
                "若用户说“集输泄漏/增压站泄漏/井口到处理厂之间泄漏”，优先映射到 core.methane_system_year "
                "且 source_type = 'GATHERING_BOOSTING'，按 basin 汇总。"
            )

        if has(
            r"输气", r"长输", r"州际管道", r"主干管网", r"干线管道",
            r"transmission", r"管网运输", r"输送途中"
        ):
            extra_hints.append(
                "若用户说“天然气长输泄漏/输气途中泄漏/州际管网泄漏”，优先映射到 core.methane_system_year "
                "且 source_type = 'TRANSMISSION_PIPELINES'，州级统计优先使用 emission_state。"
            )

        if has(
            r"ldc", r"配气", r"城市燃气", r"居民天然气", r"燃气管网",
            r"城市管网", r"本地配送", r"分销", r"入户"
        ):
            extra_hints.append(
                "若用户说“城市燃气泄漏/配气管网泄漏/居民天然气管网泄漏”，优先映射到 core.methane_system_year "
                "且 source_type = 'LDC_DIRECT_EMISSIONS'，州级统计优先使用 emission_state。"
            )

        if "泄漏" in q and not extra_hints:
            extra_hints.append(
                "用户说“甲烷泄漏”时，先区分是在问设施级甲烷排放源，还是在问供应链环节泄漏；"
                "若问题仍然模糊，先澄清再决定使用设施级表还是非点源系统表 core.methane_system_year。"
            )

        if not extra_hints:
            return base_hint
        return f"{base_hint} {' '.join(extra_hints)}"

    @classmethod
    def _infer_source_scope(cls, question: str) -> str | None:
        q = (question or "").lower()
        for source_type, keywords in cls._SOURCE_SCOPE_KEYWORDS.items():
            if any(keyword.lower() in q for keyword in keywords):
                return source_type
        return None

    @classmethod
    def _infer_facility_scope(cls, question: str) -> bool:
        q = (question or "").lower()
        return any(keyword.lower() in q for keyword in cls._FACILITY_SCOPE_KEYWORDS)

    @classmethod
    def _has_year_reference(cls, question: str) -> bool:
        q = (question or "").lower()
        if re.search(r"\b(19|20)\d{2}\b", q):
            return True
        return any(keyword in q for keyword in ("最新", "最近年份", "最新年份", "latest", "most recent"))

    @classmethod
    def _is_multi_year_question(cls, question: str) -> bool:
        q = (question or "").lower()
        return any(keyword.lower() in q for keyword in cls._MULTI_YEAR_KEYWORDS)

    @classmethod
    def _apply_latest_year_default(cls, question: str) -> str:
        q = (question or "").strip()
        if not q:
            return q
        if cls._has_year_reference(q) or cls._is_multi_year_question(q):
            return q
        return f"{q}（如果未指定年份，请使用最近年份数据）"

    @classmethod
    def _maybe_build_scope_clarification(cls, question: str) -> str | None:
        q = (question or "").strip().lower()
        if not q:
            return None

        leakage_terms = ["泄漏", "漏排", "逸散", "甲烷排放", "甲烷源"]
        if not any(term in q for term in leakage_terms):
            return None

        ask_terms = ["哪里", "哪个", "哪些", "最高", "最严重", "前", "top", "排名"]
        if not any(term in q for term in ask_terms):
            return None

        if cls._infer_facility_scope(question) or cls._infer_source_scope(question) is not None:
            return None

        return (
            "你这里说的“甲烷泄漏”还不够具体，我先确认你想看的口径。"
            "你更想看哪一类？\n"
            "1. 设施级甲烷排放源（你之前做的设施库）\n"
            "2. 油气开采区/井场/上游开采\n"
            "3. 井口到处理厂之间的集输与增压\n"
            "4. 天然气长输管道/州际主干管网\n"
            "5. 城市燃气配气管网/居民天然气系统\n"
            "你回复编号或直接说场景也可以，比如“看设施级排放源”“看长输管道”或“看城市燃气管网”。"
        )

    @classmethod
    def _remember_pending_scope(cls, session_id: str, question: str) -> None:
        if not session_id:
            return
        cls._PENDING_SCOPE_CLARIFICATIONS[session_id] = {"original_question": question}

    @classmethod
    def _clear_pending_scope(cls, session_id: str) -> None:
        if not session_id:
            return
        cls._PENDING_SCOPE_CLARIFICATIONS.pop(session_id, None)

    @classmethod
    def _resolve_pending_scope_followup(cls, session_id: str, question: str) -> str | None:
        if not session_id:
            return None
        pending = cls._PENDING_SCOPE_CLARIFICATIONS.get(session_id)
        if not pending:
            return None

        scope_selection = cls._resolve_scope_selection(question)
        if scope_selection is None:
            return None

        original_question = pending.get("original_question", "哪里甲烷泄漏最严重？")
        cls._clear_pending_scope(session_id)
        scope_phrase = cls._scope_phrase(scope_selection)
        if scope_selection == "FACILITY_LEVEL":
            return f"在{scope_phrase}这个口径下，{original_question}"
        return f"在{scope_phrase}这个环节，{original_question}"

    @classmethod
    def _maybe_build_pending_scope_reminder(cls, session_id: str, question: str) -> str | None:
        if not session_id:
            return None
        pending = cls._PENDING_SCOPE_CLARIFICATIONS.get(session_id)
        if not pending:
            return None

        q = (question or "").strip()
        if not q:
            return None
        if cls._resolve_scope_selection(question) is not None:
            return None

        # Short follow-ups are usually attempts to answer the clarification turn.
        if len(q) <= 12:
            return (
                "我还在等你选甲烷问题的口径。"
                "你可以回复 1/2/3/4/5，或者直接说“看设施级排放源”“看开采区”“看集输”“看长输管道”“看城市燃气管网”。"
            )
        return None

    @classmethod
    def _resolve_scope_selection(cls, question: str) -> str | None:
        q = (question or "").strip().lower()
        digit_map = {
            "1": "FACILITY_LEVEL",
            "2": "ONSHORE_OIL_GAS_PROD",
            "3": "GATHERING_BOOSTING",
            "4": "TRANSMISSION_PIPELINES",
            "5": "LDC_DIRECT_EMISSIONS",
        }
        if q in digit_map:
            return digit_map[q]
        if cls._infer_facility_scope(question):
            return "FACILITY_LEVEL"
        return cls._infer_source_scope(question)

    @staticmethod
    def _scope_phrase(source_type: str) -> str:
        scope_map = {
            "FACILITY_LEVEL": "设施级甲烷排放源",
            "ONSHORE_OIL_GAS_PROD": "油气开采区/井场/上游开采",
            "GATHERING_BOOSTING": "井口到处理厂之间的集输与增压",
            "TRANSMISSION_PIPELINES": "天然气长输管道/州际主干管网",
            "LDC_DIRECT_EMISSIONS": "城市燃气配气管网/居民天然气系统",
        }
        return scope_map.get(source_type, source_type)
