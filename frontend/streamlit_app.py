import sys
from pathlib import Path
import logging

import streamlit as st

# Add project root to Python import path
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.api_client import (
    send_chat_message,
    send_rag_qa,
    send_hybrid_research,
    upload_document,
    APIClientError,
)

from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)

# Add project root to Python import path
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


DEFAULT_SYSTEM_PROMPT = (
    "Provide a concise, well-structured answer. "
    "Use approximately 400–600 words unless the question "
    "requires more detail. Avoid unnecessary repetition."
)


# ==================================================
# PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Enterprise AI Operations Assistant",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ==================================================
# PROVIDER CONFIGURATION
# ==================================================

PROVIDERS = {
    "openai": {
        "name": "GPT-5",
        "deployment": "gpt-5",
        "icon": "🟢",
    },
    "anthropic": {
        "name": "Claude Sonnet 5.5",
        "deployment": "claude-sonnet-5-5",
        "icon": "🔵",
    },
}


# ==================================================
# SESSION STATE INITIALIZATION
# ==================================================

def initialize_session_state():

    defaults = {
        "openai_history": [],
        "anthropic_history": [],
        "openai_conversation_id": None,
        "anthropic_conversation_id": None,
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "user_prompt": "",
        "hybrid_research_history": [],
        "hybrid_research_error": None,
    }

    for key, value in defaults.items():

        if key not in st.session_state:
            st.session_state[key] = value


initialize_session_state()


# ==================================================
# HELPER: CLEAR CONVERSATION
# ==================================================

def clear_conversation():

    st.session_state["openai_history"] = []
    st.session_state["anthropic_history"] = []

    st.session_state["openai_conversation_id"] = None
    st.session_state["anthropic_conversation_id"] = None
    st.session_state["hybrid_research_history"] = []
    st.session_state["hybrid_research_error"] = None

    st.rerun()


# ==================================================
# HELPER: DISPLAY MODEL RESPONSE
# ==================================================

def display_response(message: dict):

    metadata = message.get("metadata") or {}

    if message.get("error"):

        st.error(message["content"])
        return

    st.markdown(message["content"])

    sources = message.get("sources") or []

    if sources:
        st.divider()
        st.markdown("**📚 Retrieved document sources**")

        for source in sources:
            source_id = source.get("source_id", "Unknown")

            with st.expander(
                f"{source_id} — "
                f"{source.get('document_id', 'Unknown document')}"
            ):
                st.write(
                    "**Chunk ID:**",
                    source.get("chunk_id", "Unknown"),
                )

                st.write(
                    "**Chunk index:**",
                    source.get("chunk_index"),
                )

                st.write(
                    "**Page number:**",
                    source.get("page_number") or "Not available",
                )

                st.write(
                    "**Similarity score:**",
                    source.get("similarity_score"),
                )

                st.write("**Retrieved text:**")
                st.write(source.get("excerpt", ""))

    if not metadata:
        return

    st.divider()

    metric_col1, metric_col2, metric_col3 = st.columns(3)

    latency = metadata.get("latency_ms")
    input_tokens = metadata.get("input_tokens")
    output_tokens = metadata.get("output_tokens")

    with metric_col1:

        if latency is not None:

            st.metric(
                "Latency",
                f"{latency / 1000:.2f}s",
            )

    with metric_col2:

        if input_tokens is not None:

            st.metric(
                "Input tokens",
                input_tokens,
            )

    with metric_col3:

        if output_tokens is not None:

            st.metric(
                "Output tokens",
                output_tokens,
            )

    with st.expander("Request and response details"):

        st.write(
            "**Provider:**",
            metadata.get("provider", "Unknown"),
        )

        st.write(
            "**Model:**",
            metadata.get("model", "Unknown"),
        )

        st.write(
            "**Status:**",
            metadata.get("status", "Unknown"),
        )

        st.code(
            metadata.get("request_id") or "Not available",
            language=None,
        )

        st.caption("Request ID")

        st.code(
            metadata.get("response_id") or "Not available",
            language=None,
        )

        st.caption("Response ID")

        st.write(
            "**Finish reason:**",
            metadata.get("finish_reason", "Unknown"),
        )

        if metadata.get("is_truncated", False):
            st.warning(
                "Response may be incomplete: the model reached "
                "its maximum output-token limit."
            )
        else:
            st.success("Model completed its response.")

        st.write(
            "**Incomplete reason:**",
            metadata.get("incomplete_reason") or "None"
        )


# ==================================================
# HELPER: DISPLAY CONVERSATION HISTORY
# ==================================================

def display_history(provider_key: str):

    history_key = f"{provider_key}_history"

    history = st.session_state[history_key]

    if not history:

        st.info(
            "No conversation yet. Enter a prompt below."
        )

        return

    for message in history:

        with st.chat_message(message["role"]):

            display_response(message)


