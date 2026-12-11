from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # Identity establishment.  Header-based identities are test/development
    # conveniences only; production deliberately fails closed until a trusted
    # authentication provider is configured.
    rice_agent_environment: Literal["test", "development", "production"] = "development"
    dev_identity_override_enabled: bool = False
    test_identity_fixture_enabled: bool = False

    # System V1 controlled authentication. This binds an environment-managed
    # PBKDF2 verifier to an existing database user without a schema migration.
    v1_controlled_auth_enabled: bool = False
    v1_controlled_auth_identifier: str = ""
    v1_controlled_auth_user_id: str = ""
    v1_controlled_auth_password_hash: str = ""
    # Multi-account authentication uses per-user PBKDF2 verifiers stored in the
    # users table. It is opt-in so existing controlled deployments stay exact.
    v1_database_auth_enabled: bool = False
    auth_session_cookie_name: str = "rice_agent_session"
    auth_session_ttl_seconds: int = 3600
    auth_cookie_secure: bool = True
    auth_cookie_samesite: Literal["lax", "strict"] = "lax"

    # Milvus
    milvus_host: str = "127.0.0.1"
    milvus_port: int = 19530
    milvus_collection: str = "rice_knowledge"

    # Embedding (local model, no API call)
    embedding_model_name: str = "BAAI/bge-small-zh-v1.5"
    embedding_device: str = "cpu"
    embedding_dim: int = 512  # must match Milvus collection index dim
    rag_model_name: str = "BAAI/bge-small-zh-v1.5"
    rag_model_local_path: str = ""
    rag_model_local_only: bool = False
    rag_preload_embedding_model: bool = False
    rag_embedding_device: str = "cpu"
    rag_embedding_cache_enabled: bool = True
    rag_query_cache_ttl_seconds: int = 600
    rag_search_cache_max_size: int = 512
    rag_search_timeout_seconds: float = 8
    rag_embedding_load_timeout_seconds: float = 12
    rule_aware_total_timeout_seconds: float = 25
    rule_aware_enable_degraded_fallback: bool = True

    # LLM — OpenAI-compatible interface
    # Set OPENAI_BASE_URL + OPENAI_MODEL to switch between providers
    # without changing any business code.
    llm_provider: str = "openai"          # informational label only
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o"
    openai_max_tokens: int = 1800
    openai_temperature: float = 0.35
    llm_timeout_seconds: float = 60
    llm_max_retries: int = 2
    llm_retry_backoff_seconds: float = 1

    # Proxy (local dev only — never hardcode in code)
    http_proxy: str = ""
    https_proxy: str = ""
    all_proxy: str = ""

    # Rule store
    rule_store_path: str = "data/rules.json"

    # External algorithm services (rice-algorithms, independently deployed).
    # URLs are deployment configuration; production code must not assume a
    # developer workstation path or port.  The legacy names remain as a
    # compatibility bridge for existing deployments and tests.
    cultivation_algorithm_base_url: str = ""
    phenology_algorithm_base_url: str = ""
    rgb_algorithm_base_url: str = ""
    multispectral_algorithm_base_url: str = ""
    satellite_algorithm_base_url: str = ""
    rgb_fertilizer_base_url: str = ""
    uav_multispectral_base_url: str = ""
    satellite_fertilizer_base_url: str = ""
    rice_phenology_base_url: str = ""
    cultivation_algorithm_enabled: bool = False
    phenology_algorithm_enabled: bool = True
    rgb_algorithm_enabled: bool = True
    multispectral_algorithm_enabled: bool = True
    satellite_algorithm_enabled: bool = True
    # Shared deployment secret for outbound algorithm calls and the inbound
    # result callback.  Empty configuration keeps the callback fail-closed.
    algorithm_api_key: str = ""
    algorithm_connect_timeout_seconds: float = 5
    # Async RGB/M3M submission, upload, progress, and result requests.  This is
    # deliberately separate from the guarded legacy Satellite synchronous path.
    algorithm_read_timeout_seconds: float = 180
    satellite_algorithm_read_timeout_seconds: float = 900
    algorithm_timeout_seconds: float = 120  # legacy combined timeout
    algorithm_poll_interval_seconds: float = 2
    algorithm_max_poll_seconds: float = 300
    algorithm_hub_base_url: str = ""
    algorithm_runtime_repository_path: str = ""
    algorithm_runtime_identity_manifest_path: str = ""
    algorithm_repository_head: str = ""
    algorithm_worktree_dirty: str = "UNKNOWN"
    algorithm_registry_services_path: str = "data/algorithm_registry/services.json"
    algorithm_registry_tasks_path: str = "data/algorithm_registry/tasks.json"
    algorithm_registry_results_path: str = "data/algorithm_registry/results.json"
    algorithm_registry_result_files_path: str = "data/algorithm_registry/result_files.json"
    # Empty means local artifact reads are disabled.  Configure one explicit
    # root; registry paths never grant filesystem access on their own.
    algorithm_result_artifact_root: str = ""
    algorithm_routing_traces_path: str = "data/algorithm_registry/routing_traces.json"
    algorithm_result_conflict_traces_path: str = "data/algorithm_registry/result_conflict_traces.json"

    # Imagery Asset Registry MVP (local JSON index + local file storage).
    # This is intentionally lightweight and can be migrated to a database later.
    imagery_storage_root: str = "data/imagery"
    imagery_registry_index_path: str = "data/imagery_registry/index.json"

    # Platform business database. Production uses PostgreSQL/PostGIS through
    # RICE_AGENT_DATABASE_URL; tests fall back to SQLite.
    rice_agent_database_url: str = ""
    rice_agent_sqlite_path: str = "data/rice_agent_platform.sqlite3"

    # Chat session uploads. These files are session_upload_only artifacts and
    # must not be promoted to Source Registry, business records, or prescriptions.
    chat_file_storage_root: str = "data/chat_files"
    chat_file_max_size_mb: int = 30

    # Versioned PDF knowledge base. Original files are retained under this
    # private storage root and are exposed only through authorized endpoints.
    knowledge_storage_root: str = "data/knowledge"
    knowledge_pdf_max_size_mb: int = 50
    knowledge_pdf_parser: str = "pymupdf"
    knowledge_pdf_parser_version: str = "pymupdf-1"
    knowledge_chunker_version: str = "page-chunker-1"
    knowledge_chunk_size_chars: int = 900
    knowledge_chunk_overlap_chars: int = 120
    knowledge_min_native_text_chars_per_page: int = 20
    knowledge_min_text_page_ratio: float = 0.4
    knowledge_ingestion_inline: bool = False
    knowledge_live_vector_index_enabled: bool = False

    # Speech transcription. Audio is processed as a transient request artifact;
    # provider credentials must stay in backend environment variables only.
    speech_provider: str = "mock"
    xunfei_app_id: str = ""
    xunfei_api_key: str = ""
    xunfei_api_secret: str = ""
    speech_upload_max_mb: int = 20

    # Web evidence search. Public web results are web_reference_only and must
    # never be promoted to Source, knowledge base entries, or prescriptions.
    web_search_provider: str = "mock"
    web_search_api_key: str = ""
    web_search_timeout_seconds: float = 8
    web_search_max_results: int = 5
    web_search_enable: bool = True


settings = Settings()
