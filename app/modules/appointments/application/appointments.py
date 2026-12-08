from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Generic, Literal, Protocol, TypeVar
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.modules.appointments.domain.appointments import (
    Appointment, AppointmentDetails, AppointmentError, AppointmentNotFound, AppointmentPeriod, AppointmentProblem,
    Change, Client, Person,
)

Item = TypeVar("Item")
Operation = Literal["created", "updated", "deleted"]
Clock = Callable[[], datetime]


@dataclass(frozen=True)
class BookingRequest:
    client: Client
    professional: Person
    starts_at: datetime
    ends_at: datetime

    def validate_start(self, now: datetime) -> None:
        if self.starts_at.utcoffset() is not None and self.starts_at < now:
            raise AppointmentError(AppointmentProblem.VALIDATION, "O início está no passado.", "starts_at")

    def to_details(self, now: datetime) -> AppointmentDetails:
        self.validate_start(now)
        return AppointmentDetails(self.client, self.professional, AppointmentPeriod(self.starts_at, self.ends_at))


@dataclass(frozen=True)
class Page(Generic[Item]):
    items: list[Item]
    page: int
    page_size: int
    total: int

    @property
    def total_pages(self) -> int:
        return (self.total + self.page_size - 1) // self.page_size


@dataclass(frozen=True)
class HistoryEvent:
    id: int
    appointment_id: UUID
    operation: Operation
    occurred_at: datetime
    changes: list[Change]
    appointment: Appointment | None


class RetryableWrite(Exception):
    """A transação foi revertida e pode ser repetida."""


class AppointmentWriter(Protocol):
    def lock(self, appointment_id: UUID) -> Appointment | None: ...

    def save(self, appointment_id: UUID, details: AppointmentDetails, *, update: bool) -> Appointment: ...

    def delete(self, appointment_id: UUID) -> Appointment | None: ...

    def record_history(self, appointment: Appointment, operation: Operation, changes: list[Change]) -> None: ...


class AppointmentRepository(Protocol):
    def transaction(self) -> AbstractContextManager[AppointmentWriter]: ...

    def list_appointments(
        self, *, query: str, bounds: tuple[datetime, datetime] | None, page: int, page_size: int,
    ) -> Page[Appointment]: ...

    def list_history(self, *, appointment_id: UUID | None, page: int, page_size: int) -> Page[HistoryEvent]: ...


class AppointmentService:
    def __init__(self, repository: AppointmentRepository):
        self.repository = repository

    def create(self, request: BookingRequest, clock: Clock) -> Appointment:
        return self._save(request, clock, uuid4(), update=False)

    def update(
        self, appointment_id: UUID, request: BookingRequest, clock: Clock,
        *, expected_updated_at: datetime | None,
    ) -> Appointment:
        return self._save(
            request, clock, appointment_id, update=True, expected_updated_at=expected_updated_at,
        )

    def _save(
        self, request: BookingRequest, clock: Clock, appointment_id: UUID,
        *, update: bool, expected_updated_at: datetime | None = None,
    ) -> Appointment:
        details = request.to_details(clock())
        try:
            return self._save_once(appointment_id, details, request, clock, update, expected_updated_at)
        except RetryableWrite:
            # The failed transaction already rolled back. Retry only once.
            return self._save_once(appointment_id, details, request, clock, update, expected_updated_at)

    def _save_once(
        self, appointment_id: UUID, details: AppointmentDetails,
        request: BookingRequest, clock: Clock, update: bool, expected_updated_at: datetime | None,
    ) -> Appointment:
        with self.repository.transaction() as writer:
            changes: list[Change] = []
            if update:
                previous = writer.lock(appointment_id)
                if previous is None:
                    raise AppointmentNotFound()
                request.validate_start(clock())
                previous.validate_edit_version(expected_updated_at)
                changes = previous.changes_to(details)
                if not changes:
                    return previous
            else:
                request.validate_start(clock())
            appointment = writer.save(appointment_id, details, update=update)
            writer.record_history(appointment, "updated" if update else "created", changes)
            return appointment

    def delete(self, appointment_id: UUID) -> None:
        with self.repository.transaction() as writer:
            deleted = writer.delete(appointment_id)
            if deleted is None:
                raise AppointmentNotFound()
            writer.record_history(deleted, "deleted", [])

    def list_appointments(
        self, *, query: str | None, day: date | None, timezone: str, page: int, page_size: int,
    ) -> Page[Appointment]:
        bounds = _day_bounds(day, timezone) if day is not None else None
        return self.repository.list_appointments(
            query=(query or "").strip(), bounds=bounds, page=page, page_size=page_size,
        )

    def list_history(self, *, appointment_id: UUID | None, page: int, page_size: int) -> Page[HistoryEvent]:
        return self.repository.list_history(appointment_id=appointment_id, page=page, page_size=page_size)


def _day_bounds(day: date, timezone: str) -> tuple[datetime, datetime]:
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise AppointmentError(AppointmentProblem.VALIDATION, "Informe um fuso IANA válido.", "timezone") from error
    try:
        start = datetime.combine(day, time.min, zone).astimezone(UTC)
        end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(UTC)
    except OverflowError as error:
        raise AppointmentError(AppointmentProblem.VALIDATION, "Data fora do intervalo aceito.", "date") from error
    return start, end


def utc_now() -> datetime:
    return datetime.now(UTC)
