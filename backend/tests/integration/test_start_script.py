"""start.sh and the shared shell helper: fail-fast validation and dual terminal/file logging."""

from __future__ import annotations

import os
import pty
import re
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
ISO_LINE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2} (INFO |WARN |ERROR|FATAL) \S+: .+"
)


def _run_bash(script: str, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        env={**os.environ, **environment},
        cwd=ROOT,
        timeout=60,
        check=False,
    )


def test_bad_config_values_stop_start_immediately_and_are_logged(tmp_path: Path) -> None:
    environment = {
        "DATA_DIR": str(tmp_path),
        "LOG_DIR": str(tmp_path / "logs"),
        "APP_PORT": "not-a-port",
        "LOG_LEVEL": "LOUD",
        "LOG_MAX_FILE_SIZE": "lots",
    }
    result = _run_bash("./start.sh", environment)
    assert result.returncode != 0
    for variable in ("APP_PORT", "LOG_LEVEL", "LOG_MAX_FILE_SIZE"):
        assert variable in result.stderr
    assert "FATAL" in result.stderr and "Invalid configuration" in result.stderr
    log_text = (tmp_path / "logs" / "setup-lifevault.log").read_text()
    assert "APP_PORT" in log_text and "FATAL" in log_text  # the file got the same failure
    assert all(ISO_LINE.match(line) for line in log_text.splitlines()), log_text


def test_equal_ports_are_rejected(tmp_path: Path) -> None:
    environment = {
        "DATA_DIR": str(tmp_path),
        "LOG_DIR": str(tmp_path / "logs"),
        "APP_PORT": "9100",
        "FRONTEND_PORT": "9100",
    }
    result = _run_bash("./start.sh", environment)
    assert result.returncode != 0 and "must differ" in result.stderr


