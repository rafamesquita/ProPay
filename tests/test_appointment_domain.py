from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.modules.appointments.application.appointments import BookingRequest
from app.modules.appointments.domain.appointments import (
    AppointmentDetails, AppointmentError, AppointmentPeriod, AppointmentProblem, Client, Cpf, Person,
)

NOW = datetime(2030, 1, 10, 14, tzinfo=UTC)


@pytest.mark.parametrize("end", [NOW - timedelta(minutes=1), NOW])
def test_period_requires_a_positive_duration(end):
    with pytest.raises(AppointmentError) as error:
        AppointmentPeriod(NOW, end)
    assert error.value.code == AppointmentProblem.VALIDATION
    assert error.value.field == "ends_at"


def test_cpf_has_canonical_equality():
    assert Cpf("529.982.247-25") == Cpf("52998224725")


@pytest.mark.parametrize("invalid", ["529.982.247-24", "11111111111", "529-982-247-25"])
def test_cpf_rejects_invalid_values(invalid):
    with pytest.raises(ValueError, match="CPF inválido"):
        Cpf(invalid)


def test_period_requires_timezone_on_both_instants():
    with pytest.raises(AppointmentError) as error:
        AppointmentPeriod(NOW, NOW.replace(tzinfo=None))
    assert error.value.field == "ends_at"


def test_period_has_equality_across_offsets():
    end = NOW + timedelta(hours=1)
    offset = timezone(timedelta(hours=-3))
    assert AppointmentPeriod(NOW, end) == AppointmentPeriod(NOW.astimezone(offset), end.astimezone(offset))


def test_booking_can_start_at_the_current_instant():
    client = Client("Pessoa de teste", Cpf("52998224725"), "client@example.com")
    professional = Person("Profissional", Cpf("11144477735"))
    request = BookingRequest(client, professional, NOW, NOW + timedelta(hours=1))

    assert request.to_details(NOW).starts_at == NOW


def test_history_reports_private_changes_without_before_and_after_values():
    client = Client("Pessoa de teste", Cpf("52998224725"), "client@example.com")
    professional = Person("Profissional", Cpf("11144477735"))
    before = AppointmentDetails(client, professional, AppointmentPeriod(NOW, NOW + timedelta(hours=1)))
    after = AppointmentDetails(
        Client(client.name, Cpf("12345678909"), "other@example.com"),
        professional,
        AppointmentPeriod(NOW, NOW + timedelta(hours=2)),
    )

    assert before.changes_to(after) == [
        {"field": "client.cpf"},
        {"field": "client.email"},
        {"field": "ends_at", "before": "2030-01-10T15:00:00Z", "after": "2030-01-10T16:00:00Z"},
    ]
