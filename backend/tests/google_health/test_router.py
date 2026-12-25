"""Tests for the link callback and for sync_user, using a real SQLite session."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import BackgroundTasks

import core.config as core_config
import google_health.activity_utils as activity_utils
import google_health.client as google_health_client
import google_health.crud as crud
import google_health.oauth as oauth
import google_health.router as router
from tests._helpers.db import create_sqlite_session

NOW = datetime(2026, 10, 20, 12, 0, tzinfo=UTC)
SCOPE = " ".join(oauth.SCOPES)


@pytest.fixture(autouse=True)
def fake_encryption():
    with (
        patch("core.cryptography.encrypt_token_fernet", lambda t: None if t is None else f"enc:{t}"),
        patch("core.cryptography.decrypt_token_fernet", lambda t: None if t is None else t.removeprefix("enc:")),
    ):
        yield


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(core_config.settings, "GOOGLE_HEALTH_CLIENT_ID", "cid")
    monkeypatch.setattr(core_config.settings, "GOOGLE_HEALTH_CLIENT_SECRET", "secret")
    monkeypatch.setattr(core_config.settings, "GOOGLE_HEALTH_REDIRECT_URI", "http://localhost/cb")


@pytest.fixture
def db():
    session = create_sqlite_session()
    yield session
    session.close()


def _tokens() -> oauth.TokenSet:
    return oauth.TokenSet("A", NOW + timedelta(hours=1), "R", SCOPE)


async def _callback(db, tasks=None, **query):
    return await router.googlehealth_callback(db, MagicMock(), tasks or BackgroundTasks(), **query)


async def test_callback_links_the_user_and_consumes_the_state(db):
    crud.set_state(7, "st", db)

    with patch("google_health.oauth.exchange_code", AsyncMock(return_value=_tokens())) as exchange:
        response = await _callback(db, state="st", code="the-code")

    assert response.status_code == 303
    assert response.headers["location"] == "/settings/integrations?googlehealth=linked"
    exchange.assert_awaited_once_with("the-code", "cid", "secret", "http://localhost/cb")
    assert crud.linked_user_ids(db) == [7]
    assert crud.get_integrations_by_state("st", db) is None


async def test_callback_with_unknown_state_is_rejected_without_calling_google(db):
    with patch("google_health.oauth.exchange_code", AsyncMock()) as exchange:
        response = await _callback(db, state="nope", code="c")

    assert response.status_code == 400
    exchange.assert_not_awaited()


async def test_callback_state_cannot_be_reused(db):
    crud.set_state(7, "st", db)
    with patch("google_health.oauth.exchange_code", AsyncMock(return_value=_tokens())):
        await _callback(db, state="st", code="c")
        second = await _callback(db, state="st", code="c")

    assert second.status_code == 400


async def test_callback_when_user_denies_access_links_nothing(db):
    crud.set_state(7, "st", db)

    with patch("google_health.oauth.exchange_code", AsyncMock()) as exchange:
        response = await _callback(db, state="st", error="access_denied")

    assert response.status_code == 303
    assert response.headers["location"].endswith("googlehealth=denied")
    exchange.assert_not_awaited()
    assert crud.linked_user_ids(db) == []
    assert crud.get_integrations_by_state("st", db) is None


async def test_callback_failed_exchange_links_nothing_and_does_not_leak(db):
    crud.set_state(7, "st", db)
    failing = AsyncMock(side_effect=oauth.GoogleHealthOAuthError("Not all required permissions were granted: x"))

    with patch("google_health.oauth.exchange_code", failing):
        response = await _callback(db, state="st", code="c")

    assert response.status_code == 303
    assert response.headers["location"].endswith("googlehealth=scopes")
    assert crud.linked_user_ids(db) == []


async def test_callback_other_exchange_failure_redirects_with_a_generic_error(db):
    crud.set_state(7, "st", db)

    with patch("google_health.oauth.exchange_code", AsyncMock(side_effect=oauth.GoogleHealthOAuthError("boom"))):
        response = await _callback(db, state="st", code="c")

    assert response.headers["location"].endswith("googlehealth=error")
    assert crud.linked_user_ids(db) == []


async def test_auth_url_stores_a_fresh_state(db):
    result = await router.googlehealth_auth_url(None, None, 7, db)

    state = crud.get_integrations(7, db).googlehealth_state
    assert state
    assert f"state={state}" in result["url"]


async def test_auth_url_needs_a_configured_client(db, monkeypatch):
    monkeypatch.setattr(core_config.settings, "GOOGLE_HEALTH_CLIENT_ID", None)
    with pytest.raises(router.HTTPException) as info:
        await router.googlehealth_auth_url(None, None, 7, db)
    assert info.value.status_code == 503


async def test_status_never_returns_tokens(db):
    crud.link(7, _tokens(), db)

    result = await router.googlehealth_status(None, None, 7, db)

    assert result["linked"] is True
    assert result["configured"] is True
    assert result["access_token_expires_at"] is not None
    assert not {"access_token", "refresh_token", "token"} & set(result)


async def test_sync_user_unlinks_when_google_rejects_the_token(db):
    crud.link(7, _tokens(), db)
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with (
        patch("google_health.token_utils.get_valid_access_token", AsyncMock(return_value="A")),
        patch("google_health.client.GoogleHealthClient", return_value=client),
        patch(
            "google_health.activity_utils.fetch_and_process_exercises",
            AsyncMock(side_effect=google_health_client.GoogleHealthAuthError("403")),
        ),
    ):
        result = await activity_utils.sync_user(7, 7, MagicMock(), db)

    assert result is None
    assert crud.linked_user_ids(db) == []
    row = crud.get_integrations(7, db)
    assert crud.broken_at(row) is not None
    assert crud.last_sync_at(row) is None


async def test_sync_user_skips_unlinked_users(db):
    with (
        patch("google_health.token_utils.get_valid_access_token", AsyncMock(return_value=None)),
        patch("google_health.client.GoogleHealthClient") as client,
    ):
        assert await activity_utils.sync_user(7, 7, MagicMock(), db) is None
    client.assert_not_called()


async def _sync(db, outcome):
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    with (
        patch("google_health.token_utils.get_valid_access_token", AsyncMock(return_value="A")),
        patch("google_health.client.GoogleHealthClient", return_value=client),
        patch("google_health.activity_utils.fetch_and_process_exercises", outcome),
    ):
        return await activity_utils.sync_user(7, 7, MagicMock(), db)


async def test_a_sync_that_gets_through_is_remembered_even_with_nothing_new(db):
    crud.link(7, _tokens(), db)

    await _sync(db, AsyncMock(return_value=None))

    assert datetime.now(UTC) - crud.last_sync_at(crud.get_integrations(7, db)) < timedelta(minutes=1)


async def test_a_failed_sync_is_not_counted_and_keeps_the_link(db):
    crud.link(7, _tokens(), db)

    await _sync(db, AsyncMock(side_effect=RuntimeError("network")))

    row = crud.get_integrations(7, db)
    assert crud.last_sync_at(row) is None
    assert crud.broken_at(row) is None
    assert crud.linked_user_ids(db) == [7]


@pytest.mark.parametrize(
    ("since", "days"),
    [
        (None, 7),
        (timedelta(hours=1), 7),
        (timedelta(days=5, hours=23), 7),
        (timedelta(days=20), 22),
        (timedelta(days=300), 60),
    ],
)
def test_catch_up_reaches_back_to_the_last_sync(db, since, days):
    crud.link(7, _tokens(), db)
    if since is not None:
        crud.store_sync_time(7, NOW - since, db)

    assert activity_utils.catch_up_days(7, db, now=NOW) == days


async def test_linking_again_fetches_what_was_missed(db):
    crud.store_sync_time(7, datetime.now(UTC) - timedelta(days=20), db)
    crud.set_state(7, "st", db)
    tasks = BackgroundTasks()

    with patch("google_health.oauth.exchange_code", AsyncMock(return_value=_tokens())):
        await _callback(db, tasks, state="st", code="c")

    (task,) = tasks.tasks
    assert task.func is router._sync_in_background
    assert task.args[:2] == (7, 22)


async def test_status_tells_a_broken_link_from_one_the_user_removed(db):
    crud.link(7, _tokens(), db)
    crud.unlink(7, db, broken_at=NOW)
    broken = await router.googlehealth_status(None, None, 7, db)
    assert broken["linked"] is False
    assert broken["broken_at"] == NOW.isoformat()

    crud.unlink(7, db)
    assert (await router.googlehealth_status(None, None, 7, db))["broken_at"] is None


async def test_status_reports_an_overdue_sync_only_while_linked(db):
    crud.link(7, _tokens(), db)
    assert (await router.googlehealth_status(None, None, 7, db))["sync_overdue"] is False

    crud.store_sync_time(7, datetime.now(UTC) - timedelta(hours=2), db)
    assert (await router.googlehealth_status(None, None, 7, db))["sync_overdue"] is False

    crud.store_sync_time(7, datetime.now(UTC) - timedelta(hours=30), db)
    assert (await router.googlehealth_status(None, None, 7, db))["sync_overdue"] is True

    crud.unlink(7, db)
    assert (await router.googlehealth_status(None, None, 7, db))["sync_overdue"] is False
