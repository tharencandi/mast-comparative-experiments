#!/usr/bin/env python3
"""
Generate Excel file with MAST analysis results. 
Should be run after execute_mast_analysis.sh or experiment.py

Generates a single Excel file with transaction timing analysis.
Can process both standard analysis files and experiment results.

For experiments, organizes data by model type (ada_independent, rtic_independent, etc.)
with k-factors as rows.

For standard analysis, creates one sheet per model.
"""

import re
import argparse
from pathlib import Path
from datetime import datetime, timezone
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

PROJECT_DIR = Path(__file__).resolve().parent.parent
MAST_OUTPUT = PROJECT_DIR / "out"
MODELS_DIR = PROJECT_DIR / "models"

# Deadlines for each transaction (in seconds) - FROM THE PAPER
# Independent model (Figures 14): Individual transactions, tight deadlines
# Offset model (Figures 15-16): Chained transactions with precedence constraints, relaxed deadlines
DEADLINES = {
    'rp_transaction': 0.5,              # Fig 14: Independent RP
    'rp_transaction_standalone': 0.5,   # Fig 14: Independent RP (same)
    'ocp_transaction': 0.8,             # Independent OCP (separate transaction)
    'alr_transaction': 1.0,             # Independent ALR (separate transaction)
    'interrupt_transaction': 0.01,      # External interrupt
    'regular_on_call_chain': 2.3,       # Fig 15: End-to-end chain deadline (RP + OCP)
    'regular_alr_chain': 3.5,           # Fig 16: End-to-end chain deadline (RP + ALR)
}

WCET_OP_NAMES = {
    'rtic': {
        'rp': 'regular_producer_small_whetstone',
        'ocp': 'on_call_producer_small_whetstone',
        'alr': 'activation_log_reader_small_whetstone',
    },
    'ada': {
        'rp': 'rp_small_whetstone',
        'ocp': 'ocp_small_whetstone',
        'alr': 'alr_small_whetstone',
    }
}


WCET_TASK_ALIASES = {
    'regular_producer': [
        'regular_producer_small_whetstone',
        'rp_small_whetstone',
        'regular_producer',
        'rp',
    ],
    'on_call_producer': [
        'on_call_producer_small_whetstone',
        'ocp_small_whetstone',
        'on_call_producer',
        'ocp',
    ],
    'activation_log_reader': [
        'activation_log_reader_small_whetstone',
        'alr_small_whetstone',
        'activation_log_reader',
        'alr',
    ],
}


def normalize_transaction_names_for_model(model_type: str | None, transactions: list[dict]) -> None:
    """Normalize equivalent transaction names for clearer cross-framework comparison.

    In Ada models, `interrupt_transaction` corresponds to RTIC's
    `ees_transaction`. Export it under `ees_transaction` so Excel sheet
    headers and downstream comparisons use a consistent label.
    """
    if not model_type or not model_type.startswith('ada_'):
        return
    for trans in transactions:
        if trans.get('transaction') == 'interrupt_transaction':
            trans['transaction'] = 'ees_transaction'


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_run_metadata(out_dir: Path) -> dict:
    """Load metadata.json written by experiment runners (if present)."""
    path = out_dir / 'metadata.json'
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def add_metadata_sheet(wb: Workbook, *, out_dir: Path, args: argparse.Namespace, config_data=None) -> None:
    """Add a 'metadata' sheet to the workbook for reproducibility."""
    ws = wb.create_sheet(title='metadata', index=0)

    run_meta = load_run_metadata(out_dir)

    def excel_safe(value):
        """Convert arbitrary Python objects into something openpyxl can store."""
        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        # openpyxl supports datetime/date types too, but keep it simple.
        try:
            return json.dumps(value, sort_keys=True)
        except TypeError:
            return str(value)

    rows = [
        ("generated_at_utc", _utc_now_iso()),
        ("out_dir", str(out_dir)),
        ("mode", "experiment" if args.experiment else "standard"),
        ("experiment_type", args.experiment_type),
        ("output_filename", args.output),
        ("config_path", args.config),
    ]

    # Include runner-provided metadata (git commit, mast version, flags, etc.)
    for k in sorted(run_meta.keys()):
        if k in {"generated_at_utc"}:
            continue
        rows.append((f"run.{k}", run_meta.get(k)))

    # Include config content (small) if available
    if isinstance(config_data, dict) and config_data:
        rows.append(("config.name", config_data.get('name')))
        rows.append(("config.output", config_data.get('output')))

    ws.append(["key", "value"])
    ws["A1"].font = Font(bold=True)
    ws["B1"].font = Font(bold=True)

    for key, value in rows:
        ws.append([key, excel_safe(value)])

    ws.column_dimensions['A'].width = 34
    ws.column_dimensions['B'].width = 80


def add_failure_summary_sheet(wb: Workbook, results_by_model: dict, *, experiment_type: str | None) -> None:
    """Add a 'failure_summary' sheet.

    For each model sheet, identifies the first sweep point where any transaction/event slack < 0,
    and reports the most critical transaction/event at that point.
    """
    if not results_by_model:
        return

    ws = wb.create_sheet(title='failure_summary', index=0)

    ws.append([
        'model',
        'sweep',
        'first_failure_point',
        'critical_transaction',
        'critical_event',
        'slack',
        'r_max',
        'blocking',
        'cpu_utilization',
        'system_slack',
    ])

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', wrap_text=True)

    def sweep_label(value):
        # value can be float (k) or string (rX, p0.0100)
        return value

    for model_type, results_list in results_by_model.items():
        first_fail = None
        for point in results_list:
            # pick the most critical transaction/event at this sweep point
            critical = None
            for t in point.get('transactions', []):
                s = t.get('slack')
                if s is None:
                    continue
                if critical is None or s < critical.get('slack', 0):
                    critical = t

            if critical and critical.get('slack') is not None and critical['slack'] < 0:
                first_fail = (point, critical)
                break

        if first_fail is None:
            ws.append([model_type, experiment_type, None, None, None, None, None, None, None, None])
            continue

        point, critical = first_fail
        ws.append([
            model_type,
            experiment_type,
            sweep_label(point.get('k')),
            critical.get('transaction'),
            critical.get('event'),
            critical.get('slack'),
            critical.get('r_max'),
            critical.get('blocking'),
            point.get('cpu_utilization'),
            point.get('system_slack'),
        ])

    # widths
    ws.column_dimensions['A'].width = 22
    ws.column_dimensions['B'].width = 10
    ws.column_dimensions['C'].width = 18
    ws.column_dimensions['D'].width = 24
    ws.column_dimensions['E'].width = 22
    ws.column_dimensions['F'].width = 10
    ws.column_dimensions['G'].width = 12
    ws.column_dimensions['H'].width = 12
    ws.column_dimensions['I'].width = 16
    ws.column_dimensions['J'].width = 14


