import re
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID


class AppointmentProblem(StrEnum):
    VALIDATION = "VALIDATION_ERROR"
    CONFLICT = "APPOINTMENT_CONFLICT"


class AppointmentError(Exception):
    def __init__(self, code: AppointmentProblem, message: str, field: str | None = None):
        super().__init__(message)
        self.code = code
        self.field = field


class AppointmentConflict(AppointmentError):
    def __init__(self):
        super().__init__(AppointmentProblem.CONFLICT, "O profissional já tem um agendamento nesse intervalo.")


CPF_PATTERN = re.compile(r"(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})")


class Cpf(str):
    """CPF válido, representado por seus 11 dígitos."""

    def __new__(cls, value: str):
        if not CPF_PATTERN.fullmatch(value):
            raise ValueError("CPF inválido")
        digits = value.replace(".", "").replace("-", "")
        if len(set(digits)) == 1:
            raise ValueError("CPF inválido")
        for length in (9, 10):
            weights = range(length + 1, 1, -1)
            total = sum(int(digit) * weight for digit, weight in zip(digits[:length], weights, strict=True))
            if (total * 10 % 11) % 10 != int(digits[length]):
                raise ValueError("CPF inválido")
        return super().__new__(cls, digits)


@dataclass(frozen=True)
class Person:
    name: str
    cpf: Cpf


@dataclass(frozen=True)
class Client(Person):
    email: str


@dataclass(frozen=True)
class AppointmentPeriod:
    starts_at: datetime
    ends_at: datetime

    def __post_init__(self) -> None:
        for field, instant in (("starts_at", self.starts_at), ("ends_at", self.ends_at)):
            if instant.utcoffset() is None:
                raise AppointmentError(AppointmentProblem.VALIDATION, "Informe um horário com fuso.", field)
        start, end = self.starts_at.astimezone(UTC), self.ends_at.astimezone(UTC)
        if end <= start:
            raise AppointmentError(
                AppointmentProblem.VALIDATION, "O término deve ser posterior ao início.", "ends_at",
            )
        object.__setattr__(self, "starts_at", start)
        object.__setattr__(self, "ends_at", end)


@dataclass(frozen=True)
class AppointmentDetails:
    client: Client
    professional: Person
    period: AppointmentPeriod

    @property
    def starts_at(self) -> datetime:
        return self.period.starts_at

    @property
    def ends_at(self) -> datetime:
        return self.period.ends_at

@dataclass(frozen=True)
class Appointment(AppointmentDetails):
    id: UUID
    created_at: datetime
    updated_at: datetime
