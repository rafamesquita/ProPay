from app.modules.appointments.application.appointments import AppointmentService
from app.infrastructure import database
from app.modules.appointments.infrastructure.appointments import PostgresAppointmentRepository


def appointment_service() -> AppointmentService:
    return AppointmentService(PostgresAppointmentRepository(database.engine))
