from __future__ import annotations

from pathlib import Path
from typing import Any


def _header_index(ws) -> dict[str, int]:
    """Build a map of header name -> 0-based column index from the first row."""
    header = [cell.value for cell in ws[1]]
    index: dict[str, int] = {}
    for i, value in enumerate(header):
        if isinstance(value, str) and value:
            index[value] = i
    return index


def _require_columns(header_map: dict[str, int], required: list[str], *, sheet: str) -> bool:
    missing = [name for name in required if name not in header_map]
    if missing:
        print(f"✗ Sheet '{sheet}' is missing required columns: {', '.join(missing)}")
        return False
    return True


def generate_graphs(excel_file: Path, out_dir: Path, models: list[str]) -> None:
    """Generate comprehensive graphs for Experiment I output."""
    if not excel_file.exists():
        print(f"✗ Excel file not found: {excel_file}")
        return

    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError:
        print("✗ Missing dependency: openpyxl (required for graph generation)")
        return

    try:
        from matplotlib import pyplot as plt  # type: ignore
        from matplotlib import cm  # type: ignore
    except ImportError:
        print("✗ Missing dependency: matplotlib (required for graph generation)")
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

        header_map = _header_index(ws)
        if not _require_columns(header_map, ['k_factor', 'system_slack_%'], sheet=sheet_name):
            continue

        k_idx = header_map['k_factor']
        sys_idx = header_map['system_slack_%']

        k_factors = []
        system_slacks = []

        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[k_idx])
            if k_val is None:
                continue
            k_factors.append(k_val)
            slack_val = to_float(row[sys_idx])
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

        header_map = _header_index(ws)
        if not _require_columns(header_map, ['k_factor', 'cpu_utilization_%', 'cpu_slack_%'], sheet=sheet_name):
            continue

        k_idx = header_map['k_factor']
        util_idx = header_map['cpu_utilization_%']
        cpu_slack_idx = header_map['cpu_slack_%']

        k_factors = []
        cpu_utilizations = []
        cpu_slacks = []

        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[k_idx])
            if k_val is None:
                continue
            k_factors.append(k_val)

            util_val = to_float(row[util_idx])
            slack_val = to_float(row[cpu_slack_idx])

            cpu_utilizations.append(float(util_val) if util_val is not None else 0)
            cpu_slacks.append(float(slack_val) if slack_val is not None else 0)

        ax_util.plot(k_factors, cpu_utilizations, marker='o', label=sheet_name,
                    linewidth=2.5, markersize=8)

        ax_cpu_slack.plot(k_factors, cpu_slacks, marker='s', label=sheet_name,
                         linewidth=2.5, markersize=8)

    ax_util.axhline(y=100, color='red', linestyle='--', linewidth=2, label='100% Utilization (Failure)')
    ax_util.axhline(y=90, color='orange', linestyle=':', linewidth=1.5, label='90% (Warning)')
    ax_util.set_xlabel('K-Factor (WCET Scaling)', fontsize=11, fontweight='bold')
    ax_util.set_ylabel('CPU Utilization (%)', fontsize=11, fontweight='bold')
    ax_util.set_title('CPU Utilization Comparison', fontsize=12, fontweight='bold')
    ax_util.legend(fontsize=10, loc='best')
    ax_util.grid(True, alpha=0.4)
    ax_util.set_ylim(bottom=0)

    ax_cpu_slack.axhline(y=0, color='red', linestyle='--', linewidth=2, label='CPU Limit (0%)')
    ax_cpu_slack.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10%)')
    ax_cpu_slack.set_xlabel('K-Factor (WCET Scaling)', fontsize=11, fontweight='bold')
    ax_cpu_slack.set_ylabel('CPU Slack (%)', fontsize=11, fontweight='bold')
    ax_cpu_slack.set_title('CPU Slack Comparison (Margin before 100%)', fontsize=12, fontweight='bold')
    ax_cpu_slack.legend(fontsize=10, loc='best')
    ax_cpu_slack.grid(True, alpha=0.4)

    plt.tight_layout()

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
        header: list[Any] = [cell.value for cell in ws[1]]

        header_map = _header_index(ws)
        if not _require_columns(
            header_map,
            ['k_factor', 'system_slack_%', 'cpu_slack_%', 'cpu_utilization_%'],
            sheet=sheet_name,
        ):
            continue

        k_idx = header_map['k_factor']
        sys_idx = header_map['system_slack_%']
        cpu_slack_idx = header_map['cpu_slack_%']
        util_idx = header_map['cpu_utilization_%']

        slack_cols: list[tuple[str, int]] = []
        for i, cell_val in enumerate(header):
            if isinstance(cell_val, str) and cell_val.endswith('_slack_%'):
                slack_cols.append((cell_val.replace('_slack_%', ''), i))

        k_factors: list[float] = []
        system_slacks: list[float] = []
        cpu_slacks: list[float] = []
        cpu_utilizations: list[float] = []
        slack_data: dict[str, list[float]] = {}

        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[k_idx])
            if k_val is None:
                continue
            k_factors.append(k_val)

            system_slack_val = to_float(row[sys_idx])
            cpu_slack_val = to_float(row[cpu_slack_idx])
            util_val = to_float(row[util_idx])

            system_slacks.append(float(system_slack_val) if system_slack_val is not None else 0)
            cpu_slacks.append(float(cpu_slack_val) if cpu_slack_val is not None else 0)
            cpu_utilizations.append(float(util_val) if util_val is not None else 0)

            for trans_name, idx in slack_cols:
                if trans_name not in slack_data:
                    slack_data[trans_name] = []

                slack_val_any: Any = row[idx]
                if isinstance(slack_val_any, str):
                    slack_val_any = float(slack_val_any.rstrip('%'))
                slack_data[trans_name].append(float(slack_val_any) if slack_val_any is not None else 0.0)

        fig = plt.figure(figsize=(16, 12))
        gs = fig.add_gridspec(3, 1, hspace=0.3)
        ax1 = fig.add_subplot(gs[0])
        ax2 = fig.add_subplot(gs[1])
        ax3 = fig.add_subplot(gs[2])

        ax1.plot(k_factors, system_slacks, marker='o', color='navy',
                linewidth=2.5, markersize=8, label='System Slack (Deadline-based)')
        ax1.plot(k_factors, cpu_slacks, marker='s', color='darkgreen',
                linewidth=2.5, markersize=8, label='CPU Slack (Utilization-based)')
        ax1.axhline(y=0, color='red', linestyle='--', linewidth=2, label='Failure (0%)')
        ax1.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10%)')
        ax1.fill_between(k_factors, 0, system_slacks, alpha=0.1, color='navy')  # type: ignore[arg-type]
        ax1.fill_between(k_factors, 0, cpu_slacks, alpha=0.1, color='darkgreen')  # type: ignore[arg-type]
        ax1.set_ylabel('Slack (%)', fontsize=11, fontweight='bold')
        ax1.set_title(f'{sheet_name}: Deadline vs Utilization Slack', fontsize=13, fontweight='bold')
        ax1.legend(fontsize=10, loc='best')
        ax1.grid(True, alpha=0.4)

        ax2.plot(k_factors, cpu_utilizations, marker='^', color='darkred',
                linewidth=2.5, markersize=8, label='CPU Utilization')
        ax2.axhline(y=100, color='red', linestyle='--', linewidth=2, label='100% Limit (Failure)')
        ax2.axhline(y=90, color='orange', linestyle=':', linewidth=1.5, label='90% (Warning)')
        ax2.fill_between(k_factors, 0, cpu_utilizations, alpha=0.1, color='darkred')  # type: ignore[arg-type]
        ax2.set_ylabel('CPU Utilization (%)', fontsize=11, fontweight='bold')
        ax2.set_title(f'{sheet_name}: CPU Utilization Trend', fontsize=13, fontweight='bold')
        ax2.legend(fontsize=10, loc='best')
        ax2.grid(True, alpha=0.4)
        ax2.set_ylim(bottom=0)

        cmap = cm.get_cmap('tab10')
        colors = [cmap(i) for i in range(len(slack_data))]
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
        header: list[Any] = [cell.value for cell in ws[1]]

        header_map = _header_index(ws)
        if 'k_factor' not in header_map:
            print(f"✗ Sheet '{sheet_name}' is missing required column: k_factor")
            continue
        k_idx = header_map['k_factor']

        slack_col_indices: list[int] = [
            i for i, cell_val in enumerate(header)
            if isinstance(cell_val, str) and cell_val.endswith('_slack_%')
        ]

        k_factors = []
        min_slacks = []

        for row in ws.iter_rows(min_row=2, values_only=True):
            k_val = to_float(row[k_idx])
            if k_val is None:
                continue
            k_factors.append(k_val)

            slack_values = []
            for idx in slack_col_indices:
                if row[idx] is not None:
                    slack_val_any: Any = row[idx]
                    if isinstance(slack_val_any, str):
                        slack_val_any = float(slack_val_any.rstrip('%'))
                    slack_values.append(float(slack_val_any))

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


