import logging

from fastapi import APIRouter, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.application.appointments import RetryableWrite
from app.domain.appointments import AppointmentError, AppointmentProblem
from app.infrastructure import database

logger = logging.getLogger(__name__)
router = APIRouter()
APPOINTMENT_STATUS = {
    AppointmentProblem.VALIDATION: 422,
    AppointmentProblem.NOT_FOUND: 404,
    AppointmentProblem.ALREADY_STARTED: 409,
    AppointmentProblem.STALE: 412,
    AppointmentProblem.CONFLICT: 409,
}


async def appointment_error(_request: Request, error: AppointmentError) -> JSONResponse:
    fields = [error.field] if error.field else []
    return JSONResponse(status_code=APPOINTMENT_STATUS[error.code], content={
        "code": error.code, "message": str(error), "fields": fields,
    })


async def validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
    fields = list(dict.fromkeys(
        ".".join(str(part) for part in detail["loc"][1:]) or "body"
        for detail in error.errors()
    ))
    return JSONResponse(status_code=422, content={
        "code": "VALIDATION_ERROR", "message": "Verifique os campos informados.", "fields": fields,
    })


async def database_error(_request: Request, error: SQLAlchemyError | RetryableWrite) -> JSONResponse:
    logger.error("Falha na operação de banco (%s)", type(error).__name__)
    return JSONResponse(status_code=500, content={
        "code": "INTERNAL_ERROR", "message": "Não foi possível concluir a operação.", "fields": [],
    })


@router.get("/health")
def health(response: Response) -> dict[str, str]:
    try:
        database.ping()
    except SQLAlchemyError as error:
        logger.error("Health check: banco indisponível (%s)", type(error).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "error", "database": "unavailable"}
    return {"status": "ok", "database": "connected"}
