from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Civic Case Management API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Database
    DATABASE_URL: str
    
    # Security
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # SMTP Notifications
    SMTP_SERVER: str | None = None
    SMTP_PORT: int = 587
    SENDER_EMAIL: str | None = None
    SENDER_PASSWORD: str | None = None

    # Blockchain (CivicAIRegistry contract)
    BLOCKCHAIN_RPC_URL: str | None = None
    BLOCKCHAIN_CONTRACT_ADDRESS: str | None = None
    BLOCKCHAIN_PRIVATE_KEY: SecretStr | None = None
    BLOCKCHAIN_EXPLORER_URL: str | None = "https://testnet.mstscan.com"

    # Limits on the complaint endpoints, which need no sign-in (counted per device, and for everyone together)
    RATE_LIMIT_WINDOW_SECONDS: int = 600
    CASE_FILING_LIMIT_PER_DEVICE: int = 20  # one 10-image scan can file 10 cases
    CASE_FILING_LIMIT_TOTAL: int = 200
    BATCH_SCAN_LIMIT_PER_DEVICE: int = 5
    BATCH_SCAN_LIMIT_TOTAL: int = 50

    # Quick screening that skips a SigLIP check when it is sure the answer is "no" (app/services/siglip_screening.py)
    SIGLIP_SCREENING: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
