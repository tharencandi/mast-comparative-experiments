from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional


def run_capture(cmd: list[str], *, cwd: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    """Run a command, capturing stdout/stderr as text."""
    try:
        return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    except (FileNotFoundError, OSError) as exc:
        # Return a synthetic CompletedProcess so callers can handle failures via returncode.
        return subprocess.CompletedProcess(
            cmd,
            returncode=127,
            stdout="",
            stderr=str(exc),
        )


def log_completed_process_failure(prefix: str, result: subprocess.CompletedProcess[str], logger) -> None:
    logger.error(prefix)
    logger.error("returncode=%s", result.returncode)
    if result.stdout:
        logger.error("stdout:\n%s", result.stdout)
    if result.stderr:
        logger.error("stderr:\n%s", result.stderr)