def _min_transaction_slack(point: dict) -> tuple[float | None, str | None, str | None, float | None, float | None]:
    """Return (min_slack, transaction, event, r_max, blocking) for a sweep point."""
    best = None
    for t in point.get('transactions', []):
        s = t.get('slack')
        if s is None:
            continue
        if best is None or s < best[0]:
            best = (s, t.get('transaction'), t.get('event'), t.get('r_max'), t.get('blocking'))
    return best if best is not None else (None, None, None, None, None)


def _first_failure_point(results_list: list[dict]) -> tuple[dict | None, dict | None]:
    """Return (point, critical_transaction_dict) for first failing point (min slack < 0)."""
    for point in results_list:
        critical = None
        for t in point.get('transactions', []):
            s = t.get('slack')
            if s is None:
                continue
            if critical is None or s < critical.get('slack', 0):
                critical = t
        if critical and critical.get('slack') is not None and critical['slack'] < 0:
            return point, critical
    return None, None


def _max_transaction_rmax(point: dict) -> tuple[float | None, str | None, str | None]:
    """Return (max_rmax, transaction, event) for a sweep point."""
    best = None
    for t in point.get('transactions', []):
        r = t.get('r_max')
        if r is None:
            continue
        if best is None or r > best[0]:
            best = (r, t.get('transaction'), t.get('event'))
    return best if best is not None else (None, None, None)


def _safe_cpu_util_before_failure(results_list: list[dict]) -> tuple[float | None, float | None, dict | None, dict | None]:
    """Return (max_safe_util, util_at_first_fail, fail_point, critical_trans)."""
    max_safe_util = None
    fail_point, critical = _first_failure_point(results_list)

    for point in results_list:
        crit = _min_transaction_slack(point)[0]
        util = point.get('cpu_utilization')
        if util is None:
            continue
        if crit is not None and crit >= 0:
            max_safe_util = util if max_safe_util is None else max(max_safe_util, util)
        else:
            break

    util_at_fail = fail_point.get('cpu_utilization') if fail_point else None
    return max_safe_util, util_at_fail, fail_point, critical


def _linear_regression_slope(xs: list[float], ys: list[float]) -> float | None:
    """Simple least-squares slope m for y = m*x + b."""
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    n = float(len(xs))
    sx = sum(xs)
    sy = sum(ys)
    sxx = sum(x * x for x in xs)
    sxy = sum(x * y for x, y in zip(xs, ys))
    denom = n * sxx - sx * sx
    if denom == 0:
        return None
    return (n * sxy - sx * sy) / denom


def add_pairwise_comparison_sheets(wb: Workbook, results_by_model: dict, *, experiment_type: str | None) -> None:
    """Add paired Ada vs RTIC sheets (independent + offset) with deltas.

    Sheets:
      - compare_independent
      - compare_offset
    """
    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    def add_pair(sheet_name: str, rtic_key: str, ada_key: str) -> None:
        rtic_list = results_by_model.get(rtic_key)
        ada_list = results_by_model.get(ada_key)
        if not rtic_list or not ada_list:
            return

        # Map by k_sort for robust alignment
        rtic_map = {r.get('k_sort', r.get('k')): r for r in rtic_list}
        ada_map = {r.get('k_sort', r.get('k')): r for r in ada_list}
        keys = sorted(set(rtic_map.keys()) & set(ada_map.keys()))

        ws = wb.create_sheet(title=sheet_name[:31], index=0)

        sweep_col = 'sweep'
        if experiment_type and experiment_type.lower() in ['iii', '3']:
            sweep_col = 'period_s'
        elif experiment_type and experiment_type.lower() in ['ii', '2']:
            sweep_col = 'round'
        else:
            sweep_col = 'k_factor'

        ws.append([
            sweep_col,
            'system_slack_ada', 'system_slack_rtic', 'delta_system_slack',
            'cpu_slack_ada', 'cpu_slack_rtic', 'delta_cpu_slack',
            'cpu_util_ada', 'cpu_util_rtic', 'delta_cpu_util',
            'min_trans_slack_ada', 'min_trans_slack_rtic', 'delta_min_trans_slack',
            'critical_trans_ada', 'critical_event_ada',
            'critical_trans_rtic', 'critical_event_rtic',
        ])

        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', wrap_text=True)

        for k in keys:
            r_rtic = rtic_map[k]
            r_ada = ada_map[k]

            # display label
            sweep_val = r_rtic.get('k')
            if experiment_type and experiment_type.lower() in ['iii', '3']:
                sweep_val = k  # numeric period

            ada_min_s, ada_t, ada_e, _, _ = _min_transaction_slack(r_ada)
            rtic_min_s, rtic_t, rtic_e, _, _ = _min_transaction_slack(r_rtic)

            ws.append([
                sweep_val,
                r_ada.get('system_slack'), r_rtic.get('system_slack'),
                (r_rtic.get('system_slack') - r_ada.get('system_slack')) if (r_rtic.get('system_slack') is not None and r_ada.get('system_slack') is not None) else None,
                r_ada.get('cpu_slack'), r_rtic.get('cpu_slack'),
                (r_rtic.get('cpu_slack') - r_ada.get('cpu_slack')) if (r_rtic.get('cpu_slack') is not None and r_ada.get('cpu_slack') is not None) else None,
                r_ada.get('cpu_utilization'), r_rtic.get('cpu_utilization'),
                (r_rtic.get('cpu_utilization') - r_ada.get('cpu_utilization')) if (r_rtic.get('cpu_utilization') is not None and r_ada.get('cpu_utilization') is not None) else None,
                ada_min_s, rtic_min_s,
                (rtic_min_s - ada_min_s) if (rtic_min_s is not None and ada_min_s is not None) else None,
                ada_t, ada_e,
                rtic_t, rtic_e,
            ])

        ws.freeze_panes = 'A2'
        # reasonable widths
        for col, width in [('A', 14), ('B', 16), ('C', 16), ('D', 18), ('E', 12), ('F', 12), ('G', 14), ('H', 12), ('I', 12), ('J', 14)]:
            ws.column_dimensions[col].width = width

    for kind, rtic_key, ada_key in pairs:
        add_pair(f'compare_{kind}', rtic_key, ada_key)


