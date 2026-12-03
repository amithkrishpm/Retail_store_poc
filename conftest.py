"""Shared pytest fixtures: disposable PostgreSQL databases named test_<hex>."""

from __future__ import annotations

import pytest

from src.testdb import create_test_database, drop_test_database, connect_to


@pytest.fixture()
def empty_test_db():
    """A brand-new, empty test database connection (no migrations applied)."""
    name = create_test_database()
    conn = connect_to(name)
    try:
        yield conn
    finally:
        conn.close()
        drop_test_database(name)
