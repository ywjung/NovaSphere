from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "IT Asset Management API"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg2://itam:itam@db:5432/itam"
    auth_username: str = "admin"
    auth_password: str = "admin1234!"
    auth_display_name: str = "시스템 관리자"
    auth_secret_key: str = "change-this-in-production"
    session_ttl_minutes: int = 8
    enforce_secure_defaults: bool = True
    seed_references_on_startup: bool = False
    force_secure_cookies: bool = False
    max_upload_size_mb: int = 20
    login_max_attempts: int = 5
    login_attempt_window_seconds: int = 300
    login_lockout_seconds: int = 600

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