# ==================================================
# HELPER: CALL A SINGLE PROVIDER
# ==================================================
def call_provider(
    provider_key: str,
    system_prompt: str,
    user_prompt: str,
    conversation_id: str | None,
    rag_mode: bool = False,
):

    if rag_mode:
        return send_rag_qa(
            question=user_prompt,
            provider=provider_key,
            system_prompt=system_prompt,
            top_k=5,
            min_score=0.2,
        )

    return send_chat_message(
        question=user_prompt,
        provider=provider_key,
        system_prompt=system_prompt,
        conversation_id=conversation_id,
    )
# ==================================================
# HELPER: SAVE PROVIDER RESULT
# ==================================================

def save_provider_result(
    provider_key: str,
    result: dict,
):

    history_key = f"{provider_key}_history"
    conversation_key = f"{provider_key}_conversation_id"

    st.session_state[conversation_key] = (
        result.get("conversation_id")
    )

    st.session_state[history_key].append({

        "role": "assistant",

        "content": result.get(
            "answer",
            "No answer returned.",
        ),

        "metadata": (
            result.get("metadata")
            or result.get("llm_metadata")
            or {}
        ),

        "sources": result.get("sources") or [],

        "rag_metadata": result.get("rag_metadata") or {},        

    })


# ==================================================
# HELPER: SAVE PROVIDER ERROR
# ==================================================

def save_provider_error(
    provider_key: str,
    error: str,
):

    history_key = f"{provider_key}_history"

    st.session_state[history_key].append({

        "role": "assistant",

        "content": error,

        "error": True,

    })


# ==================================================
# HELPER: EXECUTE MODEL REQUESTS
# ==================================================

def execute_requests(
    selected_providers: list,
    system_prompt: str,
    user_prompt: str,
    rag_mode: bool = False,
):

    # All Streamlit session state access happens
    # on the main Streamlit script thread.

    conversation_ids = {
        provider_key: st.session_state[
            f"{provider_key}_conversation_id"
        ]
        for provider_key in selected_providers
    }

    # Add user prompt to selected model histories.

    for provider_key in selected_providers:

        st.session_state[
            f"{provider_key}_history"
        ].append({
            "role": "user",
            "content": user_prompt,
        })

    results = {}
    errors = {}

    # Execute selected providers concurrently.

    with st.spinner("Waiting for model responses..."):

        with ThreadPoolExecutor(
            max_workers=len(selected_providers)
        ) as executor:

            futures = {
                executor.submit(
                    call_provider,
                    provider_key,
                    system_prompt,
                    user_prompt,
                    conversation_ids[provider_key],
                    rag_mode=rag_mode,                    
                ): provider_key

                for provider_key in selected_providers
            }

            for future in as_completed(futures):

                provider_key = futures[future]

                try:
                    logger.info(
                        "Future completed | provider=%s",
                        provider_key,
                    )                    
                    results[provider_key] = future.result()

                except APIClientError as exc:
                    logger.exception(
                        "API client error | provider=%s",
                        provider_key,
                    )                    
                    errors[provider_key] = str(exc)

                except Exception as exc:
                    logger.exception(
                        "Unexpected future error | provider=%s",
                        provider_key,
                    )                    
                    errors[provider_key] = (
                        f"Unexpected error: {exc}"
                    )

    # Update Streamlit session state on the main thread.

    for provider_key, result in results.items():

        save_provider_result(
            provider_key,
            result,
        )

    for provider_key, error in errors.items():

        save_provider_error(
            provider_key,
            error,
        )


def execute_hybrid_research(user_prompt: str):
    """Run the combined Document RAG + Compare Both Models workflow."""

    for provider_key in ("openai", "anthropic"):
        st.session_state[f"{provider_key}_history"].append({
            "role": "user",
            "content": user_prompt,
        })

    st.session_state["hybrid_research_error"] = None

    try:
        with st.spinner("Retrieving evidence and comparing model responses..."):
            result = send_hybrid_research(
                question=user_prompt,
                top_k=5,
                min_score=0.2,
                sufficiency_score=0.5,
                web_max_results=5,
            )

        for provider_key, answer_key, metadata_key in (
            ("openai", "gpt_answer", "gpt_metadata"),
            ("anthropic", "claude_answer", "claude_metadata"),
        ):
            st.session_state[f"{provider_key}_history"].append({
                "role": "assistant",
                "content": result.get(answer_key, "No answer returned."),
                "metadata": result.get(metadata_key) or {},
            })

        st.session_state["hybrid_research_history"].append(result)

    except APIClientError as exc:
        logger.exception("Hybrid research API request failed")
        st.session_state["hybrid_research_error"] = str(exc)

    except Exception as exc:
        logger.exception("Unexpected hybrid research error")
        st.session_state["hybrid_research_error"] = (
            f"Unexpected error: {exc}"
        )


