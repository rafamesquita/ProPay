from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração da aplicação, lida de variáveis de ambiente (ou do arquivo .env)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    bookflow_ip_rate: PositiveInt = 20
    bookflow_ip_burst: PositiveInt = 40
    bookflow_global_rate: PositiveInt = 80
    bookflow_global_burst: PositiveInt = 120


settings = Settings()
