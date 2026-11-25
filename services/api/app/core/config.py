from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "TikTokUploader"
    app_env: str = "development"
    web_origin: str = "http://localhost:3000"
    database_url: str = "postgresql+asyncpg://tiktok:tiktok_dev_only@localhost:5432/tiktokuploader"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    jwt_secret: str = "development-only-change-this-secret-before-deploying"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    bootstrap_agency_name: str = "Demo Agency"
    bootstrap_admin_email: str = "admin@example.com"
    bootstrap_admin_password: str = "ChangeThis-Immediately-123!"
    apify_token: str = ""
    openrouter_api_key: str = ""
    openrouter_model: str = ""
    max_upload_mb: int = 1024
    publish_max_retries: int = 3
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

settings = Settings()
