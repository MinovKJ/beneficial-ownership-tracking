from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application configuration loaded from environment variables or .env file.
    """

    # Google Cloud & Gemini
    google_api_key: Optional[str] = None
    gcp_project_id: Optional[str] = None
    gcp_region: str = "us-central1"
    gemini_model: str = "gemini-2.5-flash-preview-05-20"
    embedding_model: str = "gemini-embedding-2"

    # Registry API Keys (optional for live connectors)
    opencorporates_api_key: Optional[str] = None
    companies_house_api_key: Optional[str] = None
    opensanctions_api_key: Optional[str] = None

    # API security
    api_secret_key: Optional[str] = None

    # CORS
    cors_allowed_origins: Optional[str] = None

    # Database storage
    database_path: str = "investigations.db"

    # Investigation & Risk Settings
    secrecy_jurisdictions: Optional[str] = None
    max_traversal_nodes: int = 500
    investigation_timeout_seconds: int = 45

    # Server
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    environment: str = "development"
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
