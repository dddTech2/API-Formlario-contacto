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

    # --- WhatsApp / Evolution API ---
    evolution_url: str = 'http://localhost:8080'
    evolution_api_key: str = ''
    evolution_instance: str = 'nyo-agent'
    evolution_webhook_verify_token: str = ''

    # --- LLM (Gemini) ---
    gemini_api_key: str = ''
    gemini_model: str = 'gemini-3.1-flash-lite'
    llm_temperature: float = 0.4

    # --- Redis ---
    redis_url: str = 'redis://localhost:6379/0'

    # --- Agent behavior ---
    debounce_seconds: int = 8
    max_history_turns: int = 10
    session_ttl_hours: int = 24
    stuck_threshold: int = 3

    # --- Sandbox ---
    whatsapp_sandbox_enabled: bool = True
    allowed_phones: str = ''  # CSV of E.164 numbers

    # --- Debug ---
    whatsapp_debug: bool = False  # verbose logging in /inbox + processing

    # --- Handoff ---
    internal_phone: str = ''
    handoff_message: str = (
        'Listo, ya pasé tu caso con un ingeniero de nuestro equipo. '
        'Te contactará en menos de 24 horas hábiles. ¡Gracias por escribirnos!'
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
