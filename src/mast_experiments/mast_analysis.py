from __future__ import annotations

from pathlib import Path
from typing import Optional

from .subprocess_utils import run_capture, log_completed_process_failure


def run_offset_based_slack(model_file: Path, output_file: Path, *, logger, mast_binary: str = "mast_analysis") -> bool:
    """Run `mast_analysis offset_based -slack` for one model.

    Returns:
        True on success, False on failure (caller decides whether to abort).
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)

    cmd = [mast_binary, "offset_based", "-slack", str(model_file), str(output_file)]
    result = run_capture(cmd)
    if result.returncode != 0:
        log_completed_process_failure(
            f"MAST analysis failed for model file: {model_file}",
            result,
            logger,
        )
        return False

    return True
