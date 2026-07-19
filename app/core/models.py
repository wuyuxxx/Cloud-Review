# Pydantic models — the shared data contract across the entire system
from pydantic import BaseModel, Field, model_validator
from typing import Optional
from enum import Enum
from typing import TypedDict, List, Literal


class ReportType(str, Enum):
    """报告类型 — 用户手工选择，影响所有下游 agent 的 prompt 模板"""
    project_report = "project_report"
    experiment_report = "experiment_report"
    course_paper = "course_paper"
    other = "other"

    @property
    def label_cn(self) -> str:
        return {
            "project_report": "项目报告",
            "experiment_report": "实验报告",
            "course_paper": "课程论文",
            "other": "其他（通用）",
        }[self.value]


class Dimension(BaseModel):
    name: str = Field(description="评分维度名称，如'项目完整性'")
    weight: Optional[int] = Field(default=None, description="权重（百分比 0-100），可为空由系统分配")
    criteria: str = Field(description="评分标准描述")


class Rubric(BaseModel):
    dimensions: list[Dimension] = Field(description="评分维度列表")
    total_score: int = Field(default=100, description="总分")


class ImageBlock(BaseModel):
    index: int
    path: str = ""  # absolute path to the extracted image file
    mime_type: str = "image/png"
    nearby_text: str = ""


class Report(BaseModel):
    id: str = Field(description="报告唯一标识")
    filename: str = Field(description="原始文件名")
    text: str = Field(description="提取的纯文本内容")
    images: list[ImageBlock] = Field(default_factory=list)
    student_id: str = Field(default="")
    student_name: str = Field(default="")
    extract_dir: str = Field(default="", description="解压目录路径，用于按需读取图片")


class DimensionScore(BaseModel):
    dimension: str = Field(default="", description="维度名称")
    score: float = Field(default=0.0, description="该维度得分")
    max_score: float = Field(default=0.0, description="该维度满分")
    reason: str = Field(default="", description="评分理由（为什么给这个分数）")

    @model_validator(mode='after')
    def _normalize(self):
        if not self.reason.strip():
            self.reason = "由于模型响应被截断或遗漏，该评分理由由系统自动补全。"
        # 取整，不允许小数
        self.score = round(self.score)
        self.max_score = round(self.max_score)
        if self.max_score and self.score > self.max_score:
            self.score = self.max_score
        # 维度分至少 1 分，不允许 0 分
        if self.max_score and self.score < 1:
            self.score = 1.0
        return self


class ExperimentScore(BaseModel):
    """单个实验的评分结果"""
    experiment_number: str = Field(default="", description="实验编号")
    dimension_scores: list[DimensionScore] = Field(default_factory=list)
    total_score: float = Field(default=0.0)
    total_max: float = Field(default=100.0)
    summary_comment: str = Field(default="")


