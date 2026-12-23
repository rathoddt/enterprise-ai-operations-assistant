from functools import lru_cache

from app.core.config import Settings
from app.llm.openai_provider import OpenAIProvider
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.registry import LLMProviderRegistry
from app.services.assistant import AssistantService

from app.services.web_search import WebSearchService
from app.web_search.providers.tavily_provider import TavilySearchProvider

from app.web_search.router import SearchRouter
from app.db.repositories import EventRepository

from app.rag.ingestion_service import DocumentIngestionService
from app.rag.embeddings import EmbeddingService
from app.rag.vector_store import FAISSVectorStore
from app.rag.retrieval_service import SemanticRetrievalService
from app.rag.orchestrator import RAGOrchestrator
from app.rag.hybrid_research_orchestrator import HybridResearchOrchestrator

@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_assistant_service() -> AssistantService:
    settings = get_settings()

    providers = {}

    if settings.foundry_openai_endpoint and settings.foundry_openai_api_key:
        providers["openai"] = OpenAIProvider(
            endpoint=settings.foundry_openai_endpoint,
            api_key=settings.foundry_openai_api_key,
            deployment=settings.foundry_openai_deployment,
        )

    if settings.foundry_anthropic_endpoint and settings.foundry_anthropic_api_key:
        providers["anthropic"] = AnthropicProvider(
            endpoint=settings.foundry_anthropic_endpoint,
            api_key=settings.foundry_anthropic_api_key,
            deployment=settings.foundry_anthropic_deployment,
        )

    if not providers:
        raise RuntimeError(
            "No Foundry providers configured. Check your .env settings."
        )

    # registry = LLMProviderRegistry(providers)

    # return AssistantService(provider_registry=registry)

    registry = LLMProviderRegistry(providers)

    search_router = SearchRouter()
    web_search_service = get_web_search_service()

    # return AssistantService(
    #     provider_registry=registry,
    #     search_router=search_router,
    #     web_search_service=web_search_service,
    # )
    return AssistantService(
        provider_registry=registry,
        search_router=search_router,
        web_search_service=web_search_service,
        event_repository=EventRepository(),
    )

@lru_cache
def get_web_search_service() -> WebSearchService:
    settings = get_settings()

    if not settings.tavily_api_key:
        raise RuntimeError(
            "Tavily API key is not configured. Check your .env settings."
        )

    provider = TavilySearchProvider()

    # return WebSearchService(provider=provider)
    return WebSearchService(
        provider=provider,
        event_repository=EventRepository(),
    )

@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()


@lru_cache
def get_vector_store() -> FAISSVectorStore:
    vector_store = FAISSVectorStore()

    index_exists = vector_store.index_path.exists()
    metadata_exists = vector_store.metadata_path.exists()

    if index_exists != metadata_exists:
        raise RuntimeError(
            "FAISS index and metadata files are incomplete"
        )

    if index_exists and metadata_exists:
        vector_store.load()

    return vector_store

@lru_cache
def get_document_ingestion_service() -> DocumentIngestionService:
    return DocumentIngestionService(
        embedding_service=get_embedding_service(),
        vector_store=get_vector_store(),
    )


@lru_cache
def get_semantic_retrieval_service() -> SemanticRetrievalService:
    return SemanticRetrievalService(
        embedding_service=get_embedding_service(),
        vector_store=get_vector_store(),
    )

@lru_cache
def get_rag_orchestrator() -> RAGOrchestrator:
    settings = get_settings()

    providers = {}

    if settings.foundry_openai_endpoint and settings.foundry_openai_api_key:
        providers["openai"] = OpenAIProvider(
            endpoint=settings.foundry_openai_endpoint,
            api_key=settings.foundry_openai_api_key,
            deployment=settings.foundry_openai_deployment,
        )

    if settings.foundry_anthropic_endpoint and settings.foundry_anthropic_api_key:
        providers["anthropic"] = AnthropicProvider(
            endpoint=settings.foundry_anthropic_endpoint,
            api_key=settings.foundry_anthropic_api_key,
            deployment=settings.foundry_anthropic_deployment,
        )

    if not providers:
        raise RuntimeError(
            "No Foundry providers configured. Check your .env settings."
        )

    registry = LLMProviderRegistry(providers)

    return RAGOrchestrator(
        retrieval_service=get_semantic_retrieval_service(),
        provider_registry=registry,
    )


@lru_cache
def get_hybrid_research_orchestrator() -> HybridResearchOrchestrator:
    return HybridResearchOrchestrator(
        retrieval_service=get_semantic_retrieval_service(),
        provider_registry=get_rag_orchestrator().provider_registry,
        web_search_service=get_web_search_service(),
    )
