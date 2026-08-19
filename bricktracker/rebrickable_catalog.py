import csv
import gzip
import io
import logging
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any

from flask import current_app, g
import humanize
import requests

from .exceptions import ErrorException

logger = logging.getLogger(__name__)

CSV_HEADER = ['set_num', 'name', 'year', 'theme_id', 'num_parts', 'img_url']


# A local mirror of Rebrickable's full sets catalog, kept in its own
# database file (not app.db - it's a disposable, fully re-downloadable
# cache of public data, not any of the user's own collection/wishlist
# data), so search/theme/year filtering can run as instant local queries
# instead of a live Rebrickable API call per search.
def _database_path() -> str:
    path = current_app.config['REBRICKABLE_CATALOG_DATABASE_PATH']

    if not os.path.isabs(path):
        path = os.path.join(current_app.root_path, path)

    return path


def _connect() -> sqlite3.Connection:
    path = _database_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)

    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row

    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('PRAGMA busy_timeout=30000')

    connection.execute('''
        CREATE TABLE IF NOT EXISTS sets (
            set_num TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            year INTEGER,
            theme_id INTEGER,
            num_parts INTEGER,
            img_url TEXT
        )
    ''')
    connection.execute('CREATE INDEX IF NOT EXISTS idx_sets_theme_id ON sets(theme_id)')  # noqa: E501
    connection.execute('CREATE INDEX IF NOT EXISTS idx_sets_year ON sets(year)')  # noqa: E501
    connection.execute('''
        CREATE TABLE IF NOT EXISTS meta (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_updated TEXT,
            row_count INTEGER
        )
    ''')

    return connection


# Info about the current state of the local catalog, for the admin panel
# and for search's live-API fallback decision
def status() -> dict[str, Any]:
    connection = _connect()

    try:
        row = connection.execute(
            'SELECT last_updated, row_count FROM meta WHERE id = 1',
        ).fetchone()
    finally:
        connection.close()

    if row is None:
        return {'last_updated': None, 'row_count': 0}

    return {
        'last_updated': row['last_updated'],
        'row_count': row['row_count'] or 0,
    }


# Whether the catalog has ever been successfully imported. Search and the
# thumbnail cache both fall back to a live Rebrickable API call when this
# is False, so the feature keeps working before the catalog's first import.
def is_available() -> bool:
    return status()['row_count'] > 0


# Download Rebrickable's full sets catalog dump and import it, replacing
# whatever was previously cached. Parses fully into memory before writing,
# so a bad/partial download never wipes a working catalog.
def download_and_import() -> int:
    response = requests.get(
        current_app.config['REBRICKABLE_CATALOG_FILE_URL'],
        stream=True,
    )

    if not response.ok:
        raise ErrorException('An error occured while downloading the Rebrickable catalog file ({code})'.format(  # noqa: E501
            code=response.status_code,
        ))

    content = gzip.GzipFile(fileobj=response.raw)
    reader = csv.reader(io.TextIOWrapper(content, encoding='utf-8'))

    header = next(reader, None)
    if header != CSV_HEADER:
        raise ErrorException('Unexpected Rebrickable catalog file format (header: {header})'.format(  # noqa: E501
            header=header,
        ))

    rows = []
    for set_num, name, year, theme_id, num_parts, img_url in reader:
        rows.append((
            set_num,
            name,
            int(year) if year else None,
            int(theme_id) if theme_id else None,
            int(num_parts) if num_parts else None,
            img_url or None,
        ))

    connection = _connect()

    try:
        connection.execute('DELETE FROM sets')
        connection.executemany(
            'INSERT INTO sets (set_num, name, year, theme_id, num_parts, img_url) '  # noqa: E501
            'VALUES (?, ?, ?, ?, ?, ?)',
            rows,
        )
        connection.execute(
            'INSERT INTO meta (id, last_updated, row_count) VALUES (1, ?, ?) '  # noqa: E501
            'ON CONFLICT(id) DO UPDATE SET '
            'last_updated = excluded.last_updated, row_count = excluded.row_count',  # noqa: E501
            (datetime.now(timezone.utc).isoformat(), len(rows)),
        )
        connection.commit()
    finally:
        connection.close()

    logger.info('Rebrickable catalog updated: {count} sets'.format(
        count=len(rows),
    ))

    return len(rows)


# Look up a single set's cached image URL, without calling Rebrickable.
# Returns None if the set isn't in the local catalog (stale/never
# refreshed, or added by Rebrickable since the last import).
def image_url(set_number: str, /) -> str | None:
    connection = _connect()

    try:
        row = connection.execute(
            'SELECT img_url FROM sets WHERE set_num = ?',
            (set_number,),
        ).fetchone()
    finally:
        connection.close()

    return row['img_url'] if row is not None else None


# Search the local catalog. `words` is the already-normalized (punctuation
# stripped) query, split on whitespace - every word must appear somewhere
# in the name (AND'd, any order), which is at least as permissive as
# Rebrickable's own opaque API search.
def search(
    words: list[str],
    /,
    *,
    theme_id: int | None,
    year: int | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    conditions = []
    parameters: list[Any] = []

    for word in words:
        conditions.append("name LIKE ? ESCAPE '\\'")
        parameters.append('%{word}%'.format(word=_escape_like(word)))

    if theme_id is not None:
        conditions.append('theme_id = ?')
        parameters.append(theme_id)

    if year is not None:
        conditions.append('year = ?')
        parameters.append(year)

    where = ' AND '.join(conditions) if conditions else '1=1'

    connection = _connect()

    try:
        count = connection.execute(
            'SELECT COUNT(*) AS count FROM sets WHERE {where}'.format(
                where=where,
            ),
            parameters,
        ).fetchone()['count']

        results = connection.execute(
            'SELECT set_num, name, year, theme_id, num_parts, img_url '
            'FROM sets WHERE {where} '
            'ORDER BY year DESC, name ASC LIMIT ? OFFSET ?'.format(
                where=where,
            ),
            [*parameters, limit, offset],
        ).fetchall()
    finally:
        connection.close()

    return [dict(row) for row in results], count


def _escape_like(value: str, /) -> str:
    return (
        value
        .replace('\\', '\\\\')
        .replace('%', '\\%')
        .replace('_', '\\_')
    )


# Human-readable last-updated time, for the admin panel
def human_time(iso_timestamp: str | None, /) -> str:
    if iso_timestamp is None:
        return ''

    return datetime.fromisoformat(iso_timestamp).astimezone(
        g.timezone,
    ).strftime(current_app.config['FILE_DATETIME_FORMAT'])


# Human-readable database file size, for the admin panel
def human_size() -> str:
    path = _database_path()

    if not os.path.exists(path):
        return ''

    return humanize.naturalsize(os.path.getsize(path))
