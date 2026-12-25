"""The splits endpoint: real route, SQLite, only the owner's own runs."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth.dependencies as auth_dependencies
import core.database as core_database
import run_splits.router as router
from tests._helpers.db import create_sqlite_session
from tests.activity_feedback.test_feedback import add_tour, as_run


@pytest.fixture
def db():
    session = create_sqlite_session()
    yield session
    session.close()


@pytest.fixture
def client(db):
    app = FastAPI()
    app.include_router(router.router, prefix="/run_splits")
    app.dependency_overrides[core_database.get_db] = lambda: db
    app.dependency_overrides[auth_dependencies.validate_access_token] = lambda: None
    app.dependency_overrides[auth_dependencies.check_scopes] = lambda: None
    app.dependency_overrides[auth_dependencies.get_sub_from_access_token] = lambda: 7
    return TestClient(app)


def test_a_run_has_splits(client, db):
    run = as_run(db, add_tour(db, speed=2.5))

    body = client.get(f"/run_splits/activities/{run.id}").json()

    assert [split["number"] for split in body["splits"]] == [1, 2]
    assert body["splits"][0]["distance_m"] == 1000
    assert body["missing_start_s"] is None


def test_a_hike_has_none(client, db):
    body = client.get(f"/run_splits/activities/{add_tour(db)}").json()

    assert body["splits"] == []


def test_what_the_track_misses_is_told(client, db):
    run = as_run(db, add_tour(db), partial={"missing_start_s": 340, "missing_end_s": 1})

    body = client.get(f"/run_splits/activities/{run.id}").json()

    assert (body["missing_start_s"], body["missing_end_s"]) == (340, 1)


def test_someone_elses_run_and_an_unknown_one_are_not_found(client, db):
    other = as_run(db, add_tour(db, user_id=8))

    assert client.get(f"/run_splits/activities/{other.id}").status_code == 404
    assert client.get("/run_splits/activities/999").status_code == 404
