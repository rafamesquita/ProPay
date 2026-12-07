from contextlib import contextmanager
from datetime import datetime
from typing import Iterator
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from app.application.appointments import Page, RetryableWrite
from app.domain.appointments import Appointment, AppointmentConflict, AppointmentDetails, AppointmentPeriod, Client, Cpf, Person


INSERT = text("""
    INSERT INTO appointments (
        id, client_name, client_cpf, client_email, professional_name,
        professional_cpf, starts_at, ends_at
    )
    VALUES (
        :id, :client_name, :client_cpf, :client_email, :professional_name,
        :professional_cpf, :starts_at, :ends_at
    )
    RETURNING *
""")

UPDATE = text("""
    UPDATE appointments SET
        client_name = :client_name, client_cpf = :client_cpf,
        client_email = :client_email, professional_name = :professional_name,
        professional_cpf = :professional_cpf, starts_at = :starts_at,
        ends_at = :ends_at, updated_at = GREATEST(clock_timestamp(), updated_at + interval '1 microsecond')
    WHERE id = :id
    RETURNING *
""")

DELETE = text("DELETE FROM appointments WHERE id = :id RETURNING id")
LOCK_APPOINTMENT = text("SELECT * FROM appointments WHERE id = :id FOR UPDATE")


def _to_appointment(row) -> Appointment:
    return Appointment(
        id=row.id,
        client=Client(name=row.client_name, cpf=Cpf(row.client_cpf), email=row.client_email),
        professional=Person(name=row.professional_name, cpf=Cpf(row.professional_cpf)),
        period=AppointmentPeriod(row.starts_at, row.ends_at),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class PostgresAppointmentWriter:
    def __init__(self, connection: Connection):
        self.connection = connection

    def lock(self, appointment_id: UUID) -> Appointment | None:
        row = self.connection.execute(LOCK_APPOINTMENT, {"id": appointment_id}).one_or_none()
        return _to_appointment(row) if row is not None else None

    def save(self, appointment_id: UUID, details: AppointmentDetails, *, update: bool) -> Appointment:
        statement = UPDATE if update else INSERT
        row = self.connection.execute(statement, {
            "id": appointment_id,
            "client_name": details.client.name,
            "client_cpf": details.client.cpf,
            "client_email": details.client.email,
            "professional_name": details.professional.name,
            "professional_cpf": details.professional.cpf,
            "starts_at": details.starts_at,
            "ends_at": details.ends_at,
        }).one()
        return _to_appointment(row)


    def delete(self, appointment_id: UUID) -> bool:
        removed_id = self.connection.execute(DELETE, {"id": appointment_id}).scalar_one_or_none()
        return removed_id is not None


class PostgresAppointmentRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    @contextmanager
    def transaction(self) -> Iterator[PostgresAppointmentWriter]:
        try:
            with self.engine.begin() as connection:
                yield PostgresAppointmentWriter(connection)
        except DBAPIError as error:
            original = error.orig
            sqlstate = getattr(original, "sqlstate", None)
            constraint = getattr(getattr(original, "diag", None), "constraint_name", None)
            if sqlstate == "23P01" and constraint == "appointments_professional_no_overlap":
                raise AppointmentConflict() from None
            if sqlstate == "40P01":
                raise RetryableWrite() from error
            raise

    def list_appointments(
        self, *, query: str, bounds: tuple[datetime, datetime] | None, page: int, page_size: int,
    ) -> Page[Appointment]:
        clauses = []
        params: dict[str, str | datetime] = {}
        if query:
            params["query"] = query
            name_match = (
                "strpos(unaccent(lower(normalize(client_name || ' ' || professional_name))), "
                "unaccent(lower(normalize(:query)))) > 0"
            )
            digits = query.replace(".", "").replace("-", "")
            if digits.isascii() and digits.isdecimal():
                params["cpf"] = digits
                name_match += " OR strpos(client_cpf, :cpf) > 0 OR strpos(professional_cpf, :cpf) > 0"
            clauses.append(f"({name_match})")

        if bounds is not None:
            params["start"], params["end"] = bounds
            clauses.append("starts_at >= :start AND starts_at < :end")

        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count = text(f"SELECT count(*) FROM appointments{where}")
        select_page = text(f"""
            SELECT * FROM appointments{where}
            ORDER BY starts_at, id LIMIT :limit OFFSET :offset
        """)
        offset = (page - 1) * page_size
        items = []
        with self.engine.connect() as connection:
            # Both queries see the same snapshot even if another request changes the agenda.
            connection.execution_options(isolation_level="REPEATABLE READ")
            total = connection.execute(count, params).scalar_one()
            if offset < total:
                rows = connection.execute(select_page, {**params, "limit": page_size, "offset": offset})
                items = [_to_appointment(row) for row in rows]
        return Page(items, page, page_size, total)
