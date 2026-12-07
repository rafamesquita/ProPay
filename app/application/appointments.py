from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from app.domain.appointments import (
    Appointment, AppointmentDetails, AppointmentError, AppointmentPeriod, AppointmentProblem,
    Client, Person,
)


@dataclass(frozen=True)
class BookingRequest:
    client: Client
    professional: Person
    starts_at: datetime
    ends_at: datetime

    def to_details(self, now: datetime) -> AppointmentDetails:
        if self.starts_at.utcoffset() is not None and self.starts_at < now:
            raise AppointmentError(AppointmentProblem.VALIDATION, "O início está no passado.", "starts_at")
        return AppointmentDetails(self.client, self.professional, AppointmentPeriod(self.starts_at, self.ends_at))


class RetryableWrite(Exception):
    """A transação foi revertida e pode ser repetida."""


class AppointmentWriter(Protocol):
    def create(self, appointment_id: UUID, details: AppointmentDetails) -> Appointment: ...


class AppointmentRepository(Protocol):
    def transaction(self) -> AbstractContextManager[AppointmentWriter]: ...


class AppointmentService:
    def __init__(self, repository: AppointmentRepository):
        self.repository = repository

    def create(self, request: BookingRequest, now: datetime) -> Appointment:
        details = request.to_details(now)
        appointment_id = uuid4()
        try:
            return self._create_once(appointment_id, details)
        except RetryableWrite:
            # The failed transaction already rolled back. Retry only once.
            return self._create_once(appointment_id, details)

    def _create_once(self, appointment_id: UUID, details: AppointmentDetails) -> Appointment:
        with self.repository.transaction() as writer:
            return writer.create(appointment_id, details)


def utc_now() -> datetime:
    return datetime.now(UTC)
