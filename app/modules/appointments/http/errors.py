from fastapi import Request
from fastapi.responses import JSONResponse

from app.modules.appointments.domain.appointments import AppointmentError, AppointmentProblem


APPOINTMENT_STATUS = {
    AppointmentProblem.VALIDATION: 422,
    AppointmentProblem.NOT_FOUND: 404,
    AppointmentProblem.STALE: 412,
    AppointmentProblem.CONFLICT: 409,
}


async def appointment_error(_request: Request, error: AppointmentError) -> JSONResponse:
    fields = [error.field] if error.field else []
    return JSONResponse(status_code=APPOINTMENT_STATUS[error.code], content={
        "code": error.code, "message": str(error), "fields": fields,
    })
