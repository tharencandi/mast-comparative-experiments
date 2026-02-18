from __future__ import annotations

import json
import sys
from pathlib import Path

from .logging_utils import setup_logging
from .mast_analysis import run_mast_analysis_slack
from .subprocess_utils import run_capture, log_completed_process_failure
from .graphs import generate_graphs_experiment_iii
from .metadata import collect_git_commit, collect_mast_version, write_run_metadata

from generate_mast_models import load_wcet_values, generate_and_save_models, apply_same_whetstone_wcet


def run_experiment_iii(config_path: str | Path, *, use_same_whetstone_wcet: bool | None = None) -> int:
    """Experiment III: Overhead Efficiency Comparison."""
    config_path = Path(config_path)
    if not config_path.exists():
        print(f"✗ Experiment III config not found: {config_path}")
        return 1

    with open(config_path, 'r') as f:
        config = json.load(f)

    # Default policy for overhead-focused experiments: keep workload identical across frameworks.
    if use_same_whetstone_wcet is None:
        use_same_whetstone_wcet = bool(config.get('use_same_whetstone_wcet', True))

    initial_period = config.get('initial_period', 1.0)
    final_period = config.get('final_period', 0.01)
    step = config.get('step', 0.05)
    models = config.get('models', ['rtic_independent', 'ada_independent'])
    output_name = config.get('output', 'experiment_iii_results.xlsx')

    script_dir = Path(__file__).resolve().parent.parent
    logger = setup_logging(script_dir, logger_name="mast.experiment.iii", log_filename="experiment_iii.log")

    project_dir = script_dir.parent
    models_dir = project_dir / 'models'

    variant = 'workload_same_wcet' if use_same_whetstone_wcet else 'workload_native_wcet'
    out_dir = project_dir / 'out' / 'experiments' / 'exp_iii' / variant
    models_root = models_dir / 'experiments' / 'exp_iii' / variant

    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    models_root.mkdir(parents=True, exist_ok=True)

    write_run_metadata(
        out_dir,
        {
            "experiment": "iii",
            "variant": variant,
            "use_same_whetstone_wcet": bool(use_same_whetstone_wcet),
            "config_path": str(config_path),
            "models": models,
            "models_root": str(models_root),
            "out_dir": str(out_dir),
            "git_commit": collect_git_commit(project_dir),
            "mast_version": collect_mast_version(),
        },
    )

    print("=" * 80)
    print("EXPERIMENT III: OVERHEAD EFFICIENCY COMPARISON")
    print("=" * 80)
    print(f"Config: {config_path}")
    print(f"Period range: {initial_period} -> {final_period} (step: {step})")
    print(f"Models: {', '.join(models)}")
    print("Workload: Minimum (k=1)")
    print("=" * 80)

    period_values = []
    current_period = float(initial_period)
    while current_period >= float(final_period):
        period_values.append(current_period)
        current_period -= float(step)

    if period_values and period_values[-1] != final_period and final_period > 0:
        period_values.append(float(final_period))

    total_analyses = len(period_values) * len(models)
    current_count = 0

    base_wcet = load_wcet_values(script_dir)
    if use_same_whetstone_wcet:
        base_wcet = apply_same_whetstone_wcet(base_wcet, source_profile='ada')

    for period in period_values:
        period_scale_factor = float(period) / float(initial_period)

        print(f"\n{'=' * 80}")
        print(f"PERIOD: {period:.4f}s (scale factor: {period_scale_factor:.4f})")
        print(f"{'=' * 80}")

        period_id = f"p{period:.4f}".replace('.', '_')

        print(f"\nGenerating models (period={period:.4f}s)...")

        try:
            generate_and_save_models(
                script_dir,
                base_wcet,
                experiment_id=period_id,
                rtic_profile='rtic',
                models_to_generate=models,
                period_scale_factor=period_scale_factor,
                models_root=models_root,
            )
        except Exception as exc:
            logger.error("Model generation failed for period=%s", period)
            logger.exception(exc)
            print("✗ Model generation failed!")
            print(exc)
            return 1

        print("✓ Models generated")

        for model in models:
            current_count += 1
            print(f"\n[{current_count}/{total_analyses}] Analyzing {model} (period={period:.4f}s)...")

            model_file = models_root / model / f'{period_id}.txt'
            output_file = out_dir / model / f'{period_id}_analysis.txt'

            if not model_file.exists():
                logger.error("Model file not found: %s", model_file)
                print(f"✗ Model file not found: {model_file}")
                continue

            analysis = 'offset_based' if model.endswith('_offset') else 'classic_rm'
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
        '--experiment-type', 'iii',
        '--output', output_name,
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
    print("GENERATING EXPERIMENT III GRAPHS")
    print(f"{'=' * 80}")

    excel_file = out_dir / 'reports' / output_name
    generate_graphs_experiment_iii(excel_file, out_dir, models)

    print(f"\n{'=' * 80}")
    print("EXPERIMENT III COMPLETE!")
    print(f"{'=' * 80}")
    print(f"Results: {excel_file}")
    print(f"Graphs: {out_dir / 'reports' / 'graphs'}/")
    print(f"{'=' * 80}")

    return 0