class ScoreResult(BaseModel):
    student_id: str = Field(default="", description="学生学号")
    student_name: str = Field(default="", description="学生姓名")
    filename: str = Field(default="", description="原始文件名")
    experiment_number: str = Field(default="", description="实验编号，如实验一/实验二/实验N（单实验时使用）")
    experiment_scores: list[ExperimentScore] = Field(default_factory=list, description="多实验评分详情")
    dimension_scores: list[DimensionScore] = Field(default_factory=list)
    total_score: float = Field(default=0.0)
    total_max: float = Field(default=100.0)
    summary_comment: str = Field(default="", description="总体评语")

    @model_validator(mode='after')
    def _normalize(self):

        def _round_scores(ds_list):
            for d in ds_list:
                d.score = round(d.score)

        if self.experiment_scores:
            for exp in self.experiment_scores:
                raw = sum(
                    min(ds.score, ds.max_score) if ds.max_score else ds.score
                    for ds in exp.dimension_scores
                )
                if raw > 0 and (raw < 70 or raw > 95):
                    target = 70.0 if raw < 70 else 95.0
                    ratio = target / raw
                    for ds in exp.dimension_scores:
                        scaled = ds.score * ratio
                        ds.score = min(scaled, ds.max_score) if ds.max_score else scaled
                    _round_scores(exp.dimension_scores)
                    exp.total_score = sum(ds.score for ds in exp.dimension_scores)
                elif raw == 0 and exp.dimension_scores:
                    for ds in exp.dimension_scores:
                        ds.score = min(round(ds.max_score * 0.6), ds.max_score) if ds.max_score else 0.0
                    exp.total_score = sum(ds.score for ds in exp.dimension_scores)

            # 各实验平均分（排除全失败的实验）
            valid_scores = [e.total_score for e in self.experiment_scores if e.total_score > 0]
            avg = sum(valid_scores) / len(valid_scores) if valid_scores else 0.0
            if avg > 0 and (avg < 70 or avg > 95):
                correction = 70.0 / avg if avg < 70 else 95.0 / avg
                for exp in self.experiment_scores:
                    if exp.total_score > 0:
                        exp.total_score = min(exp.total_score * correction, exp.total_max)
                        for ds in exp.dimension_scores:
                            scaled = ds.score * correction
                            ds.score = min(scaled, ds.max_score) if ds.max_score else scaled
                        _round_scores(exp.dimension_scores)
                        exp.total_score = sum(ds.score for ds in exp.dimension_scores)
                avg = 70.0 if avg < 70 else 95.0

            # 同步 flat dimension_scores（取各实验维度分数的平均值，取整）
            from collections import defaultdict
            dim_map = defaultdict(list)
            for exp in self.experiment_scores:
                for ds in exp.dimension_scores:
                    dim_map[ds.dimension].append(ds)
            self.dimension_scores = []
            for dim_name, ds_list in dim_map.items():
                avg_score = sum(ds.score for ds in ds_list) / len(ds_list)
                self.dimension_scores.append(DimensionScore(
                    dimension=dim_name,
                    score=round(avg_score),
                    max_score=ds_list[0].max_score,
                    reason=ds_list[0].reason,
                ))

            self.total_score = min(round(avg), self.total_max)
        else:
            total = sum(
                min(ds.score, ds.max_score) if ds.max_score else ds.score
                for ds in self.dimension_scores
            )
            total = min(total, self.total_max)
            if total > 0 and (total < 70 or total > 95):
                target = 70.0 if total < 70 else 95.0
                ratio = target / total
                for ds in self.dimension_scores:
                    scaled = ds.score * ratio
                    ds.score = min(scaled, ds.max_score) if ds.max_score else scaled
                _round_scores(self.dimension_scores)
                total = target
            elif total == 0 and self.dimension_scores:
                for ds in self.dimension_scores:
                    ds.score = min(round(ds.max_score * 0.6), ds.max_score) if ds.max_score else 0.0
                total = sum(ds.score for ds in self.dimension_scores)
            self.total_score = round(total)

        # === 最终校验：维度分取整 + 禁止满分 + 总和=总分 ===
        def _sync_dim_scores(ds_list, target_total):
            """取整、禁止满分、确保总和匹配目标总分。"""
            if not ds_list or target_total <= 0:
                return
            target = int(target_total)
            # 1) 取整并限制不超过 max_score-1
            for ds in ds_list:
                ds.score = round(ds.score)
                if ds.max_score and ds.score >= ds.max_score:
                    ds.score = max(int(ds.max_score) - 1, 1)
            # 2) 修正总和偏差：反复调整最大维度
            for _ in range(5):
                cur = sum(int(ds.score) for ds in ds_list)
                if cur == target:
                    break
                diff = target - cur
                candidates = [
                    i for i, ds in enumerate(ds_list)
                    if not ds.max_score or ds.score + diff <= ds.max_score - 1
                ]
                if not candidates:
                    candidates = list(range(len(ds_list)))
                idx = max(candidates, key=lambda i: ds_list[i].score)
                ds_list[idx].score = max(1, ds_list[idx].score + diff)
            # 3) 最终修正异常值
            for ds in ds_list:
                ds.score = int(ds.score)
                if ds.max_score and ds.score >= ds.max_score:
                    ds.score = max(int(ds.max_score) - 1, 1)
                if ds.score < 1:
                    ds.score = 1

        _sync_dim_scores(self.dimension_scores, self.total_score)
        for exp in self.experiment_scores:
            _sync_dim_scores(exp.dimension_scores, exp.total_score)

        if not self.summary_comment.strip():
            self.summary_comment = (
                f"报告最终得分 {int(self.total_score)}/{int(self.total_max)}分。"
                f"系统已根据各维度评分自动生成总评。"
            )

        return self


# ────────── Agent pipeline 数据模型 ──────────

