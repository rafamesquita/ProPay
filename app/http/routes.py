from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime

from app.application.appointments import AppointmentService, utc_now
from app.dependencies import appointment_service
from app.http.schemas import Appointment, AppointmentInput, AppointmentPage, ErrorResponse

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


@router.put("/{appointment_id}", responses={
    409: {"model": ErrorResponse, "description": "Conflito de horário ou agendamento já iniciado"},
    404: {"model": ErrorResponse, "description": "Agendamento não encontrado"},
    412: {"model": ErrorResponse, "description": "O agendamento foi alterado por outra edição"},
})
def update(
    appointment_id: UUID, data: AppointmentInput, service: Service, now: Now,
    expected_updated_at: Annotated[AwareDatetime | None, Query(
        description="Valor de updated_at recebido ao abrir a edição",
    )] = None,
) -> Appointment:
    appointment = service.update(appointment_id, data.to_booking_request(), now, expected_updated_at=expected_updated_at)
    return Appointment.model_validate(appointment, from_attributes=True)


@router.get("")
def list_all(
    service: Service,
    page: Annotated[int, Query(ge=1, description="Número da página")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Agendamentos por página")] = 20,
) -> AppointmentPage:
    result = service.list_appointments(page=page, page_size=page_size)
    return AppointmentPage.model_validate(result, from_attributes=True)
