from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    app_name: str = 'N&O Holding Contact API'
    database_url: str = 'sqlite:///./contact_leads.db'
    allowed_origin: str = 'https://nyoholding.com'

    smtp_host: str = ''
    smtp_port: int = 587
    smtp_user: str = ''
    smtp_password: str = ''
    smtp_from: str = 'no-reply@nyoholding.com'
    smtp_use_tls: bool = True

    sales_inbox: str = 'comercial@nyoholding.com'

    rate_limit_per_hour: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
