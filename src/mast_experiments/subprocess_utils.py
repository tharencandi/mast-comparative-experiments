from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Iterable, Optional


def run_capture(cmd: list[str], *, cwd: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    """Run a command, capturing stdout/stderr as text."""
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)


def log_completed_process_failure(prefix: str, result: subprocess.CompletedProcess[str], logger) -> None:
    logger.error(prefix)
    logger.error("returncode=%s", result.returncode)
    if result.stdout:
        logger.error("stdout:\n%s", result.stdout)
    if result.stderr:
        logger.error("stderr:\n%s", result.stderr)
