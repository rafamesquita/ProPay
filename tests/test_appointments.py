from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier, local
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.modules.appointments.application.appointments import RetryableWrite
from app.modules.appointments.http.routes import request_clock
from app.infrastructure import database
from app.main import app
from app.migrate import migrate

pytestmark = pytest.mark.integration


@pytest.fixture
def api(monkeypatch, db, auth_headers):
    monkeypatch.setattr(database, "engine", db)
    monkeypatch.setitem(app.dependency_overrides, request_clock, lambda: lambda: datetime(2099, 1, 10, 12, tzinfo=UTC))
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


def test_started_appointment_can_move_to_a_future_period(api, monkeypatch):
    appointment = api.post("/appointments", json=booking()).json()
    monkeypatch.setitem(app.dependency_overrides, request_clock, lambda: lambda: datetime(2099, 1, 10, 14, tzinfo=UTC))
    invalid = api.put(f"/appointments/{appointment['id']}", json=booking("13:00", "15:00"))
    assert invalid.status_code == 422

    response = api.put(f"/appointments/{appointment['id']}", json=booking("16:00", "17:00"))
    assert response.status_code == 200
    assert response.json()["starts_at"] == "2099-01-10T16:00:00Z"
    assert api.get("/appointments").json()["items"] == [response.json()]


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


def created(api, payload):
    response = api.post("/appointments", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_history_tracks_changes_and_survives_deletion(api):
    original = created(api, booking())
    path = f"/appointments/{original['id']}"
    changed = booking("14:30", "15:00")
    changed["client"].update(name="Nome alterado", cpf="123.456.789-09", email="other@example.com")
    edited = api.put(path, json=changed)
    assert edited.status_code == 200

    repeated = api.put(path, json=changed)
    assert repeated.json()["updated_at"] == edited.json()["updated_at"]
    assert api.delete(path).status_code == 204
    response = api.get("/appointments/history", params={"appointment_id": original["id"]})
    assert response.status_code == 200
    deleted, updated, initial = response.json()["items"]
    assert [event["operation"] for event in (deleted, updated, initial)] == ["deleted", "updated", "created"]
    assert all(event["appointment_id"] == original["id"] for event in (deleted, updated, initial))
    assert initial["appointment"] == original
    assert updated["appointment"] == deleted["appointment"] == edited.json()
    assert all(event["occurred_at"].endswith("Z") for event in (deleted, updated, initial))
    assert updated["changes"] == [
        {"field": "client.name", "before": original["client"]["name"], "after": "Nome alterado"},
        {"field": "client.cpf"},
        {"field": "client.email"},
        {"field": "starts_at", "before": "2099-01-10T14:00:00Z", "after": "2099-01-10T14:30:00Z"},
    ]
    empty = api.get("/appointments/history", params={"appointment_id": str(uuid4())})
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "page": 1, "page_size": 5, "total": 0, "total_pages": 0}
    assert api.get("/appointments/history", params={"appointment_id": "invalid"}).status_code == 422


def test_stale_edit_preserves_current_appointment_and_history(api):
    original = created(api, booking())
    path = f"/appointments/{original['id']}"
    version = {"expected_updated_at": original["updated_at"]}
    first_edit = booking()
    first_edit["client"]["name"] = "Mudança salva"
    accepted = api.put(path, params=version, json=first_edit)
    assert accepted.status_code == 200

    stale_edit = booking()
    stale_edit["professional"]["name"] = "Mudança concorrente"
    rejected = api.put(path, params=version, json=stale_edit)
    assert rejected.status_code == 412
    assert rejected.json()["code"] == "STALE_APPOINTMENT"
    assert api.get("/appointments").json()["items"] == [accepted.json()]
    assert [event["operation"] for event in api.get("/appointments/history", params={"appointment_id": original["id"]}).json()["items"]] == ["updated", "created"]

    stale_edit["client"]["name"] = accepted.json()["client"]["name"]
    fresh = api.put(path, params={"expected_updated_at": accepted.json()["updated_at"]}, json=stale_edit)
    assert fresh.status_code == 200


