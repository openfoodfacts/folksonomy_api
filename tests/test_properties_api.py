"""API and lifespan tests for property documentation endpoints."""

from __future__ import annotations

import logging
from pathlib import Path
from types import MappingProxyType

import pytest
from fastapi.testclient import TestClient

import folksonomy.api as api_module
import folksonomy.db as db_module
import folksonomy.utils.properties as properties_module
from folksonomy.api import app
from folksonomy.routes.properties import get_property_registry
from folksonomy.utils.properties import (
    PropertyDirectoryNotFoundError,
    PropertyLoaderError,
    load_properties,
)


def _write_yaml(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _synthetic_boolean_yaml(key: str) -> str:
    return (
        "schema_version: 1\n"
        f"key: {key}\n"
        "name:\n"
        f"  en: Example {key}\n"
        "description:\n"
        f"  en: Synthetic description for {key}.\n"
        "why_contribute:\n"
        f"  en: Synthetic rationale for {key}.\n"
        "references:\n"
        f"  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/{key}\n"
        "value_type: boolean\n"
        "input_widget:\n"
        "  type: toggle\n"
        "  variant: switch\n"
    )


def _synthetic_decimal_yaml(key: str, *, wikidata_pid: str = "P1234") -> str:
    return (
        "schema_version: 1\n"
        f"key: {key}\n"
        "name:\n"
        f"  en: Example {key}\n"
        "description:\n"
        f"  en: Synthetic decimal description for {key}.\n"
        "why_contribute:\n"
        f"  en: Synthetic rationale for {key}.\n"
        "icon: off:sample-icon\n"
        "references:\n"
        f"  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/{key}\n"
        f"  wikidata_property: {wikidata_pid}\n"
        "value_type: decimal\n"
        "unit:\n"
        "  symbol: g\n"
        "  name:\n"
        "    en: Grams\n"
        "input_widget:\n"
        "  type: number\n"
        "  variant: input\n"
        "applicability:\n"
        "  projects:\n"
        "    - openfoodfacts\n"
        "  categories:\n"
        "    - en:test-category\n"
        "themes:\n"
        "  - sample\n"
        "knowledge_panel:\n"
        "  level: encouragement\n"
        "  display_type: value_with_icon\n"
        "  show_unit: true\n"
        "  show_wiki_link: true\n"
        "  show_wikidata_link: true\n"
    )


@pytest.fixture
def restore_app_state():
    had_properties = hasattr(app.state, "properties")
    previous_properties = getattr(app.state, "properties", None)
    previous_overrides = dict(app.dependency_overrides)
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        if had_properties:
            app.state.properties = previous_properties
        elif hasattr(app.state, "properties"):
            delattr(app.state, "properties")


@pytest.fixture
def forbid_db_transaction(monkeypatch: pytest.MonkeyPatch):
    calls: list[str] = []

    class _NoDbTransaction:
        async def __aenter__(self):
            calls.append("entered")
            raise AssertionError("db.transaction() must not run for /properties routes")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(db_module, "transaction", lambda: _NoDbTransaction())
    return calls


def test_list_and_detail_responses_deterministic_order_and_encoded_colons(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    restore_app_state,
    forbid_db_transaction,
):
    props_dir = tmp_path / "properties"
    _write_yaml(props_dir / "zeta.yaml", _synthetic_boolean_yaml("zeta"))
    _write_yaml(
        props_dir / "nutrients" / "fat.yaml",
        _synthetic_decimal_yaml("nutrients:fat", wikidata_pid="P2658"),
    )
    _write_yaml(
        props_dir / "alpha" / "nested" / "item.yml",
        _synthetic_boolean_yaml("alpha:nested:item"),
    )
    loaded = load_properties(props_dir)
    # Supply intentionally unsorted mapping to confirm route enforces deterministic order.
    unsorted = {
        "zeta": loaded["zeta"],
        "nutrients:fat": loaded["nutrients:fat"],
        "alpha:nested:item": loaded["alpha:nested:item"],
    }
    monkeypatch.setattr(api_module, "load_properties", lambda: unsorted)

    with TestClient(app) as client:
        list_resp = client.get("/properties")
        assert list_resp.status_code == 200
        summaries = list_resp.json()
        assert [item["key"] for item in summaries] == [
            "alpha:nested:item",
            "nutrients:fat",
            "zeta",
        ]
        fat_summary = summaries[1]
        assert fat_summary["unit_symbol"] == "g"
        assert fat_summary["icon"] == "off:sample-icon"
        assert fat_summary["projects"] == ["openfoodfacts"]
        assert fat_summary["categories"] == ["en:test-category"]
        assert fat_summary["themes"] == ["sample"]
        assert "knowledge_panel" not in fat_summary

        flat_resp = client.get("/properties/zeta")
        assert flat_resp.status_code == 200
        flat_doc = flat_resp.json()
        assert flat_doc["key"] == "zeta"
        assert flat_doc["boolean_values"]["true_value"] == "yes"
        assert flat_doc["knowledge_panel"]["level"] == "info"
        assert flat_doc["references"]["wikidata_url"] is None

        raw_colon_resp = client.get("/properties/nutrients:fat")
        encoded_colon_resp = client.get("/properties/nutrients%3Afat")
        assert raw_colon_resp.status_code == 200
        assert encoded_colon_resp.status_code == 200
        assert raw_colon_resp.json() == encoded_colon_resp.json()

        doc = raw_colon_resp.json()
        assert doc["key"] == "nutrients:fat"
        assert (
            doc["references"]["wikidata_url"]
            == "https://www.wikidata.org/wiki/Property:P2658"
        )
        assert doc["knowledge_panel"] == {
            "level": "encouragement",
            "display_type": "value_with_icon",
            "show_unit": True,
            "show_wiki_link": True,
            "show_wikidata_link": True,
        }

        deep_resp = client.get("/properties/alpha:nested:item")
        assert deep_resp.status_code == 200
        assert deep_resp.json()["key"] == "alpha:nested:item"

        assert client.post("/properties", json={}).status_code == 405

    assert forbid_db_transaction == []


def test_unknown_and_invalid_property_keys_return_404_and_422(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    restore_app_state,
    forbid_db_transaction,
):
    props_dir = tmp_path / "properties"
    _write_yaml(props_dir / "sample.yaml", _synthetic_boolean_yaml("sample"))
    monkeypatch.setattr(api_module, "load_properties", lambda: load_properties(props_dir))

    with TestClient(app) as client:
        missing_resp = client.get("/properties/unknown:property")
        assert missing_resp.status_code == 404
        assert missing_resp.json() == {"detail": "Property documentation not found"}
        assert str(tmp_path) not in missing_resp.text

        for bad_key in ("Color", "con", "foo..bar", "foo:", "nutrients%5Cfat"):
            resp = client.get(f"/properties/{bad_key}")
            assert resp.status_code == 422, f"Expected 422 for {bad_key!r}, got {resp.status_code}"
            assert resp.json() == {"detail": "Invalid property key"}
            assert str(tmp_path) not in resp.text

        # Percent-encoded slashes are rejected by either routing (404) or key validation (422).
        slash_resp = client.get("/properties/nutrients%2Ffat")
        assert slash_resp.status_code in (404, 422)
        assert str(tmp_path) not in slash_resp.text

    assert forbid_db_transaction == []


def test_uninitialized_registry_returns_sanitized_503(
    restore_app_state, forbid_db_transaction
):
    if hasattr(app.state, "properties"):
        delattr(app.state, "properties")

    client = TestClient(app)
    for path in ("/properties", "/properties/sample"):
        resp = client.get(path)
        assert resp.status_code == 503
        assert resp.json() == {"detail": "Property documentation is currently unavailable"}

    assert forbid_db_transaction == []


def test_missing_default_directory_logs_warning_and_initializes_empty_registry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    restore_app_state,
    forbid_db_transaction,
):
    missing_dir = tmp_path / "missing_properties"
    monkeypatch.setattr(properties_module, "DEFAULT_PROPERTIES_DIR", missing_dir)

    with caplog.at_level(logging.WARNING, logger="folksonomy.api"):
        with TestClient(app) as client:
            assert app.state.properties == MappingProxyType({})
            list_resp = client.get("/properties")
            assert list_resp.status_code == 200
            assert list_resp.json() == []

            detail_resp = client.get("/properties/sample")
            assert detail_resp.status_code == 404
            assert str(missing_dir) not in detail_resp.text

    assert any("initializing empty property registry" in rec.message for rec in caplog.records)
    assert forbid_db_transaction == []