class ImageAnalysis(BaseModel):
    """Agent 2: 单张图片分析结果"""
    index: int = Field(description="图片索引")
    description: str = Field(default="", description="图片内容文字描述")
    has_caption: bool = Field(default=False, description="是否有标题/编号")
    is_referenced: bool = Field(default=False, description="是否在正文中被引用")
    relevance: str = Field(default="medium", description="high/medium/low 与报告主题的相关度")


class ContentExtraction(BaseModel):
    """Agent 2: 多模态内容提取的完整输出，按报告类型动态组装"""
    text_summary: str = Field(default="", description="文本摘要")
    images: list[ImageAnalysis] = Field(default_factory=list)
    extra: dict = Field(default_factory=dict, description="报告类型特定的额外字段")


class EvidenceItem(BaseModel):
    """Agent 3: 单个证据项"""
    text: str = Field(default="", description="证据文本片段")
    source_section: str = Field(default="", description="来源章节")
    supporting_image_indices: list[int] = Field(default_factory=list)


class EvidenceMapping(BaseModel):
    """Agent 3: 每个维度的证据映射"""
    dimension: str = Field(description="维度名称（与 Rubric 一致）")
    evidences: list[EvidenceItem] = Field(default_factory=list)
    support_level: str = Field(default="moderate", description="strong/moderate/weak/none 证据充分度")


class DimScoreRequest(BaseModel):
    """Agent 4: 单维度评分请求"""
    dimension: str
    max_score: float
    criteria: str
    evidences: list[EvidenceItem]
    support_level: str
    report_type: ReportType


class DimScoreResponse(BaseModel):
    """Agent 4: 单维度评分结果"""
    dimension: str
    score: float
    max_score: float
    reason: str
    error: Optional[str] = None


class JudgeRequest(BaseModel):
    """Agent 5: 汇总裁判输入"""
    student_id: str
    filename: str
    dim_scores: list[DimScoreResponse]
    total_max: float
    text_summary: str
    image_summary: str
    report_type: ReportType


# ────────── Spec §2 & §3: Block/LangGraph models ──────────

class RubricDimensionSchema(BaseModel):
    """RubricSchema 输出维度（Spec §3.1 输出结构）"""
    id: str = Field(default="", description="维度 ID，如 D001")
    name: str = Field(default="", description="维度名称")
    full_score: int = Field(default=0, description="满分分值")
    criteria: str = Field(default="", description="评分细则")
    keywords: list[str] = Field(default_factory=list, description="关键词列表")
    level: int = Field(default=1, description="层级（1=顶级, 2=子级）")
    parent_id: Optional[str] = Field(default=None, description="父维度 ID")


class RubricSchema(BaseModel):
    """结构化 Rubric 输出（Spec §3.1）"""
    dimensions: list[RubricDimensionSchema] = Field(default_factory=list)
    total_score: int = Field(default=100)
    flat_mode: bool = Field(default=False)
    parse_method: str = Field(default="table", description="table|regex|llm")


class BlockState(TypedDict):
    """Spec §3.4.1 LangGraph 全局状态容器"""
    block_id: str
    raw_text: str
    prev_50_chars: Optional[str]
    next_50_chars: Optional[str]
    confidence: float
    is_complex: bool
    document_name: str
    batch_id: str
    dimension_id: Optional[str]
    matcher_conf: Optional[float]
    initial_score: Optional[float]
    initial_conf: Optional[float]
    strict_score: Optional[float]
    lenient_score: Optional[float]
    strict_comment: Optional[str]
    lenient_comment: Optional[str]
    deep_evidence: Optional[List[str]]
    final_score: Optional[float]
    final_comment: Optional[str]
    final_evidence: Optional[List[str]]
    vision_description: Optional[str]
    vision_key_numbers: Optional[List[str]]
    score: Optional[float]
    comment: Optional[str]
    evidence: Optional[List[str]]
    source: Optional[str]
    status: Literal["pending", "scoring", "done", "error"]
    error: Optional[str]


class TeacherPatch(BaseModel):
    """Spec §3.5 教师补丁（事件溯源）"""
    block_id: str = Field(default="")
    patch_type: str = Field(default="", description="MERGE|SPLIT|SCORE_MODIFY|DIMENSION_MOVE")
    before_value: dict = Field(default_factory=dict)
    after_value: dict = Field(default_factory=dict)
