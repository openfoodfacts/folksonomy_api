import contextlib
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from folksonomy import db
from folksonomy.api import app
from folksonomy.models import User
from folksonomy.utils.auth import get_current_user

ExecutedCall = tuple[str, tuple[Any, ...] | list[Any]]


class _FakeCursor:
    def __init__(self, fetchone_value: Any = None, rowcount: int = 1) -> None:
        self._fetchone_value = fetchone_value
        self.rowcount = rowcount

    async def fetchone(self) -> Any:
        return self._fetchone_value


def _patch_db(
    monkeypatch: pytest.MonkeyPatch,
    cursor_factory: Callable[[int], _FakeCursor] | None = None,
) -> list[ExecutedCall]:
    executed: list[ExecutedCall] = []

    @contextlib.asynccontextmanager
    async def noop_transaction():
        yield _FakeCursor()

    async def fake_db_exec(query: str, params: tuple[Any, ...] | list[Any] = ()):
        executed.append((query, params))
        cursor = (
            cursor_factory(len(executed))
            if cursor_factory is not None
            else _FakeCursor(fetchone_value=[[]])
        )
        return cursor, "0.1ms"

    monkeypatch.setattr(db, "transaction", noop_transaction)
    monkeypatch.setattr(db, "db_exec", fake_db_exec)
    return executed


@pytest.fixture
def fake_db(monkeypatch: pytest.MonkeyPatch) -> list[ExecutedCall]:
    return _patch_db(monkeypatch)


def test_product_versions_normalizes_key_case(fake_db: list[ExecutedCall]) -> None:
    with TestClient(app) as client:
        response = client.get("/product/3701027900003/ Color /versions")
    assert response.status_code == 200
    assert len(fake_db) == 1
    assert fake_db[0][1] == ("3701027900003", "", "color")


def test_values_by_key_normalizes_key_case(fake_db: list[ExecutedCall]) -> None:
    with TestClient(app) as client:
        response = client.get("/values/ COLOR ")
    assert response.status_code == 200
    assert len(fake_db) == 1
    assert fake_db[0][1][:2] == ["", "color"]


def test_products_list_normalizes_key_case(fake_db: list[ExecutedCall]) -> None:
    with TestClient(app) as client:
        response = client.get("/products?k=%20Color%20")
    assert response.status_code == 200
    assert len(fake_db) == 1
    assert fake_db[0][1] == ["", "color"]


def test_products_list_rejects_whitespace_key(fake_db: list[ExecutedCall]) -> None:
    with TestClient(app) as client:
        response = client.get("/products?k=%20%20")
    assert response.status_code == 422
    assert fake_db == []


def test_products_stats_normalizes_key_case(fake_db: list[ExecutedCall]) -> None:
    with TestClient(app) as client:
        response = client.get("/products/stats?k=%20Color%20")
    assert response.status_code == 200
    assert len(fake_db) == 1
    assert fake_db[0][1] == ["", "color"]


def test_product_delete_normalizes_key_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executed = _patch_db(monkeypatch, lambda _step: _FakeCursor(rowcount=1))
    app.dependency_overrides[get_current_user] = lambda: User(user_id="foo")
    try:
        with TestClient(app) as client:
            response = client.delete("/product/3701027900001/%20Color%20?version=1")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert response.json() == "ok"
    assert len(executed) == 2
    assert executed[0][1] == ("foo", "3701027900001", "", "color", 1)
    assert executed[1][1] == ("3701027900001", "", "color")


def test_product_delete_conflict_check_normalizes_key_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def cursor_for_step(step: int) -> _FakeCursor:
        if step == 1:
            return _FakeCursor(rowcount=1)
        if step == 2:
            return _FakeCursor(rowcount=0)
        return _FakeCursor(fetchone_value=[2], rowcount=1)

    executed = _patch_db(monkeypatch, cursor_for_step)
    app.dependency_overrides[get_current_user] = lambda: User(user_id="foo")
    try:
        with TestClient(app) as client:
            response = client.delete("/product/3701027900001/COLOR?version=1")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 422
    assert len(executed) == 3
    assert executed[2][1] == ("3701027900001", "", "color")