def test_existing_non_directory_and_invalid_yaml_fail_startup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    restore_app_state,
):
    not_a_dir = _write_yaml(tmp_path / "properties", "key: x\n")
    monkeypatch.setattr(properties_module, "DEFAULT_PROPERTIES_DIR", not_a_dir)
    with pytest.raises(PropertyDirectoryNotFoundError):
        with TestClient(app):
            pass

    invalid_dir = tmp_path / "invalid_properties"
    _write_yaml(invalid_dir / "valid.yaml", _synthetic_boolean_yaml("valid"))
    bad_file = _write_yaml(invalid_dir / "broken.yaml", "key: [unclosed\n")
    monkeypatch.setattr(properties_module, "DEFAULT_PROPERTIES_DIR", invalid_dir)

    with caplog.at_level(logging.ERROR, logger="folksonomy.api"):
        with pytest.raises(PropertyLoaderError):
            with TestClient(app):
                pass

    assert any(str(bad_file) in rec.message for rec in caplog.records)


def test_broken_symlink_properties_dir_fails_startup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    restore_app_state,
):
    broken_link = tmp_path / "properties"
    try:
        broken_link.symlink_to(tmp_path / "missing_target", target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"OS does not permit creating symlinks: {exc}")

    monkeypatch.setattr(properties_module, "DEFAULT_PROPERTIES_DIR", broken_link)
    with caplog.at_level(logging.ERROR, logger="folksonomy.api"):
        with pytest.raises(PropertyDirectoryNotFoundError):
            with TestClient(app):
                pass

    assert any(str(broken_link) in rec.message for rec in caplog.records)


