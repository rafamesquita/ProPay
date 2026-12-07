from app.application.appointments import AppointmentService
from app.infrastructure import database
from app.infrastructure.appointments import PostgresAppointmentRepository


def appointment_service() -> AppointmentService:
    return AppointmentService(PostgresAppointmentRepository(database.engine))
