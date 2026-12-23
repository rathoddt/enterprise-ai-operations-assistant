from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


def test_hybrid_result_previews_and_offers_markdown_download():
    markdown = "# Research\n\nFinal answer [W1].\n"
    response = {
        "question": "Compare these sources",
        "retrieval_status": "insufficient",
        "web_fallback_used": True,
        "document_sources": [],
        "web_sources": [{
            "source_id": "W1",
            "title": "Example source",
            "url": "https://example.com/source",
            "content": "Evidence excerpt.",
        }],
        "gpt_answer": "GPT answer [W1]",
        "gpt_metadata": {
            "provider": "openai",
            "model": "gpt-5",
            "status": "success",
        },
        "claude_answer": "Claude answer [W1]",
        "claude_metadata": {
            "provider": "anthropic",
            "model": "claude-sonnet-5-5",
            "status": "success",
        },
        "synthesis": "Final answer [W1]",
        "synthesis_metadata": {
            "provider": "anthropic",
            "model": "claude-sonnet-5-5",
            "status": "success",
        },
        "markdown_content": markdown,
        "markdown_filename": "hybrid_research_test.md",
        "markdown_generated_at": "2026-11-18T00:00:00Z",
    }

    with patch(
        "frontend.api_client.send_hybrid_research",
        return_value=response,
    ) as send_research:
        app = AppTest.from_file(
            Path(__file__).resolve().parents[1] / "frontend" / "streamlit_app.py",
            default_timeout=20,
        ).run()
        app.radio(key="request_mode").set_value("Document RAG").run()
        app.text_area(key="user_prompt").set_value("Compare these sources")
        app.form_submit_button[0].click().run()

    assert not app.exception
    send_research.assert_called_once()
    assert app.download_button
    assert app.download_button[0].label == "Download Markdown"
    assert any("Final answer [W1]" in item.value for item in app.markdown)
    assert any("Artifact generated at" in item.value for item in app.caption)
    assert app.link_button[0].url == "https://example.com/source"
