from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.application.appointments import AppointmentService, utc_now
from app.dependencies import appointment_service
from app.http.schemas import Appointment, AppointmentInput, ErrorResponse

router = APIRouter(
    prefix="/appointments",
    tags=["appointments"],
    responses={
        422: {"model": ErrorResponse, "description": "Dados da requisição inválidos"},
        500: {"model": ErrorResponse, "description": "Falha na operação de banco"},
    },
)
Service = Annotated[AppointmentService, Depends(appointment_service)]
Now = Annotated[datetime, Depends(utc_now)]


@router.post("", status_code=201, responses={
    409: {"model": ErrorResponse, "description": "Sobreposição de horários para o mesmo profissional"},
})
def create(data: AppointmentInput, service: Service, now: Now) -> Appointment:
    return Appointment.model_validate(service.create(data.to_booking_request(), now), from_attributes=True)
