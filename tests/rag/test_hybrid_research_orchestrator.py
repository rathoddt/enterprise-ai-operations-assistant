import asyncio
from unittest.mock import AsyncMock, Mock

from app.llm.schemas import LLMResult
from app.rag.hybrid_research_orchestrator import HybridResearchOrchestrator
from app.rag.hybrid_schemas import HybridResearchRequest
from app.rag.schemas import DocumentChunk
from app.web_search.schemas import WebSearchResponse, WebSearchResult


def _llm_result(provider: str, answer: str) -> LLMResult:
    return LLMResult(answer=answer, provider=provider, model="test-model")


def _orchestrator(chunks, web_results=None):
    retrieval = Mock()
    retrieval.retrieve = AsyncMock(return_value=chunks)
    web_search = Mock()
    web_search.search = AsyncMock(
        return_value=WebSearchResponse(
            query="question here",
            provider="tavily",
            results=web_results or [],
        )
    )
    openai = Mock()
    openai.generate = AsyncMock(
        return_value=_llm_result("openai", "GPT response [W1]")
    )
    anthropic = Mock()
    anthropic.generate = AsyncMock(
        side_effect=[
            _llm_result("anthropic", "Claude response [W1]"),
            _llm_result("anthropic", "Synthesis [W1]"),
        ]
    )
    registry = Mock()
    registry.get_provider.side_effect = {"openai": openai, "anthropic": anthropic}.get
    return (
        HybridResearchOrchestrator(retrieval, registry, web_search),
        retrieval,
        web_search,
        openai,
        anthropic,
    )


def test_uses_web_fallback_and_sends_same_evidence_to_both_models():
    web_result = WebSearchResult(
        title="Reference",
        url="https://example.com/reference",
        content="Relevant evidence.",
        score=0.9,
    )
    orchestrator, _, web_search, openai, anthropic = _orchestrator(
        [], [web_result]
    )

    response = asyncio.run(
        orchestrator.answer(HybridResearchRequest(question="question here"))
    )

    assert response.retrieval_status == "insufficient"
    assert response.web_fallback_used is True
    assert response.web_sources[0].source_id == "W1"
    assert response.synthesis == "Synthesis [W1]"
    assert response.markdown_content.find("Synthesis [W1]") >= 0
    assert response.markdown_filename.endswith(".md")
    assert response.markdown_generated_at.tzinfo is not None
    web_search.search.assert_awaited_once()
    gpt_prompt = openai.generate.await_args.kwargs["user_prompt"]
    claude_prompt = anthropic.generate.await_args_list[0].kwargs["user_prompt"]
    assert gpt_prompt == claude_prompt
    assert "[W1]" in gpt_prompt
    synthesis_prompt = anthropic.generate.await_args_list[1].kwargs["user_prompt"]
    assert "draft, not a source" in synthesis_prompt
    assert "original evidence identifiers" in synthesis_prompt


def test_skips_web_search_when_document_evidence_is_retrieved():
    chunk = DocumentChunk(
        chunk_id="chunk-1",
        document_id="doc-1",
        chunk_index=0,
        text="Document evidence.",
        token_count=3,
        page_number=1,
    )
    orchestrator, _, web_search, _, _ = _orchestrator(
        [{"chunk": chunk, "score": 0.9}]
    )

    response = asyncio.run(
        orchestrator.answer(HybridResearchRequest(question="question here"))
    )

    assert response.retrieval_status == "sufficient"
    assert response.web_fallback_used is False
    assert response.document_sources[0].source_id == "S1"
    web_search.search.assert_not_awaited()


def test_low_scoring_document_evidence_triggers_web_fallback():
    chunk = DocumentChunk(
        chunk_id="chunk-weak",
        document_id="doc-1",
        chunk_index=0,
        text="Possibly relevant evidence.",
        token_count=3,
    )
    web_result = WebSearchResult(
        title="Reference",
        url="https://example.com/reference",
        content="Additional evidence.",
    )
    orchestrator, _, web_search, _, _ = _orchestrator(
        [{"chunk": chunk, "score": 0.3}], [web_result]
    )

    response = asyncio.run(
        orchestrator.answer(HybridResearchRequest(question="question here"))
    )

    assert response.retrieval_status == "insufficient"
    assert response.web_fallback_used is True
    assert response.document_sources[0].source_id == "S1"
    assert response.web_sources[0].source_id == "W1"
    web_search.search.assert_awaited_once()


def test_empty_web_fallback_still_reports_that_search_was_attempted():
    orchestrator, _, web_search, _, _ = _orchestrator([])

    response = asyncio.run(
        orchestrator.answer(HybridResearchRequest(question="question here"))
    )

    assert response.web_fallback_used is True
    assert response.web_sources == []
    assert "Web fallback returned no source records." in response.markdown_content
    web_search.search.assert_awaited_once()


def test_empty_synthesis_fails_without_returning_an_artifact():
    orchestrator, _, _, _, anthropic = _orchestrator([])
    anthropic.generate.side_effect = [
        _llm_result("anthropic", "Claude draft"),
        _llm_result("anthropic", "   "),
    ]

    import pytest

    with pytest.raises(RuntimeError, match="empty response"):
        asyncio.run(
            orchestrator.answer(
                HybridResearchRequest(question="question here")
            )
        )
