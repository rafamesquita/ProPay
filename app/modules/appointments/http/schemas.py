import re
from datetime import UTC, date, datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, BeforeValidator, EmailStr, StringConstraints, field_validator

from app.modules.appointments.application.appointments import BookingRequest
from app.modules.appointments.domain.appointments import Client as BookingClient, Cpf, Person as BookingPerson

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def require_date_format(value: object) -> object:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Informe uma data no formato AAAA-MM-DD")
    return value


FilterDate = Annotated[date, BeforeValidator(require_date_format)]


class ErrorResponse(BaseModel):
    code: str
    message: str
    fields: list[str]


class AuthenticationErrorResponse(BaseModel):
    detail: str


class Person(BaseModel):
    name: Name
    cpf: str

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value: str) -> Cpf:
        return Cpf(value)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Nome inválido")
        return value


class Client(Person):
    email: EmailStr


class AppointmentInput(BaseModel):
    client: Client
    professional: Person
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def require_datetime_format(cls, value: object) -> object:
        if isinstance(value, datetime):
            return value
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})",
            value,
        ):
            raise ValueError("Informe uma data ISO 8601 com fuso horário")
        return value

    @field_validator("starts_at", "ends_at")
    @classmethod
    def to_utc(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(UTC)
        except OverflowError as error:
            raise ValueError("Data fora do intervalo aceito em UTC") from error

    def to_booking_request(self) -> BookingRequest:
        return BookingRequest(
            client=BookingClient(self.client.name, self.client.cpf, self.client.email),
            professional=BookingPerson(self.professional.name, self.professional.cpf),
            starts_at=self.starts_at,
            ends_at=self.ends_at,
        )


class Appointment(AppointmentInput):
    id: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def timestamps_to_utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


PageItem = TypeVar("PageItem")


class Page(BaseModel, Generic[PageItem]):
    items: list[PageItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class AppointmentPage(Page[Appointment]):
    pass


class AppointmentChange(BaseModel):
    field: str
    before: str | None = None
    after: str | None = None


class AppointmentHistoryEvent(BaseModel):
    id: int
    appointment_id: UUID
    operation: Literal["created", "updated", "deleted"]
    occurred_at: AwareDatetime
    changes: list[AppointmentChange]
    appointment: Appointment | None = None

    @field_validator("occurred_at")
    @classmethod
    def timestamp_to_utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class AppointmentHistoryPage(Page[AppointmentHistoryEvent]):
    pass
