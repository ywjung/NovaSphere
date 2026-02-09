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

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
