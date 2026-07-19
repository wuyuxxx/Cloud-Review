"""LangGraph Agent Orchestrator — 多 Agent 评分流水线。
支持多实验报告识别 + 每个实验独立评分（纯 asyncio 并行）。

流水线（每份报告）：
  Agent2(多模态提取) → detect_experiments(双线路: 正则+专用LLM)
    → 若多实验: parallel asyncio 每个实验独立评分 → Agent6(强模型汇总)
    → 若单实验: Agent3 → Agent4(并行各维度) → Agent5(汇总裁判)
"""
import asyncio
import logging
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.models import (
    DimensionScore,
    ExperimentScore,
    Report,
    ReportType,
    Rubric,
    ScoreResult,
)
from app.llm.adapter import RoleBasedAdapter as ZhipuAdapter
from app.llm.experiment import extract_experiment_window

logger = logging.getLogger("uvicorn")


# ── Shared state schema ────────────────────────────────────────────

class GraphState(TypedDict):
    report: Report
    rubric: Rubric
    report_type: ReportType
    extraction: Optional[dict]
    experiment_numbers: list[str]
    experiment_results: list[ExperimentScore]
    result: Optional[ScoreResult]
    errors: list[str]


class AgentOrchestrator:
    """LangGraph 多 Agent 评分编排器，支持多实验识别 + asyncio 并行评分。"""

    def __init__(self, adapter: ZhipuAdapter):
        self.adapter = adapter
        self._graph: StateGraph | None = None

    # ── Graph 构造 ─────────────────────────────────────────────────

    def _build_graph(self) -> StateGraph:
        builder = StateGraph(GraphState)

        builder.add_node("agent2_extract", self._node_agent2)
        builder.add_node("detect_experiments", self._node_detect_experiments)
        builder.add_node("parse_format", self._node_parse_format)
        builder.add_node("score_single", self._node_score_single)
        builder.add_node("score_experiments", self._node_score_experiments)
        builder.add_node("agent6_aggregate", self._node_agent6)

        builder.add_edge(START, "agent2_extract")

        builder.add_conditional_edges(
            "agent2_extract",
            self._route_after_extract,
            {
                "experiment": "detect_experiments",
                "project": "parse_format",
                "other": "detect_experiments",
            },
        )

        builder.add_conditional_edges(
            "detect_experiments",
            self._route_after_detection,
            {
                "multi": "score_experiments",
                "single": "score_single",
            },
        )

        builder.add_edge("parse_format", "score_single")
        builder.add_edge("score_experiments", "agent6_aggregate")
        builder.add_edge("agent6_aggregate", END)
        builder.add_edge("score_single", END)

        return builder.compile()

    def _route_after_extract(self, state: GraphState) -> str:
        """根据报告类型路由到不同的后续节点。"""
        report_type = state.get("report_type")
        if report_type == ReportType.experiment_report:
            logger.info(f"[Route] 实验报告模式")
            return "experiment"
        elif report_type == ReportType.project_report:
            logger.info(f"[Route] 项目报告模式 - 需要格式拆解")
            return "project"
        else:
            logger.info(f"[Route] 通用模式")
            return "other"

    def _route_after_detection(self, state: GraphState) -> str:
        """实验编号≥2 走多实验并行评分，否则走单实验流水线。"""
        exp_nums = state.get("experiment_numbers", [])
        if len(exp_nums) >= 2:
            logger.info(f"[Route] 多实验模式: {exp_nums}")
            return "multi"
        logger.info(f"[Route] 单实验模式: {exp_nums if exp_nums else '无实验编号'}")
        return "single"

    # ── Agent 节点 ─────────────────────────────────────────────────

    async def _node_agent2(self, state: GraphState) -> dict:
        """Agent2: 多模态内容提取（不再负责实验检测）。"""
        report, rt = state["report"], state["report_type"]
        try:
            extraction = await self.adapter.extract_content(report, rt)
            return {"extraction": extraction}
        except Exception as e:
            logger.warning(f"[Agent2] 提取失败 {report.filename}: {e}")
            return {
                "extraction": {
                    "text_summary": f"（提取失败: {str(e)[:100]}）",
                    "images": [],
                    "extra": {},
                },
                "errors": [f"Agent2: {str(e)[:100]}"],
            }

    async def _node_detect_experiments(self, state: GraphState) -> dict:
        """双线路实验检测节点（正则 + 专用 LLM）。"""
        report = state["report"]
        report_text = report.text

        try:
            exp_nums = await self.adapter.detect_experiments(report_text)
            return {"experiment_numbers": exp_nums}
        except Exception as e:
            logger.warning(f"[Detect] 实验检测失败 {report.filename}: {e}")
            return {
                "experiment_numbers": [],
                "errors": [f"detect_experiments: {str(e)[:100]}"],
            }

    async def _node_parse_format(self, state: GraphState) -> dict:
        """项目报告格式拆解：提取标题层级、章节结构、参考文献格式等。"""
        report = state["report"]
        extraction = state.get("extraction") or {}
        text = extraction.get("text_summary", "") or report.text

        try:
            format_info = await self.adapter.parse_project_format(text)
            extraction["format_info"] = format_info
            logger.info(f"[Format] 项目报告格式拆解完成: {format_info}")
            return {"extraction": extraction, "experiment_numbers": []}
        except Exception as e:
            logger.warning(f"[Format] 格式拆解失败 {report.filename}: {e}")
            return {
                "extraction": extraction,
                "experiment_numbers": [],
                "errors": [f"parse_format: {str(e)[:100]}"],
            }

    async def _node_score_single(self, state: GraphState) -> dict:
        """单实验流水线：Agent3→Agent4(并行各维度)→Agent5。"""
        report, rubric, rt = state["report"], state["rubric"], state["report_type"]
        extraction = state.get("extraction") or {}
        logger.info(f"[Agent3-5] 开始单实验评分: {report.filename}, 维度数: {len(rubric.dimensions)}")

        # Agent3: 证据映射
        logger.info(f"[Agent3] 开始证据映射")
        try:
            mappings = await self.adapter.map_evidence(rubric, extraction, rt)
            logger.info(f"[Agent3] 证据映射完成: {len(mappings or [])} 个维度")
        except Exception as e:
            logger.error(f"[Agent3] 证据映射失败: {e}")
            mappings = [
                {"dimension": d.name, "evidences": [], "support_level": "none"}
                for d in rubric.dimensions
            ]

        evidence_map = {m.get("dimension", ""): m for m in (mappings or [])}

        # Agent4: 各维度并行评分
        logger.info(f"[Agent4] 开始各维度并行评分")
        async def _score_dim(dim):
            evidence = evidence_map.get(dim.name, {})
            try:
                result = await self.adapter.score_dimension(
                    dim_name=dim.name,
                    max_score=float(dim.weight or 10),
                    criteria=dim.criteria,
                    evidences=evidence.get("evidences", []),
                    support_level=evidence.get("support_level", "moderate"),
                    report_type=rt,
                )
                logger.info(f"[Agent4] 维度 '{dim.name}' 评分完成: {result.get('score', 0)}/{result.get('max_score', 0)}")
                return result
            except Exception as e:
                logger.error(f"[Agent4] 维度 '{dim.name}' 评分异常: {e}")
                return {
                    "dimension": dim.name, "score": 0.0,
                    "max_score": float(dim.weight or 10),
                    "reason": f"评分异常（{str(e)[:100]}）",
                    "error": str(e)[:200],
                }

        dim_scores = await asyncio.gather(*[_score_dim(d) for d in rubric.dimensions])
        logger.info(f"[Agent4] 所有维度评分完成: {len(dim_scores)} 个维度")

        # Agent5: 汇总裁判
        text_summary = extraction.get("text_summary", "（无摘要）")
        images = extraction.get("images", [])
        image_summary = (
            "; ".join(f"图{i.get('index', n)}: {i.get('description', '')[:80]}"
                     for n, i in enumerate(images))
            if images else "（无图片）"
        )

        logger.info(f"[Agent5] 开始汇总裁判")
        try:
            result = await self.adapter.judge(
                report.student_id, report.filename, dim_scores,
                float(rubric.total_score), text_summary, image_summary, rt,
            )
            logger.info(f"[Agent5] 汇总裁判完成: {result.total_score}/{result.total_max}, summary_comment={repr(result.summary_comment[:100]) if result.summary_comment else 'EMPTY'}")
            exp_nums = state.get("experiment_numbers", [])
            if exp_nums:
                result.experiment_number = exp_nums[0]
            return {"result": result}
        except Exception as e:
            logger.error(f"[Agent5] 汇总裁判失败 {report.filename}: {e}")
            fallback = self._direct_assemble(report, dim_scores, rubric)
            logger.info(f"[Agent5] 使用保底结果: {fallback.total_score}/{fallback.total_max}, summary_comment={repr(fallback.summary_comment[:100])}")
            return {"result": fallback}

    async def _node_score_experiments(self, state: GraphState) -> dict:
        """多实验并行评分：每个实验独立走 Agent3→Agent4→Agent5，纯 asyncio 并行。"""
        report, rubric, rt = state["report"], state["rubric"], state["report_type"]
        extraction = state.get("extraction") or {}
        exp_nums = state.get("experiment_numbers", [])
        report_text = report.text

        logger.info(f"[MultiExp] 开始并行评分 {len(exp_nums)} 个实验: {exp_nums}")

        sem = asyncio.Semaphore(5)

        async def _score_one_experiment(en: str) -> ExperimentScore | None:
            async with sem:
                try:
                    logger.info(f"[MultiExp/{en}] 开始评分")
                    # 截取该实验的文本窗口（非全文）
                    exp_text = extract_experiment_window(report_text, en, exp_nums)
                    logger.info(f"[MultiExp/{en}] 截取文本窗口: {len(exp_text)} chars")

                    # Agent3(experiment): 从该实验文本窗口找证据
                    mappings = await self.adapter.map_experiment_evidence(
                        rubric, extraction, en, exp_text, rt,
                    )
                    evidence_map = {m.get("dimension", ""): m for m in (mappings or [])}

                    # Agent4: 各维度并行评分
                    async def _score_dim(dim):
                        evidence = evidence_map.get(dim.name, {})
                        try:
                            return await self.adapter.score_dimension(
                                dim_name=dim.name,
                                max_score=float(dim.weight or 10),
                                criteria=dim.criteria,
                                evidences=evidence.get("evidences", []),
                                support_level=evidence.get("support_level", "moderate"),
                                report_type=rt,
                            )
                        except Exception as e:
                            return {
                                "dimension": dim.name, "score": 0.0,
                                "max_score": float(dim.weight or 10),
                                "reason": f"评分异常（{str(e)[:100]}）",
                                "error": str(e)[:200],
                            }

                    dim_scores = await asyncio.gather(
                        *[_score_dim(d) for d in rubric.dimensions],
                    )
                    dim_scores = [
                        s if isinstance(s, dict) else {
                            "dimension": rubric.dimensions[i].name,
                            "score": 0.0,
                            "max_score": float(rubric.dimensions[i].weight or 10),
                            "reason": "维度评分异常",
                            "error": str(s)[:200],
                        }
                        for i, s in enumerate(dim_scores)
                    ]

                    # Agent5(experiment): 实验级汇总裁判
                    try:
                        judge_result = await self.adapter.judge_experiment(
                            en, dim_scores, float(rubric.total_score),
                            exp_text, rt,
                        )
                    except Exception as e:
                        logger.warning(f"[MultiExp/{en}] judge_experiment失败: {e}")
                        judge_result = {
                            "total_score": sum(s.get("score", 0) for s in dim_scores),
                            "summary_comment": f"{en}评分完成（汇总裁判异常）",
                            "dimension_scores": dim_scores,
                        }

                    exp_score = ExperimentScore(
                        experiment_number=en,
                        total_score=float(judge_result.get("total_score", 0)),
                        total_max=float(rubric.total_score),
                        summary_comment=judge_result.get("summary_comment", ""),
                        dimension_scores=[
                            DimensionScore(
                                dimension=ds.get("dimension", ""),
                                score=float(ds.get("score", 0)),
                                max_score=float(ds.get("max_score", 0)),
                                reason=ds.get("reason", ""),
                            )
                            for ds in (judge_result.get("dimension_scores") or dim_scores)
                        ],
                    )

                    logger.info(f"[MultiExp/{en}] 评分完成: {exp_score.total_score:.1f}/{exp_score.total_max}")
                    return exp_score

                except Exception as e:
                    logger.error(f"[MultiExp/{en}] 评分流水线失败: {e}")
                    return None

        tasks = [_score_one_experiment(en) for en in exp_nums]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        exp_scores: list[ExperimentScore] = []
        for en, res in zip(exp_nums, results):
            if isinstance(res, ExperimentScore):
                exp_scores.append(res)
            else:
                logger.warning(f"[MultiExp/{en}] 评分失败: {res}")
                # 保底：为每个维度创建占位分数（平均分）
                placeholder_dims = [
                    DimensionScore(
                        dimension=d.name,
                        score=float(d.weight or 10) * 0.5,
                        max_score=float(d.weight or 10),
                        reason=f"{en}评分异常，系统生成平均分",
                    )
                    for d in rubric.dimensions
                ]
                exp_scores.append(ExperimentScore(
                    experiment_number=en,
                    total_max=float(rubric.total_score),
                    dimension_scores=placeholder_dims,
                    summary_comment=f"{en}评分异常",
                ))

        # 即使全失败也返回占位，避免后续聚合节点空指针
        return {"experiment_results": exp_scores}

    async def _node_agent6(self, state: GraphState) -> dict:
        """Agent6: 使用强模型汇总多实验评分结果。"""
        report = state["report"]
        rubric = state["rubric"]
        extraction = state.get("extraction") or {}
        experiment_results = state.get("experiment_results", [])

        if not experiment_results:
            logger.warning(f"[Agent6] 无实验结果: {report.filename}")
            return {"result": self._fallback_result(report, rubric, "多实验评分无结果")}

        # 尝试强模型总结（只使用评语，不覆盖原始实验分数）
        try:
            exp_dicts = [e.model_dump() for e in experiment_results]
            report_text = report.text
            summary = await self.adapter.summarize_multi_experiment(
                exp_dicts, report_text, report.student_id, float(rubric.total_score),
            )
            if summary and "experiment_scores" in summary:
                agent6_scores = summary.get("experiment_scores", [])
                # 只使用 Agent6 的评语和维度分数理由，保留原始总分
                for i, exp_d in enumerate(agent6_scores):
                    if i >= len(experiment_results):
                        break
                    original_exp = experiment_results[i]
                    original_exp.summary_comment = exp_d.get("summary_comment", original_exp.summary_comment)
                    # 覆盖维度评分理由（维度名称匹配时），但不改分数
                    agent6_dims = exp_d.get("dimension_scores", [])
                    for ad in agent6_dims:
                        for od in original_exp.dimension_scores:
                            if od.dimension == ad.get("dimension", ""):
                                if ad.get("reason"):
                                    od.reason = ad.get("reason", od.reason)
                                break

            summary_comment = summary.get("summary_comment", "")
        except Exception as e:
            logger.warning(f"[Agent6] 强模型汇总失败: {e}，使用简单聚合")
            summary_comment = ""

        # 展平所有维度分数（保留原始维度名，不加[实验N]前缀）
        all_dim_scores = []
        for exp in experiment_results:
            for ds in exp.dimension_scores:
                all_dim_scores.append(ds)

        # 综合评语：优先用 Agent6 的，否则拼接各实验评语
        if not summary_comment:
            exp_comments = [
                f"{exp.experiment_number}: {exp.summary_comment}"
                for exp in experiment_results if exp.summary_comment
            ]
            summary_comment = "\n".join(exp_comments) if exp_comments else "多实验评分完成"

        # 总分 = 各实验平均分（规范化由 ScoreResult._normalize 处理）
        avg_score = (
            sum(e.total_score for e in experiment_results) / len(experiment_results)
            if experiment_results else 0.0
        )

        result = ScoreResult(
            student_id=report.student_id,
            filename=report.filename,
            experiment_scores=experiment_results,
            dimension_scores=all_dim_scores,
            total_score=avg_score,
            total_max=float(rubric.total_score),
            summary_comment=summary_comment,
        )
        logger.info(f"[Agent6] 聚合完成: {report.filename} 总分={avg_score:.1f}, {len(experiment_results)}个实验")
        return {"result": result}

    # ── 降级方案 ───────────────────────────────────────────────────

    @staticmethod
    def _direct_assemble(report: Report, dim_scores: list[dict],
                         rubric: Rubric) -> ScoreResult:
        dss = []
        for s in dim_scores:
            ds = DimensionScore(
                dimension=s.get("dimension", ""),
                score=float(s.get("score", 0)),
                max_score=float(s.get("max_score", 0)),
                reason=s.get("reason", ""),
            )
            if s.get("error"):
                ds._error = s["error"]
            dss.append(ds)
        return ScoreResult(
            student_id=report.student_id,
            student_name=report.student_name,
            filename=report.filename,
            dimension_scores=dss,
            total_max=float(rubric.total_score),
            summary_comment="汇总裁判异常，已直接汇总各维度分数。",
        )

    @staticmethod
    def _fallback_result(report: Report, rubric: Rubric,
                         error_msg: str) -> ScoreResult:
        placeholder_dims = [
            DimensionScore(
                dimension=d.name,
                score=float(d.weight or 10) * 0.5,
                max_score=float(d.weight or 10),
                reason=f"评分异常（{error_msg[:80]}），系统生成平均分",
            )
            for d in rubric.dimensions
        ]
        return ScoreResult(
            student_id=report.student_id,
            student_name=report.student_name,
            filename=report.filename,
            dimension_scores=placeholder_dims,
            total_max=float(rubric.total_score),
            summary_comment=f"AI 评分失败：{error_msg}",
        )

    @staticmethod
    def _empty_report_result(report: Report, rubric: Rubric) -> ScoreResult:
        placeholder_dims = [
            DimensionScore(
                dimension=d.name,
                score=0.0,
                max_score=float(d.weight or 10),
                reason="自动拒绝：报告内容为空",
            )
            for d in rubric.dimensions
        ]
        return ScoreResult(
            student_id=report.student_id,
            student_name=report.student_name,
            filename=report.filename,
            dimension_scores=placeholder_dims,
            total_max=float(rubric.total_score),
            summary_comment="自动拒绝：报告内容为空",
        )

    # ── 对外接口 ───────────────────────────────────────────────────

    async def score_single(self, report: Report, rubric: Rubric,
                           report_type: ReportType,
                           progress_callback=None) -> ScoreResult:
        """对单个报告执行评分流水线。"""
        if self._graph is None:
            self._graph = self._build_graph()

        initial: GraphState = {
            "report": report,
            "rubric": rubric,
            "report_type": report_type,
            "extraction": None,
            "experiment_numbers": [],
            "experiment_results": [],
            "result": None,
            "errors": [],
        }

        status_map = {
            "agent2_extract": ("提取内容...", 15),
            "detect_experiments": ("检测实验数据...", 20),
            "parse_format": ("解析报告格式...", 30),
            "score_single": ("文本评判中...", 70),
            "score_experiments": ("多实验评分中...", 50),
            "agent6_aggregate": ("汇总评分结果...", 85),
        }

        final_state = None
        async for state in self._graph.astream(initial):
            final_state = state
            
            if progress_callback:
                current_node = None
                for key in state:
                    if key in status_map:
                        current_node = key
                        break
                
                if current_node:
                    message, percentage = status_map.get(current_node, (f"{current_node} 执行中...", 50))
                    await progress_callback({
                        "type": "progress",
                        "percentage": percentage,
                        "message": message,
                        "filename": report.filename,
                    })

        if final_state:
            logger.info(f"[score_single] final_state keys: {list(final_state.keys())}")
            result_val = final_state.get("result")
            logger.info(f"[score_single] result value type: {type(result_val)}, is None: {result_val is None}")
            
            if result_val is None:
                logger.error(f"[score_single] result is None! final_state content: {final_state}")
                for key in final_state:
                    val = final_state[key]
                    if hasattr(val, '__dict__'):
                        logger.info(f"  {key}: {type(val).__name__} = {val.__dict__}")
                    else:
                        logger.info(f"  {key}: {type(val)} = {val}")
            
            if progress_callback:
                await progress_callback({
                    "type": "progress",
                    "percentage": 100,
                    "message": f"{report.filename} 评分完成",
                    "filename": report.filename,
                })
            return result_val or self._fallback_result(
                report, rubric, "流水线未产生评分结果",
            )
        
        return self._fallback_result(report, rubric, "流水线未产生评分结果")

    async def score_all(self, reports: list[Report], rubric: Rubric,
                        report_type: ReportType,
                        max_concurrency: int = 8,
                        progress_callback=None) -> tuple[list[ScoreResult], list[dict]]:
        """批量评分多个报告，受并发度限制。"""
        sem = asyncio.Semaphore(max_concurrency)
        total_reports = len(reports)
        completed_count = 0

        if progress_callback:
            await progress_callback({
                "type": "progress",
                "total": total_reports,
                "completed": 0,
                "percentage": 0,
                "message": "开始评分...",
            })

        async def _score_one(report: Report) -> ScoreResult:
            nonlocal completed_count
            async with sem:
                logger.info(f"[Orchestrator] 开始评分: {report.filename}")
                try:
                    async def _progress_cb(event):
                        event["total_reports"] = total_reports
                        event["completed_count"] = completed_count
                        if progress_callback:
                            await progress_callback(event)
                    
                    result = await self.score_single(report, rubric, report_type, _progress_cb)
                    completed_count += 1
                    if progress_callback:
                        await progress_callback({
                            "type": "progress",
                            "total": total_reports,
                            "completed": completed_count,
                            "percentage": int(completed_count / total_reports * 100),
                            "filename": report.filename,
                            "message": f"已完成 {completed_count}/{total_reports} 份报告",
                        })
                    return result
                except Exception as e:
                    completed_count += 1
                    logger.error(f"[Orchestrator] 评分失败 {report.filename}: {e}")
                    return self._fallback_result(report, rubric, str(e)[:200])

        tasks = []
        for r in reports:
            if not r.text or len(r.text.strip()) < 10:
                logger.warning(f"[Orchestrator] 报告内容为空: {r.filename}")
                tasks.append(self._empty_report_result(r, rubric))
            else:
                tasks.append(_score_one(r))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        scores: list[ScoreResult] = []
        errors: list[dict] = []
        for report, res in zip(reports, results):
            if isinstance(res, ScoreResult):
                scores.append(res)
                for ds in res.dimension_scores:
                    if getattr(ds, "_error", None):
                        errors.append({
                            "filename": report.filename,
                            "dimension": ds.dimension,
                            "error": ds._error,
                        })
            elif isinstance(res, Exception):
                errors.append({"filename": report.filename, "error": str(res)[:200]})
                scores.append(self._fallback_result(report, rubric, str(res)[:200]))
            else:
                scores.append(self._fallback_result(report, rubric, "未知错误"))

        return scores, errors
