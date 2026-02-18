from __future__ import annotations

import json
import sys
from pathlib import Path

from .logging_utils import setup_logging
from .mast_analysis import run_mast_analysis_slack
from .subprocess_utils import run_capture, log_completed_process_failure
from .graphs import generate_graphs_experiment_ii
from .metadata import collect_git_commit, collect_mast_version, write_run_metadata

from generate_mast_models import (
    load_wcet_values,
    generate_and_save_models,
    scale_wcet_data_with_workload_factors,
)


def run_experiment_ii(config_path: str | Path) -> int:
    """Experiment II: Maximum Sustainable Utilisation using per-workload scaling."""
    config_path = Path(config_path)
    if not config_path.exists():
        print(f"✗ Experiment II config not found: {config_path}")
        return 1

    with open(config_path, 'r') as f:
        config = json.load(f)

    rtic_profile = config.get('rtic_profile', 'rtic')
    configurations = config.get('configurations', [])
    output_name = config.get('output', 'experiment_ii_results.xlsx')

    if not configurations:
        print("✗ No configurations defined in Experiment II config")
        return 1

    script_dir = Path(__file__).resolve().parent.parent
    logger = setup_logging(script_dir, logger_name="mast.experiment.ii", log_filename="experiment_ii.log")

    project_dir = script_dir.parent
    models_dir = project_dir / 'models'
    out_dir = project_dir / 'out' / 'experiments' / 'exp_ii'
    models_root = models_dir / 'experiments' / 'exp_ii'

    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    models_root.mkdir(parents=True, exist_ok=True)

    write_run_metadata(
        out_dir,
        {
            "experiment": "ii",
            "config_path": str(config_path),
            "rtic_profile": rtic_profile,
            "models_root": str(models_root),
            "out_dir": str(out_dir),
            "git_commit": collect_git_commit(project_dir),
            "mast_version": collect_mast_version(),
        },
    )

    print("=" * 80)
    print("EXPERIMENT II: MAXIMUM SUSTAINABLE UTILISATION")
    print("=" * 80)
    print(f"Config: {config_path}")
    print(f"RTIC profile: {rtic_profile}")
    print(f"Configurations: {len(configurations)}")
    print("=" * 80)

    base_wcet = load_wcet_values(script_dir)

    total_analyses = len(configurations)

    for current, cfg in enumerate(configurations, start=1):
        model = cfg.get('model')
        round_id = cfg.get('id', f"r{current}")
        scales = {
            'rp': cfg.get('rp_k', 1.0),
            'ocp': cfg.get('ocp_k', 1.0),
            'alr': cfg.get('alr_k', 1.0),
        }

        print(f"\n{'=' * 80}")
        print(f"[{current}/{total_analyses}] {model} - {round_id}")
        print(f"RP k={scales['rp']}, OCP k={scales['ocp']}, ALR k={scales['alr']}")
        print(f"{'=' * 80}")

        print("\nGenerating model...")

        scaled_wcet = scale_wcet_data_with_workload_factors(base_wcet, scales)

        try:
            generate_and_save_models(
                script_dir,
                scaled_wcet,
                experiment_id=round_id,
                rtic_profile=rtic_profile,
                models_to_generate=[model],
                models_root=models_root,
            )
        except Exception as exc:
            logger.error("Model generation failed for %s - %s", model, round_id)
            logger.exception(exc)
            print("✗ Model generation failed!")
            print(exc)
            return 1

        print("✓ Model generated")

        print(f"\nAnalyzing {model}...")

        model_file = models_root / model / f'{round_id}.txt'
        output_file = out_dir / model / f'{round_id}_analysis.txt'

        if not model_file.exists():
            logger.error("Model file not found: %s", model_file)
            print(f"✗ Model file not found: {model_file}")
            continue

        analysis = 'offset_based' if str(model).endswith('_offset') else 'classic_rm'
        ok = run_mast_analysis_slack(model_file, output_file, analysis=analysis, logger=logger)
        if not ok:
            print("✗ MAST analysis failed!")
            continue

        print(f"✓ Analysis complete: {output_file.name}")

    print(f"\n{'=' * 80}")
    print("GENERATING EXCEL REPORT")
    print(f"{'=' * 80}")

    excel_cmd = [
        sys.executable,
        str(script_dir / 'generate_csv.py'),
        '--out-dir', str(out_dir),
        '--experiment',
        '--experiment-type', 'ii',
        '--output', output_name,
        '--config', str(config_path),
    ]

    result = run_capture(excel_cmd)
    if result.returncode != 0:
        log_completed_process_failure("Excel generation failed", result, logger)
        print("✗ Excel generation failed!")
        print(result.stderr)
        return 1

    if result.stdout:
        print(result.stdout)

    print(f"\n{'=' * 80}")
    print("GENERATING EXPERIMENT II GRAPHS")
    print(f"{'=' * 80}")

    excel_file = out_dir / 'reports' / output_name
    generate_graphs_experiment_ii(excel_file, out_dir)

    print(f"\n{'=' * 80}")
    print("EXPERIMENT II COMPLETE!")
    print(f"{'=' * 80}")
    print(f"Results: {out_dir / 'reports' / output_name}")
    print(f"Graphs: {out_dir / 'reports' / 'graphs'}/")

    return 0
