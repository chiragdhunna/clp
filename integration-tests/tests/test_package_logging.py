"""Verify that package script logs identify the source file and line."""

import subprocess
import sys
from pathlib import Path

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
    assert f"[{expected_logger}:3] test message" in result.stderr