def test_history_paginates_all_appointments_and_filters_by_id(api):
    original = created(api, booking())
    path = f"/appointments/{original['id']}"
    for number in range(6):
        changed = booking()
        changed["client"]["name"] = f"Edição {number}"
        assert api.put(path, json=changed).status_code == 200

    other = created(api, booking("16:00", "17:00"))
    assert api.delete(f"/appointments/{other['id']}").status_code == 204
    full = api.get("/appointments/history", params={"page_size": 20}).json()
    assert (full["page"], full["page_size"], full["total"], full["total_pages"]) == (1, 20, 9, 1)
    assert [event["appointment_id"] for event in full["items"]] == [other["id"]] * 2 + [original["id"]] * 7

    first = api.get("/appointments/history").json()
    assert first["page_size"] == 5
    second = api.get("/appointments/history", params={"page_size": 5, "page": 2}).json()
    assert first["items"] + second["items"] == full["items"]

    filters = {"appointment_id": original["id"], "page_size": 5}
    first = api.get("/appointments/history", params=filters).json()
    second = api.get("/appointments/history", params={**filters, "page": 2}).json()
    last = api.get("/appointments/history", params={**filters, "page": 3}).json()
    assert (first["page"], first["page_size"], first["total"], first["total_pages"]) == (1, 5, 7, 2)
    assert [event["changes"][0]["after"] for event in first["items"]] == [
        "Edição 5", "Edição 4", "Edição 3", "Edição 2", "Edição 1",
    ]
    assert second["page"] == 2
    assert len(second["items"]) == 2
    assert second["items"][0]["changes"][0]["after"] == "Edição 0"
    assert second["items"][1]["operation"] == "created"
    assert last == {"items": [], "page": 3, "page_size": 5, "total": 7, "total_pages": 2}
    assert api.get("/appointments/history", params={"page_size": 101}).status_code == 422


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_history_write_failure_rolls_back_appointment_change(api, db, method):
    original = None if method == "POST" else created(api, booking())
    path = f"/appointments/{original['id']}" if original else "/appointments"
    body = booking()
    body["client"]["name"] = "Não persistir"
    kwargs = {} if method == "DELETE" else {"json": body}

    def fail_history(_conn, _cursor, statement, *_args):
        if statement.lstrip().startswith("INSERT INTO appointment_history"):
            raise SQLAlchemyError("simulated history write error")

    event.listen(db, "before_cursor_execute", fail_history)
    try:
        assert api.request(method, path, **kwargs).status_code == 500
    finally:
        event.remove(db, "before_cursor_execute", fail_history)

    assert api.get("/appointments").json()["items"] == ([original] if original else [])
    events = api.get("/appointments/history").json()["items"]
    assert [event["operation"] for event in events] == (["created"] if original else [])
    if original:
        assert events[0]["appointment"] == original


def test_concurrent_edits_record_the_preceding_value(api, db):
    original = created(api, booking())
    path = f"/appointments/{original['id']}"
    barrier = Barrier(2)

    def before_lock(_conn, _cursor, statement, *_args):
        if statement.startswith("SELECT * FROM appointments") and "FOR UPDATE" in statement:
            barrier.wait(timeout=10)

    def rename(name):
        data = booking()
        data["client"]["name"] = name
        return api.put(path, json=data)

    event.listen(db, "before_cursor_execute", before_lock)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            requests = [executor.submit(rename, name) for name in ("Primeira edição", "Segunda edição")]
            assert [request.result(timeout=20).status_code for request in requests] == [200, 200]
    finally:
        event.remove(db, "before_cursor_execute", before_lock)

    latest, earlier, initial = api.get("/appointments/history", params={"appointment_id": original["id"]}).json()["items"]
    assert [event["operation"] for event in (latest, earlier, initial)] == ["updated", "updated", "created"]
    assert earlier["changes"][0]["before"] == original["client"]["name"]
    assert latest["changes"][0]["before"] == earlier["changes"][0]["after"]
    assert latest["changes"][0]["after"] == api.get("/appointments").json()["items"][0]["client"]["name"]


def test_history_migration_preserves_existing_appointments(api, db):
    original = created(api, booking())
    # Restore the schema and ledger that existed before migration 003.
    with db.begin() as connection:
        connection.execute(text("DROP TABLE appointment_history"))
        connection.execute(text(
            "DELETE FROM bookflow_schema_migrations WHERE version = '003_appointment_history.sql'"
        ))

    migrate(db)
    migrate(db)

    assert api.get("/appointments").json()["items"] == [original]
    filters = {"appointment_id": original["id"]}
    response = api.get("/appointments/history", params=filters)
    assert response.status_code == 200
    assert response.json()["items"] == []

    edited = api.put(f"/appointments/{original['id']}", json=booking("16:00", "17:00"))
    assert edited.status_code == 200, edited.text
    (first,) = api.get("/appointments/history", params=filters).json()["items"]
    assert first["operation"] == "updated"
    assert first["appointment"] == edited.json()
    assert first["changes"][0]["before"] == original["starts_at"]