def add_experiment_i_response_tables(wb: Workbook, results_by_model: dict) -> None:
    """Add Experiment I response-time tables (RTIC vs Ada) for independent/offset."""
    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    for kind, rtic_key, ada_key in pairs:
        rtic_list = results_by_model.get(rtic_key)
        ada_list = results_by_model.get(ada_key)
        if not rtic_list or not ada_list:
            continue

        rtic_map = {r.get('k_sort', r.get('k')): r for r in rtic_list}
        ada_map = {r.get('k_sort', r.get('k')): r for r in ada_list}
        keys = sorted(set(rtic_map.keys()) & set(ada_map.keys()))
        if not keys:
            continue

        ws = wb.create_sheet(title=f'exp_i_rmax_{kind}'[:31], index=0)
        ws.append(['Workload (k)', 'RTIC Response Time (s)', 'Ada Response Time (s)', 'Delta (%)'])
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', wrap_text=True)

        for k in keys:
            rtic_point = rtic_map[k]
            ada_point = ada_map[k]

            rtic_rmax, _, _ = _max_transaction_rmax(rtic_point)
            ada_rmax, _, _ = _max_transaction_rmax(ada_point)
            delta_pct = None
            if rtic_rmax is not None and ada_rmax not in (None, 0):
                delta_pct = ((rtic_rmax - ada_rmax) / ada_rmax) * 100.0

            ws.append([rtic_point.get('k'), rtic_rmax, ada_rmax, delta_pct])

        ws.freeze_panes = 'A2'
        ws.column_dimensions['A'].width = 14
        ws.column_dimensions['B'].width = 24
        ws.column_dimensions['C'].width = 24
        ws.column_dimensions['D'].width = 12


def add_experiment_ii_breaking_snapshot_sheet(wb: Workbook, results_by_model: dict) -> None:
    """Add Experiment II breaking-point snapshot including lateness at first miss."""
    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    ws = wb.create_sheet(title='exp_ii_breaking_snapshot', index=0)
    ws.append([
        'pair',
        'framework',
        'breaking_round',
        'max_safe_cpu_util_%',
        'cpu_util_at_first_miss_%',
        'critical_transaction',
        'critical_event',
        'r_max_s',
        'deadline_s',
        'lateness_s',
    ])

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', wrap_text=True)

    for kind, rtic_key, ada_key in pairs:
        for framework, model_key in [('rtic', rtic_key), ('ada', ada_key)]:
            results_list = results_by_model.get(model_key) or []
            if not results_list:
                continue

            max_safe_util, util_at_fail, fail_point, critical = _safe_cpu_util_before_failure(results_list)
            trans = critical.get('transaction') if critical else None
            deadline = DEADLINES.get(trans) if trans else None
            r_max = critical.get('r_max') if critical else None

            lateness = None
            if r_max is not None and deadline is not None:
                lateness = max(0.0, float(r_max) - float(deadline))

            ws.append([
                kind,
                framework,
                fail_point.get('k') if fail_point else None,
                max_safe_util,
                util_at_fail,
                trans,
                critical.get('event') if critical else None,
                r_max,
                deadline,
                lateness,
            ])

    ws.freeze_panes = 'A2'
    for col, width in [('A', 12), ('B', 12), ('C', 14), ('D', 20), ('E', 22), ('F', 22), ('G', 22), ('H', 12), ('I', 12), ('J', 12)]:
        ws.column_dimensions[col].width = width


def add_experiment_iii_overhead_summary_sheet(wb: Workbook, results_by_model: dict) -> None:
    """Add Experiment III summary with critical frequency and slack-vs-frequency slope."""
    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    ws = wb.create_sheet(title='exp_iii_overhead_summary', index=0)
    ws.append([
        'pair',
        'framework',
        'critical_frequency_hz',
        'first_fail_period_s',
        'slack_slope_pct_per_hz',
    ])

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', wrap_text=True)

    for kind, rtic_key, ada_key in pairs:
        for framework, model_key in [('rtic', rtic_key), ('ada', ada_key)]:
            results_list = results_by_model.get(model_key) or []
            if not results_list:
                continue

            # critical frequency = max safe frequency (safe means min transaction slack >= 0)
            safe_freqs = []
            freqs = []
            slacks = []
            first_fail_period = None
            for point in results_list:
                period = point.get('k_sort')
                if period in (None, 0):
                    continue
                freq = 1.0 / float(period)
                min_slack, _, _, _, _ = _min_transaction_slack(point)
                if min_slack is None:
                    continue
                freqs.append(freq)
                slacks.append(float(min_slack))
                if min_slack >= 0:
                    safe_freqs.append(freq)
                elif first_fail_period is None:
                    first_fail_period = period

            critical_freq = max(safe_freqs) if safe_freqs else None
            slope = _linear_regression_slope(freqs, slacks)

            ws.append([
                kind,
                framework,
                critical_freq,
                first_fail_period,
                slope,
            ])

    ws.freeze_panes = 'A2'
    ws.column_dimensions['A'].width = 12
    ws.column_dimensions['B'].width = 12
    ws.column_dimensions['C'].width = 20
    ws.column_dimensions['D'].width = 20
    ws.column_dimensions['E'].width = 24


def add_comparison_summary_sheet(wb: Workbook, results_by_model: dict, *, experiment_type: str | None) -> None:
    """Add a compact comparison_summary sheet with threshold metrics."""
    ws = wb.create_sheet(title='comparison_summary', index=0)

    ws.append([
        'pair',
        'metric',
        'rtic_value',
        'ada_value',
        'delta_rtic_minus_ada',
        'ratio_rtic_over_ada',
        'rtic_failure_point',
        'ada_failure_point',
        'rtic_critical_transaction',
        'ada_critical_transaction',
    ])

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', wrap_text=True)

    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    def threshold_value(results_list: list[dict]) -> float | None:
        if not results_list:
            return None

        safe: list[float] = []
        for r in results_list:
            k_sort = r.get('k_sort')
            min_slack = _min_transaction_slack(r)[0]
            if k_sort is None or min_slack is None:
                continue
            if min_slack >= 0:
                safe.append(float(k_sort))

        # Determine "safe limit" based on experiment type.
        if experiment_type and experiment_type.lower() in ['iii', '3']:
            # Smaller period is harder; choose minimum safe period.
            return min(safe) if safe else None
        else:
            # Larger k is harder; choose maximum safe k.
            return max(safe) if safe else None

    for kind, rtic_key, ada_key in pairs:
        rtic_list = results_by_model.get(rtic_key) or []
        ada_list = results_by_model.get(ada_key) or []
        if not rtic_list or not ada_list:
            continue

        rtic_thr = threshold_value(rtic_list)
        ada_thr = threshold_value(ada_list)

        rtic_fail_point, rtic_crit = _first_failure_point(rtic_list)
        ada_fail_point, ada_crit = _first_failure_point(ada_list)

        ratio = (rtic_thr / ada_thr) if (rtic_thr is not None and ada_thr not in (None, 0)) else None
        delta = (rtic_thr - ada_thr) if (rtic_thr is not None and ada_thr is not None) else None

        metric = 'max_safe_k' if not (experiment_type and experiment_type.lower() in ['iii', '3']) else 'min_safe_period_s'
        ws.append([
            kind,
            metric,
            rtic_thr,
            ada_thr,
            delta,
            ratio,
            rtic_fail_point.get('k') if rtic_fail_point else None,
            ada_fail_point.get('k') if ada_fail_point else None,
            rtic_crit.get('transaction') if rtic_crit else None,
            ada_crit.get('transaction') if ada_crit else None,
        ])

    ws.freeze_panes = 'A2'
    ws.column_dimensions['A'].width = 14
    ws.column_dimensions['B'].width = 18
    ws.column_dimensions['C'].width = 14
    ws.column_dimensions['D'].width = 14
    ws.column_dimensions['E'].width = 18
    ws.column_dimensions['F'].width = 16


