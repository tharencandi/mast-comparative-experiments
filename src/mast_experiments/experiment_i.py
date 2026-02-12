from __future__ import annotations

import sys
from pathlib import Path

from .logging_utils import setup_logging
from .mast_analysis import run_offset_based_slack
from .subprocess_utils import run_capture, log_completed_process_failure
from .graphs import generate_graphs

from generate_mast_models import load_wcet_values, generate_and_save_models, scale_wcet_data


def run_experiment(max_k: int = 25, step: int = 1, models: list[str] | None = None) -> int:
    """Experiment I: WCET scaling experiment."""
    if models is None:
        models = ['rtic_independent', 'rtic_offset', 'ada_independent', 'ada_offset']

    script_dir = Path(__file__).resolve().parent.parent  # .../src
    logger = setup_logging(script_dir, logger_name="mast.experiment.i", log_filename="experiment_i.log")

    project_dir = script_dir.parent
    models_dir = project_dir / 'models'
    out_dir = project_dir / 'out'

    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(exist_ok=True)

    print("=" * 80)
    print("MAST WCET SCALING EXPERIMENT (I)")
    print("=" * 80)
    print(f"K-factor range: 1 to {max_k} (step: {step})")
    print(f"Models: {', '.join(models)}")
    print("=" * 80)

    k_values: list[int] = list(range(1, max_k + 1, step))

    # Progress tracking: for each k we do 1 generation + N analyses.
    total_steps = len(k_values) * (1 + len(models))
    current_step = 0

    base_wcet = load_wcet_values(script_dir)

    for k in k_values:
        print(f"\n{'=' * 80}")
        print(f"K-FACTOR: {k}")
        print(f"{'=' * 80}")

        current_step += 1
        print(f"\n[{current_step}/{total_steps}] Generating models (k={k})...")

        try:
            scaled_wcet = scale_wcet_data(base_wcet, scale_factor=float(k))
            generate_and_save_models(
                script_dir,
                scaled_wcet,
                experiment_id=f'k{k}',
                rtic_profile='rtic',
                models_to_generate=models,
            )
        except Exception as exc:
            logger.error("Model generation failed (k=%s)", k)
            logger.exception(exc)
            print("✗ Model generation failed!")
            print(exc)
            return 1

        print("✓ Models generated")

        for model in models:
            current_step += 1
            print(f"\n[{current_step}/{total_steps}] Analyzing {model} (k={k})...")

            model_file = models_dir / model / f'k{k}.txt'
            output_file = out_dir / model / f'k{k}_analysis.txt'

            if not model_file.exists():
                logger.error("Model file not found: %s", model_file)
                print(f"✗ Model file not found: {model_file}")
                continue

            ok = run_offset_based_slack(model_file, output_file, logger=logger)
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
        '--experiment',
        '--experiment-type', 'i',
        '--output', 'experiment_results.xlsx',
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
    print("GENERATING GRAPHS")
    print(f"{'=' * 80}")

    excel_file = out_dir / 'reports' / 'experiment_results.xlsx'
    generate_graphs(excel_file, out_dir, models)

    print(f"\n{'=' * 80}")
    print("EXPERIMENT I COMPLETE!")
    print(f"{'=' * 80}")
    print(f"Results: {excel_file}")
    print(f"Graphs: {out_dir / 'reports' / 'graphs'}/")
    print(f"{'=' * 80}")

    return 0
