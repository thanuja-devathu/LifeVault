from __future__ import annotations

import logging
import re
from pathlib import Path

import pytest

from app.core.config import ConfigurationError, Settings, get_settings, parse_size
from app.core.logging import configure_logging, get_logger

LOG_LINE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2} "
    r"(DEBUG|INFO |WARN |ERROR|FATAL) lifevault\.[\w-]+(?: \[[0-9a-f]+\])?: .+$"
)


def _flush_handlers() -> None:
    for handler in logging.getLogger().handlers:
        handler.flush()


def test_log_rotation_obeys_max_bytes_and_backup_files(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "lifevault.log"
    configure_logging(level="INFO", log_path=log_path, max_bytes=2048, backup_files=3)
    log = get_logger("rotation-test")
    for entry_number in range(400):
        log.info("entry %d %s", entry_number, "x" * 60)
    _flush_handlers()
    files = sorted(log_file.name for log_file in log_path.parent.glob("lifevault.log*"))
    assert files == ["lifevault.log", "lifevault.log.1", "lifevault.log.2", "lifevault.log.3"]
    assert all(
        log_file.stat().st_size <= 2048 + 200 for log_file in log_path.parent.glob("lifevault.log*")
    )
    # Re-configuring (a restart) must not truncate the existing log.
    size_before = log_path.stat().st_size
    configure_logging(level="INFO", log_path=log_path, max_bytes=2048, backup_files=3)
    assert log_path.stat().st_size == size_before


def test_log_rotation_without_backups_still_bounds_the_active_file(tmp_path: Path) -> None:
    log_path = tmp_path / "lifevault.log"
    configure_logging(level="INFO", log_path=log_path, max_bytes=1024, backup_files=0)
    log = get_logger("rotation-test")
    for entry_number in range(50):
        log.info("entry %d %s", entry_number, "x" * 60)
    _flush_handlers()
    assert log_path.stat().st_size <= 1024
    assert list(tmp_path.iterdir()) == [log_path]
    assert "entry 49" in log_path.read_text()


def test_every_log_line_has_timestamp_level_and_component(tmp_path: Path, capsys) -> None:
    log_path = tmp_path / "lines.log"
    configure_logging(level="DEBUG", log_path=log_path, max_bytes=100_000, backup_files=1)
    log = get_logger("format-test")
    log.debug("debug message")
    log.info("info message")
    log.warning("warning message")
    log.error("error message")
    log.critical("fatal message")
    _flush_handlers()
    file_lines = log_path.read_text().splitlines()
    assert len(file_lines) == 5 and all(LOG_LINE.match(line) for line in file_lines), file_lines
    assert [line.split()[1] for line in file_lines] == ["DEBUG", "INFO", "WARN", "ERROR", "FATAL"]
    console_lines = capsys.readouterr().err.splitlines()
    assert console_lines == file_lines  # the console and the file receive identical lines


def test_server_and_library_loggers_use_the_same_handlers(tmp_path: Path) -> None:
    log_path = tmp_path / "server.log"
    configure_logging(level="INFO", log_path=log_path, max_bytes=100_000, backup_files=1)
    logging.getLogger("uvicorn.error").warning("from the server")
    logging.getLogger("alembic.runtime.migration").info("from a library")
    _flush_handlers()
    text = log_path.read_text()
    assert "uvicorn.error: from the server" in text and "from a library" in text


def test_config_validation(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_port=70000)  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        Settings(_env_file=None, chunk_target_tokens=100, chunk_overlap_tokens=100)  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        Settings(_env_file=None, allowed_extensions=" , ")  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        Settings(_env_file=None, log_max_file_size="lots")  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        Settings(_env_file=None, storage_budget_mb=-2)  # type: ignore[call-arg]
    ok = Settings(
        _env_file=None,  # type: ignore[call-arg]
        data_dir=tmp_path,
        database_url="sqlite:///./x.db",
        storage_budget_mb=-1,
    )
    assert ok.database_url.startswith("sqlite:////") and ok.is_loopback
    assert ok.storage_budget_mb == -1


@pytest.mark.parametrize(
    ("text", "expected"),
    [("10MB", 10 * 1024**2), ("512kb", 512 * 1024), ("1GB", 1024**3), ("2048", 2048)],
)
def test_log_sizes_are_parsed(text: str, expected: int) -> None:
    assert parse_size(text) == expected


def test_bad_configuration_is_reported_with_the_variable_name(monkeypatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    monkeypatch.setenv("APP_PORT", "70000")
    get_settings.cache_clear()
    try:
        with pytest.raises(ConfigurationError) as raised:
            get_settings()
    finally:
        get_settings.cache_clear()
    message = str(raised.value)
    assert "config.env" in message and "LOG_LEVEL" in message and "APP_PORT" in message


def test_configuration_errors_do_not_include_input_values(monkeypatch) -> None:
    monkeypatch.setenv("APP_PORT", "private-value")
    monkeypatch.setenv("LOG_MAX_FILE_SIZE", "another-private-value")
    get_settings.cache_clear()
    try:
        with pytest.raises(ConfigurationError) as raised:
            get_settings()
    finally:
        get_settings.cache_clear()
    assert "APP_PORT" in str(raised.value)
    assert "private-value" not in str(raised.value)


def test_the_shipped_config_file_is_valid() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.log_max_bytes >= 1024 and settings.cors_origin_list
    get_settings.cache_clear()


def test_example_config_is_valid_and_defaults_to_local_access(monkeypatch) -> None:
    for variable in ("APP_HOST", "FRONTEND_HOST", "HF_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    template = Path(__file__).resolve().parents[3] / "config.env.example"
    settings = Settings(_env_file=template)  # type: ignore[call-arg]
    assert settings.is_loopback and settings.frontend_host == "127.0.0.1"
    assert settings.hf_token == ""
