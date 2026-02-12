from __future__ import annotations

from pathlib import Path
from typing import Literal

from .subprocess_utils import run_capture, log_completed_process_failure


AnalysisType = Literal["classic_rm", "offset_based"]


def run_mast_analysis_slack(
    model_file: Path,
    output_file: Path,
    *,
    analysis: AnalysisType,
    logger,
    mast_binary: str = "mast_analysis",
) -> bool:
    """Run one MAST analysis with `-slack`.

    Use:
      - `classic_rm` for independent models
      - `offset_based` for offset-based (chained) models

    Returns:
        True on success, False on failure (caller decides whether to abort).
    """

    output_file.parent.mkdir(parents=True, exist_ok=True)

    cmd = [mast_binary, analysis, "-slack", str(model_file), str(output_file)]
    result = run_capture(cmd)
    if result.returncode != 0:
        log_completed_process_failure(
            f"MAST analysis failed ({analysis}) for model file: {model_file}",
            result,
            logger,
        )
        return False

    return True


def run_offset_based_slack(model_file: Path, output_file: Path, *, logger, mast_binary: str = "mast_analysis") -> bool:
    """Compatibility wrapper for older callers."""
    return run_mast_analysis_slack(
        model_file,
        output_file,
        analysis="offset_based",
        logger=logger,
        mast_binary=mast_binary,
    )


def run_classic_rm_slack(model_file: Path, output_file: Path, *, logger, mast_binary: str = "mast_analysis") -> bool:
    return run_mast_analysis_slack(
        model_file,
        output_file,
        analysis="classic_rm",
        logger=logger,
        mast_binary=mast_binary,
    )
