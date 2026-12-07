from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.application.appointments import RetryableWrite
from app.domain.appointments import AppointmentError
from app.http import routes, system


app = FastAPI(title="BookFlow API", version="0.1.0")
app.include_router(routes.router)
app.include_router(system.router)
app.add_exception_handler(AppointmentError, system.appointment_error)
app.add_exception_handler(RequestValidationError, system.validation_error)
app.add_exception_handler(SQLAlchemyError, system.database_error)
app.add_exception_handler(RetryableWrite, system.database_error)