def test_invalid_log_size_does_not_truncate_existing_setup_log(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    existing_log = log_dir / "setup-lifevault.log"
    existing_log.write_text("existing log entry\n")
    result = _run_bash(
        "./start.sh",
        {"DATA_DIR": str(tmp_path), "LOG_DIR": str(log_dir), "LOG_MAX_FILE_SIZE": "0"},
    )
    assert result.returncode != 0 and "at least 1KB" in result.stderr
    assert "existing log entry" in existing_log.read_text()


def test_missing_or_malformed_config_does_not_expose_values(tmp_path: Path) -> None:
    config = tmp_path / "custom.env"
    log_dir = tmp_path / "logs"
    script = f"""
        SCRIPT_COMPONENT=demo
        source scripts/common.sh
        CONFIG_FILE='{config}'
        LOG_DIR='{log_dir}'
        load_config
    """
    missing = _run_bash(script, {})
    assert missing.returncode != 0 and "config.env.example" in missing.stderr
    config.write_text("invalid secret-value-without-equals\n")
    malformed = _run_bash(script, {})
    assert malformed.returncode != 0 and "line 1" in malformed.stderr
    assert "secret-value-without-equals" not in malformed.stderr
    assert "secret-value-without-equals" not in (log_dir / "setup-lifevault.log").read_text()


def test_invalid_service_url_does_not_expose_its_value(tmp_path: Path) -> None:
    result = _run_bash(
        "./start.sh",
        {
            "DATA_DIR": str(tmp_path),
            "LOG_DIR": str(tmp_path / "logs"),
            "OLLAMA_ENABLED": "true",
            "OLLAMA_BASE_URL": "secret-value-without-a-url-scheme",
        },
    )
    assert result.returncode != 0 and "OLLAMA_BASE_URL" in result.stderr
    assert "secret-value-without-a-url-scheme" not in result.stderr


def test_start_fails_if_setup_log_cannot_be_created(tmp_path: Path) -> None:
    not_a_directory = tmp_path / "not-a-directory"
    not_a_directory.write_text("not a directory")
    result = _run_bash("./start.sh", {"DATA_DIR": str(tmp_path), "LOG_DIR": str(not_a_directory)})
    assert result.returncode != 0
    assert "Cannot initialize the setup log" in result.stderr


@pytest.mark.parametrize("version", ["18.20.0", "20.18.0", "21.0.0", "22.11.0"])
def test_start_rejects_node_versions_unsupported_by_vite(tmp_path: Path, version: str) -> None:
    if not shutil.which("node"):
        pytest.skip("Node.js is required to exercise version validation")
    preload = tmp_path / "node-version.cjs"
    preload.write_text(
        f'Object.defineProperty(process.versions, "node", {{ value: "{version}" }});'
    )
    result = _run_bash(
        "./start.sh",
        {
            "DATA_DIR": str(tmp_path),
            "LOG_DIR": str(tmp_path / "logs"),
            "NODE_OPTIONS": f"--require={preload}",
            "BOOTSTRAP_INSTALL_RUNTIMES": "false",
        },
    )
    assert result.returncode != 0
    assert "Node.js 20.19+" in result.stderr


def test_help_explains_usage_without_starting_anything(tmp_path: Path) -> None:
    result = _run_bash("./start.sh --help", {"DATA_DIR": str(tmp_path), "LOG_DIR": str(tmp_path)})
    assert result.returncode == 0 and "--restore ZIP" in result.stdout


def test_start_rejects_conflicting_restore_and_setup_modes(tmp_path: Path) -> None:
    result = _run_bash("./start.sh --restore --setup-only", {"DATA_DIR": str(tmp_path)})
    assert result.returncode != 0 and "cannot be combined" in result.stderr


def test_invalid_vision_auto_pull_setting_is_rejected(tmp_path: Path) -> None:
    result = _run_bash(
        "./start.sh",
        {
            "DATA_DIR": str(tmp_path),
            "LOG_DIR": str(tmp_path / "logs"),
            "OLLAMA_AUTO_PULL_VISION": "yes",
        },
    )
    assert result.returncode != 0 and "OLLAMA_AUTO_PULL_VISION" in result.stderr


@pytest.mark.parametrize(
    ("auto_answer", "auto_vision", "vision", "installed", "url", "expected"),
    [
        ("false", "false", "vision:1", "", "http://127.0.0.1:11434", []),
        ("true", "true", "vision:1", "", "http://127.0.0.1:11434", ["answer:1", "vision:1"]),
        ("false", "true", "vision:1", "", "http://127.0.0.1:11434", ["vision:1"]),
        ("true", "true", "", "", "http://127.0.0.1:11434", ["answer:1"]),
        ("true", "true", "vision:1", "answer:1 vision:1", "http://localhost:11434", []),
        ("true", "true", "vision:1", "", "http://example.test:11434", ["answer:1"]),
    ],
)
def test_ollama_model_pulls_follow_configuration(
    tmp_path: Path,
    auto_answer: str,
    auto_vision: str,
    vision: str,
    installed: str,
    url: str,
    expected: list[str],
) -> None:
    project = tmp_path / "project"
    (project / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts/common.sh", project / "scripts/common.sh")
    start = (ROOT / "start.sh").read_text()
    assert start.endswith('main "$@"\n')
    (project / "start.sh").write_text(start[: -len('main "$@"\n')])
    binaries = tmp_path / "bin"
    binaries.mkdir()
    (binaries / "curl").write_text("#!/bin/bash\nexit 0\n")
    (binaries / "ollama").write_text(
        '#!/bin/bash\nprintf "%s %s\\n" "$OLLAMA_HOST" "$*" >> "$CALLS"\n'
        'if [[ "$1" == list ]]; then\n'
        '  printf "NAME ID\\n"\n'
        '  for model in $INSTALLED; do printf "%s id\\n" "$model"; done\n'
        "fi\n"
    )
    (binaries / "curl").chmod(0o755)
    (binaries / "ollama").chmod(0o755)
    calls = tmp_path / "calls"
    result = _run_bash(
        f'source "{project}/start.sh"; ensure_ollama',
        {
            "PATH": f"{binaries}:{os.environ['PATH']}",
            "CALLS": str(calls),
            "INSTALLED": installed,
            "OLLAMA_ENABLED": "true",
            "OLLAMA_BASE_URL": url,
            "OLLAMA_MODEL": "answer:1",
            "OLLAMA_VISION_MODEL": vision,
            "OLLAMA_AUTO_PULL": auto_answer,
            "OLLAMA_AUTO_PULL_VISION": auto_vision,
            "SETUP_ONLY": "0",
        },
    )
    assert result.returncode == 0, result.stderr
    lines = calls.read_text().splitlines()
    assert [line for line in lines if " pull " in line] == [
        f"{url} pull {model}" for model in expected
    ]
    assert all(line.startswith(f"{url} ") for line in lines)


def test_stop_does_not_signal_an_unverified_process(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    process = subprocess.Popen(["sleep", "60"])
    try:
        pid_file = run_dir / "api.pid"
        pid_file.write_text(str(process.pid))
        result = _run_bash(
            "./stop.sh", {"DATA_DIR": str(tmp_path), "LOG_DIR": str(tmp_path / "logs")}
        )
        assert result.returncode != 0
        assert "no signal was sent" in result.stderr
        assert process.poll() is None
        assert pid_file.read_text() == str(process.pid)
    finally:
        process.terminate()
        process.wait(timeout=10)


def _reset_environment(data: Path) -> dict[str, str]:
    with socket.socket() as api, socket.socket() as web:
        api.bind(("127.0.0.1", 0))
        web.bind(("127.0.0.1", 0))
        return {
            "DATA_DIR": str(data),
            "DATABASE_URL": f"sqlite:///{data / 'lifevault.db'}",
            "UPLOAD_DIR": str(data / "uploads"),
            "FAISS_DIR": str(data / "index"),
            "TEMP_DIR": str(data / "tmp"),
            "MODEL_CACHE_DIR": str(data / "models"),
            "LOG_DIR": str(data / "logs"),
            "APP_HOST": "127.0.0.1",
            "APP_PORT": str(api.getsockname()[1]),
            "FRONTEND_HOST": "127.0.0.1",
            "FRONTEND_PORT": str(web.getsockname()[1]),
        }


def _confirm_reset(environment: dict[str, str], answer: bytes) -> subprocess.CompletedProcess[str]:
    master, terminal = pty.openpty()
    try:
        os.write(master, answer + b"\n")
        return subprocess.run(
            ["bash", "./start.sh", "--reset"],
            stdin=terminal,
            capture_output=True,
            text=True,
            env={**os.environ, **environment},
            cwd=ROOT,
            timeout=15,
            check=False,
        )
    finally:
        os.close(terminal)
        os.close(master)


def test_reset_requires_exact_confirmation_and_preserves_backups(tmp_path: Path) -> None:
    data = tmp_path / "test vault"
    deleted = [
        "uploads/original.pdf",
        "index/vector.bin",
        "tmp/unfinished.part",
        "lifevault.db",
        "lifevault.db-wal",
        "lifevault.db-shm",
        "lifevault.db-journal",
    ]
    preserved = ["models/model.bin", "backups/vault.zip", "restore-previous-123/lifevault.db"]
    for name in deleted + preserved:
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)

    environment = _reset_environment(data)
    noninteractive = _run_bash("./start.sh --reset </dev/null", environment)
    assert noninteractive.returncode != 0 and "interactive terminal" in noninteractive.stderr
    cancelled = _confirm_reset(environment, b"reset lifevault")
    assert cancelled.returncode != 0 and "Reset cancelled" in cancelled.stderr
    assert all((data / name).read_text() == name for name in deleted)

    confirmed = _confirm_reset(environment, b"RESET LIFEVAULT")
    assert confirmed.returncode == 0, confirmed.stderr
    assert "Active vault reset" in confirmed.stdout
    assert all(not (data / name).exists() for name in deleted)
    assert all((data / name).read_text() == name for name in preserved)
    assert (data / "logs/setup-lifevault.log").is_file()
    assert not (data / "run/start.lock").exists()


def test_reset_refuses_live_launcher_and_custom_paths(tmp_path: Path) -> None:
    data = tmp_path / "vault"
    (data / "run").mkdir(parents=True)
    lock = data / "run/start.lock"
    lock.write_text(str(os.getpid()))
    database = data / "lifevault.db"
    database.touch()
    environment = _reset_environment(data)
    running = _confirm_reset(environment, b"RESET LIFEVAULT")
    assert running.returncode != 0 and "already running" in running.stderr
    assert lock.read_text() == str(os.getpid())
    lock.unlink()
    custom = _confirm_reset(
        {**environment, "UPLOAD_DIR": str(tmp_path / "outside")}, b"RESET LIFEVAULT"
    )
    assert custom.returncode != 0 and "standard vault layout" in custom.stderr
    assert database.is_file()


def _uninstall_copy(tmp_path: Path) -> Path:
    project = tmp_path / "lifevault"
    (project / "scripts").mkdir(parents=True)
    (project / "frontend").mkdir()
    (project / "backend" / "app" / "__pycache__").mkdir(parents=True)
    shutil.copy2(ROOT / "uninstall.sh", project / "uninstall.sh")
    shutil.copy2(ROOT / "scripts" / "common.sh", project / "scripts" / "common.sh")
    with socket.socket() as api, socket.socket() as web:
        api.bind(("127.0.0.1", 0))
        web.bind(("127.0.0.1", 0))
        (project / "config.env").write_text(
            "APP_HOST=127.0.0.1\n"
            f"APP_PORT={api.getsockname()[1]}\n"
            "FRONTEND_HOST=127.0.0.1\n"
            f"FRONTEND_PORT={web.getsockname()[1]}\n"
            "DATABASE_URL=sqlite:///./data/lifevault.db\n"
        )
    for path in (
        "data/uploads/file.txt",
        "data/backups/backup.zip",
        "data/models/model",
        "data/lifevault.db",
        ".venv/bin/python",
        ".tools/node/bin/node",
        "frontend/node_modules/package/file",
        "frontend/dist/index.html",
        "backend/app/__pycache__/module.pyc",
        "backend/app/module.py",
        "frontend/source.tsx",
    ):
        entry = project / path
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_text(path)
    return project


def _run_uninstall(project: Path, answer: bytes | None) -> subprocess.CompletedProcess[str]:
    environment = {"PATH": os.defpath, "HOME": os.environ["HOME"]}
    if answer is None:
        return subprocess.run(
            ["bash", "./uninstall.sh"],
            cwd=project,
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    master, terminal = pty.openpty()
    try:
        os.write(master, answer + b"\n")
        return subprocess.run(
            ["bash", "./uninstall.sh"],
            cwd=project,
            env=environment,
            stdin=terminal,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    finally:
        os.close(terminal)
        os.close(master)


def test_uninstall_requires_confirmation_and_preserves_source(tmp_path: Path) -> None:
    project = _uninstall_copy(tmp_path)
    with (project / "config.env").open("a") as configuration:
        configuration.write("OLLAMA_MODEL=custom-model:latest\n")
    original_config = (project / "config.env").read_bytes()
    outside_backup = tmp_path / "outside-backup.zip"
    outside_backup.write_text("external")
    assert _run_uninstall(project, None).returncode != 0
    cancelled = _run_uninstall(project, b"no")
    assert cancelled.returncode != 0 and "cancelled" in cancelled.stderr
    assert (project / "data/uploads/file.txt").exists()
    assert (project / ".venv/bin/python").exists()

    confirmed = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert confirmed.returncode == 0, confirmed.stderr
    for path in (
        "data",
        ".venv",
        ".tools",
        "frontend/node_modules",
        "frontend/dist",
        "backend/app/__pycache__",
    ):
        assert not (project / path).exists()
    assert (project / "config.env").read_bytes() == original_config
    assert (project / "backend/app/module.py").is_file()
    assert (project / "frontend/source.tsx").is_file()
    assert outside_backup.read_text() == "external"


def test_uninstall_refuses_custom_storage_and_symlinks(tmp_path: Path) -> None:
    project = _uninstall_copy(tmp_path)
    with (project / "config.env").open("a") as configuration:
        configuration.write("UPLOAD_DIR=/outside/uploads\n")
    rejected = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert rejected.returncode != 0 and "Custom paths" in rejected.stderr
    assert (project / "data/uploads/file.txt").exists()
    config = project / "config.env"
    config.write_text(config.read_text().replace("UPLOAD_DIR=/outside/uploads\n", ""))
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "sentinel").write_text("keep")
    (project / "data" / "run").symlink_to(outside, target_is_directory=True)
    rejected = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert rejected.returncode != 0 and "symbolic link" in rejected.stderr
    assert (outside / "sentinel").read_text() == "keep"
    assert (project / "data/uploads/file.txt").exists()


def test_uninstall_refuses_missing_config(tmp_path: Path) -> None:
    project = _uninstall_copy(tmp_path)
    (project / "config.env").unlink()
    result = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert result.returncode != 0 and "Configuration file not found" in result.stderr
    assert (project / "data/uploads/file.txt").exists()
    assert (project / ".venv/bin/python").exists()


def test_uninstall_refuses_live_process_and_occupied_port(tmp_path: Path) -> None:
    project = _uninstall_copy(tmp_path)
    run = project / "data/run"
    run.mkdir()
    lock = run / "start.lock"
    lock.write_text(f"{os.getpid()}\n")
    result = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert result.returncode != 0 and "still running" in result.stderr
    lock.unlink()
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        config = project / "config.env"
        lines = config.read_text().splitlines()
        config.write_text(
            "\n".join(line for line in lines if not line.startswith("APP_PORT="))
            + f"\nAPP_PORT={occupied.getsockname()[1]}\n"
        )
        result = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert result.returncode != 0 and "configured service port" in result.stderr
    assert (project / "data/uploads/file.txt").exists()


def test_start_reuses_preserved_config_after_uninstall(tmp_path: Path) -> None:
    project = _uninstall_copy(tmp_path)
    shutil.copy2(ROOT / "start.sh", project / "start.sh")
    shutil.copy2(ROOT / "config.env.example", project / "config.env.example")
    original_config = (project / "config.env").read_bytes()
    removed = _run_uninstall(project, b"UNINSTALL LIFEVAULT")
    assert removed.returncode == 0, removed.stderr
    environment = {
        "PATH": os.defpath,
        "HOME": os.environ["HOME"],
        "APP_PORT": "invalid",
    }
    started = subprocess.run(
        ["bash", "./start.sh"],
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert started.returncode != 0 and "APP_PORT" in started.stderr
    assert (project / "config.env").read_bytes() == original_config
    assert not (project / "data/lifevault.db").exists()


def test_shell_log_lines_go_to_terminal_and_file_and_rotate(tmp_path: Path) -> None:
    log_file = tmp_path / "demo.log"
    script = f"""
        SCRIPT_COMPONENT=demo
        source scripts/common.sh
        LOG_PATH='{log_file}'
        LOG_MAX_FILE_SIZE=1KB
        LOG_MAX_BACKUP_FILES=2
        log_info 'hello from the script'
        log_error 'something failed'
        head -c 2000 /dev/zero | tr '\\0' 'x' >> "$LOG_PATH"
        rotate_log
        log_info 'after rotation'
    """
    result = _run_bash(script, {})
    assert result.returncode == 0, result.stderr
    assert "hello from the script" in result.stdout and "something failed" in result.stderr
    assert (tmp_path / "demo.log.1").exists()
    assert "after rotation" in log_file.read_text()
    assert "hello from the script" in (tmp_path / "demo.log.1").read_text()


def test_shell_logging_rotates_during_output_and_limits_backups(tmp_path: Path) -> None:
    log_file = tmp_path / "stream.log"
    script = f"""
        SCRIPT_COMPONENT=demo
        source scripts/common.sh
        LOG_PATH='{log_file}'
        LOG_MAX_FILE_SIZE=1KB
        LOG_MAX_BACKUP_FILES=2
        for number in $(seq 1 100); do log_info "entry $number $(printf '%080d' "$number")"; done
    """
    result = _run_bash(script, {})
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "stream.log.1").exists()
    assert (tmp_path / "stream.log.2").exists()
    assert not (tmp_path / "stream.log.3").exists()
    assert "entry 100" in log_file.read_text()
    assert log_file.stat().st_size < 1200


def test_concurrent_shell_log_streams_are_not_interleaved(tmp_path: Path) -> None:
    log_file = tmp_path / "concurrent.log"
    script = f"""
        SCRIPT_COMPONENT=demo
        source scripts/common.sh
        LOG_PATH='{log_file}'
        LOG_MAX_FILE_SIZE=1MB
        LOG_MAX_BACKUP_FILES=2
        for worker in $(seq 1 4); do
          (for entry in $(seq 1 30); do log_info "worker-$worker entry-$entry"; done) &
        done
        wait
    """
    result = _run_bash(script, {})
    assert result.returncode == 0, result.stderr
    lines = log_file.read_text().splitlines()
    assert len(lines) == 120
    assert all(ISO_LINE.match(line) for line in lines)
    for worker in range(1, 5):
        assert sum(f"worker-{worker} " in line for line in lines) == 30


def test_unexpected_command_failures_are_logged_as_fatal(tmp_path: Path) -> None:
    log_file = tmp_path / "trap.log"
    script = f"""
        SCRIPT_COMPONENT=demo
        source scripts/common.sh
        LOG_PATH='{log_file}'
        false
        echo unreachable
    """
    result = _run_bash(script, {})
    assert result.returncode != 0 and "unreachable" not in result.stdout
    assert "FATAL" in result.stderr and "false" in result.stderr
    assert "FATAL" in log_file.read_text()


def test_a_failing_setup_command_is_logged_once_with_its_output(tmp_path: Path) -> None:
    log_file = tmp_path / "command.log"
    script = f"""
        SCRIPT_COMPONENT=demo
        source scripts/common.sh
        LOG_PATH='{log_file}'
        run_logged installer bash -c 'echo downloading packages; echo disk full >&2; exit 3'
        echo unreachable
    """
    result = _run_bash(script, {})
    assert result.returncode != 0 and "unreachable" not in result.stdout
    assert result.stderr.count("FATAL") == 1 and "exit 3" in result.stderr
    log_text = log_file.read_text()
    assert "installer: downloading packages" in log_text and "installer: disk full" in log_text
    assert "FATAL" in log_text
