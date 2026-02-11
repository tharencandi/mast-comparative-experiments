#!/usr/bin/env python3
"""
MAST Experiment Runner
======================
Generates and analyzes MAST models with scaled WCET values.

This script automates the full experiment pipeline:
1. Generate models with increasing WCET scale factors (k=1 to k=25)
2. Run MAST offset_based analysis on all models
3. Parse results and generate Excel report
4. Create graphs showing slack vs k-factor

The baseline WCET values are stored in wcet_values.json.
Only workload operations (containing 'whetstone') are scaled.
System operations (communication, context switches) remain constant.

Usage:
    python experiment.py [--max-k 25] [--step 1] [--models rtic_independent,ada_independent]
"""

import sys
import subprocess
import argparse
import json
import logging
from pathlib import Path
import matplotlib.pyplot as plt
from openpyxl import load_workbook

from generate_mast_models import (
    load_wcet_values,
    generate_and_save_models,
    scale_wcet_data_with_workload_factors,
)


def setup_logging(script_dir):
    """Configure logging to console and file."""
    project_dir = Path(script_dir).parent
    log_dir = project_dir / 'out' / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / 'experiment.log'

    logger = logging.getLogger("mast.experiment")
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def run_experiment(max_k=25, step=1, models=None):
    """
    Run the full WCET scaling experiment.
    
    Args:
        max_k: Maximum scaling factor
        step: Step size for k-factor
        models: List of model types to analyze (default: all 4 models)
    """
    if models is None:
        models = ['rtic_independent', 'rtic_offset', 'ada_independent', 'ada_offset']
    
    script_dir = Path(__file__).parent
    logger = setup_logging(script_dir)
    project_dir = script_dir.parent
    models_dir = project_dir / 'models'
    out_dir = project_dir / 'out'
    
    # Ensure directories exist
    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(exist_ok=True)
    
    print("="*80)
    print("MAST WCET SCALING EXPERIMENT")
    print("="*80)
    print(f"K-factor range: 1 to {max_k} (step: {step})")
    print(f"Models: {', '.join(models)}")
    print("="*80)
    
    k_values = []
    k = 1
    while k <= max_k:
        k_values.append(k)
        k += step
    
    total_analyses = len(k_values) * len(models)
    current = 0
    
    for k in k_values:
        print(f"\n{'='*80}")
        print(f"K-FACTOR: {k}")
        print(f"{'='*80}")
        
        # Step 1: Generate models with this k-factor
        print(f"\n[{current+1}/{total_analyses}] Generating models (k={k})...")
        
        gen_cmd = [
            sys.executable,
            str(script_dir / 'generate_mast_models.py'),
            '--scale', str(k),
            '--experiment-id', f'k{k}',
            '--quiet'
        ]
        
        result = subprocess.run(gen_cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error("Model generation failed (k=%s)", k)
            if result.stdout:
                logger.error("stdout:\n%s", result.stdout)
            if result.stderr:
                logger.error("stderr:\n%s", result.stderr)
            print(f"✗ Model generation failed!")
            print(result.stderr)
            return 1
        
        print(f"✓ Models generated")
        
        # Step 2: Run MAST analysis on each model
        for model in models:
            current += 1
            print(f"\n[{current}/{total_analyses}] Analyzing {model} (k={k})...")
            
            model_file = models_dir / model / f'k{k}.txt'
            output_file = out_dir / model / f'k{k}_analysis.txt'
            
            # Ensure output directory exists
            output_file.parent.mkdir(parents=True, exist_ok=True)
            
            if not model_file.exists():
                logger.error("Model file not found: %s", model_file)
                print(f"✗ Model file not found: {model_file}")
                continue
            
            mast_cmd = [
                'mast_analysis',
                'offset_based',
                '-slack',
                str(model_file),
                str(output_file)
            ]
            
            result = subprocess.run(mast_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error("MAST analysis failed for %s (k=%s)", model, k)
                if result.stdout:
                    logger.error("stdout:\n%s", result.stdout)
                if result.stderr:
                    logger.error("stderr:\n%s", result.stderr)
                print(f"✗ MAST analysis failed!")
                print(result.stderr)
                continue
            
            print(f"✓ Analysis complete: {output_file.name}")
    
    # Step 3: Generate Excel report
    print(f"\n{'='*80}")
    print("GENERATING EXCEL REPORT")
    print(f"{'='*80}")
    
    excel_cmd = [
        sys.executable,
        str(script_dir / 'generate_csv.py'),
        '--experiment',
        '--experiment-type', 'i',
        '--output', 'experiment_results.xlsx'
    ]
    
    result = subprocess.run(excel_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("Excel generation failed")
        if result.stdout:
            logger.error("stdout:\n%s", result.stdout)
        if result.stderr:
            logger.error("stderr:\n%s", result.stderr)
        print(f"✗ Excel generation failed!")
        print(result.stderr)
        return 1
    
    print(result.stdout)
    
    # Step 4: Generate graphs
    print(f"\n{'='*80}")
    print("GENERATING GRAPHS")
    print(f"{'='*80}")
    
    excel_file = out_dir / 'reports' / 'experiment_results.xlsx'
    generate_graphs(excel_file, out_dir, models)
    
    print(f"\n{'='*80}")
    print("EXPERIMENT COMPLETE!")
    print(f"{'='*80}")
    print(f"Results: {excel_file}")
    print(f"Graphs: {out_dir / 'reports' / 'graphs'}/")
    print(f"{'='*80}")
    
    return 0


def run_experiment_ii(config_path):
    """
    Run Experiment II: Maximum Sustainable Utilisation using per-workload scaling.

    Config JSON structure:
      {
        "rtic_profile": "rtic",
        "output": "experiment_ii_results.xlsx",
        "configurations": [
          {"model": "rtic_independent", "id": "r1", "rp_k": 1, "ocp_k": 1, "alr_k": 1},
          {"model": "ada_independent", "id": "r1", "rp_k": 1, "ocp_k": 1, "alr_k": 1},
          ...
        ]
      }
    """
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

    script_dir = Path(__file__).parent
    logger = setup_logging(script_dir)
    project_dir = script_dir.parent
    models_dir = project_dir / 'models'
    out_dir = project_dir / 'out'

    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(exist_ok=True)

    print("="*80)
    print("EXPERIMENT II: MAXIMUM SUSTAINABLE UTILISATION")
    print("="*80)
    print(f"Config: {config_path}")
    print(f"RTIC profile: {rtic_profile}")
    print(f"Configurations: {len(configurations)}")
    print("="*80)

    total_analyses = len(configurations)
    
    for current, cfg in enumerate(configurations, start=1):
        model = cfg.get('model')
        round_id = cfg.get('id', f"r{current}")
        scales = {
            'rp': cfg.get('rp_k', 1.0),
            'ocp': cfg.get('ocp_k', 1.0),
            'alr': cfg.get('alr_k', 1.0),
        }

        print(f"\n{'='*80}")
        print(f"[{current}/{total_analyses}] {model} - {round_id}")
        print(f"RP k={scales['rp']}, OCP k={scales['ocp']}, ALR k={scales['alr']}")
        print(f"{'='*80}")

        print(f"\nGenerating model...")

        base_wcet = load_wcet_values(script_dir)
        scaled_wcet = scale_wcet_data_with_workload_factors(base_wcet, scales)

        # Generate only the specified model
        try:
            generate_and_save_models(
                script_dir,
                scaled_wcet,
                experiment_id=round_id,
                rtic_profile=rtic_profile,
                models_to_generate=[model]
            )
        except Exception as exc:
            logger.error("Model generation failed for %s - %s", model, round_id)
            logger.exception(exc)
            print("✗ Model generation failed!")
            print(exc)
            return 1

        print("✓ Model generated")

        print(f"\nAnalyzing {model}...")

        model_file = models_dir / model / f'{round_id}.txt'
        output_file = out_dir / model / f'{round_id}_analysis.txt'

        output_file.parent.mkdir(parents=True, exist_ok=True)

        if not model_file.exists():
            logger.error("Model file not found: %s", model_file)
            print(f"✗ Model file not found: {model_file}")
            continue

        mast_cmd = [
            'mast_analysis',
            'offset_based',
            '-slack',
            str(model_file),
            str(output_file)
        ]

        result = subprocess.run(mast_cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error("MAST analysis failed for %s - %s", model, round_id)
            if result.stdout:
                logger.error("stdout:\n%s", result.stdout)
            if result.stderr:
                logger.error("stderr:\n%s", result.stderr)
            print("✗ MAST analysis failed!")
            print(result.stderr)
            continue

        print(f"✓ Analysis complete: {output_file.name}")

    print(f"\n{'='*80}")
    print("GENERATING EXCEL REPORT")
    print(f"{'='*80}")

    excel_cmd = [
        sys.executable,
        str(script_dir / 'generate_csv.py'),
        '--experiment',
        '--experiment-type', 'ii',
        '--output', output_name,
        '--config', str(config_path)
    ]

    result = subprocess.run(excel_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("✗ Excel generation failed!")
        print(result.stderr)
        return 1

    print(result.stdout)

    print(f"\n{'='*80}")
    print("EXPERIMENT II COMPLETE!")
    print(f"{'='*80}")

    return 0


def run_experiment_iii(config_path):
    """
    Run Experiment III: Overhead Efficiency Comparison
    
    Progressively decrease the period of the regular producer while keeping
    computational workload at minimum. This quantifies and compares the relative
    efficiency of runtime overheads in each framework.
    
    Config JSON structure:
      {
        "name": "Experiment III: Overhead Efficiency Comparison",
        "output": "experiment_iii_results.xlsx",
        "initial_period": 1.0,
        "final_period": 0.01,
        "step": 0.05,
        "models": ["rtic_independent", "ada_independent"]
      }
    """
    config_path = Path(config_path)
    if not config_path.exists():
        print(f"✗ Experiment III config not found: {config_path}")
        return 1

    with open(config_path, 'r') as f:
        config = json.load(f)

    initial_period = config.get('initial_period', 1.0)
    final_period = config.get('final_period', 0.01)
    step = config.get('step', 0.05)
    models = config.get('models', ['rtic_independent', 'ada_independent'])
    output_name = config.get('output', 'experiment_iii_results.xlsx')

    script_dir = Path(__file__).parent
    logger = setup_logging(script_dir)
    project_dir = script_dir.parent
    models_dir = project_dir / 'models'
    out_dir = project_dir / 'out'

    models_dir.mkdir(exist_ok=True)
    out_dir.mkdir(exist_ok=True)

    print("="*80)
    print("EXPERIMENT III: OVERHEAD EFFICIENCY COMPARISON")
    print("="*80)
    print(f"Config: {config_path}")
    print(f"Period range: {initial_period} -> {final_period} (step: {step})")
    print(f"Models: {', '.join(models)}")
    print(f"Workload: Minimum (k=1)")
    print("="*80)

    # Generate period values (decreasing from initial to final)
    period_values = []
    current_period = initial_period
    while current_period >= final_period:
        period_values.append(current_period)
        current_period -= step
    
    # Ensure final period is included if not already
    if period_values[-1] != final_period and final_period > 0:
        period_values.append(final_period)

    total_analyses = len(period_values) * len(models)
    current_count = 0

    # Load base WCET values (minimum workload, no scaling)
    base_wcet = load_wcet_values(script_dir)

    for period in period_values:
        # Calculate the period scale factor relative to the initial period
        period_scale_factor = period / initial_period
        
        print(f"\n{'='*80}")
        print(f"PERIOD: {period:.4f}s (scale factor: {period_scale_factor:.4f})")
        print(f"{'='*80}")
        
        # Generate identifier for this period
        period_id = f"p{period:.4f}".replace('.', '_')
        
        print(f"\nGenerating models (period={period:.4f}s)...")
        
        try:
            generate_and_save_models(
                script_dir,
                base_wcet,
                experiment_id=period_id,
                rtic_profile='rtic',
                models_to_generate=models,
                period_scale_factor=period_scale_factor
            )
        except Exception as exc:
            logger.error("Model generation failed for period=%s", period)
            logger.exception(exc)
            print("✗ Model generation failed!")
            print(exc)
            return 1

        print("✓ Models generated")

        # Analyze each model
        for model in models:
            current_count += 1
            print(f"\n[{current_count}/{total_analyses}] Analyzing {model} (period={period:.4f}s)...")

            model_file = models_dir / model / f'{period_id}.txt'
            output_file = out_dir / model / f'{period_id}_analysis.txt'

            output_file.parent.mkdir(parents=True, exist_ok=True)

            if not model_file.exists():
                logger.error("Model file not found: %s", model_file)
                print(f"✗ Model file not found: {model_file}")
                continue

            mast_cmd = [
                'mast_analysis',
                'offset_based',
                '-slack',
                str(model_file),
                str(output_file)
            ]

            result = subprocess.run(mast_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error("MAST analysis failed for %s (period=%s)", model, period)
                if result.stdout:
                    logger.error("stdout:\n%s", result.stdout)
                if result.stderr:
                    logger.error("stderr:\n%s", result.stderr)
                print(f"✗ MAST analysis failed!")
                print(result.stderr)
                continue

            print(f"✓ Analysis complete: {output_file.name}")

    # Generate Excel report
    print(f"\n{'='*80}")
    print("GENERATING EXCEL REPORT")
    print(f"{'='*80}")

    excel_cmd = [
        sys.executable,
        str(script_dir / 'generate_csv.py'),
        '--experiment',
        '--experiment-type', 'iii',
        '--output', output_name
    ]

    result = subprocess.run(excel_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("Excel generation failed")
        if result.stdout:
            logger.error("stdout:\n%s", result.stdout)
        if result.stderr:
            logger.error("stderr:\n%s", result.stderr)
        print(f"✗ Excel generation failed!")
        print(result.stderr)
        return 1

    print(result.stdout)

    # Generate graphs (use Experiment III specific graphs)
    print(f"\n{'='*80}")
    print("GENERATING EXPERIMENT III GRAPHS")
    print(f"{'='*80}")

    excel_file = out_dir / 'reports' / output_name
    generate_graphs_experiment_iii(excel_file, out_dir, models)

    print(f"\n{'='*80}")
    print("EXPERIMENT III COMPLETE!")
    print(f"{'='*80}")
    print(f"Results: {excel_file}")
    print(f"Graphs: {out_dir / 'reports' / 'graphs'}/")
    print(f"{'='*80}")

    return 0


def generate_graphs(excel_file, out_dir, models):
    """
    Generate comprehensive graphs from experiment results.
    
    Creates multiple visualizations:
    1. System-level slack comparison across all models
    2. Per-model detailed transaction slack analysis
    3. Critical points highlighting (slack < 0 or < 10%)
    """
    if not excel_file.exists():
        print(f"✗ Excel file not found: {excel_file}")
        return

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip()
            if text.lower().startswith('k'):
                text = text[1:]
            text = text.rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None
    
    graphs_dir = out_dir / 'reports' / 'graphs'
    graphs_dir.mkdir(parents=True, exist_ok=True)
    
    wb = load_workbook(excel_file)
    
    # =========================================================================
    # Graph 1: System-level slack comparison across all models
    # =========================================================================
    print(f"\nGenerating system-level comparison graph...")
    
    plt.figure(figsize=(14, 8))
    
    all_model_data = {}
    for sheet_name in wb.sheetnames:
        if sheet_name not in models:
            continue
        
        ws = wb[sheet_name]
        header = [cell.value for cell in ws[1]]
        
        k_factors = []
        system_slacks = []
        
        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[0])
            if k_val is None:
                continue
            k_factors.append(k_val)
            slack_val = to_float(row[1])  # system_slack_% is column 1
            system_slacks.append(float(slack_val) if slack_val is not None else 0)
        
        all_model_data[sheet_name] = {
            'k_factors': k_factors,
            'system_slacks': system_slacks
        }
        
        plt.plot(k_factors, system_slacks, marker='o', linewidth=2.5, 
                markersize=8, label=sheet_name)
    
    # Add reference lines
    plt.axhline(y=0, color='red', linestyle='--', linewidth=2, label='Deadline (0% slack)')
    plt.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10% slack)')
    
    plt.xlabel('K-Factor (WCET Scaling)', fontsize=12, fontweight='bold')
    plt.ylabel('System Slack (%)', fontsize=12, fontweight='bold')
    plt.title('System-Level Schedulability: All Models Comparison', fontsize=14, fontweight='bold')
    plt.legend(fontsize=11, loc='best')
    plt.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)
    plt.tight_layout()
    
    graph_file = graphs_dir / 'system_slack_comparison.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Saved: system_slack_comparison.png")
    
    # =========================================================================
    # Graph 2: CPU Metrics Comparison (Utilization and CPU Slack)
    # =========================================================================
    print(f"\nGenerating CPU metrics comparison...")
    
    fig, (ax_util, ax_cpu_slack) = plt.subplots(1, 2, figsize=(16, 6))
    
    for sheet_name in wb.sheetnames:
        if sheet_name not in models:
            continue
        
        ws = wb[sheet_name]
        header = [cell.value for cell in ws[1]]
        
        k_factors = []
        cpu_utilizations = []
        cpu_slacks = []
        
        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[0])
            if k_val is None:
                continue
            k_factors.append(k_val)
            
            # Column 2 is cpu_utilization_%, Column 3 is cpu_slack_%
            # But wait, let me recount: 0=k_factor, 1=system_slack_%, 2=cpu_slack_%, 3=cpu_utilization_%
            # Actually from the code I wrote: system_slack (1), cpu_slack (2), cpu_utilization (3)
            util_val = to_float(row[3])  # cpu_utilization is column 3 (4th column, 0-indexed)
            slack_val = to_float(row[2])  # cpu_slack is column 2 (3rd column, 0-indexed)
            
            cpu_utilizations.append(float(util_val) if util_val is not None else 0)
            cpu_slacks.append(float(slack_val) if slack_val is not None else 0)
        
        # Plot CPU utilization
        ax_util.plot(k_factors, cpu_utilizations, marker='o', label=sheet_name,
                    linewidth=2.5, markersize=8)
        
        # Plot CPU slack
        ax_cpu_slack.plot(k_factors, cpu_slacks, marker='s', label=sheet_name,
                         linewidth=2.5, markersize=8)
    
    # Configure CPU Utilization subplot
    ax_util.axhline(y=100, color='red', linestyle='--', linewidth=2, label='100% Utilization (Failure)')
    ax_util.axhline(y=90, color='orange', linestyle=':', linewidth=1.5, label='90% (Warning)')
    ax_util.set_xlabel('K-Factor (WCET Scaling)', fontsize=11, fontweight='bold')
    ax_util.set_ylabel('CPU Utilization (%)', fontsize=11, fontweight='bold')
    ax_util.set_title('CPU Utilization Comparison', fontsize=12, fontweight='bold')
    ax_util.legend(fontsize=10, loc='best')
    ax_util.grid(True, alpha=0.4)
    ax_util.set_ylim(bottom=0)
    
    # Configure CPU Slack subplot
    ax_cpu_slack.axhline(y=0, color='red', linestyle='--', linewidth=2, label='CPU Limit (0%)')
    ax_cpu_slack.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10%)')
    ax_cpu_slack.set_xlabel('K-Factor (WCET Scaling)', fontsize=11, fontweight='bold')
    ax_cpu_slack.set_ylabel('CPU Slack (%)', fontsize=11, fontweight='bold')
    ax_cpu_slack.set_title('CPU Slack Comparison (Margin before 100%)', fontsize=12, fontweight='bold')
    ax_cpu_slack.legend(fontsize=10, loc='best')
    ax_cpu_slack.grid(True, alpha=0.4)
    
    plt.tight_layout()
    
    # Save the graph
    graph_file = graphs_dir / 'cpu_metrics_comparison.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Saved: cpu_metrics_comparison.png")
    
    # =========================================================================
    # Graph 3: Per-model detailed analysis (now includes CPU metrics)
    # =========================================================================
    for sheet_name in wb.sheetnames:
        if sheet_name not in models:
            continue
        
        print(f"\nGenerating detailed graph for {sheet_name}...")
        
        ws = wb[sheet_name]
        header = [cell.value for cell in ws[1]]
        
        # Read data
        k_factors = []
        system_slacks = []
        cpu_slacks = []
        cpu_utilizations = []
        slack_data = {}
        
        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[0])
            if k_val is None:
                continue
            k_factors.append(k_val)
            # Convert slack values to float, handling string percentages
            system_slack_val = to_float(row[1])
            cpu_slack_val = to_float(row[2])
            util_val = to_float(row[3])
            
            system_slacks.append(float(system_slack_val) if system_slack_val is not None else 0)
            cpu_slacks.append(float(cpu_slack_val) if cpu_slack_val is not None else 0)
            cpu_utilizations.append(float(util_val) if util_val is not None else 0)
            
            # Extract transaction slack columns (now starting at index 4)
            for i in range(4, len(header), 2):
                if header[i] and header[i].endswith('_slack_%'):
                    trans_name = header[i].replace('_slack_%', '')
                    
                    if trans_name not in slack_data:
                        slack_data[trans_name] = []
                    
                    slack_val = row[i]
                    if isinstance(slack_val, str):
                        slack_val = float(slack_val.rstrip('%'))
                    slack_data[trans_name].append(float(slack_val) if slack_val is not None else 0)
        
        # Create figure with 3 subplots: system/cpu slack, cpu utilization, and transactions
        fig = plt.figure(figsize=(16, 12))
        gs = fig.add_gridspec(3, 1, hspace=0.3)
        ax1 = fig.add_subplot(gs[0])
        ax2 = fig.add_subplot(gs[1])
        ax3 = fig.add_subplot(gs[2])
        
        # Subplot 1: System-level and CPU slack (deadline-based vs utilization-based)
        ax1.plot(k_factors, system_slacks, marker='o', color='navy', 
                linewidth=2.5, markersize=8, label='System Slack (Deadline-based)')
        ax1.plot(k_factors, cpu_slacks, marker='s', color='darkgreen',
                linewidth=2.5, markersize=8, label='CPU Slack (Utilization-based)')
        ax1.axhline(y=0, color='red', linestyle='--', linewidth=2, label='Failure (0%)')
        ax1.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10%)')
        ax1.fill_between(k_factors, 0, system_slacks, alpha=0.1, color='navy')
        ax1.fill_between(k_factors, 0, cpu_slacks, alpha=0.1, color='darkgreen')
        ax1.set_ylabel('Slack (%)', fontsize=11, fontweight='bold')
        ax1.set_title(f'{sheet_name}: Deadline vs Utilization Slack', fontsize=13, fontweight='bold')
        ax1.legend(fontsize=10, loc='best')
        ax1.grid(True, alpha=0.4)
        
        # Subplot 2: CPU utilization
        ax2.plot(k_factors, cpu_utilizations, marker='^', color='darkred',
                linewidth=2.5, markersize=8, label='CPU Utilization')
        ax2.axhline(y=100, color='red', linestyle='--', linewidth=2, label='100% Limit (Failure)')
        ax2.axhline(y=90, color='orange', linestyle=':', linewidth=1.5, label='90% (Warning)')
        ax2.fill_between(k_factors, 0, cpu_utilizations, alpha=0.1, color='darkred')
        ax2.set_ylabel('CPU Utilization (%)', fontsize=11, fontweight='bold')
        ax2.set_title(f'{sheet_name}: CPU Utilization Trend', fontsize=13, fontweight='bold')
        ax2.legend(fontsize=10, loc='best')
        ax2.grid(True, alpha=0.4)
        ax2.set_ylim(bottom=0)
        
        # Subplot 3: Transaction-level slack
        colors = plt.cm.tab10(range(len(slack_data)))
        for (trans_name, slack_values), color in zip(slack_data.items(), colors):
            ax3.plot(k_factors, slack_values, marker='o', label=trans_name, 
                    linewidth=2, markersize=6, color=color)
        
        ax3.axhline(y=0, color='red', linestyle='--', linewidth=2, label='Deadline (0%)')
        ax3.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10%)')
        ax3.set_xlabel('K-Factor (WCET Scaling)', fontsize=11, fontweight='bold')
        ax3.set_ylabel('Slack (%)', fontsize=11, fontweight='bold')
        ax3.set_title(f'{sheet_name}: Transaction-Level Slack', fontsize=13, fontweight='bold')
        ax3.legend(fontsize=9, loc='best', ncol=2)
        ax3.grid(True, alpha=0.4)
        
        # Save the graph
        graph_file = graphs_dir / f'{sheet_name}_detailed_analysis.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        
        print(f"✓ Saved: {sheet_name}_detailed_analysis.png")
    
    # =========================================================================
    # Graph 3: Critical points analysis - where slack becomes critical
    # =========================================================================
    print(f"\nGenerating critical points analysis...")
    
    fig, ax = plt.subplots(figsize=(14, 8))
    
    for sheet_name in wb.sheetnames:
        if sheet_name not in models:
            continue
        
        ws = wb[sheet_name]
        header = [cell.value for cell in ws[1]]
        
        k_factors = []
        min_slacks = []  # Minimum slack across all transactions per k-factor
        
        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[0])
            if k_val is None:
                continue
            k_factors.append(k_val)
            
            # Find minimum slack (excluding system slack)
            slack_values = []
            for i in range(2, len(header), 2):
                if header[i] and header[i].endswith('_slack_%'):
                    if row[i] is not None:
                        slack_val = row[i]
                        if isinstance(slack_val, str):
                            slack_val = float(slack_val.rstrip('%'))
                        slack_values.append(float(slack_val))
            
            min_slack = min(slack_values) if slack_values else 0
            min_slacks.append(min_slack)
        
        ax.plot(k_factors, min_slacks, marker='s', linewidth=2.5, markersize=8, 
               label=f'{sheet_name} (most critical transaction)')
    
    ax.axhline(y=0, color='red', linestyle='--', linewidth=2.5, label='Deadline Violation (0%)')
    ax.axhline(y=10, color='orange', linestyle=':', linewidth=2, label='Low Margin (10%)')
    ax.fill_between(ax.get_xlim(), 0, 10, alpha=0.1, color='orange', label='Warning Zone')
    ax.fill_between(ax.get_xlim(), -50, 0, alpha=0.15, color='red', label='Failure Zone')
    
    ax.set_xlabel('K-Factor (WCET Scaling)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Most Critical Transaction Slack (%)', fontsize=12, fontweight='bold')
    ax.set_title('Critical Schedulability Points: Which Model Fails First?', fontsize=14, fontweight='bold')
    ax.legend(fontsize=11, loc='best')
    ax.grid(True, alpha=0.4)
    ax.set_ylim(bottom=-20)
    
    plt.tight_layout()
    
    graph_file = graphs_dir / 'critical_points_analysis.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    
    print(f"✓ Saved: critical_points_analysis.png")
    
    wb.close()


