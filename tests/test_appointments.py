from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier, local
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text

from app.application.appointments import utc_now
from app.infrastructure import database
from app.main import app

pytestmark = pytest.mark.integration


@pytest.fixture
def api(monkeypatch, db, auth_headers):
    monkeypatch.setattr(database, "engine", db)
    monkeypatch.setitem(app.dependency_overrides, utc_now, lambda: datetime(2099, 1, 10, 12, tzinfo=UTC))
    with TestClient(app, headers=auth_headers) as client:
        yield client


def booking(start="14:00", end="15:00", cpf="111.444.777-35"):
    return {
        "client": {"name": "  Pessoa de teste ", "cpf": "529.982.247-25", "email": "client@example.com"},
        "professional": {"name": "Profissional de teste", "cpf": cpf},
        "starts_at": f"2099-01-10T{start}:00Z",
        "ends_at": f"2099-01-10T{end}:00Z",
    }


def test_create_persists_normalized_data(api, db):
    payload = booking()
    payload["starts_at"] = "2099-01-10T11:00:00-03:00"
    response = api.post("/appointments", json=payload)
    assert response.status_code == 201, response.text
    appointment = response.json()
    assert appointment["starts_at"] == "2099-01-10T14:00:00Z"
    assert appointment["client"]["name"] == "Pessoa de teste"
    assert appointment["client"]["cpf"] == "52998224725"
    assert appointment["created_at"] and appointment["updated_at"]
    with db.connect() as connection:
        assert str(connection.scalar(text("SELECT id FROM appointments"))) == appointment["id"]


@pytest.mark.parametrize(("start", "end"), [
    ("14:00", "15:00"), ("13:30", "14:30"), ("14:30", "15:30"), ("13:00", "16:00"), ("14:10", "14:20"),
])
def test_same_professional_cannot_reserve_an_overlapping_period(api, db, start, end):
    assert api.post("/appointments", json=booking()).status_code == 201
    response = api.post("/appointments", json=booking(start, end, cpf="11144477735"))
    assert response.status_code == 409
    assert response.json()["code"] == "APPOINTMENT_CONFLICT"
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM appointments")) == 1


def test_consecutive_appointments_and_different_professionals_are_allowed(api):
    assert api.post("/appointments", json=booking()).status_code == 201
    assert api.post("/appointments", json=booking("15:00", "16:00")).status_code == 201
    assert api.post("/appointments", json=booking(cpf="52998224725")).status_code == 201


@pytest.mark.parametrize(("field", "value"), [
    ("starts_at", "2099-01-10T11:59:59Z"),
    ("ends_at", "2099-01-10T14:00:00Z"),
    ("ends_at", "2099-01-10T13:59:59Z"),
    ("starts_at", "2099-01-10T14:00:00"),
    ("client.name", " "),
    ("professional.name", ""),
    ("client.cpf", "52998224724"),
    ("professional.cpf", "11111111111"),
    ("client.email", "sem-arroba"),
])
def test_invalid_input_returns_422_without_writing(api, db, field, value):
    payload = booking()
    if "." in field:
        parent, key = field.split(".")
        payload[parent][key] = value
    else:
        payload[field] = value
    response = api.post("/appointments", json=payload)
    assert response.status_code == 422
    assert response.json()["fields"] == [field]
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM appointments")) == 0


def test_concurrent_reservations_only_commit_one_booking(api, db):
    barrier = Barrier(2)
    worker = local()

    def before_write(_connection, _cursor, statement, *_args):
        if statement.lstrip().startswith("INSERT INTO appointments") and not getattr(worker, "synchronized", False):
            worker.synchronized = True
            barrier.wait(timeout=10)

    event.listen(db, "before_cursor_execute", before_write)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            requests = [executor.submit(api.post, "/appointments", json=payload) for payload in (
                booking(), booking("14:30", "15:30"),
            )]
            responses = [request.result(timeout=20) for request in requests]
    finally:
        event.remove(db, "before_cursor_execute", before_write)

    assert sorted(response.status_code for response in responses) == [201, 409]
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM appointments")) == 1


def test_update_success_and_conflicts_keep_the_previous_state(api, db):
    original = api.post("/appointments", json=booking()).json()
    assert api.post("/appointments", json=booking("15:00", "16:00")).status_code == 201
    path = f"/appointments/{original['id']}"
    desired = booking()
    desired["client"]["name"] = "Nome atualizado"
    version = {"expected_updated_at": original["updated_at"]}
    response = api.put(path, json=desired, params=version)
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["client"]["name"] == "Nome atualizado"
    assert updated["updated_at"] > original["updated_at"]
    assert updated["created_at"] == original["created_at"]

    stale = api.put(path, json=booking("17:00", "18:00"), params=version)
    assert stale.status_code == 412
    assert stale.json()["code"] == "STALE_APPOINTMENT"
    overlap = api.put(path, json=booking("14:30", "15:30"))
    assert overlap.status_code == 409
    assert overlap.json()["code"] == "APPOINTMENT_CONFLICT"
    assert api.put(path, json=booking("11:00", "12:00")).status_code == 422

    with db.connect() as connection:
        persisted = connection.execute(text(
            "SELECT client_name, starts_at, ends_at, updated_at FROM appointments WHERE id = :id"
        ), {"id": original["id"]}).one()
    assert persisted.client_name == updated["client"]["name"]
    for field in ("starts_at", "ends_at", "updated_at"):
        assert getattr(persisted, field) == datetime.fromisoformat(updated[field])
    assert api.put(f"/appointments/{uuid4()}", json=desired).status_code == 404


