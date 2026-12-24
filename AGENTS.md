# Ground Rules

1. We always follow best practices.
2. Only uv commands are executed.
3. At the end – after asking – run:
   - `uv run poe suite`
   It combines all checks in the right order and should be run in the first place.
   Only if `suite` fails in a later stage and you try to fix that issue, run the
   individual commands as needed:
   - `uv run poe fix`
   - `uv run poe check`
   - `uv run poe test`
4. We use type annotations. Function signatures (parameters and return values)
   are always annotated. Local variables only when the type is not
   unambiguously inferable otherwise.
5. For `Result` objects, both `Result.state` and `Result.value` are always
   checked explicitly – never just one of the two. Normally the two are
   coherent, but that is not guaranteed.
6. A failure of `uv run poe check` due to `nocommit` markers does not count as
   an error. Only point it out, do not fix it and do not remove the markers.
   That does not stop `check` from being run. Other `check` errors are treated
   normally.

# Architecture

Twitch/Discord chat bot with a FastAPI web dashboard (Python 3.12+, uv).
Everything lives under `src/bot/`:

- `main.py` – FastAPI app. Its lifespan runs `core/startup.py`, starts the
  message and broadcast loops and finally runs `core/terminate.py`.
- `chat/` – platform connection: Twitch and Discord clients, receiving and
  dispatching chat messages (`message_handler.py`, `handle_commands.py`).
- `core/` – business logic: commands, aliases, counters, quotes, timers,
  broadcast messages, auth and feature flags. `chat/` and `frontend/` call into
  it, and it uses `database/` for persistence.
- `database/` – SQLite via SQLAlchemy, one module per feature. The database file
  is `data/bot.db`. Schema changes go through Alembic (`migrations/`,
  `uv run poe migrate`).
- `frontend/` – web dashboard: `routes/`, Jinja2 `templates/`, `static/` and
  login via Twitch/Discord.
- `helpers/log.py` – logging, used by all layers.

Each layer keeps its data types in its own `types/` folder.
`core/types/result.py` defines `Result`/`ResultState`, which are returned across
all layers (see rule 5).

Tests are in `src/test/` (pytest, pytest-asyncio). The poe tasks
`fix`/`check`/`test` call `scripts/check.py`.