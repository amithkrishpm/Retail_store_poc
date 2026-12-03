"""Disposable PostgreSQL databases for tests (always named ``test_<hex>``)."""

from __future__ import annotations

import uuid

import psycopg
from psycopg import sql
from psycopg import Connection

from src.db import assert_demo_database, get_db_config


def _admin_conn() -> Connection:
    return psycopg.connect(**get_db_config("postgres"), autocommit=True)


def create_test_database() -> str:
    """Create an empty ``test_<hex>`` database and return its name."""
    name = f"test_{uuid.uuid4().hex[:12]}"
    assert_demo_database(name)
    with _admin_conn() as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return name


def drop_test_database(name: str) -> None:
    """Drop a test database (refuses anything not ``test_*``)."""
    if not name.startswith("test_"):
        raise RuntimeError(f"Refusing to drop non-test database: {name}")
    with _admin_conn() as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def connect_to(name: str) -> Connection:
    """Open a (non-autocommit) connection to the named database."""
    return psycopg.connect(**get_db_config(name))