def display_hybrid_research(result: dict, result_index: int):
    """Show retrieval status, source references, synthesis, and metadata."""

    retrieval_status = result.get("retrieval_status", "unknown")
    st.write(f"**Retrieval status:** {retrieval_status.title()}")

    fallback_triggered = result.get("web_fallback_used", False)
    st.write(
        "**Web search fallback:** "
        + ("Triggered" if fallback_triggered else "Not triggered")
    )

    st.markdown("#### Final Claude synthesis")
    st.markdown(result.get("synthesis") or "No synthesis returned.")
    synthesis_metadata = result.get("synthesis_metadata") or {}
    if synthesis_metadata:
        with st.expander("Synthesis model metadata"):
            st.json(synthesis_metadata)

    markdown_content = result.get("markdown_content") or ""
    if markdown_content.strip():
        st.markdown("#### Markdown artifact")
        with st.expander("Preview Markdown artifact"):
            st.markdown(markdown_content)
        st.download_button(
            "Download Markdown",
            data=markdown_content,
            file_name=result.get("markdown_filename") or "hybrid_research.md",
            mime="text/markdown",
            key=f"hybrid_markdown_download_{result_index}",
        )
        generated_at = result.get("markdown_generated_at")
        if generated_at:
            st.caption(f"Artifact generated at {generated_at}")
    else:
        st.caption("Markdown artifact is unavailable for this result.")

    document_sources = result.get("document_sources") or []
    st.markdown("#### Retrieved document sources")
    if not document_sources:
        st.caption("No document sources were retrieved.")
    for source in document_sources:
        source_id = source.get("source_id", "Unknown")
        with st.expander(
            f"{source_id} — {source.get('document_id', 'Unknown document')}"
        ):
            st.write(f"**Chunk ID:** {source.get('chunk_id', 'Unknown')}")
            st.write(f"**Page:** {source.get('page_number') or 'Not available'}")
            st.write(f"**Similarity:** {source.get('similarity_score')}")
            st.write(source.get("excerpt") or "")

    web_sources = result.get("web_sources") or []
    st.markdown("#### Web sources")
    if not web_sources:
        st.caption("No web sources were returned.")
    for source in web_sources:
        source_id = source.get("source_id", "Unknown")
        title = source.get("title") or source.get("url") or source_id
        url = source.get("url")
        if url:
            st.link_button(f"[{source_id}] {title}", url)
        else:
            st.write(f"[{source_id}] {title}")
        with st.expander(f"{source_id} source details"):
            st.caption(source.get("published_date") or "Publication date unavailable")
            st.write(source.get("content") or "")




# ==================================================
# APPLICATION HEADER
# ==================================================

st.title("🤖 Enterprise AI Operations Assistant")

st.caption(
    "Compare Azure AI Foundry GPT-5 and Claude Sonnet 5.5"
)

st.divider()



# ==================================================
# CONFIGURATION AND USER PROMPT
# ==================================================

config_col, prompt_col = st.columns(
    [1, 2],
    gap="large",
)

# ==================================================
# COLUMN 1: SYSTEM PROMPT + DOCUMENT UPLOAD
# ==================================================

with config_col:

    st.subheader("⚙️ System Prompt")

    system_prompt = st.text_area(
        "Define model behaviour and response instructions",
        height=180,
        max_chars=8000,
        key="system_prompt",
    )

    st.caption(
        "Applied to Normal Chat and single-model Document RAG. "
        "Hybrid research uses built-in grounding instructions."
    )

    st.divider()

    st.subheader("📚 Document Knowledge Base")

    st.caption(
        "Upload PDF, DOCX, TXT or Markdown documents "
        "to extract, chunk and generate embeddings."
    )

    uploaded_file = st.file_uploader(
        "Choose a document",
        type=["pdf", "docx", "txt", "md"],
        help="Maximum file size: 20 MB",
    )

    if st.button(
        "Upload and Index Document",
        disabled=uploaded_file is None,
        type="primary",
        use_container_width=True,
    ):

        try:
            with st.spinner(
                "Uploading document and generating embeddings..."
            ):
                result = upload_document(
                    filename=uploaded_file.name,
                    file_content=uploaded_file.getvalue(),
                )

            st.success(
                result.get(
                    "message",
                    "Document uploaded and processed successfully.",
                )
            )

            document = result.get("document") or {}
            chunks = result.get("chunks") or []

            st.caption(
                f"Chunks: {len(chunks)} | "
                f"Embeddings: {result.get('embedding_count', 0)} | "
                f"Dimensions: {result.get('embedding_dimensions', 0)}"
            )

            if document:
                with st.expander("Document details"):
                    st.json(document)

        except APIClientError as exc:
            st.error(f"Document upload failed: {exc}")

        except Exception as exc:
            logger.exception("Unexpected document upload error")
            st.error(f"Unexpected error: {exc}")


