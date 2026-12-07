from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.domain.appointments import AppointmentError, AppointmentPeriod, AppointmentProblem, Cpf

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
