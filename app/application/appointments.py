from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Generic, Protocol, TypeVar
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.appointments import (
    Appointment, AppointmentDetails, AppointmentError, AppointmentNotFound, AppointmentPeriod, AppointmentProblem,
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


Item = TypeVar("Item")


@dataclass(frozen=True)
class Page(Generic[Item]):
    items: list[Item]
    page: int
    page_size: int
    total: int

    @property
    def total_pages(self) -> int:
        return (self.total + self.page_size - 1) // self.page_size


class RetryableWrite(Exception):
    """A transação foi revertida e pode ser repetida."""


class AppointmentWriter(Protocol):
    def lock(self, appointment_id: UUID) -> Appointment | None: ...

    def save(self, appointment_id: UUID, details: AppointmentDetails, *, update: bool) -> Appointment: ...


    def delete(self, appointment_id: UUID) -> bool: ...


class AppointmentRepository(Protocol):
    def transaction(self) -> AbstractContextManager[AppointmentWriter]: ...

    def list_appointments(
        self, *, query: str, bounds: tuple[datetime, datetime] | None, page: int, page_size: int,
    ) -> Page[Appointment]: ...


class AppointmentService:
    def __init__(self, repository: AppointmentRepository):
        self.repository = repository

    def create(self, request: BookingRequest, now: datetime) -> Appointment:
        return self._save(request.to_details(now), now, uuid4(), update=False)

    def update(
        self, appointment_id: UUID, request: BookingRequest, now: datetime,
        *, expected_updated_at: datetime | None,
    ) -> Appointment:
        return self._save(
            request.to_details(now), now, appointment_id, update=True, expected_updated_at=expected_updated_at,
        )

    def _save(
        self, details: AppointmentDetails, now: datetime, appointment_id: UUID,
        *, update: bool, expected_updated_at: datetime | None = None,
    ) -> Appointment:
        try:
            return self._save_once(appointment_id, details, now, update, expected_updated_at)
        except RetryableWrite:
            # The failed transaction already rolled back. Retry only once.
            return self._save_once(appointment_id, details, now, update, expected_updated_at)

    def _save_once(
        self, appointment_id: UUID, details: AppointmentDetails, now: datetime,
        update: bool, expected_updated_at: datetime | None,
    ) -> Appointment:
        with self.repository.transaction() as writer:
            if update:
                previous = writer.lock(appointment_id)
                if previous is None:
                    raise AppointmentNotFound()
                previous.validate_for_edit(now, expected_updated_at)
                if AppointmentDetails(previous.client, previous.professional, previous.period) == details:
                    return previous
            return writer.save(appointment_id, details, update=update)

    def delete(self, appointment_id: UUID) -> None:
        with self.repository.transaction() as writer:
            if not writer.delete(appointment_id):
                raise AppointmentNotFound()

    def list_appointments(
        self, *, query: str | None, day: date | None, timezone: str, page: int, page_size: int,
    ) -> Page[Appointment]:
        bounds = _day_bounds(day, timezone) if day is not None else None
        return self.repository.list_appointments(
            query=(query or "").strip(), bounds=bounds, page=page, page_size=page_size,
        )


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