def parse_wcet_from_model(model_path, op_name):
    """Extract WCET value for a specific operation from a MAST model file."""
    try:
        content = model_path.read_text()
    except FileNotFoundError:
        return None

    # More precise pattern: match Operation block with specific operation name
    # and extract WCET without crossing operation boundaries
    pattern = (
        r"Operation\s*\(\s*Type[^)]*Name\s*=>\s*" + re.escape(op_name) +
        r"\s*,\s*Worst_Case_Execution_Time\s*=>\s*([\d.E+\-]+)"
    )
    match = re.search(pattern, content, re.DOTALL)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def infer_model_and_run_from_analysis_path(filepath: Path):
    """Infer model type and run identifier from an analysis file path."""
    run_name = filepath.stem.replace('_analysis', '')
    parent_name = filepath.parent.name

    # New structure: .../<model_type>/<run>_analysis.txt
    if parent_name not in {'out', 'reports', 'experiments'}:
        return parent_name, run_name

    # Old structure fallback: <model_type>_<run>_analysis.txt
    m = re.match(r'^(?P<model>.+)_(?P<run>k[\d.]+|r\d+|p[\d_]+|base)$', run_name)
    if m:
        return m.group('model'), m.group('run')

    return None, run_name


def resolve_model_file(model_type: str | None, run_name: str) -> Path | None:
    """Resolve corresponding .txt model file for a given analysis output."""
    if not model_type:
        return None

    candidates = [
        MODELS_DIR / model_type / f"{run_name}.txt",
    ]

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def make_unique_sheet_title(base_title: str, used_titles: set[str]) -> str:
    """Create a unique Excel-safe sheet title (<=31 chars)."""
    base = (base_title or 'sheet')[:31]
    if base not in used_titles:
        used_titles.add(base)
        return base

    i = 1
    while True:
        suffix = f"_{i}"
        candidate = f"{base[:31 - len(suffix)]}{suffix}"
        if candidate not in used_titles:
            used_titles.add(candidate)
            return candidate
        i += 1


def extract_task_wcet_rows(model_file: Path | None):
    """Extract key task WCETs from model file for summary table."""
    if model_file is None:
        return []

    rows = []
    for task_name, aliases in WCET_TASK_ALIASES.items():
        wcet = None
        for op_name in aliases:
            wcet = parse_wcet_from_model(model_file, op_name)
            if wcet is not None:
                break
        rows.append((task_name, wcet))
    return rows


def pretty_model_label(model_type: str | None, run_name: str):
    if model_type:
        if run_name == 'base':
            return model_type
        return f"{model_type}_{run_name}"
    return run_name