def test_list_paginates_filtered_results_in_stable_order(api):
    first = created(api, booking())
    second = created(api, booking(cpf="529.982.247-25"))
    another = booking("15:00", "16:00")
    another["client"]["name"] = "Fora da busca"
    created(api, another)
    ordered = sorted([first, second], key=lambda item: item["id"])

    filters = {"q": "Pessoa de teste", "date": "2099-01-10", "page_size": 1}
    for page, items in enumerate(([ordered[0]], [ordered[1]], []), start=1):
        response = api.get("/appointments", params={**filters, "page": page})
        assert response.status_code == 200
        assert response.json() == {
            "items": items, "page": page, "page_size": 1, "total": 2, "total_pages": 2,
        }


def test_concurrent_edits_cannot_move_two_appointments_to_overlapping_periods(api, db):
    originals = [created(api, booking("13:00", "14:00")), created(api, booking("14:00", "15:00"))]
    proposals = [booking("16:00", "17:00"), booking("16:30", "17:30")]
    barrier = Barrier(2)
    worker = local()

    def before_update(_connection, _cursor, statement, *_args):
        if statement.lstrip().startswith("UPDATE appointments") and not getattr(worker, "synchronized", False):
            worker.synchronized = True
            barrier.wait(timeout=10)

    event.listen(db, "before_cursor_execute", before_update)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            requests = [
                executor.submit(api.put, f"/appointments/{row['id']}", json=payload)
                for row, payload in zip(originals, proposals, strict=True)
            ]
            responses = [request.result(timeout=20) for request in requests]
    finally:
        event.remove(db, "before_cursor_execute", before_update)

    assert sorted(response.status_code for response in responses) == [200, 409]
    saved = {row["id"]: row for row in api.get("/appointments").json()["items"]}
    for original, response in zip(originals, responses, strict=True):
        appointment_id = original["id"]
        events = api.get("/appointments/history", params={"appointment_id": appointment_id}).json()["items"]
        if response.status_code == 409:
            assert response.json()["code"] == "APPOINTMENT_CONFLICT"
            assert saved[appointment_id] == original
            assert [event["operation"] for event in events] == ["created"]
        else:
            assert saved[appointment_id] == response.json()
            assert [event["operation"] for event in events] == ["updated", "created"]


def test_equivalent_instants_conflict_across_time_zones(api):
    original = created(api, booking())
    equivalent = booking()
    equivalent["starts_at"] = "2099-01-10T11:00:00-03:00"
    equivalent["ends_at"] = "2099-01-10T12:00:00-03:00"

    response = api.post("/appointments", json=equivalent)

    assert response.status_code == 409
    assert response.json()["code"] == "APPOINTMENT_CONFLICT"
    assert api.get("/appointments").json()["items"] == [original]


def test_direct_database_write_enforces_exclusion(api, db):
    created(api, booking())
    with pytest.raises(IntegrityError) as violation:
        with db.begin() as connection:
            connection.execute(text("""
                INSERT INTO appointments (
                    id, client_name, client_cpf, client_email, professional_name,
                    professional_cpf, starts_at, ends_at
                )
                SELECT :id, client_name, client_cpf, client_email, professional_name,
                       professional_cpf, starts_at, ends_at FROM appointments
            """), {"id": uuid4()})
    assert violation.value.orig.sqlstate == "23P01"
    assert violation.value.orig.diag.constraint_name == "appointments_professional_no_overlap"


@pytest.mark.parametrize("clock_advances_on", ["row_lock", "retry"])
def test_reschedule_rejects_a_start_that_passes_during_the_write(api, db, monkeypatch, clock_advances_on):
    original = created(api, booking())
    now = datetime(2099, 1, 10, 15, tzinfo=UTC)
    monkeypatch.setitem(app.dependency_overrides, request_clock, lambda: lambda: now)

    def advance_clock(_connection, _cursor, statement, *_args):
        nonlocal now
        if clock_advances_on == "row_lock" and "FOR UPDATE" in statement:
            now = datetime(2099, 1, 10, 16, 1, tzinfo=UTC)
        if clock_advances_on == "retry" and statement.lstrip().startswith("UPDATE appointments"):
            now = datetime(2099, 1, 10, 16, 1, tzinfo=UTC)
            raise RetryableWrite()

    event_name = "after_cursor_execute" if clock_advances_on == "row_lock" else "before_cursor_execute"
    event.listen(db, event_name, advance_clock)
    try:
        response = api.put(f"/appointments/{original['id']}", json=booking("16:00", "17:00"))
    finally:
        event.remove(db, event_name, advance_clock)

    assert response.status_code == 422
    assert response.json()["fields"] == ["starts_at"]
    assert api.get("/appointments").json()["items"] == [original]
    history = api.get("/appointments/history", params={"appointment_id": original["id"]}).json()["items"]
    assert [entry["operation"] for entry in history] == ["created"]
