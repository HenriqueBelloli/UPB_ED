"""DuckDB functions used by NorthMart's protected dbt models."""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Optional

import duckdb
from dbt.adapters.duckdb.plugins import BasePlugin


def _read_key() -> bytes:
    raw_key = os.environ.get("NORTHMART_HASH_KEY", "").strip()
    if not raw_key:
        raise RuntimeError(
            "NORTHMART_HASH_KEY is required to build protected NorthMart models"
        )
    if len(raw_key) < 32:
        raise RuntimeError("NORTHMART_HASH_KEY must contain at least 32 characters")
    return raw_key.encode("utf-8")


def _keyed_hash(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    key = _read_key()
    return hmac.new(key, str(value).encode("utf-8"), hashlib.sha256).hexdigest()


class Plugin(BasePlugin):
    """Register the keyed hash UDF on every dbt DuckDB connection."""

    def initialize(self, plugin_config):
        # Fail at adapter initialization, before any model can expose data.
        self._key = _read_key()

    def configure_connection(self, conn: duckdb.DuckDBPyConnection):
        conn.create_function(
            "keyed_hash",
            _keyed_hash,
            [duckdb.sqltypes.VARCHAR],
            duckdb.sqltypes.VARCHAR,
            null_handling="special",
        )
