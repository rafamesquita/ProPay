from sqlalchemy import create_engine, text

from app.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 5},
)


def ping() -> None:
    """Executa uma consulta trivial. Levanta exceção se o banco estiver indisponível."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
