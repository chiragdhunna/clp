"""Verify that package script logs identify the logger and line."""

import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.mark.package
@pytest.mark.parametrize(
    ("module_name", "logger_name"),
    [
        ("clp_package_utils", "root_logger"),
        ("clp_py_utils.initialize-results-cache", "logger"),
    ],
)
def test_package_script_logs_include_source(
    tmp_path: Path, module_name: str, logger_name: str
) -> None:
    """Run the legacy logging setup in isolation and inspect its console output."""
    script = tmp_path / "emit_log.py"
    script.write_text(
        "import importlib\n"
        f"module = importlib.import_module({module_name!r})\n"
        f"module.{logger_name}.info('test message')\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(script)], capture_output=True, check=True, text=True
    )
    expected_logger = "root" if module_name == "clp_package_utils" else "initialize-results-cache"
    assert re.search(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3} INFO "
        rf"\[{re.escape(expected_logger)}:3\] test message$",
        result.stderr,
        re.MULTILINE,
    )


@pytest.mark.package
@pytest.mark.parametrize(
    ("module_name", "extra_args"),
    [
        ("compress", ("missing.log",)),
        ("decompress", ("x", "--extraction-dir", "{tmp_path}", "missing.log")),
        ("start_clp", ()),
        ("stop_clp", ()),
        ("native.compress", ("--logs-list", "missing.log")),
        ("native.decompress", ("x", "--extraction-dir", "{tmp_path}", "missing.log")),
    ],
)
def test_module_logs_package_qualified_name(
    tmp_path: Path, module_name: str, extra_args: tuple[str, ...]
) -> None:
    """Exercise the module entry points used by the package launchers."""
    qualified_name = f"clp_package_utils.scripts.{module_name}"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            qualified_name,
            "--config",
            str(tmp_path / "missing-config.yaml"),
            *(arg.format(tmp_path=tmp_path) for arg in extra_args),
        ],
        capture_output=True,
        check=False,
        text=True,
        env=os.environ | {"CLP_HOME": str(tmp_path)},
        cwd=tmp_path,
    )
    assert result.returncode != 0
    assert re.search(rf"\[{re.escape(qualified_name)}:\d+\] Failed to load config\.", result.stderr)


@pytest.mark.package
def test_database_errors_include_source(caplog: pytest.LogCaptureFixture) -> None:
    """Database connection errors should identify the adapter rather than the root logger."""
    import mariadb
    import mysql.connector
    from clp_py_utils.clp_config import Database, DatabaseEngine
    from clp_py_utils.sql_adapter import SqlAdapter
    from mysql.connector import errorcode

    with (
        patch.object(Database, "get_mysql_connection_params", return_value={}),
        caplog.at_level(logging.ERROR),
    ):
        adapter = SqlAdapter(Database(type=DatabaseEngine.MYSQL))
        for error in (
            mysql.connector.Error("denied", errno=errorcode.ER_ACCESS_DENIED_ERROR),
            mysql.connector.Error("missing", errno=errorcode.ER_BAD_DB_ERROR),
            mysql.connector.Error("other"),
        ):
            with (
                patch("mysql.connector.connect", side_effect=error),
                pytest.raises(mysql.connector.Error),
            ):
                adapter.create_connection()

        adapter = SqlAdapter(Database(type=DatabaseEngine.MARIADB))
        with (
            patch("mariadb.connect", side_effect=mariadb.Error("connection failed")),
            pytest.raises(mariadb.Error),
        ):
            adapter.create_connection()

    assert len(caplog.records) == 4
    assert all(record.name == "clp_py_utils.sql_adapter" for record in caplog.records)
    assert all(record.lineno > 0 for record in caplog.records)
