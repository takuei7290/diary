-- Migration number: 0001 	 2026-12-08T15:51:21.149Z

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login_name TEXT NOT NULL UNIQUE CHECK (
        login_name <> '' AND login_name NOT GLOB '*[^a-z0-9]*'
    ),
    display_name TEXT NOT NULL CHECK (display_name <> ''),
    password_hash TEXT NOT NULL,
    failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until TEXT NOT NULL CHECK (
        substr(locked_until, 20) = '+09:00'
        AND substr(locked_until, 1, 19) IS strftime('%Y-%m-%dT%H:%M:%S', substr(locked_until, 1, 19))
    )
) STRICT;

CREATE TABLE notebooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (name <> '')
) STRICT;

CREATE TABLE memberships (
    user_id INTEGER NOT NULL REFERENCES users (id),
    notebook_id INTEGER NOT NULL REFERENCES notebooks (id),
    PRIMARY KEY (user_id, notebook_id)
) STRICT;

CREATE TABLE entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    notebook_id INTEGER NOT NULL REFERENCES notebooks (id),
    author_id INTEGER NOT NULL REFERENCES users (id),
    body TEXT NOT NULL CHECK (body <> '' AND length(body) <= 5000),
    entry_date TEXT NOT NULL CHECK (entry_date IS date(entry_date)),
    created_at TEXT NOT NULL CHECK (
        substr(created_at, 20) = '+09:00'
        AND substr(created_at, 1, 19) IS strftime('%Y-%m-%dT%H:%M:%S', substr(created_at, 1, 19))
    ),
    updated_at TEXT NOT NULL CHECK (
        substr(updated_at, 20) = '+09:00'
        AND substr(updated_at, 1, 19) IS strftime('%Y-%m-%dT%H:%M:%S', substr(updated_at, 1, 19))
    ),
    UNIQUE (notebook_id, author_id, entry_date)
) STRICT;

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users (id),
    created_at TEXT NOT NULL CHECK (
        substr(created_at, 20) = '+09:00'
        AND substr(created_at, 1, 19) IS strftime('%Y-%m-%dT%H:%M:%S', substr(created_at, 1, 19))
    ),
    expires_at TEXT NOT NULL CHECK (
        substr(expires_at, 20) = '+09:00'
        AND substr(expires_at, 1, 19) IS strftime('%Y-%m-%dT%H:%M:%S', substr(expires_at, 1, 19))
    )
) STRICT;

CREATE INDEX entries_notebook_id_entry_date ON entries (notebook_id, entry_date);
CREATE INDEX sessions_user_id ON sessions (user_id);