def parse_mast_output(filepath):
    """Parse MAST analysis output file and extract metrics.
    
    Extracts schedulability analysis results from MAST offset_based analysis.
    Includes slack analysis when -slack flag is used.
    
    MAST Output Format:
    - Real_Time_Situation header with model metadata and overall slack
    - Transaction blocks with Name and Results
    - Each Result has: Event_Name, Worst_Blocking_Time, 
      Worst_Global_Response_Times, Best_Global_Response_Times, Jitters, and Slack
    """
    
    with open(filepath, 'r') as f:
        content = f.read()
    
    results = {
        'transactions': [],
        'system_slack': None,           # Real_Time_Situation slack (deadline-based)
        'cpu_slack': None,              # Processing_Resource slack (utilization-based)
        'cpu_utilization': None         # Actual CPU utilization percentage
    }
    
    # =========================================================================
    # SYSTEM-LEVEL SLACK (Real_Time_Situation block)
    # =========================================================================
    # Extract overall system slack from Real_Time_Situation block
    # This is the deadline-based slack - margin before any transaction misses deadline
    rts_pattern = r'Real_Time_Situation\s*\((.*?)\);'
    rts_match = re.search(rts_pattern, content, re.DOTALL)
    if rts_match:
        rts_block = rts_match.group(1)
        # Look for slack value in Results
        slack_match = re.search(r'Results\s*=>\s*\(\((.*?)\)\)', rts_block, re.DOTALL)
        if slack_match:
            slack_section = slack_match.group(1)
            slack_val_match = re.search(r'Value\s*=>\s*(>=)?([\d.E+\-]+)', slack_section)
            if slack_val_match:
                has_gte = slack_val_match.group(1)
                slack_value = float(slack_val_match.group(2))
                # If has >= prefix, it means value is at least this much, use as-is
                results['system_slack'] = slack_value
    
    # =========================================================================
    # CPU UTILIZATION METRICS (Processing_Resource block)
    # =========================================================================
    # Extract CPU slack and utilization from Processing_Resource block
    # CPU Slack: margin before CPU reaches 100% utilization (utilization-based)
    # CPU Utilization: actual percentage of CPU being used
    proc_pattern = r'Processing_Resource\s*\(\s*Name\s*=>\s*cpu,(.*?)\);'
    proc_match = re.search(proc_pattern, content, re.DOTALL)
    if proc_match:
        proc_block = proc_match.group(1)
        # Look for Results block in processing resource
        results_match = re.search(r'Results\s*=>\s*\(\((.*?)\)\)', proc_block, re.DOTALL)
        if results_match:
            results_section = results_match.group(1)
            # Extract CPU Slack value
            slack_val_match = re.search(r'Type\s*=>\s*Slack,\s*Value\s*=>\s*(>=)?([\d.E+\-]+)', results_section)
            if slack_val_match:
                slack_value = float(slack_val_match.group(2))
                results['cpu_slack'] = slack_value
            # Extract CPU Utilization value
            util_match = re.search(r'Type\s*=>\s*Utilization,\s*Total\s*=>\s*([\d.E+\-]+)', results_section)
            if util_match:
                util_value = float(util_match.group(1))
                results['cpu_utilization'] = util_value
    
    # =========================================================================
    # TRANSACTION END-TO-END ANALYSIS
    # =========================================================================
    # Parse Transaction blocks:
    #   Transaction (
    #      Name => transaction_name,
    #      Results => ((Type => Slack, Value => X%), (Type => Timing_Result, Event_Name => event, ...)))
    #
    # Key metrics extracted:
    #
    # 1. Slack (from -slack flag):
    #    - Per-transaction slack percentage
    #    - Indicates schedulability margin
    #
    # 2. Response Time (R_min, R_max):
    #    - R_min: Best_Global_Response_Times -> Time_Value
    #    - R_max: Worst_Global_Response_Times -> Time_Value
    #    - Measured from Referenced_Event (transaction activation)
    #
    # 3. Blocking Time:
    #    - Worst_Blocking_Time from Results
    #    - Under IPCP: max critical section time of lower priority tasks
    #
    # 4. Jitter:
    #    - Jitters -> Time_Value from Results
    #    - Variation in response time (R_max - R_min)
    # =========================================================================
    
    # Find all Transaction blocks
    trans_pattern = r'Transaction\s*\(\s*Name\s*=>\s*(\w+),\s*Results\s*=>\s*\(\((.*?)\)\)\);'
    
    for match in re.finditer(trans_pattern, content, re.DOTALL):
        trans_name = match.group(1)
        results_block = match.group(2)
        
        # Extract transaction-level slack (from -slack flag)
        trans_slack = None
        slack_match = re.search(r'Type\s*=>\s*Slack,\s*Value\s*=>\s*(>=)?([\d.E+\-]+)', results_block)
        if slack_match:
            has_gte = slack_match.group(1)  # Will be '>=' or None
            slack_value = float(slack_match.group(2))
            # Store the numeric slack value (>= cases just mean "at least this value")
            trans_slack = slack_value
        
        # Split multiple results by Type => Timing_Result
        result_sections = re.split(r'\),\s*\(Type\s*=>\s*Timing_Result', results_block)
        
        for i, section in enumerate(result_sections):
            # Re-add the split delimiter for all but first
            if i > 0:
                section = 'Type => Timing_Result' + section
            
            # Extract Event_Name
            event_match = re.search(r'Event_Name\s*=>\s*(\w+)', section)
            event_name = event_match.group(1) if event_match else None
            
            # Extract Worst_Blocking_Time
            blocking_match = re.search(r'Worst_Blocking_Time\s*=>\s*([\d.E+-]+)', section)
            blocking = float(blocking_match.group(1)) if blocking_match else None
            
            # Extract Best_Global_Response_Times -> Time_Value
            best_match = re.search(r'Best_Global_Response_Times\s*=>\s*\(\(.*?Time_Value\s*=>\s*([\d.E+-]+)', section, re.DOTALL)
            r_min = float(best_match.group(1)) if best_match else None
            
            # Extract Worst_Global_Response_Times -> Time_Value
            worst_match = re.search(r'Worst_Global_Response_Times\s*=>\s*\(\(.*?Time_Value\s*=>\s*([\d.E+-]+)', section, re.DOTALL)
            r_max = float(worst_match.group(1)) if worst_match else None
            
            # Extract Jitters -> Time_Value
            jitter_match = re.search(r'Jitters\s*=>\s*\(\(.*?Time_Value\s*=>\s*([\d.E+-]+)', section, re.DOTALL)
            jitter = float(jitter_match.group(1)) if jitter_match else None
            
            # Extract Referenced_Event for context
            ref_event_match = re.search(r'Referenced_Event\s*=>\s*(\w+)', section)
            ref_event = ref_event_match.group(1) if ref_event_match else None
            
            # Skip entries without actual timing data (these are just Slack-only results)
            if event_name is None or r_max is None:
                continue
            
            # Calculate slack: (Deadline - R_max) / Deadline (if not from -slack flag)
            # Slack > 0 means schedulable, < 0 means deadline miss
            slack = trans_slack
            if slack is None and r_max is not None and trans_name in DEADLINES:
                deadline = DEADLINES[trans_name]
                slack = (deadline - r_max) / deadline
            
            results['transactions'].append({
                'transaction': trans_name,
                'event': event_name,
                'referenced_event': ref_event,
                'r_min': r_min,
                'r_max': r_max,
                'blocking': blocking,
                'jitter': jitter,
                'slack': slack
            })
    
    return results


def process_experiment_results(analysis_files, config_data=None):
    """Process experiment results and group by model type."""
    results_by_model = {}
    
    # Build config lookup if available
    config_lookup = {}
    if config_data and 'configurations' in config_data:
        for cfg in config_data['configurations']:
            model = cfg.get('model')
            round_id = cfg.get('id')
            if model and round_id:
                key = (model, round_id)
                config_lookup[key] = cfg

    def parse_k_factor(filename, order_index):
        base = filename.replace('_analysis', '')

        if base.startswith('k'):
            try:
                return float(base.split('k')[1]), float(base.split('k')[1])
            except (ValueError, IndexError):
                return base, order_index

        if base.startswith('r'):
            round_part = base.split('_')[0]  # e.g., r1
            try:
                return round_part, int(round_part[1:])
            except (ValueError, IndexError):
                return round_part, order_index
        
        # Handle Experiment III period-based naming: p0_0100 -> period 0.01
        if base.startswith('p'):
            try:
                # p0_0100 -> extract 0_0100, replace _ with ., convert to float
                period_str = base[1:].replace('_', '.')
                period_val = float(period_str)
                return f"p{period_val:.4f}", period_val
            except (ValueError, IndexError):
                return base, order_index

        return base, order_index

    for order_index, filepath in enumerate(analysis_files):
        # Extract model type from parent directory or filename
        # New structure: out/<model_type>/k5_analysis.txt
        # Old structure: out/<model_type>_k5_analysis.txt
        model_type = filepath.parent.name if filepath.parent.name != 'out' else filepath.stem.split('_k')[0].replace('_analysis', '')
        
        filename = filepath.stem  # e.g., 'k5_analysis' or 'ada_independent_k5_analysis'
        
        # Extract k-factor or experiment identifier
        # Pattern: k<factor>_analysis or <model_type>_k<factor>_analysis
        # Or: r<round>_analysis for Experiment II
        # Or: p<period>_analysis for Experiment III (e.g., p0_0100 = period 0.01)
        if filename.startswith('k'):
            parts = filename.replace('_analysis', '').split('k')
            k_factor = float(parts[1]) if len(parts) > 1 else 1.0
            k_sort = k_factor
        elif filename.startswith('r'):
            k_factor, k_sort = parse_k_factor(filename, order_index)
        elif filename.startswith('p'):
            # Experiment III: period-based naming
            k_factor, k_sort = parse_k_factor(filename, order_index)
        else:
            parts = filename.replace('_analysis', '').split('_k')
            try:
                k_factor = float(parts[1]) if len(parts) > 1 else 1.0
                k_sort = k_factor
            except ValueError:
                k_factor, k_sort = parse_k_factor(filename, order_index)
        
        # Parse the analysis
        results = parse_mast_output(filepath)
        normalize_transaction_names_for_model(model_type, results['transactions'])
        
        if model_type not in results_by_model:
            results_by_model[model_type] = []
        
        # Get k-factor details from config if available
        cfg = config_lookup.get((model_type, str(k_factor)))
        rp_k = cfg.get('rp_k') if cfg else None
        ocp_k = cfg.get('ocp_k') if cfg else None
        alr_k = cfg.get('alr_k') if cfg else None
        
        results_by_model[model_type].append({
            'k': k_factor,
            'k_sort': k_sort,
            'rp_k': rp_k,
            'ocp_k': ocp_k,
            'alr_k': alr_k,
            'system_slack': results['system_slack'],       # Deadline-based slack
            'cpu_slack': results['cpu_slack'],             # Utilization-based slack
            'cpu_utilization': results['cpu_utilization'], # Actual CPU utilization %
            'transactions': results['transactions']
        })
    
    # Sort by k-factor within each model
    for model_type in results_by_model:
        results_by_model[model_type].sort(key=lambda x: x.get('k_sort', x['k']))
    
    return results_by_model


