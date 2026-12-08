from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime

from app.modules.appointments.application.appointments import AppointmentService, Clock, utc_now
from app.modules.appointments.dependencies import appointment_service
from app.http.auth import require_token
from app.modules.appointments.http.schemas import (
    Appointment, AppointmentHistoryPage, AppointmentInput, AppointmentPage,
    AuthenticationErrorResponse, ErrorResponse, FilterDate,
)

NOT_FOUND = {"model": ErrorResponse, "description": "Agendamento não encontrado"}

router = APIRouter(
    prefix="/appointments",
    tags=["appointments"],
    dependencies=[Depends(require_token)],
    responses={
        401: {"model": AuthenticationErrorResponse, "description": "Token de acesso ausente ou inválido"},
        422: {"model": ErrorResponse, "description": "Dados da requisição inválidos"},
        429: {"model": ErrorResponse, "description": "Limite de requisições excedido"},
        500: {"model": ErrorResponse, "description": "Falha na operação de banco"},
        503: {"model": AuthenticationErrorResponse, "description": "Acesso à agenda ainda não configurado"},
    },
)
Service = Annotated[AppointmentService, Depends(appointment_service)]


def request_clock() -> Clock:
    return utc_now


RequestClock = Annotated[Clock, Depends(request_clock)]


WRITE_ERRORS = {
    413: {"model": ErrorResponse, "description": "O corpo da requisição excede 16 KiB"},
}


@router.post("", status_code=201, responses={
    **WRITE_ERRORS,
    409: {"model": ErrorResponse, "description": "Sobreposição de horários para o mesmo profissional"},
})
def create(data: AppointmentInput, service: Service, clock: RequestClock) -> Appointment:
    return Appointment.model_validate(service.create(data.to_booking_request(), clock), from_attributes=True)


@router.put("/{appointment_id}", responses={
    **WRITE_ERRORS,
    409: {"model": ErrorResponse, "description": "Conflito de horário"},
    404: NOT_FOUND,
    412: {"model": ErrorResponse, "description": "O agendamento foi alterado por outra edição"},
})
def update(
    appointment_id: UUID, data: AppointmentInput, service: Service, clock: RequestClock,
    expected_updated_at: Annotated[AwareDatetime | None, Query(
        description="Valor de updated_at recebido ao abrir a edição",
    )] = None,
) -> Appointment:
    appointment = service.update(appointment_id, data.to_booking_request(), clock, expected_updated_at=expected_updated_at)
    return Appointment.model_validate(appointment, from_attributes=True)


@router.delete("/{appointment_id}", status_code=204, responses={404: NOT_FOUND})
def delete(appointment_id: UUID, service: Service) -> Response:
    service.delete(appointment_id)
    return Response(status_code=204)


@router.get("/history", response_model_exclude_none=True)
def history(
    service: Service,
    appointment_id: Annotated[UUID | None, Query(description="ID do agendamento")] = None,
    page: Annotated[int, Query(ge=1, description="Número da página")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Eventos por página")] = 5,
) -> AppointmentHistoryPage:
    result = service.list_history(appointment_id=appointment_id, page=page, page_size=page_size)
    return AppointmentHistoryPage.model_validate(result, from_attributes=True)


@router.get("")
def list_all(
    service: Service,
    q: Annotated[str | None, Query(
        max_length=200, pattern=r"^[^\x00]*$", description="Nome ou CPF do cliente ou profissional",
    )] = None,
    day: Annotated[FilterDate | None, Query(
        alias="date", description="Data de início do agendamento no fuso informado",
    )] = None,
    timezone: Annotated[str, Query(
        max_length=100, description="Fuso IANA usado pelo filtro de data",
    )] = "America/Sao_Paulo",
    page: Annotated[int, Query(ge=1, description="Número da página")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Agendamentos por página")] = 20,
) -> AppointmentPage:
    result = service.list_appointments(query=q, day=day, timezone=timezone, page=page, page_size=page_size)
    return AppointmentPage.model_validate(result, from_attributes=True)
