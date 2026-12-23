import pytest

from app.rag.schemas import KnowledgePublicationCandidate
from app.rag.markdown_generator import MarkdownGenerator
from app.llm.schemas import LLMMetadata
from app.models.schemas import RAGSource
from app.rag.hybrid_schemas import WebSource


def create_candidate(**overrides):
    data = {
        "original_question": "Which IT companies operate in Navi Mumbai?",
        "answer": "Several IT companies operate in Navi Mumbai.",
        "knowledge_category": "company_research",
        "producer_type": "llm",
        "producer_name": "GPT-5",
        "operation_name": None,
        "source_request_id": "request-123",
        "provider": "openai",
        "model": "gpt-5",
        "publication_reason": "Relevant company research",
        "approved_for_publication": True,
    }

    data.update(overrides)
    return KnowledgePublicationCandidate(**data)


def test_generate_markdown_document():
    generator = MarkdownGenerator()
    candidate = create_candidate()

    result = generator.generate(candidate)

    assert result.startswith("---\n")
    assert "# Which IT companies operate in Navi Mumbai?" in result
    assert "## Research Answer" in result
    assert "Several IT companies operate in Navi Mumbai." in result
    assert "knowledge_category: company_research" in result
    assert "producer_type: llm" in result
    assert "status: published" in result


def test_generate_markdown_with_source_references():
    generator = MarkdownGenerator()
    candidate = create_candidate()

    sources = [
        "https://example.com/companies",
        "https://example.com/locations",
    ]

    result = generator.generate(candidate, sources)

    assert "https://example.com/companies" in result
    assert "https://example.com/locations" in result


def test_generate_markdown_without_sources():
    generator = MarkdownGenerator()
    candidate = create_candidate()

    result = generator.generate(candidate)

    assert "No external sources provided." in result


def test_generate_markdown_for_agent():
    generator = MarkdownGenerator()

    candidate = create_candidate(
        producer_type="agent",
        producer_name="CompanyResearchAgent",
        operation_name="company_discovery",
    )

    result = generator.generate(candidate)

    assert "producer_type: agent" in result
    assert "CompanyResearchAgent" in result
    assert "company_discovery" in result


def test_yaml_metadata_escapes_special_characters():
    generator = MarkdownGenerator()

    candidate = create_candidate(
        producer_name='Research "Assistant": Mumbai',
        source_request_id="request-456",
    )

    result = generator.generate(candidate)

    assert 'producer_name: "Research \\"Assistant\\": Mumbai"' in result
    assert 'source_request_id: "request-456"' in result


def test_generate_markdown_returns_trailing_newline():
    generator = MarkdownGenerator()
    candidate = create_candidate()

    result = generator.generate(candidate)

    assert result.endswith("\n")


def test_generate_hybrid_research_artifact_preserves_synthesis_and_sources():
    generator = MarkdownGenerator()
    document_source = RAGSource(
        source_id="S1",
        document_id="doc-1",
        chunk_id="chunk-1",
        chunk_index=0,
        page_number=2,
        similarity_score=0.82,
        excerpt="Document excerpt.",
    )
    web_source = WebSource(
        source_id="W1",
        title="Research reference",
        url="https://example.com/research?q=hybrid answer",
        content="Web excerpt.",
        score=0.91,
        published_date="2026-11-18",
    )
    metadata = LLMMetadata(
        provider="anthropic",
        model="claude-sonnet-5-5",
        status="success",
        request_id="request-1",
        input_tokens=120,
        output_tokens=80,
    )

    artifact = generator.generate_hybrid_research(
        question="What does the evidence show?",
        synthesis="The final answer cites [S1] and [W1].",
        retrieval_status="insufficient",
        web_fallback_used=True,
        document_sources=[document_source],
        web_sources=[web_source],
        model_metadata={"Claude synthesis": metadata},
    )

    assert "publication_status: unpublished" in artifact.content
    assert "The final answer cites [S1] and [W1]." in artifact.content
    assert "#### [S1] Document doc-1" in artifact.content
    assert "Document excerpt." in artifact.content
    assert "#### [W1] Research reference" in artifact.content
    assert "[Research reference](https://example.com/research?q=hybrid%20answer)" in artifact.content
    assert "Web excerpt." in artifact.content
    assert "Web search fallback attempted: **yes**" in artifact.content
    assert "claude-sonnet-5-5" in artifact.content
    assert artifact.filename.endswith(".md")
    assert "/" not in artifact.filename and "\\" not in artifact.filename
    assert artifact.generated_at.tzinfo is not None
    assert artifact.content.endswith("\n")


def test_hybrid_artifact_rejects_empty_synthesis():
    generator = MarkdownGenerator()

    with pytest.raises(ValueError, match="without a synthesis"):
        generator.generate_hybrid_research(
            question="Question",
            synthesis="   ",
            retrieval_status="insufficient",
            web_fallback_used=False,
            document_sources=[],
            web_sources=[],
            model_metadata={},
        )