def create_standard_workbook(analysis_files):
    """Create workbook for standard analysis (one sheet per file).

    Layout matches paper-style summary:
    - Task/WCET table
    - Transaction summary table
    - System slack and total utilization lines
    """
    wb = Workbook()
    active_ws = wb.active
    if active_ws is not None:
        wb.remove(active_ws)

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    used_titles = set()
    
    for filepath in analysis_files:
        model_type, run_name = infer_model_and_run_from_analysis_path(filepath)
        model_label = pretty_model_label(model_type, run_name)

        sheet_title = make_unique_sheet_title(model_label, used_titles)

        model_file = resolve_model_file(model_type, run_name)
        wcet_rows = extract_task_wcet_rows(model_file)
        results = parse_mast_output(filepath)
        normalize_transaction_names_for_model(model_type, results['transactions'])

        ws = wb.create_sheet(title=sheet_title)

        # Model header
        ws.append(["Model", model_label])
        ws["A1"].font = Font(bold=True)
        ws["B1"].font = Font(bold=True)
        ws.append(["Analysis file", str(filepath)])
        ws.append(["Model file", str(model_file) if model_file else "(not found)"])
        ws.append([])

        # Task WCET table
        ws.append(['Task', 'WCET'])
        for cell in ws[5]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')

        for task_name, wcet in wcet_rows:
            ws.append([task_name, wcet])

        ws.append([])

        # Transaction summary table
        tx_header_row = ws.max_row + 1
        ws.append(['Transaction', 'R_min', 'R_max', 'Slack', 'Worst blocking time', 'Jitter'])
        for cell in ws[tx_header_row]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')

        for trans in results['transactions']:
            tx_name = trans.get('transaction')
            event = trans.get('event')
            display_name = tx_name if not event else f"{tx_name} {event}"
            ws.append([
                display_name,
                trans.get('r_min'),
                trans.get('r_max'),
                trans.get('slack'),
                trans.get('blocking'),
                trans.get('jitter'),
            ])

        ws.append([])
        ws.append(['System slack', results.get('system_slack')])
        ws.append(['Total utilisation', results.get('cpu_utilization')])

        # Number formatting
        for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
            for cell in row:
                if isinstance(cell.value, float):
                    cell.number_format = '0.######'

        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    val = "" if cell.value is None else str(cell.value)
                    if len(val) > max_length:
                        max_length = len(val)
                except Exception:
                    pass
            adjusted_width = min(max_length + 2, 60)
            ws.column_dimensions[column_letter].width = adjusted_width

        print(f"✓ Added sheet: {sheet_title}")
    
    return wb


def create_experiment_workbook(results_by_model, config_data=None):
    """Create workbook for experiment results (k-factors as rows)."""
    wb = Workbook()
    active_ws = wb.active
    if active_ws is not None:
        wb.remove(active_ws)
    
    # Check if any result has per-workload k-factors
    has_workload_factors = False
    for results_list in results_by_model.values():
        if results_list and any(r.get('rp_k') is not None for r in results_list):
            has_workload_factors = True
            break
    
    for model_type, results_list in results_by_model.items():
        ws = wb.create_sheet(title=model_type[:31])
        
        # Collect all unique transactions
        all_transactions = set()
        for result in results_list:
            for trans in result['transactions']:
                all_transactions.add((trans['transaction'], trans['event']))
        
        all_transactions = sorted(all_transactions)
        
        # Detect if this is period-based experiment (Experiment III)
        is_period_based = False
        if results_list and isinstance(results_list[0]['k'], str) and results_list[0]['k'].startswith('p'):
            is_period_based = True
        
        # Build header with per-workload k-factors if available
        if has_workload_factors:
            header = [
                'round',
                'rp_k',
                'ocp_k',
                'alr_k',
                'system_slack_%',
                'cpu_slack_%',
                'cpu_utilization_%'
            ]
        elif is_period_based:
            header = [
                'period_s',
                'system_slack_%',
                'cpu_slack_%',
                'cpu_utilization_%'
            ]
        else:
            header = [
                'k_factor',
                'system_slack_%',
                'cpu_slack_%',
                'cpu_utilization_%'
            ]
        for trans_name, event_name in all_transactions:
            header.append(f"{trans_name}_{event_name}_slack_%")
            header.append(f"{trans_name}_{event_name}_r_max_s")
        
        ws.append(header)
        
        # Style header
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', wrap_text=True)
        
        # Write data rows (one per k-factor or round)
        for result in results_list:
            k = result['k']
            
            # For period-based experiments, extract numeric value for sorting/graphing
            if is_period_based and isinstance(k, str) and k.startswith('p'):
                k_display = float(k[1:])  # Remove 'p' prefix and convert to float
            else:
                k_display = k
            
            if has_workload_factors:
                row = [
                    k_display,
                    result.get('rp_k'),
                    result.get('ocp_k'),
                    result.get('alr_k'),
                    result['system_slack'],
                    result['cpu_slack'],
                    result['cpu_utilization']
                ]
            else:
                row = [
                    k_display,
                    result['system_slack'],
                    result['cpu_slack'],
                    result['cpu_utilization']
                ]
            
            # Build transaction lookup
            trans_lookup = {}
            for trans in result['transactions']:
                key = (trans['transaction'], trans['event'])
                trans_lookup[key] = trans
            
            # Add slack and r_max for each transaction
            for trans_key in all_transactions:
                if trans_key in trans_lookup:
                    trans = trans_lookup[trans_key]
                    row.append(trans['slack'])
                    row.append(trans['r_max'])
                else:
                    row.append(None)
                    row.append(None)
            
            ws.append(row)
        
        # Highlight critical slack values (low margin - below 10%)
        # and deadline misses (negative slack or very high values mean failures)
        warning_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")  # Yellow
        miss_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")      # Red
        
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            for i, cell in enumerate(row[1:], start=1):  # Skip k_factor column
                if cell.value is not None and isinstance(cell.value, (int, float)):
                    # Check if this is a slack column
                    # Columns: system_slack (1), cpu_slack (2), cpu_utilization (3), then transaction pairs
                    if i == 1 or i == 2:  # system_slack and cpu_slack columns
                        slack_val = cell.value
                        if slack_val < 0:  # Deadline miss
                            cell.fill = miss_fill
                        elif slack_val < 10:  # Low margin (< 10%)
                            cell.fill = warning_fill
                    elif i > 3 and (i - 4) % 2 == 0:  # Slack columns in transaction pairs
                        slack_val = cell.value
                        if slack_val < 0:  # Deadline miss
                            cell.fill = miss_fill
                        elif slack_val < 10:  # Low margin (< 10%)
                            cell.fill = warning_fill
        
        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Format percentage columns as numbers with 2 decimal places
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            for i, cell in enumerate(row[1:], start=1):
                # Format: system_slack (1), cpu_slack (2), cpu_utilization (3), then slack/r_max pairs
                if i <= 3:  # First three columns are percentages
                    if cell.value is not None and isinstance(cell.value, (int, float)):
                        cell.number_format = '0.00'
                elif i > 3 and (i - 4) % 2 == 0:  # Slack percentage columns in transaction pairs
                    if cell.value is not None and isinstance(cell.value, (int, float)):
                        cell.number_format = '0.00'
        
        print(f"✓ Added sheet: {model_type} ({len(results_list)} k-factors)")
    
    return wb