def test_runtime_loader_error_returns_sanitized_500_and_logs_details(
    caplog: pytest.LogCaptureFixture, restore_app_state, forbid_db_transaction
):
    secret_path = Path("/srv/internal/secret_properties/broken.yaml")
    raw_yaml = "secret_token: super-sensitive-value"

    def _failing_registry():
        raise PropertyLoaderError(
            f"Malformed YAML in {secret_path}: {raw_yaml}",
            source_path=secret_path,
        )

    app.dependency_overrides[get_property_registry] = _failing_registry

    with caplog.at_level(logging.ERROR, logger="folksonomy.api"):
        client = TestClient(app, raise_server_exceptions=False)
        for path in ("/properties", "/properties/sample"):
            resp = client.get(path)
            assert resp.status_code == 500
            assert resp.json() == {
                "detail": "Property documentation is currently unavailable"
            }
            assert str(secret_path) not in resp.text
            assert raw_yaml not in resp.text

    assert any(str(secret_path) in rec.message for rec in caplog.records)
    assert forbid_db_transaction == []


def test_registry_loaded_once_during_lifespan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    restore_app_state,
    forbid_db_transaction,
):
    props_dir = tmp_path / "properties"
    _write_yaml(props_dir / "sample.yaml", _synthetic_boolean_yaml("sample"))
    real_docs = load_properties(props_dir)
    call_count = 0

    def _counting_loader():
        nonlocal call_count
        call_count += 1
        return real_docs

    monkeypatch.setattr(api_module, "load_properties", _counting_loader)

    with TestClient(app) as client:
        assert call_count == 1
        assert client.get("/properties").status_code == 200
        assert client.get("/properties/sample").status_code == 200
        assert client.get("/properties/missing").status_code == 404
        assert call_count == 1

    assert forbid_db_transaction == []


def test_non_properties_route_still_uses_db_transaction_middleware(
    restore_app_state, monkeypatch: pytest.MonkeyPatch
):
    calls: list[str] = []

    class _TrackingTransaction:
        async def __aenter__(self):
            calls.append("entered")
            raise RuntimeError("stop-before-db")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(db_module, "transaction", lambda: _TrackingTransaction())
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/ping")
    assert resp.status_code == 500
    assert calls == ["entered"]

    # Prefix edge case: /properties-other must also remain transactional.
    calls.clear()
    resp_other = client.get("/properties-other")
    assert resp_other.status_code == 500
    assert calls == ["entered"]
