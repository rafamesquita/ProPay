from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.http import system
from app.http.body_limit import BodyLimitMiddleware
from app.http.rate_limit import RateLimitMiddleware
from app.infrastructure.config import settings
from app.modules.appointments.application.appointments import RetryableWrite
from app.modules.appointments.domain.appointments import AppointmentError
from app.modules.appointments.http import errors, routes


app = FastAPI(title="BookFlow API", version="0.1.0")
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(
    RateLimitMiddleware,
    ip_rate=settings.bookflow_ip_rate,
    ip_burst=settings.bookflow_ip_burst,
    global_rate=settings.bookflow_global_rate,
    global_burst=settings.bookflow_global_burst,
    trusted_proxy_ip=str(settings.bookflow_trusted_proxy_ip) if settings.bookflow_trusted_proxy_ip else None,
)
app.include_router(routes.router)
app.include_router(system.router)
app.add_exception_handler(AppointmentError, errors.appointment_error)
app.add_exception_handler(RequestValidationError, system.validation_error)
app.add_exception_handler(SQLAlchemyError, system.database_error)
app.add_exception_handler(RetryableWrite, system.database_error)