def generate_graphs_experiment_iii(excel_file, out_dir, models):
    """
    Generate specialized graphs for Experiment III (Overhead Efficiency Comparison).
    
    Graphs show:
    - Period (X-axis) vs System Slack (Y-axis)
    - Framework comparison (RTIC vs Ada)
    - Overhead efficiency metrics
    - Critical failure points
    """
    if not excel_file.exists():
        print(f"✗ Excel file not found: {excel_file}")
        return

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip()
            if text.lower().startswith('p'):
                text = text[1:]
            text = text.rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None
    
    graphs_dir = out_dir / 'reports' / 'graphs'
    graphs_dir.mkdir(parents=True, exist_ok=True)
    
    wb = load_workbook(excel_file)
    
    print(f"\nGenerating Experiment III specialized graphs...")
    
    # =========================================================================
    # Graph 1: Period vs System Slack Comparison (All Frameworks)
    # =========================================================================
    print(f"\nGenerating: experiment_iii_period_vs_slack.png")
    
    plt.figure(figsize=(14, 8))
    
    all_model_data = {}
    for sheet_name in wb.sheetnames:
        if sheet_name not in models or sheet_name == 'experiment_ii_summary':
            continue
        
        ws = wb[sheet_name]
        
        periods = []
        system_slacks = []
        
        for row in ws.iter_rows(min_row=2, values_only=True):
            period_val = to_float(row[0])
            if period_val is None:
                continue
            periods.append(period_val)
            slack_val = to_float(row[1])  # system_slack_% is column 1
            system_slacks.append(float(slack_val) if slack_val is not None else 0)
        
        all_model_data[sheet_name] = {
            'periods': periods,
            'slacks': system_slacks
        }
        
        plt.plot(periods, system_slacks, marker='o', linewidth=2.5, 
                markersize=8, label=sheet_name)
    
    # Add reference lines
    plt.axhline(y=0, color='red', linestyle='--', linewidth=2.5, label='Deadline (0% slack)', alpha=0.7)
    plt.axhline(y=10, color='orange', linestyle=':', linewidth=2, label='Low margin (10% slack)', alpha=0.7)
    
    plt.xlabel('Period (seconds)', fontsize=13, fontweight='bold')
    plt.ylabel('System Slack (%)', fontsize=13, fontweight='bold')
    plt.title('Experiment III: Period vs System Schedulability Slack', fontsize=14, fontweight='bold')
    plt.legend(fontsize=11, loc='best')
    plt.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)
    plt.xscale('log')  # Log scale for period (shows range better)
    plt.tight_layout()
    
    graph_file = graphs_dir / 'experiment_iii_period_vs_slack.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Saved: experiment_iii_period_vs_slack.png")
    
    # =========================================================================
    # Graph 2: Framework Comparison - Overhead Efficiency
    # =========================================================================
    print(f"\nGenerating: experiment_iii_overhead_efficiency.png")
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6))
    
    # Left: RTIC models
    for model in ['rtic_independent', 'rtic_offset']:
        if model in all_model_data:
            data = all_model_data[model]
            ax1.plot(data['periods'], data['slacks'], marker='o', linewidth=2.5, 
                    markersize=8, label=model)
    
    # Right: Ada models
    for model in ['ada_independent', 'ada_offset']:
        if model in all_model_data:
            data = all_model_data[model]
            ax2.plot(data['periods'], data['slacks'], marker='s', linewidth=2.5, 
                    markersize=8, label=model)
    
    # Configure both subplots
    for ax, title, framework in [(ax1, 'RTIC Framework', 'RTIC'), (ax2, 'Ada Ravenscar Framework', 'Ada')]:
        ax.axhline(y=0, color='red', linestyle='--', linewidth=2, label='Failure Point (0%)')
        ax.fill_between(ax.get_xlim(), 0, 10, alpha=0.1, color='orange', label='Low Margin Zone')
        ax.fill_between(ax.get_xlim(), -50, 0, alpha=0.15, color='red', label='Failure Zone')
        
        ax.set_xlabel('Period (seconds)', fontsize=12, fontweight='bold')
        ax.set_ylabel('System Slack (%)', fontsize=12, fontweight='bold')
        ax.set_title(f'{framework}\nSchedulability vs Period', fontsize=12, fontweight='bold')
        ax.legend(fontsize=10, loc='best')
        ax.grid(True, alpha=0.4)
        ax.set_xscale('log')
        ax.set_ylim(bottom=-50)
    
    plt.tight_layout()
    graph_file = graphs_dir / 'experiment_iii_overhead_efficiency.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Saved: experiment_iii_overhead_efficiency.png")
    
    # =========================================================================
    # Graph 3: Critical Failure Points Analysis
    # =========================================================================
    print(f"\nGenerating: experiment_iii_critical_points.png")
    
    fig, ax = plt.subplots(figsize=(14, 8))
    
    # Find critical points (where slack crosses zero)
    critical_points = {}
    for model, data in all_model_data.items():
        periods = data['periods']
        slacks = data['slacks']
        
        # Find the period where slack is closest to zero (most critical)
        min_positive = None
        critical_period = None
        for p, s in zip(periods, slacks):
            if s >= 0 and (min_positive is None or s < min_positive):
                min_positive = s
                critical_period = p
        
        if critical_period is not None:
            critical_points[model] = critical_period
        
        ax.plot(periods, slacks, marker='o', linewidth=2.5, markersize=8, label=model)
    
    # Mark critical points
    for model, period in critical_points.items():
        ax.plot(period, 0, 'D', markersize=12, label=f'{model} (critical)')
    
    ax.axhline(y=0, color='red', linestyle='--', linewidth=2.5, label='Failure Threshold')
    ax.fill_between(ax.get_xlim(), 0, 1000, alpha=0.1, color='green', label='Safe Zone')
    ax.fill_between(ax.get_xlim(), -1000, 0, alpha=0.15, color='red', label='Failure Zone')
    
    ax.set_xlabel('Period (seconds)', fontsize=13, fontweight='bold')
    ax.set_ylabel('System Slack (%)', fontsize=13, fontweight='bold')
    ax.set_title('Experiment III: Critical Failure Points\n(Shortest Period Before Deadline Misses)', 
                fontsize=14, fontweight='bold')
    ax.legend(fontsize=10, loc='best', ncol=2)
    ax.grid(True, alpha=0.4)
    ax.set_xscale('log')
    ax.set_ylim(bottom=-20)
    
    plt.tight_layout()
    graph_file = graphs_dir / 'experiment_iii_critical_points.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Saved: experiment_iii_critical_points.png")
    
    # =========================================================================
    # Graph 4: CPU Utilization vs Period
    # =========================================================================
    print(f"\nGenerating: experiment_iii_utilization_vs_period.png")
    
    plt.figure(figsize=(14, 8))
    
    for sheet_name in wb.sheetnames:
        if sheet_name not in models or sheet_name == 'experiment_ii_summary':
            continue
        
        ws = wb[sheet_name]
        
        periods = []
        utilizations = []
        
        for row in ws.iter_rows(min_row=2, values_only=True):
            period_val = to_float(row[0])
            if period_val is None:
                continue
            periods.append(period_val)
            util_val = to_float(row[3])  # cpu_utilization_% is column 3
            utilizations.append(float(util_val) if util_val is not None else 0)
        
        plt.plot(periods, utilizations, marker='o', linewidth=2.5, 
                markersize=8, label=sheet_name)
    
    plt.axhline(y=100, color='red', linestyle='--', linewidth=2.5, label='CPU Limit (100%)', alpha=0.7)
    plt.axhline(y=90, color='orange', linestyle=':', linewidth=2, label='High Load (90%)', alpha=0.7)
    
    plt.xlabel('Period (seconds)', fontsize=13, fontweight='bold')
    plt.ylabel('CPU Utilization (%)', fontsize=13, fontweight='bold')
    plt.title('Experiment III: CPU Utilization vs Period\n(How Efficiently Each Framework Uses CPU)', 
             fontsize=14, fontweight='bold')
    plt.legend(fontsize=11, loc='best')
    plt.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)
    plt.xscale('log')
    plt.tight_layout()
    
    graph_file = graphs_dir / 'experiment_iii_utilization_vs_period.png'
    plt.savefig(graph_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Saved: experiment_iii_utilization_vs_period.png")
    
    # =========================================================================
    # Graph 5: Overhead Efficiency Ranking (Summary)
    # =========================================================================
    print(f"\nGenerating: experiment_iii_efficiency_ranking.png")
    
    fig, ax = plt.subplots(figsize=(12, 8))
    
    # Calculate efficiency metric: minimum period while maintaining positive slack
    efficiency_scores = {}
    for model, data in all_model_data.items():
        periods = data['periods']
        slacks = data['slacks']
        
        # Find smallest period where slack is still non-negative
        safe_periods = [p for p, s in zip(periods, slacks) if s >= 0]
        if safe_periods:
            min_safe_period = min(safe_periods)
            efficiency_scores[model] = min_safe_period
        else:
            efficiency_scores[model] = None
    
    # Sort by efficiency (lower period = better)
    sorted_models = sorted([(m, p) for m, p in efficiency_scores.items() if p is not None], 
                          key=lambda x: x[1])
    
    if sorted_models:
        models_list = [m for m, _ in sorted_models]
        periods_list = [p for _, p in sorted_models]
        colors = ['green' if i < 2 else 'blue' if i < 4 else 'orange' for i in range(len(models_list))]
        
        bars = ax.barh(models_list, periods_list, color=colors, alpha=0.7, edgecolor='black', linewidth=1.5)
        
        # Add value labels on bars
        for i, (bar, period) in enumerate(zip(bars, periods_list)):
            ax.text(period + 0.005, bar.get_y() + bar.get_height()/2, 
                   f'{period:.4f}s', va='center', fontsize=11, fontweight='bold')
        
        ax.set_xlabel('Minimum Safe Period (seconds)', fontsize=12, fontweight='bold')
        ax.set_title('Experiment III: Overhead Efficiency Ranking\n(Lower Period = Better Overhead Efficiency)', 
                    fontsize=13, fontweight='bold')
        ax.grid(True, alpha=0.3, axis='x')
        plt.tight_layout()
        
        graph_file = graphs_dir / 'experiment_iii_efficiency_ranking.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: experiment_iii_efficiency_ranking.png")
    
    wb.close()
    print(f"\n✓ All Experiment III graphs saved to: {graphs_dir}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Run MAST WCET scaling experiment',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run full experiment (k=1, 6, 11, 16, 21, with default step=5)
  python experiment.py

  # Run with smaller steps
  python experiment.py --max-k 25 --step 1

  # Analyze only independent models
  python experiment.py --models rtic_independent,ada_independent

  # Quick test with step=5
  python experiment.py --max-k 10

    # Run Experiment II from config
    python experiment.py --experiment-ii-config ../experiment_ii_config.json
    
    # Run Experiment III from config
    python experiment.py --experiment-iii-config ../experiment_iii_config.json
        """
    )
    
    parser.add_argument(
        '--max-k',
        type=int,
        default=30,
        help='Maximum k-factor value (default: 30)'
    )
    
    parser.add_argument(
        '--step',
        type=int,
        default=5,
        help='Step size for k-factor (default: 5)'
    )
    
    parser.add_argument(
        '--models',
        type=str,
        default=None,
        help='Comma-separated list of models (default: all 4 models)'
    )
    parser.add_argument(
        '--experiment-ii-config',
        type=str,
        default=None,
        help='Run Experiment II using the specified config JSON'
    )
    parser.add_argument(
        '--experiment-iii-config',
        type=str,
        default=None,
        help='Run Experiment III using the specified config JSON'
    )
    
    args = parser.parse_args()
    
    if args.experiment_ii_config:
        return run_experiment_ii(args.experiment_ii_config)
    
    if args.experiment_iii_config:
        return run_experiment_iii(args.experiment_iii_config)

    models = None
    if args.models:
        models = [m.strip() for m in args.models.split(',')]

    return run_experiment(
        max_k=args.max_k,
        step=args.step,
        models=models
    )


if __name__ == "__main__":
    exit(main())