# ==================================================
# COLUMN 2: USER PROMPT AND SUBMISSION CONTROLS
# ==================================================

with prompt_col:

    request_mode = st.radio(
        "Request mode",
        options=["Normal Chat", "Document RAG"],
        horizontal=True,
        key="request_mode",
    )

    rag_mode = request_mode == "Document RAG"

    if rag_mode:
        st.caption(
            "Answers will be grounded in your indexed documents. "
            "All documents are searched unless a document filter "
            "is supplied. Comparing both models uses hybrid research "
            "with web fallback when document evidence is insufficient."
        )
    else:
        st.caption(
            "Answers will use the normal LLM chat workflow."
        )

    st.subheader("💬 User Prompt")

    with st.form("user_prompt_form"):

        user_prompt = st.text_area(
            "Enter your question or task",
            placeholder=(
                "Example: What are my primary skills? "
                "Refer to the uploaded resume."
            ),
            height=180,
            max_chars=2000,
            key="user_prompt",
        )

        button_col1, button_col2, button_col3 = st.columns(3)

        with button_col1:
            compare_button = st.form_submit_button(
                "⚖️ Compare Both Models",
                type="primary",
                use_container_width=True,
            )

        with button_col2:
            openai_button = st.form_submit_button(
                "🟢 GPT-5 Only",
                use_container_width=True,
            )

        with button_col3:
            anthropic_button = st.form_submit_button(
                "🔵 Claude Only",
                use_container_width=True,
            )


# ==================================================
# PROCESS SUBMISSION
# ==================================================

selected_providers = []

if compare_button:

    selected_providers = [
        "openai",
        "anthropic",
    ]

elif openai_button:

    selected_providers = [
        "openai",
    ]

elif anthropic_button:

    selected_providers = [
        "anthropic",
    ]


if selected_providers:

    if not user_prompt.strip():

        st.warning(
            "Please enter a user prompt before submitting."
        )

    elif not system_prompt.strip() and not (
        rag_mode and selected_providers == ["openai", "anthropic"]
    ):

        st.warning(
            "Please enter a system prompt before submitting."
        )

    else:
        st.session_state["hybrid_research_error"] = None
        if rag_mode and selected_providers == ["openai", "anthropic"]:
            execute_hybrid_research(user_prompt)
        else:
            execute_requests(
                selected_providers=selected_providers,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                rag_mode=rag_mode,
            )

        st.rerun()


# ==================================================
# RESPONSE DISPLAY
# ==================================================

st.divider()

st.subheader("📊 Model Responses")

openai_col, anthropic_col = st.columns(
    2,
    gap="large",
)


# ==================================================
# LEFT COLUMN: GPT-5
# ==================================================

with openai_col:

    st.markdown("### 🟢 GPT-5")

    st.caption(
        f"Azure AI Foundry deployment: "
        f"{PROVIDERS['openai']['deployment']}"
    )

    st.divider()

    display_history("openai")


# ==================================================
# RIGHT COLUMN: CLAUDE
# ==================================================

with anthropic_col:

    st.markdown("### 🔵 Claude Sonnet 5.5")

    st.caption(
        f"Azure AI Foundry deployment: "
        f"{PROVIDERS['anthropic']['deployment']}"
    )

    st.divider()

    display_history("anthropic")


if st.session_state.get("hybrid_research_error"):
    st.error(
        f"Hybrid research failed: "
        f"{st.session_state['hybrid_research_error']}"
    )

hybrid_history = st.session_state.get("hybrid_research_history") or []
if hybrid_history:
    st.divider()
    st.subheader("Hybrid research details")
    for index, result in enumerate(hybrid_history):
        with st.expander(
            f"Research result: {result.get('question', 'Question')}",
            expanded=index == len(hybrid_history) - 1,
        ):
            display_hybrid_research(result, index)


# ==================================================
# FOOTER / CONTROLS
# ==================================================

st.divider()

footer_col1, footer_col2 = st.columns([4, 1])

with footer_col1:

    st.caption(
        "Enterprise AI Operations Assistant | "
        "FastAPI + Streamlit + Azure AI Foundry"
    )

with footer_col2:

    if st.button(
        "🗑️ Clear Conversations",
        use_container_width=True,
    ):

        clear_conversation()

