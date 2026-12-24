# Ground Rules

1. No write-type Git operations (no staging either).
2. No feature creep. We only do what we have discussed, or ask first.
3. We always follow best practices.
4. Ask if you are unsure.
5. Only uv commands are executed.
6. No commands are executed without asking first.
7. Always look at the README.
8. At the end – after asking – run:
   - `uv run poe suite`
   It combines all checks in the right order and should be run in the first place.
   Only if `suite` fails in a later stage and you try to fix that issue, run the
   individual commands as needed:
   - `uv run poe fix`
   - `uv run poe check`
   - `uv run poe test`
9. We use type annotations. Function signatures (parameters and return values)
   are always annotated. Local variables only when the type is not
   unambiguously inferable otherwise.
10. For `Result` objects, both `Result.state` and `Result.value` are always
    checked explicitly – never just one of the two. Normally the two are
    coherent, but that is not guaranteed.
11. A failure of `uv run poe check` due to `nocommit` markers does not count as
    an error. Only point it out, do not fix it and do not remove the markers.
    That does not stop `check` from being run. Other `check` errors are treated
    normally.
12. Rename the chat to match the task:
    - working on an issue: `Issue {NR}: {title}`
    - reviewing a PR: `PR {NR}: {title}`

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
all layers (see rule 10).

Tests are in `src/test/` (pytest, pytest-asyncio). The poe tasks
`fix`/`check`/`test` call `scripts/check.py`.