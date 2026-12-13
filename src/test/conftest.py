"""Pytest configuration and fixtures for all tests."""

import os

# Set environment variables before any imports that might load `CONFIG`.
# This must happen at module level, before pytest collection, because
# otherwise loading the `CONFIG` variable fails if the environment variables
# are not set (e.g., in CI environments, where the `.env` file does not
# exist).
os.environ.setdefault("DISCORD_TOKEN", "DISCORD_TOKEN")
os.environ.setdefault("TWITCH_CLIENT_ID", "TWITCH_CLIENT_ID")
os.environ.setdefault("TWITCH_CREDENTIALS", "TWITCH_CREDENTIALS")
os.environ.setdefault("JWT_SECRET", "JWT_SECRET")
os.environ.setdefault("TWITCH_LIVE_MESSAGE_COOLDOWN_IN_SECONDS", "7200")
os.environ.setdefault("COMMAND_RESPONSE_COOLDOWN_IN_SECONDS", "15")
os.environ.setdefault("ALIAS_RESPONSE_COOLDOWN_IN_SECONDS", "15")
os.environ.setdefault("QUOTE_RESPONSE_COOLDOWN_IN_SECONDS", "3600")
os.environ.setdefault("CONSOLE_LOG_LEVEL", "WARNING")
os.environ.setdefault("FILE_LOG_LEVEL", "ERROR")

import shutil  # noqa: E402
from collections.abc import Generator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from bot.core.types.cooldown import CooldownsWrapper  # noqa: E402
from bot.core.types.programm_parts import PROGRAMM_PARTS  # noqa: E402
from bot.database.database import Database  # noqa: E402
from bot.database.types.fields import TABLE_BOT_CONFIG_NAME  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_quote_cooldown() -> None:  # pyright: ignore [reportUnusedFunction]
    if PROGRAMM_PARTS.cooldowns_unwrapped() is None:
        PROGRAMM_PARTS.cooldowns = CooldownsWrapper()
    PROGRAMM_PARTS.cooldowns.quote_response_cooldown.data.clear()


@pytest.fixture(autouse=True)
def _isolate_log_file(  # pyright: ignore [reportUnusedFunction]
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Keep every test from appending to the real data/log.txt.
    monkeypatch.setattr("bot.helpers.log._LOG_FILE_PATH", tmp_path / "log.txt")


@pytest.fixture(scope="session")
def migrated_database_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    # Runs the real migrations once, so the tests use the same schema as production.
    path = tmp_path_factory.mktemp("database") / "template.db"
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    command.upgrade(config, "head")
    return path


@pytest.fixture
def database(
    migrated_database_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Database, None, None]:
    """A fresh, fully migrated database with the bots 1 and 2, available via `PROGRAMM_PARTS.database`."""
    path = tmp_path / "bot.db"
    shutil.copy(migrated_database_path, path)
    monkeypatch.setattr("bot.database.database.DATABASE_PATH", path)

    instance = Database.create()
    assert instance is not None
    monkeypatch.setattr(PROGRAMM_PARTS, "_database", instance)
    for bot_id in (1, 2):
        result = instance.insert(TABLE_BOT_CONFIG_NAME, {"id": bot_id, "twitch_user_id": f"user_{bot_id}"})
        assert result.state.success
        assert result.value == bot_id

    yield instance
    instance.close()