def generate_graphs_experiment_iii(excel_file: Path, out_dir: Path, models: list[str]) -> None:
    """Generate specialized graphs for Experiment III."""
    if not excel_file.exists():
        print(f"✗ Excel file not found: {excel_file}")
        return

    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError:
        print("✗ Missing dependency: openpyxl (required for graph generation)")
        return

    try:
        from matplotlib import pyplot as plt  # type: ignore
    except ImportError:
        print("✗ Missing dependency: matplotlib (required for graph generation)")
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

        header_map = _header_index(ws)
        if not _require_columns(header_map, ['period_s', 'system_slack_%'], sheet=sheet_name):
            continue
        period_idx = header_map['period_s']
        sys_idx = header_map['system_slack_%']

        periods = []
        system_slacks = []

        for row in ws.iter_rows(min_row=2, values_only=True):
            period_val = to_float(row[period_idx])
            if period_val is None:
                continue
            periods.append(period_val)
            slack_val = to_float(row[sys_idx])
            system_slacks.append(float(slack_val) if slack_val is not None else 0)

        all_model_data[sheet_name] = {
            'periods': periods,
            'slacks': system_slacks
        }

        plt.plot(periods, system_slacks, marker='o', linewidth=2.5,
                markersize=8, label=sheet_name)

    plt.axhline(y=0, color='red', linestyle='--', linewidth=2.5, label='Deadline (0% slack)', alpha=0.7)
    plt.axhline(y=10, color='orange', linestyle=':', linewidth=2, label='Low margin (10% slack)', alpha=0.7)

    plt.xlabel('Period (seconds)', fontsize=13, fontweight='bold')
    plt.ylabel('System Slack (%)', fontsize=13, fontweight='bold')
    plt.title('Experiment III: Period vs System Schedulability Slack', fontsize=14, fontweight='bold')
    plt.legend(fontsize=11, loc='best')
    plt.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)
    plt.xscale('log')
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

    for model in ['rtic_independent', 'rtic_offset']:
        if model in all_model_data:
            data = all_model_data[model]
            ax1.plot(data['periods'], data['slacks'], marker='o', linewidth=2.5,
                    markersize=8, label=model)

    for model in ['ada_independent', 'ada_offset']:
        if model in all_model_data:
            data = all_model_data[model]
            ax2.plot(data['periods'], data['slacks'], marker='s', linewidth=2.5,
                    markersize=8, label=model)

    for ax, framework in [(ax1, 'RTIC'), (ax2, 'Ada')]:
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

    critical_points = {}
    for model, data in all_model_data.items():
        periods = data['periods']
        slacks = data['slacks']

        min_positive = None
        critical_period = None
        for p, s in zip(periods, slacks):
            if s >= 0 and (min_positive is None or s < min_positive):
                min_positive = s
                critical_period = p

        if critical_period is not None:
            critical_points[model] = critical_period

        ax.plot(periods, slacks, marker='o', linewidth=2.5, markersize=8, label=model)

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

        header_map = _header_index(ws)
        if not _require_columns(header_map, ['period_s', 'cpu_utilization_%'], sheet=sheet_name):
            continue
        period_idx = header_map['period_s']
        util_idx = header_map['cpu_utilization_%']

        periods = []
        utilizations = []

        for row in ws.iter_rows(min_row=2, values_only=True):
            period_val = to_float(row[period_idx])
            if period_val is None:
                continue
            periods.append(period_val)
            util_val = to_float(row[util_idx])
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

    efficiency_scores = {}
    for model, data in all_model_data.items():
        periods = data['periods']
        slacks = data['slacks']

        safe_periods = [p for p, s in zip(periods, slacks) if s >= 0]
        if safe_periods:
            efficiency_scores[model] = min(safe_periods)
        else:
            efficiency_scores[model] = None

    sorted_models = sorted(
        [(m, p) for m, p in efficiency_scores.items() if p is not None],
        key=lambda x: x[1],
    )

    if sorted_models:
        models_list = [m for m, _ in sorted_models]
        periods_list = [p for _, p in sorted_models]
        colors = ['green' if i < 2 else 'blue' if i < 4 else 'orange' for i in range(len(models_list))]

        bars = ax.barh(models_list, periods_list, color=colors, alpha=0.7, edgecolor='black', linewidth=1.5)

        for bar, period in zip(bars, periods_list):
            ax.text(
                period + 0.005,
                bar.get_y() + bar.get_height() / 2,
                f'{period:.4f}s',
                va='center',
                fontsize=11,
                fontweight='bold',
            )

        ax.set_xlabel('Minimum Safe Period (seconds)', fontsize=12, fontweight='bold')
        ax.set_title(
            'Experiment III: Overhead Efficiency Ranking\n(Lower Period = Better Overhead Efficiency)',
            fontsize=13,
            fontweight='bold',
        )
        ax.grid(True, alpha=0.3, axis='x')
        plt.tight_layout()

        graph_file = graphs_dir / 'experiment_iii_efficiency_ranking.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: experiment_iii_efficiency_ranking.png")

    wb.close()
    print(f"\n✓ All Experiment III graphs saved to: {graphs_dir}")
