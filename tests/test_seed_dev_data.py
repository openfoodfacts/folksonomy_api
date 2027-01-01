import pytest

from scripts import seed_dev_data


def test_seed_requires_development_environment(monkeypatch):
    monkeypatch.setattr(seed_dev_data.settings, "ENVIRONMENT", "production")

    with pytest.raises(RuntimeError, match="ENVIRONMENT must be 'development'"):
        import asyncio

        asyncio.run(seed_dev_data.seed_database())


def test_cli_requires_confirmation(monkeypatch):
    monkeypatch.setattr("sys.argv", ["seed_dev_data"])

    with pytest.raises(SystemExit) as exc:
        seed_dev_data.main()

    assert exc.value.code == 2


def test_seed_inserts_new_records_and_skips_existing(monkeypatch, capsys):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    monkeypatch.setattr(seed_dev_data.settings, "ENVIRONMENT", "development")

    rowcounts = [1, 0, 1, 0, 1, 0]
    executed_queries = []
    terminated = []

    @asynccontextmanager
    async def fake_transaction():
        yield None

    async def fake_db_exec(query, params):
        executed_queries.append((query, params))
        return SimpleNamespace(rowcount=rowcounts[len(executed_queries) - 1]), "0ms"

    async def fake_terminate():
        terminated.append(True)

    monkeypatch.setattr(seed_dev_data.db, "transaction", fake_transaction)
    monkeypatch.setattr(seed_dev_data.db, "db_exec", fake_db_exec)
    monkeypatch.setattr(seed_dev_data.db, "terminate", fake_terminate)

    asyncio.run(seed_dev_data.seed_database())

    output = capsys.readouterr().out

    assert len(executed_queries) == len(seed_dev_data.SAMPLE_DATA)
    assert all(
        "ON CONFLICT (product, owner, k) DO NOTHING" in q for q, _ in executed_queries
    )
    assert all(
        params[3] == "" and params[4] == 1 and params[5] == "dev-seed"
        for _, params in executed_queries
    )
    assert "Inserted: 3" in output
    assert "Skipped (already existing): 3" in output
    assert terminated == [True]


def test_seed_exits_transaction_with_error_and_terminates_on_failure(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    monkeypatch.setattr(seed_dev_data.settings, "ENVIRONMENT", "development")

    tx_events = []
    terminated = []
    call_count = 0

    @asynccontextmanager
    async def fake_transaction():
        tx_events.append("enter")
        try:
            yield None
        except BaseException:
            tx_events.append("rollback")
            raise
        else:
            tx_events.append("commit")

    async def failing_db_exec(query, params):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("simulated db failure")
        return SimpleNamespace(rowcount=1), "0ms"

    async def fake_terminate():
        terminated.append(True)

    monkeypatch.setattr(seed_dev_data.db, "transaction", fake_transaction)
    monkeypatch.setattr(seed_dev_data.db, "db_exec", failing_db_exec)
    monkeypatch.setattr(seed_dev_data.db, "terminate", fake_terminate)

    with pytest.raises(RuntimeError, match="simulated db failure"):
        asyncio.run(seed_dev_data.seed_database())

    assert tx_events == ["enter", "rollback"]
    assert terminated == [True]


def test_seed_does_not_touch_db_when_environment_is_not_development(monkeypatch):
    import asyncio

    monkeypatch.setattr(seed_dev_data.settings, "ENVIRONMENT", "production")
    db_called = []

    def fail_if_called(*args, **kwargs):
        db_called.append(True)
        raise AssertionError("Database must not be accessed outside development")

    monkeypatch.setattr(seed_dev_data.db, "transaction", fail_if_called)
    monkeypatch.setattr(seed_dev_data.db, "terminate", fail_if_called)

    with pytest.raises(RuntimeError, match="ENVIRONMENT must be 'development'"):
        asyncio.run(seed_dev_data.seed_database())

    assert db_called == []
