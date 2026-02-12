from __future__ import annotations

import sys
from pathlib import Path

from .logging_utils import setup_logging
from .mast_analysis import run_mast_analysis_slack
from .subprocess_utils import run_capture, log_completed_process_failure
from .graphs import generate_graphs
from .metadata import collect_git_commit, collect_mast_version, write_run_metadata

from generate_mast_models import (
    load_wcet_values,
    generate_and_save_models,
    scale_wcet_data,
    apply_same_whetstone_wcet,
)


def run_experiment(
    max_k: int = 25,
    step: int = 1,
    models: list[str] | None = None,
    *,
    use_same_whetstone_wcet: bool = True,
) -> int:
    """Experiment I: WCET scaling experiment."""
    if models is None:
        models = ['rtic_independent', 'rtic_offset', 'ada_independent', 'ada_offset']

    script_dir = Path(__file__).resolve().parent.parent  # .../src
    logger = setup_logging(script_dir, logger_name="mast.experiment.i", log_filename="experiment_i.log")

    project_dir = script_dir.parent
    models_dir = project_dir / 'models'

    variant = 'workload_same_wcet' if use_same_whetstone_wcet else 'workload_native_wcet'
    out_dir = project_dir / 'out' / 'experiments' / 'exp_i' / variant
    models_root = models_dir / 'experiments' / 'exp_i' / variant

    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    models_root.mkdir(parents=True, exist_ok=True)

    write_run_metadata(
        out_dir,
        {
            "experiment": "i",
            "variant": variant,
            "use_same_whetstone_wcet": bool(use_same_whetstone_wcet),
            "max_k": max_k,
            "step": step,
            "models": models,
            "models_root": str(models_root),
            "out_dir": str(out_dir),
            "git_commit": collect_git_commit(project_dir),
            "mast_version": collect_mast_version(),
        },
    )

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
    if use_same_whetstone_wcet:
        # Make RTIC workload WCETs match Ada whetstone WCETs (removes workload as a factor).
        base_wcet = apply_same_whetstone_wcet(base_wcet, source_profile='ada')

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
                models_root=models_root,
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

            model_file = models_root / model / f'k{k}.txt'
            output_file = out_dir / model / f'k{k}_analysis.txt'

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
        '--experiment-type', 'i',
        '--output', 'experiment_i_results.xlsx',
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

    excel_file = out_dir / 'reports' / 'experiment_i_results.xlsx'
    generate_graphs(excel_file, out_dir, models)

    print(f"\n{'=' * 80}")
    print("EXPERIMENT I COMPLETE!")
    print(f"{'=' * 80}")
    print(f"Results: {excel_file}")
    print(f"Graphs: {out_dir / 'reports' / 'graphs'}/")
    print(f"{'=' * 80}")

    return 0
