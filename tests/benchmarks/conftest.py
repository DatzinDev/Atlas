"""Create a separate disposable database even when CI shares a PostGIS server."""

import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

DATABASE_URL_ENV = "AMATL_TEST_DATABASE_URL"


@pytest.fixture(scope="session")
def database_url():
    url = os.environ.get(DATABASE_URL_ENV)
    if not url:
        pytest.skip(f"{DATABASE_URL_ENV} is not set; run `docker compose up -d` first")
    return url


@pytest.fixture
async def bench_db(database_url):
    name = "amatl_bench_test_" + uuid4().hex
    admin = await psycopg.AsyncConnection.connect(database_url, autocommit=True)
    try:
        await admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        url = make_conninfo(database_url, dbname=name)
        async with await psycopg.AsyncConnection.connect(
            url, autocommit=True, row_factory=dict_row
        ) as conn:
            await conn.execute("CREATE EXTENSION postgis")
            yield conn
    finally:
        await admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))
        await admin.close()