def test_started_appointment_cannot_move_to_a_future_period(api, monkeypatch):
    appointment = api.post("/appointments", json=booking()).json()
    monkeypatch.setitem(app.dependency_overrides, utc_now, lambda: datetime(2099, 1, 10, 14, tzinfo=UTC))
    response = api.put(f"/appointments/{appointment['id']}", json=booking("16:00", "17:00"))
    assert response.status_code == 409
    assert response.json()["code"] == "APPOINTMENT_ALREADY_STARTED"


def test_list_appointments_starts_empty(api):
    response = api.get("/appointments")
    assert response.status_code == 200
    assert response.json() == {"items": [], "page": 1, "page_size": 20, "total": 0, "total_pages": 0}


def test_list_appointments_orders_by_start_then_id(api):
    later = api.post("/appointments", json=booking("15:00", "16:00"))
    first_candidate = api.post("/appointments", json=booking())
    second_candidate = api.post("/appointments", json=booking(cpf="52998224725"))
    assert [result.status_code for result in (later, first_candidate, second_candidate)] == [201, 201, 201]
    tied = sorted((first_candidate.json(), second_candidate.json()), key=lambda appointment: appointment["id"])

    response = api.get("/appointments")

    assert response.status_code == 200
    assert response.json()["items"] == [*tied, later.json()]
    pages = [api.get("/appointments", params={"page": i, "page_size": 1}).json() for i in range(1, 5)]
    assert [item for page in pages for item in page["items"]] == [*tied, later.json()]
    assert pages[-1] == {"items": [], "page": 4, "page_size": 1, "total": 3, "total_pages": 3}


@pytest.mark.parametrize(("field", "value"), [("page", 0), ("page_size", 0), ("page_size", 101)])
def test_invalid_pagination(api, field, value):
    response = api.get("/appointments", params={field: value})
    assert response.status_code == 422
    assert response.json()["fields"] == [field]

def test_search_matches_client_and_professional_without_accents(api):
    desired = booking()
    desired["client"]["name"] = "João de Sá"
    desired["professional"]["name"] = "Lúcia Andrade"
    first = api.post("/appointments", json=desired)
    other = api.post("/appointments", json=booking("15:00", "16:00", cpf="12345678909"))
    assert first.status_code == other.status_code == 201
    for query in ("  JOAO  ", "lúcia", "444.777", "11144477735"):
        response = api.get("/appointments", params={"q": query, "page_size": 1})
        assert response.status_code == 200, response.text
        assert response.json()["items"] == [first.json()]
        assert response.json()["total"] == 1
    assert api.get("/appointments", params={"q": "%"}).json()["items"] == []


def test_search_by_client_cpf(api):
    desired = api.post("/appointments", json=booking())
    data = booking("15:00", "16:00")
    data["client"]["cpf"] = "12345678909"
    assert api.post("/appointments", json=data).status_code == desired.status_code == 201
    assert api.get("/appointments", params={"q": "529.982.247-25"}).json()["items"] == [desired.json()]


def test_date_filter_uses_local_day_and_combines_with_search(api):
    def schedule(name, start, end):
        data = booking()
        data["client"]["name"] = name
        data["starts_at"], data["ends_at"] = start, end
        response = api.post("/appointments", json=data)
        assert response.status_code == 201, response.text
        return response.json()

    previous = schedule("Anterior", "2099-01-11T02:59:00Z", "2099-01-11T03:00:00Z")
    first = schedule("João", "2099-01-11T03:00:00Z", "2099-01-11T03:01:00Z")
    last = schedule("Maria", "2099-01-12T02:59:00Z", "2099-01-12T03:00:00Z")
    schedule("João", "2099-01-12T03:00:00Z", "2099-01-12T03:01:00Z")

    filters = {"date": "2099-01-11"}
    assert api.get("/appointments", params=filters).json()["items"] == [first, last]
    assert api.get("/appointments", params={**filters, "timezone": "UTC"}).json()["items"] == [previous, first]
    assert api.get("/appointments", params={**filters, "q": "Joao"}).json()["items"] == [first]


@pytest.mark.parametrize(("params", "field"), [
    ({"date": "2099-02-30"}, "date"),
    ({"date": "2099-01-11", "timezone": "invalid/zone"}, "timezone"),
])
def test_invalid_filters(api, params, field):
    response = api.get("/appointments", params=params)
    assert response.status_code == 422
    assert response.json()["fields"] == [field]


def test_delete_removes_appointment_and_releases_period(api):
    original = api.post("/appointments", json=booking())
    assert original.status_code == 201, original.text
    path = f"/appointments/{original.json()['id']}"

    deleted = api.delete(path)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert api.get("/appointments").json()["items"] == []
    missing = api.delete(path)
    assert missing.status_code == 404
    assert missing.json()["code"] == "APPOINTMENT_NOT_FOUND"

    replacement = api.post("/appointments", json=booking())
    assert replacement.status_code == 201, replacement.text
    assert replacement.json()["id"] != original.json()["id"]
