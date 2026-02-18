from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .subprocess_utils import run_capture


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def collect_git_commit(project_dir: Path) -> Optional[str]:
    result = run_capture(["git", "rev-parse", "--short", "HEAD"], cwd=project_dir)
    if result.returncode != 0:
        return None
    return (result.stdout or "").strip() or None


def collect_mast_version(mast_binary: str = "mast_analysis") -> Optional[str]:
    # Not all installs support --version; treat failure as "unknown".
    result = run_capture([mast_binary, "--version"])
    if result.returncode != 0:
        return None
    return (result.stdout or "").strip() or None


def write_run_metadata(out_dir: Path, metadata: dict[str, Any]) -> Path:
    """Write a metadata.json file in the experiment output directory."""
    out_dir.mkdir(parents=True, exist_ok=True)

    payload: dict[str, Any] = {
        "generated_at_utc": _utc_now_iso(),
        **metadata,
    }

    path = out_dir / "metadata.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return path
