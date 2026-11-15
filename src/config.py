import os
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    google_api_key: Optional[str] = os.getenv("GOOGLE_API_KEY", "")
    gcp_project_id: Optional[str] = os.getenv("GCP_PROJECT_ID", "")
    gcp_region: str = os.getenv("GCP_REGION", "us-central1")
    
    opencorporates_api_key: Optional[str] = os.getenv("OPENCORPORATES_API_KEY", "")
    companies_house_api_key: Optional[str] = os.getenv("COMPANIES_HOUSE_API_KEY", "")
    opensanctions_api_key: Optional[str] = os.getenv("OPENSANCTIONS_API_KEY", "")
    
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    environment: str = "development"
    log_level: str = "INFO"

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
