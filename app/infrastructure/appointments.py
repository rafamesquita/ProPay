from contextlib import contextmanager
from typing import Iterator
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from app.application.appointments import RetryableWrite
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

    def create(self, appointment_id: UUID, details: AppointmentDetails) -> Appointment:
        row = self.connection.execute(INSERT, {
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
