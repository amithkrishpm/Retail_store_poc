"""Fixtures for backend tests: fully-migrated disposable databases (module-scoped for speed)."""

from __future__ import annotations

import pytest

from src.ingest import ingest_baseline
from src.migrate import apply_pending
from src.testdb import connect_to, create_test_database, drop_test_database


@pytest.fixture(scope="module")
def migrated_db_name():
    """Disposable DB with every migration applied, empty of data."""
    name = create_test_database()
    c = connect_to(name)
    try:
        apply_pending(c)
    finally:
        c.close()
    yield name
    drop_test_database(name)


@pytest.fixture(scope="module")
def baseline_db_name():
    """Disposable DB with every migration applied and the 09:00 baseline ingested."""
    name = create_test_database()
    c = connect_to(name)
    try:
        apply_pending(c)
        ingest_baseline(c)
    finally:
        c.close()
    yield name
    drop_test_database(name)


@pytest.fixture()
def conn(migrated_db_name):
    """Connection to the empty migrated DB; rolls back whatever the test did."""
    c = connect_to(migrated_db_name)
    try:
        yield c
    finally:
        c.rollback()
        c.close()


@pytest.fixture()
def bconn(baseline_db_name):
    """Connection to the baseline DB; rolls back whatever the test did."""
    c = connect_to(baseline_db_name)
    try:
        yield c
    finally:
        c.rollback()
        c.close()