def find_final_round_id(results_by_model):
    round_ids = set()
    for results_list in results_by_model.values():
        for result in results_list:
            k_val = result.get('k')
            if isinstance(k_val, str) and re.match(r'^r\d+$', k_val):
                round_ids.add(k_val)

    if not round_ids:
        return None

    return max(round_ids, key=lambda r: int(r[1:]))


def get_final_round_result(results_by_model, model_type, final_round_id):
    results_list = results_by_model.get(model_type, [])
    for result in results_list:
        if result.get('k') == final_round_id:
            return result
    return None


def build_transaction_order(transactions):
    preferred = [
        'rp_transaction',
        'ocp_transaction',
        'alr_transaction',
        'interrupt_transaction',
        'ees_transaction',
        'regular_on_call_chain',
        'regular_alr_chain',
    ]
    remaining = [t for t in sorted(transactions) if t not in preferred]
    ordered = [t for t in preferred if t in transactions]
    return ordered + remaining


def add_experiment_ii_summary_sheet(wb, results_by_model):
    final_round_id = find_final_round_id(results_by_model)
    if not final_round_id:
        return

    ws = wb.create_sheet(title='experiment_ii_summary', index=0)

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    section_font = Font(bold=True, size=12)

    def write_side_by_side_tables(start_row, rtic_model, ada_model):
        """Write RTIC and Ada tables side by side starting at start_row."""
        
        rtic_result = get_final_round_result(results_by_model, rtic_model, final_round_id)
        ada_result = get_final_round_result(results_by_model, ada_model, final_round_id)

        def trans_lookup(result):
            lookup = {}
            if result:
                for trans in result['transactions']:
                    lookup[trans['transaction']] = trans
            return lookup

        rtic_lookup = trans_lookup(rtic_result)
        ada_lookup = trans_lookup(ada_result)

        all_trans = set(rtic_lookup.keys()) | set(ada_lookup.keys())
        trans_order = build_transaction_order(all_trans)

        # Left column (Ada) starts at column 1
        # Right column (RTIC) starts at column 5
        left_col = 1
        right_col = 5

        current_row = start_row

        # Title row with round ID
        ws.cell(row=current_row, column=left_col, value=f"Ada Ravenscar ({final_round_id})")
        ws.cell(row=current_row, column=left_col).font = section_font
        ws.cell(row=current_row, column=right_col, value=f"RTIC ({final_round_id})")
        ws.cell(row=current_row, column=right_col).font = section_font
        current_row += 1

        # Scale factors row (if available)
        if ada_result and ada_result.get('rp_k') is not None:
            ws.cell(row=current_row, column=left_col, value="Scale factors:")
            ws.cell(row=current_row, column=left_col).font = Font(bold=True)
            ws.cell(row=current_row, column=left_col + 1, value=f"RP: {ada_result.get('rp_k')}, OCP: {ada_result.get('ocp_k')}, ALR: {ada_result.get('alr_k')}")
            current_row += 1
        
        if rtic_result and rtic_result.get('rp_k') is not None:
            ws.cell(row=current_row - 1, column=right_col, value="Scale factors:")
            ws.cell(row=current_row - 1, column=right_col).font = Font(bold=True)
            ws.cell(row=current_row - 1, column=right_col + 1, value=f"RP: {rtic_result.get('rp_k')}, OCP: {rtic_result.get('ocp_k')}, ALR: {rtic_result.get('alr_k')}")
        
        if ada_result and ada_result.get('rp_k') is not None:
            current_row += 1  # Extra spacing after scale factors

        # Transaction section header
        ws.cell(row=current_row, column=left_col, value="Transaction")
        ws.cell(row=current_row, column=left_col + 1, value="R_max")
        ws.cell(row=current_row, column=left_col + 2, value="Slack")
        ws.cell(row=current_row, column=left_col + 3, value="Worst blocking time")

        ws.cell(row=current_row, column=right_col, value="Transaction")
        ws.cell(row=current_row, column=right_col + 1, value="R_max")
        ws.cell(row=current_row, column=right_col + 2, value="Slack")
        ws.cell(row=current_row, column=right_col + 3, value="Worst blocking time")

        for col in [left_col, left_col + 1, left_col + 2, left_col + 3, right_col, right_col + 1, right_col + 2, right_col + 3]:
            cell = ws.cell(row=current_row, column=col)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', wrap_text=True)
        current_row += 1

        # Transaction rows
        for trans_name in trans_order:
            ada_trans = ada_lookup.get(trans_name)
            rtic_trans = rtic_lookup.get(trans_name)

            ws.cell(row=current_row, column=left_col, value=trans_name)
            ws.cell(row=current_row, column=left_col + 1, value=ada_trans.get('r_max') if ada_trans else None)
            ws.cell(row=current_row, column=left_col + 2, value=ada_trans.get('slack') if ada_trans else None)
            ws.cell(row=current_row, column=left_col + 3, value=ada_trans.get('blocking') if ada_trans else None)

            ws.cell(row=current_row, column=right_col, value=trans_name)
            ws.cell(row=current_row, column=right_col + 1, value=rtic_trans.get('r_max') if rtic_trans else None)
            ws.cell(row=current_row, column=right_col + 2, value=rtic_trans.get('slack') if rtic_trans else None)
            ws.cell(row=current_row, column=right_col + 3, value=rtic_trans.get('blocking') if rtic_trans else None)
            current_row += 1

        current_row += 1  # Blank line

        # System metrics
        ws.cell(row=current_row, column=left_col, value="System slack")
        ws.cell(row=current_row, column=left_col + 1, value=ada_result.get('system_slack') if ada_result else None)
        ws.cell(row=current_row, column=right_col, value="System slack")
        ws.cell(row=current_row, column=right_col + 1, value=rtic_result.get('system_slack') if rtic_result else None)
        current_row += 1

        ws.cell(row=current_row, column=left_col, value="Total utilisation")
        ws.cell(row=current_row, column=left_col + 1, value=ada_result.get('cpu_utilization') if ada_result else None)
        ws.cell(row=current_row, column=right_col, value="Total utilisation")
        ws.cell(row=current_row, column=right_col + 1, value=rtic_result.get('cpu_utilization') if rtic_result else None)
        current_row += 1

        return current_row + 2

    # Independent models
    next_row = write_side_by_side_tables(1, 'rtic_independent', 'ada_independent')
    
    # Offset models
    write_side_by_side_tables(next_row, 'rtic_offset', 'ada_offset')

    # Auto-adjust column widths
    for col in range(1, 10):
        max_length = 0
        for cell_row in ws.iter_rows(min_col=col, max_col=col):
            for cell in cell_row:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
        ws.column_dimensions[chr(64 + col)].width = min(max_length + 2, 25)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Convert MAST analysis results to Excel format'
    )
    parser.add_argument(
        '--out-dir',
        type=str,
        default=None,
        help='Directory containing analysis outputs (default: ./out). Reports are written under <out-dir>/reports/.',
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        default=None,
        help='Output Excel filename (default: mast_analysis_results.xlsx)'
    )
    parser.add_argument(
        '--experiment',
        action='store_true',
        help='Process experiment results (k-factor analysis)'
    )
    parser.add_argument(
        '--experiment-type',
        type=str,
        choices=['i', 'ii', 'iii', '1', '2', '3'],
        default=None,
        help='Specify experiment type: i/1 (Experiment I: k-factors), ii/2 (Experiment II: per-workload), iii/3 (Experiment III: periods)'
    )
    parser.add_argument(
        '--config',
        type=str,
        default=None,
        help='Path to experiment config JSON file (for Experiment II)'
    )
    
    args = parser.parse_args()
    
    print("="*80)
    print("MAST Analysis Results to Excel Converter")
    print("="*80)
    
    output_dir = Path(args.out_dir) if args.out_dir else Path(MAST_OUTPUT)
    if not output_dir.exists():
        print(f"✗ Output directory '{output_dir}' not found!")
        print("  Run a baseline/experiment first to generate analysis outputs.")
        return 1
    
    # Find all analysis files (in subdirectories or root)
    analysis_files = sorted(output_dir.glob('**/*_analysis.txt'))
    
    if not analysis_files:
        print(f"\n✗ No analysis files found in {MAST_OUTPUT}!")
        return 1
    
    # Filter by experiment type if specified
    if args.experiment and args.experiment_type:
        # Map experiment type shortcuts to patterns
        exp_type = args.experiment_type.lower()
        exp_name = f"Experiment type '{exp_type}'"
        if exp_type in ['i', '1']:
            # Experiment I: k-factor files (e.g., k1_analysis.txt, k5_analysis.txt)
            analysis_files = [f for f in analysis_files if f.stem.replace('_analysis', '').startswith('k')]
            exp_name = "Experiment I (K-Factor Scaling)"
        elif exp_type in ['ii', '2']:
            # Experiment II: round files (e.g., r1_analysis.txt, r2_analysis.txt)
            analysis_files = [f for f in analysis_files if f.stem.replace('_analysis', '').startswith('r')]
            exp_name = "Experiment II (Maximum Sustainable Utilisation)"
        elif exp_type in ['iii', '3']:
            # Experiment III: period files (e.g., p0_0100_analysis.txt, p0_5000_analysis.txt)
            analysis_files = [f for f in analysis_files if f.stem.replace('_analysis', '').startswith('p')]
            exp_name = "Experiment III (Overhead Efficiency Comparison)"
        
        if not analysis_files:
            print(f"✗ No analysis files found for {exp_name}!")
            return 1
        
        print(f"Processing {exp_name}")
    
    print(f"\nFound {len(analysis_files)} analysis files")
    
    if args.experiment:
        # Experiment mode: group by model type, organize by k-factor
        config_data = None
        if args.config:
            with open(args.config, 'r') as f:
                config_data = json.load(f)
        
        results_by_model = process_experiment_results(analysis_files, config_data)
        wb = create_experiment_workbook(results_by_model, config_data)
        # Add reproducibility + summary sheets
        add_metadata_sheet(wb, out_dir=output_dir, args=args, config_data=config_data)
        add_failure_summary_sheet(wb, results_by_model, experiment_type=args.experiment_type)
        add_comparison_summary_sheet(wb, results_by_model, experiment_type=args.experiment_type)
        add_pairwise_comparison_sheets(wb, results_by_model, experiment_type=args.experiment_type)

        exp_type = (args.experiment_type or '').lower()
        if exp_type in ['i', '1']:
            add_experiment_i_response_tables(wb, results_by_model)
        elif exp_type in ['ii', '2']:
            add_experiment_ii_breaking_snapshot_sheet(wb, results_by_model)
        elif exp_type in ['iii', '3']:
            add_experiment_iii_overhead_summary_sheet(wb, results_by_model)

        # Experiment II has a dedicated summary sheet
        if exp_type in ['ii', '2']:
            add_experiment_ii_summary_sheet(wb, results_by_model)
        output_filename = args.output or 'experiment_results.xlsx'
    else:
        # Standard mode: one sheet per analysis file
        wb = create_standard_workbook(analysis_files)
        add_metadata_sheet(wb, out_dir=output_dir, args=args)
        output_filename = args.output or 'mast_analysis_results.xlsx'
    
    # Save Excel file in reports subdirectory
    reports_dir = output_dir / 'reports'
    reports_dir.mkdir(parents=True, exist_ok=True)
    excel_path = reports_dir / output_filename
    wb.save(excel_path)
    
    print(f"\n{'='*80}")
    print(f"✓ Created Excel file: {excel_path}")
    print(f"  Total sheets: {len(wb.sheetnames)}")
    print(f"{'='*80}")
    
    return 0


if __name__ == "__main__":
    exit(main())
