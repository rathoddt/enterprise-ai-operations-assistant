from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.llm.schemas import LLMMetadata
from app.models.schemas import RAGSource


class HybridResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=2000)
    document_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.2, ge=0.0, le=1.0)
    sufficiency_score: float = Field(default=0.5, ge=0.0, le=1.0)
    web_max_results: int = Field(default=5, ge=1, le=10)


class WebSource(BaseModel):
    source_id: str
    title: str
    url: str
    content: str
    score: float | None = None
    published_date: str | None = None


class HybridResearchResponse(BaseModel):
    question: str
    status: Literal["success"]
    retrieval_status: Literal["sufficient", "insufficient"]
    web_fallback_used: bool
    document_sources: list[RAGSource] = Field(default_factory=list)
    web_sources: list[WebSource] = Field(default_factory=list)
    gpt_answer: str
    gpt_metadata: LLMMetadata
    claude_answer: str
    claude_metadata: LLMMetadata
    synthesis: str
    synthesis_metadata: LLMMetadata
    markdown_content: str = Field(min_length=1)
    markdown_filename: str = Field(min_length=1)
    markdown_generated_at: datetime
