import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit
from uuid import uuid4

from app.llm.schemas import LLMMetadata
from app.models.schemas import RAGSource
from app.rag.schemas import KnowledgePublicationCandidate
from app.rag.hybrid_schemas import WebSource


@dataclass(frozen=True)
class GeneratedMarkdownArtifact:
    content: str
    filename: str
    generated_at: datetime


class MarkdownGenerator:
    """Generate structured Markdown documents from approved research."""

    def generate(
        self,
        candidate: KnowledgePublicationCandidate,
        source_references: list[str] | None = None,
    ) -> str:
        """Generate a Markdown document from a publication candidate."""

        research_date = datetime.now(timezone.utc).isoformat()

        def yaml_string(value: str) -> str:
            # JSON double-quoted strings are valid YAML scalars.
            return json.dumps(value, ensure_ascii=False)

        sources = source_references or []

        source_section = (
            "\n".join(f"- {source}" for source in sources)
            if sources
            else "- No external sources provided."
        )

        operation = candidate.operation_name or "Not applicable"

        markdown = f"""---
document_type: research_result
knowledge_category: {candidate.knowledge_category}
producer_type: {candidate.producer_type}
producer_name: {yaml_string(candidate.producer_name)}
research_date: {yaml_string(research_date)}
source_request_id: {yaml_string(candidate.source_request_id)}
provider: {yaml_string(candidate.provider)}
model: {yaml_string(candidate.model)}
status: published
---

# {candidate.original_question}

## Research Answer

{candidate.answer}

## Research Metadata

- **Knowledge Category:** {candidate.knowledge_category}
- **Producer Type:** {candidate.producer_type}
- **Producer Name:** {candidate.producer_name}
- **Operation Name:** {operation}
- **Provider:** {candidate.provider}
- **Model:** {candidate.model}
- **Source Request ID:** {candidate.source_request_id}
- **Research Date:** {research_date}
- **Publication Reason:** {candidate.publication_reason}

## Sources

{source_section}
"""

        return markdown.strip() + "\n"

    def generate_hybrid_research(
        self,
        *,
        question: str,
        synthesis: str,
        retrieval_status: str,
        web_fallback_used: bool,
        document_sources: list[RAGSource],
        web_sources: list[WebSource],
        model_metadata: dict[str, LLMMetadata],
    ) -> GeneratedMarkdownArtifact:
        """Create an unpublished Markdown artifact from hybrid research."""

        if not synthesis or not synthesis.strip():
            raise ValueError("Cannot generate an artifact without a synthesis")

        generated_at = datetime.now(timezone.utc)
        timestamp = generated_at.strftime("%Y%m%dT%H%M%SZ")
        filename = f"hybrid_research_{timestamp}_{uuid4().hex[:8]}.md"

        def inline_text(value: str) -> str:
            return re.sub(r"([\\`*_{}\[\]()#+.!|>])", r"\\\1", value)

        def fenced_text(value: str) -> str:
            longest = max(
                (len(match.group(0)) for match in re.finditer(r"`+", value)),
                default=0,
            )
            fence = "`" * max(3, longest + 1)
            return f"{fence}text\n{value}\n{fence}"

        def source_link(title: str, url: str) -> str:
            try:
                parsed = urlsplit(url)
            except ValueError:
                return f"{inline_text(title)} — `{url}`"
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                return f"{inline_text(title)} — `{url}`"
            safe_url = quote(url, safe=":/?#[]@!$&'()*+,;=%")
            return f"[{inline_text(title)}]({safe_url})"

        def metadata_lines(label: str, metadata: LLMMetadata) -> list[str]:
            lines = [
                f"- **{label}:** {metadata.provider} / {metadata.model}",
                f"  - Status: {metadata.status}",
            ]
            if metadata.latency_ms is not None:
                lines.append(f"  - Latency: {metadata.latency_ms} ms")
            if metadata.input_tokens is not None:
                lines.append(f"  - Input tokens: {metadata.input_tokens}")
            if metadata.output_tokens is not None:
                lines.append(f"  - Output tokens: {metadata.output_tokens}")
            if metadata.request_id:
                lines.append(f"  - Request ID: `{metadata.request_id}`")
            if metadata.finish_reason:
                lines.append(f"  - Finish reason: {metadata.finish_reason}")
            if metadata.is_truncated:
                lines.append("  - **Warning:** response may be incomplete")
            if metadata.incomplete_reason:
                lines.append(f"  - Incomplete reason: {metadata.incomplete_reason}")
            return lines

        lines = [
            "---",
            "document_type: hybrid_research_artifact",
            f"generated_at: {json.dumps(generated_at.isoformat())}",
            f"retrieval_status: {retrieval_status}",
            f"web_fallback_used: {str(web_fallback_used).lower()}",
            "publication_status: unpublished",
            "---",
            "",
            "# Hybrid research",
            "",
            "## Research question",
            "",
            fenced_text(question),
            "",
            "## Final Claude synthesis",
            "",
            synthesis.strip(),
            "",
            "## Retrieval and limitations",
            "",
            f"- Document retrieval status: **{retrieval_status}**",
            f"- Web search fallback attempted: **{'yes' if web_fallback_used else 'no'}**",
        ]

        if retrieval_status == "insufficient":
            lines.append(
                "- Retrieved document evidence did not meet the configured sufficiency threshold."
            )
        if web_fallback_used and not web_sources:
            lines.append("- Web fallback returned no source records.")

        lines.extend(["", "## Research metadata", ""])
        for label, metadata in model_metadata.items():
            lines.extend(metadata_lines(label, metadata))

        lines.extend(["", "## Sources", ""])
        if document_sources:
            lines.extend(["### Documents", ""])
            for source in document_sources:
                lines.extend([
                    f"#### [{source.source_id}] Document {inline_text(source.document_id)}",
                    "",
                    f"- Chunk ID: `{inline_text(source.chunk_id)}`",
                    f"- Chunk index: {source.chunk_index}",
                    f"- Page: {source.page_number if source.page_number is not None else 'Not available'}",
                    f"- Similarity score: {source.similarity_score:.4f}",
                ])
                if source.excerpt:
                    lines.extend(["", "Excerpt:", "", fenced_text(source.excerpt)])
                lines.append("")

        if web_sources:
            lines.extend(["### Web", ""])
            for source in web_sources:
                title = source.title or source.url
                lines.extend([
                    f"#### [{source.source_id}] {inline_text(title)}",
                    "",
                    f"- URL: {source_link(title, source.url)}",
                    f"- Published: {source.published_date or 'Not available'}",
                ])
                if source.score is not None:
                    lines.append(f"- Search score: {source.score:.4f}")
                if source.content:
                    lines.extend(["", "Source excerpt:", "", fenced_text(source.content)])
                lines.append("")

        if not document_sources and not web_sources:
            lines.append("No source records were returned.")

        return GeneratedMarkdownArtifact(
            content="\n".join(lines).rstrip() + "\n",
            filename=filename,
            generated_at=generated_at,
        )
