import logging

from fastapi import FastAPI, Response, status
from sqlalchemy.exc import SQLAlchemyError

from app import database

logger = logging.getLogger(__name__)

app = FastAPI(title="BookFlow API", version="0.1.0")


@app.get("/health")
def health(response: Response) -> dict[str, str]:
    try:
        database.ping()
    except SQLAlchemyError:
        logger.exception("Health check: banco de dados indisponível")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "error", "database": "unavailable"}
    return {"status": "ok", "database": "connected"}
