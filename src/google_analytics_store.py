"""Every write to the plugin's tables, and the sync state.

Functions take an open cursor, so the caller decides what is one transaction.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from psycopg2.extras import execute_values


def dicts(cur) -> list[dict[str, Any]]:
    """The rows of the last query as dicts."""
    names = [column[0] for column in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


# ── Properties ──────────────────────────────────────────────────────────────


def save_properties(cur, account_summaries: list[dict[str, Any]]) -> int:
    """Save Google's property list and return how many there are. The current
    selection stays."""
    properties = {}
    for account in account_summaries:
        for prop in account.get("propertySummaries") or []:
            property_id = prop.get("property", "").removeprefix("properties/")
            if property_id:
                properties[property_id] = (
                    property_id, account.get("name", "").removeprefix("accountSummaries/"),
                    account.get("displayName", ""), prop.get("displayName", ""), json.dumps(prop))
    if properties:
        execute_values(cur, """
            INSERT INTO ga_properties (property_id, account_id, account_name, property_name, raw_data)
            VALUES %s
            ON CONFLICT (property_id) DO UPDATE SET
                account_id = EXCLUDED.account_id, account_name = EXCLUDED.account_name,
                property_name = EXCLUDED.property_name, raw_data = EXCLUDED.raw_data, last_synced_at = now()
        """, list(properties.values()))
    return len(properties)


def list_properties(cur) -> list[dict[str, Any]]:
    cur.execute("""
        SELECT property_id, account_name, property_name, is_selected
        FROM ga_properties ORDER BY account_name, property_name
    """)
    return dicts(cur)


def selected_property(cur) -> dict[str, Any] | None:
    cur.execute("SELECT property_id, property_name FROM ga_properties WHERE is_selected LIMIT 1")
    return next(iter(dicts(cur)), None)


def select_property(cur, property_id: str) -> dict[str, Any] | None:
    """Make this the property to sync and show. None, and no change, if there
    is no such property."""
    cur.execute("""
        UPDATE ga_properties SET is_selected = (property_id = %(id)s)
        WHERE EXISTS (SELECT 1 FROM ga_properties WHERE property_id = %(id)s)
          AND is_selected <> (property_id = %(id)s)
    """, {"id": property_id})
    selected = selected_property(cur)
    return selected if selected and selected["property_id"] == property_id else None


# ── Report rows ─────────────────────────────────────────────────────────────


def replace_days(cur, table: str, rows: list[dict[str, Any]], property_id: str, start: date, end: date) -> int:
    """Make `rows` the table's only rows for these days, so rows that Google
    has since removed or relabelled go too. No rows at all changes nothing: a
    faulty answer must not wipe saved days."""
    if not rows:
        return 0
    columns = list(rows[0])
    cur.execute(f"DELETE FROM {table} WHERE property_id = %s AND date BETWEEN %s AND %s", (property_id, start, end))
    execute_values(cur, f"INSERT INTO {table} ({', '.join(columns)}) VALUES %s",
                   [tuple(row[c] for c in columns) for row in rows], page_size=1000)
    return len(rows)


# ── Sync state ──────────────────────────────────────────────────────────────

ORGANIC_ERROR = "organic_error"      # state key: why the last organic report failed


def sync_key(report: str, property_id: str) -> str:
    """State key of a report's checkpoint: {"history_from", "synced_to", ...}."""
    return f"sync:{report}:{property_id}"


def read_state(cur, key: str) -> dict[str, Any] | None:
    cur.execute("SELECT value FROM ga_sync_state WHERE key = %s", (key,))
    row = cur.fetchone()
    return row[0] if row else None


def save_state(cur, key: str, value: dict[str, Any]) -> None:
    cur.execute("""
        INSERT INTO ga_sync_state (key, value) VALUES (%s, %s::jsonb)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
    """, (key, json.dumps(value)))


def delete_state(cur, key: str) -> None:
    cur.execute("DELETE FROM ga_sync_state WHERE key = %s", (key,))
