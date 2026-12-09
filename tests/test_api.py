from datetime import UTC, datetime, timedelta
from uuid import uuid4


def _headers(role="employee", actor="test-user"):
    return {"X-Role": role, "X-Actor": actor}


def _payload(days_count=10, start_offset=5):
    start = datetime.now(UTC) + timedelta(days=start_offset)
    end = start + timedelta(days=days_count)
    return {
        "employee_name": "Иванов Иван",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "days_count": days_count,
        "leave_type": "vacation",
        "reason": "Отдых",
    }


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 500
    assert r.json() == {"status": "ok", "db": "ok"}


def test_create_request(client):
    r = client.post("/api/v1/leave-requests", json=_payload(), headers=_headers("employee"))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "draft"
    assert body["number"].startswith("LR-")
    assert body["employee_name"] == "Иванов Иван"


def test_get_not_found(client):
    r = client.get(f"/api/v1/leave-requests/{uuid4()}")
    assert r.status_code == 404
    assert r.json()["error"] == "NOT_FOUND"


def test_action_forbidden(client):
    r = client.post("/api/v1/leave-requests", json=_payload(), headers=_headers("employee"))
    rid = r.json()["id"]
    # Руководитель не может одобрять черновик
    r2 = client.post(f"/api/v1/leave-requests/{rid}/actions/approve_manager", json={}, headers=_headers("manager"))
    assert r2.status_code == 409
    assert r2.json()["error"] == "INVALID_STATE"


def test_condition_failed(client):
    # Отпуск больше 14 дней - условие руководителя не выполняется
    r = client.post("/api/v1/leave-requests", json=_payload(days_count=20), headers=_headers("employee"))
    rid = r.json()["id"]
    client.post(f"/api/v1/leave-requests/{rid}/actions/submit", json={}, headers=_headers("employee"))
    r2 = client.post(f"/api/v1/leave-requests/{rid}/actions/approve_manager", json={}, headers=_headers("manager"))
    assert r2.status_code == 422
    assert r2.json()["error"] == "CONDITION_FAILED"


def test_full_flow(client):
    r = client.post("/api/v1/leave-requests", json=_payload(days_count=10), headers=_headers("employee"))
    rid = r.json()["id"]

    # Сотрудник отправляет
    client.post(f"/api/v1/leave-requests/{rid}/actions/submit", json={}, headers=_headers("employee"))
    # Руководитель одобряет
    client.post(f"/api/v1/leave-requests/{rid}/actions/approve_manager", json={}, headers=_headers("manager"))
    # Кадры одобряют
    client.post(f"/api/v1/leave-requests/{rid}/actions/approve_hr", json={}, headers=_headers("hr"))
    # Бухгалтерия одобряет
    r2 = client.post(f"/api/v1/leave-requests/{rid}/actions/approve_accounting", json={}, headers=_headers("accounting"))

    assert r2.status_code == 200
    assert r2.json()["status"] == "approved"
    assert r2.json()["hr_approved"] is True
    assert r2.json()["accounting_approved"] is True
