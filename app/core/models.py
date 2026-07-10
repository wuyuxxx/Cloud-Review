# Pydantic models — the shared data contract across the entire system
from pydantic import BaseModel, Field, model_validator
from typing import Optional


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
        if self.max_score and self.score > self.max_score:
            self.score = self.max_score
        return self


class ScoreResult(BaseModel):
    student_id: str = Field(default="", description="学生姓名/标识")
    filename: str = Field(default="", description="原始文件名")
    dimension_scores: list[DimensionScore] = Field(default_factory=list)
    total_score: float = Field(default=0.0)
    total_max: float = Field(default=100.0)
    summary_comment: str = Field(default="", description="总体评语")

    @model_validator(mode='after')
    def _normalize(self):
        # 从各维度实际分数重新计算总分
        total = sum(
            min(ds.score, ds.max_score) if ds.max_score else ds.score
            for ds in self.dimension_scores
        )
        total = min(total, self.total_max)

        # 硬性区间钳制：正常评分保障在 70-95 之间（得 0 分表示异常/自动拒绝，不钳制）
        if total > 0:
            if total < 70:
                total = 70.0
            elif total > 95:
                total = 95.0

        self.total_score = total

        # 总评缺失时自动补全
        if not self.summary_comment.strip():
            self.summary_comment = (
                f"报告最终得分 {total:.1f}/{self.total_max:.1f}。"
                f"系统已根据各维度评分自动生成总评。"
            )

        return self
