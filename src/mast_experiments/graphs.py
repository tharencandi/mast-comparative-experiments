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


def _find_slack_columns(ws) -> list[int]:
    header = [cell.value for cell in ws[1]]
    indices: list[int] = []
    for i, v in enumerate(header):
        if isinstance(v, str) and v.endswith('_slack_%'):
            indices.append(i)
    return indices


def _find_rmax_columns(ws) -> list[int]:
    header = [cell.value for cell in ws[1]]
    indices: list[int] = []
    for i, v in enumerate(header):
        if isinstance(v, str) and v.endswith('_r_max_s'):
            indices.append(i)
    return indices


_RMAX_DEADLINE_RULES: list[tuple[str, float]] = [
    # Order matters: more specific names first.
    ('rp_transaction_standalone', 0.5),
    ('rp_transaction', 0.5),
    ('regular_on_call_chain', 2.3),
    ('regular_alr_chain', 3.5),
    ('ocp_transaction', 0.8),
    ('alr_transaction', 1.0),
    ('ees_transaction', 0.01),
    ('interrupt_transaction', 0.01),
]


def _deadline_for_rmax_header(header_name: str) -> float | None:
    """Return deadline for an R_max column header using transaction-name rules."""
    name = header_name.lower()
    if not name.endswith('_r_max_s'):
        return None
    for key, deadline in _RMAX_DEADLINE_RULES:
        if key in name:
            return deadline
    return None


def _min_sustainable_period_by_rmax(ws, *, x_col: str = 'period_s') -> float | None:
    """Minimum period with all known R_max values within their transaction deadlines."""
    header_map = _header_index(ws)
    if x_col not in header_map:
        return None
    xi = header_map[x_col]

    header = [cell.value for cell in ws[1]]
    checked_cols: list[tuple[int, float]] = []
    for i, v in enumerate(header):
        if not isinstance(v, str):
            continue
        deadline = _deadline_for_rmax_header(v)
        if deadline is not None:
            checked_cols.append((i, deadline))

    if not checked_cols:
        return None

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    min_safe_period: float | None = None
    for row in ws.iter_rows(min_row=2, values_only=True):
        period = to_float(row[xi])
        if period is None:
            continue

        seen_any = False
        is_safe = True
        for idx, deadline in checked_cols:
            rmax = to_float(row[idx])
            if rmax is None:
                continue
            seen_any = True
            if rmax > deadline:
                is_safe = False
                break

        if seen_any and is_safe:
            min_safe_period = period if min_safe_period is None else min(min_safe_period, period)

    return min_safe_period


def _first_failure_from_sheet(ws, *, sweep_col: str) -> float | None:
    """Return the first sweep value where any slack column < 0 (transaction slack columns)."""
    header_map = _header_index(ws)
    if sweep_col not in header_map:
        return None
    sweep_idx = header_map[sweep_col]
    slack_cols = _find_slack_columns(ws)
    if not slack_cols:
        return None

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    for row in ws.iter_rows(min_row=2, values_only=True):
        sweep = to_float(row[sweep_idx])
        if sweep is None:
            continue
        slacks: list[float] = []
        for idx in slack_cols:
            v = to_float(row[idx])
            if v is not None:
                slacks.append(v)
        if slacks and min(slacks) < 0:
            return sweep
    return None


def _series(ws, *, x_col: str, y_col: str):
    header_map = _header_index(ws)
    if x_col not in header_map or y_col not in header_map:
        return [], []
    xi = header_map[x_col]
    yi = header_map[y_col]

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    xs: list[float] = []
    ys: list[float] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        x = to_float(row[xi])
        y = to_float(row[yi])
        if x is None or y is None:
            continue
        xs.append(float(x))
        ys.append(float(y))
    return xs, ys


def _min_slack_series(ws, *, x_col: str) -> tuple[list[float], list[float]]:
    """Return (x, min_transaction_slack) where min slack is computed from *_slack_% columns."""
    header_map = _header_index(ws)
    if x_col not in header_map:
        return [], []
    xi = header_map[x_col]
    slack_cols = _find_slack_columns(ws)
    if not slack_cols:
        return [], []

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    xs: list[float] = []
    mins: list[float] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        x = to_float(row[xi])
        if x is None:
            continue
        slacks: list[float] = []
        for idx in slack_cols:
            v = to_float(row[idx])
            if v is not None:
                slacks.append(v)
        if not slacks:
            continue
        xs.append(float(x))
        mins.append(min(slacks))
    return xs, mins


def _max_rmax_series(ws, *, x_col: str) -> tuple[list[float], list[float]]:
    """Return (x, max_rmax) where max_rmax is computed from *_r_max_s columns."""
    header_map = _header_index(ws)
    if x_col not in header_map:
        return [], []
    xi = header_map[x_col]
    rmax_cols = _find_rmax_columns(ws)
    if not rmax_cols:
        return [], []

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    xs: list[float] = []
    maxes: list[float] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        x = to_float(row[xi])
        if x is None:
            continue
        values: list[float] = []
        for idx in rmax_cols:
            v = to_float(row[idx])
            if v is not None:
                values.append(v)
        if not values:
            continue
        xs.append(float(x))
        maxes.append(max(values))
    return xs, maxes


def _max_rmax_categorical(ws, *, x_col: str) -> tuple[list[str], list[float]]:
    """Return (labels, max_rmax) for categorical x (e.g., rounds)."""
    header_map = _header_index(ws)
    if x_col not in header_map:
        return [], []
    xi = header_map[x_col]
    rmax_cols = _find_rmax_columns(ws)
    if not rmax_cols:
        return [], []

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    labels: list[str] = []
    maxes: list[float] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        x = row[xi]
        label = str(x).strip() if x is not None else ''
        if not label:
            continue
        values: list[float] = []
        for idx in rmax_cols:
            v = to_float(row[idx])
            if v is not None:
                values.append(v)
        if not values:
            continue
        labels.append(label)
        maxes.append(max(values))
    return labels, maxes


def _transaction_rmax_columns(ws, transaction_keys: list[str]) -> list[int]:
    """Return column indices for *_r_max_s headers matching any transaction key."""
    keys = [k.lower() for k in transaction_keys]
    header = [cell.value for cell in ws[1]]
    indices: list[int] = []
    for i, v in enumerate(header):
        if not isinstance(v, str):
            continue
        name = v.lower()
        if not name.endswith('_r_max_s'):
            continue
        if any(k in name for k in keys):
            indices.append(i)
    return indices


def _transaction_rmax_series(ws, *, x_col: str, transaction_keys: list[str]) -> tuple[list[float], list[float]]:
    """Return (x, r_max) for one logical transaction selected by key aliases."""
    header_map = _header_index(ws)
    if x_col not in header_map:
        return [], []
    xi = header_map[x_col]
    rmax_cols = _transaction_rmax_columns(ws, transaction_keys)
    if not rmax_cols:
        return [], []

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    xs: list[float] = []
    ys: list[float] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        x = to_float(row[xi])
        if x is None:
            continue
        vals: list[float] = []
        for idx in rmax_cols:
            v = to_float(row[idx])
            if v is not None:
                vals.append(v)
        if not vals:
            continue
        xs.append(float(x))
        ys.append(max(vals))
    return xs, ys


def _transaction_rmax_categorical(ws, *, x_col: str, transaction_keys: list[str]) -> tuple[list[str], list[float]]:
    """Return (labels, r_max) for categorical x (e.g. round) and transaction keys."""
    header_map = _header_index(ws)
    if x_col not in header_map:
        return [], []
    xi = header_map[x_col]
    rmax_cols = _transaction_rmax_columns(ws, transaction_keys)
    if not rmax_cols:
        return [], []

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    labels: list[str] = []
    ys: list[float] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        x = row[xi]
        label = str(x).strip() if x is not None else ''
        if not label:
            continue
        vals: list[float] = []
        for idx in rmax_cols:
            v = to_float(row[idx])
            if v is not None:
                vals.append(v)
        if not vals:
            continue
        labels.append(label)
        ys.append(max(vals))
    return labels, ys


def _align_by_x(xs_a, ys_a, xs_b, ys_b, *, round_to: int = 6):
    a = {round(x, round_to): y for x, y in zip(xs_a, ys_a)}
    b = {round(x, round_to): y for x, y in zip(xs_b, ys_b)}
    keys = sorted(set(a.keys()) & set(b.keys()))
    return [k for k in keys], [a[k] for k in keys], [b[k] for k in keys]


def _max_safe_utilization_from_sheet(ws, *, sweep_col: str, util_col: str = 'cpu_utilization_%') -> tuple[float | None, float | None, float | None]:
    """Return (max_safe_util, util_at_first_fail, first_fail_sweep)."""
    header_map = _header_index(ws)
    if sweep_col not in header_map or util_col not in header_map:
        return None, None, None

    sweep_idx = header_map[sweep_col]
    util_idx = header_map[util_col]
    slack_cols = _find_slack_columns(ws)
    if not slack_cols:
        return None, None, None

    def to_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip().rstrip('%')
            try:
                return float(text)
            except ValueError:
                return None
        return None

    max_safe = None
    util_at_fail = None
    fail_sweep = None

    for row in ws.iter_rows(min_row=2, values_only=True):
        sweep = to_float(row[sweep_idx]) if isinstance(row[sweep_idx], (int, float, str)) else None
        util = to_float(row[util_idx])
        slacks = []
        for idx in slack_cols:
            s = to_float(row[idx])
            if s is not None:
                slacks.append(s)
        if util is None or not slacks:
            continue

        if min(slacks) >= 0:
            max_safe = util if max_safe is None else max(max_safe, util)
        else:
            util_at_fail = util
            fail_sweep = sweep
            break

    return max_safe, util_at_fail, fail_sweep


def _linear_regression_slope(xs: list[float], ys: list[float]) -> float | None:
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
    # Graph 1-2: System-level slack comparison split by model family
    # =========================================================================
    print(f"\nGenerating system-level comparison graphs (independent/offset)...")

    model_pairs = [
        ('independent', ['rtic_independent', 'ada_independent']),
        ('offset', ['rtic_offset', 'ada_offset']),
    ]

    for family, family_models in model_pairs:
        available_models = [m for m in family_models if m in wb.sheetnames and m in models]
        if not available_models:
            continue

        series_data: dict[str, tuple[list[float], list[float]]] = {}

        for sheet_name in available_models:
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
                slack = float(slack_val) if slack_val is not None else 0
                system_slacks.append(slack)

            series_data[sheet_name] = (k_factors, system_slacks)

        if not series_data:
            continue

        fig, (ax_main, ax_delta) = plt.subplots(
            2, 1, figsize=(12, 9), sharex=True,
            gridspec_kw={'height_ratios': [3, 1], 'hspace': 0.08}
        )

        markers = {'rtic_independent': 'o', 'ada_independent': 's', 'rtic_offset': 'o', 'ada_offset': 's'}
        linestyles = {'rtic_independent': '-', 'ada_independent': '--', 'rtic_offset': '-', 'ada_offset': '--'}

        for sheet_name in available_models:
            if sheet_name not in series_data:
                continue
            k_factors, system_slacks = series_data[sheet_name]
            ax_main.plot(
                k_factors,
                system_slacks,
                marker=markers.get(sheet_name, 'o'),
                linestyle=linestyles.get(sheet_name, '-'),
                linewidth=2.5,
                markersize=7,
                label=sheet_name,
            )

        ax_main.axhline(y=0, color='red', linestyle='--', linewidth=2, label='Deadline (0% slack)')
        ax_main.axhline(y=10, color='orange', linestyle=':', linewidth=1.5, label='Low margin (10% slack)')
        ax_main.set_ylabel('System Slack (%)', fontsize=12, fontweight='bold')
        ax_main.set_title(f'System-Level Schedulability: {family.capitalize()} Models', fontsize=14, fontweight='bold')
        ax_main.legend(fontsize=11, loc='best')
        ax_main.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)

        rtic_name = f'rtic_{family}'
        ada_name = f'ada_{family}'
        if rtic_name in series_data and ada_name in series_data:
            xs_r, ys_r = series_data[rtic_name]
            xs_a, ys_a = series_data[ada_name]
            ks, rtic_y, ada_y = _align_by_x(xs_r, ys_r, xs_a, ys_a)
            if ks:
                delta = [r - a for r, a in zip(rtic_y, ada_y)]
                ax_delta.plot(ks, delta, marker='d', color='purple', linewidth=2.0, markersize=5,
                              label='Δ RTIC − Ada')
                ax_delta.axhline(y=0, color='black', linewidth=1)
                ax_delta.grid(True, alpha=0.3)
                ax_delta.legend(fontsize=10, loc='best')

        ax_delta.set_xlabel('K-Factor (WCET Scaling)', fontsize=12, fontweight='bold')
        ax_delta.set_ylabel('Δ Slack (%)', fontsize=11, fontweight='bold')

        # Inset zoom around the decision region near deadline crossing.
        # This avoids log scaling while still making overlapping curves readable.
        inset = ax_main.inset_axes([0.08, 0.08, 0.38, 0.34])
        for sheet_name in available_models:
            if sheet_name not in series_data:
                continue
            k_factors, system_slacks = series_data[sheet_name]
            inset.plot(
                k_factors,
                system_slacks,
                marker=markers.get(sheet_name, 'o'),
                linestyle=linestyles.get(sheet_name, '-'),
                linewidth=1.8,
                markersize=4,
            )
        inset.axhline(y=0, color='red', linestyle='--', linewidth=1.2)
        inset.axhline(y=10, color='orange', linestyle=':', linewidth=1.0)
        inset.set_ylim(-5, 25)

        threshold_xs: list[float] = []
        for _, (xs, ys) in series_data.items():
            for x, y in zip(xs, ys):
                if y <= 25:
                    threshold_xs.append(x)
        if threshold_xs:
            start_k = max(min(threshold_xs) - 2, min(min(xs) for xs, _ in series_data.values()))
            end_k = max(max(xs) for xs, _ in series_data.values())
            inset.set_xlim(start_k, end_k)

        inset.set_title('Zoom: -5% to 25%', fontsize=9)
        inset.grid(True, alpha=0.3)

        # Do not use tight_layout with inset axes (it triggers a Matplotlib warning).
        fig.subplots_adjust(top=0.94, bottom=0.08, left=0.08, right=0.98, hspace=0.08)

        graph_name = f'system_slack_comparison_{family}.png'
        graph_file = graphs_dir / graph_name
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: {graph_name}")

    # =========================================================================
    # Graph 1b-2b: RP max response-time comparison split by model family
    # =========================================================================
    print(f"\nGenerating RP max response-time comparison graphs (independent/offset)...")

    for family, family_models in model_pairs:
        available_models = [m for m in family_models if m in wb.sheetnames and m in models]
        if not available_models:
            continue

        series_data: dict[str, tuple[list[float], list[float]]] = {}
        rp_keys = ['rp_transaction', 'rp_transaction_standalone']
        for sheet_name in available_models:
            ws = wb[sheet_name]
            xs, ys = _transaction_rmax_series(ws, x_col='k_factor', transaction_keys=rp_keys)
            if xs and ys:
                series_data[sheet_name] = (xs, ys)

        if not series_data:
            continue

        fig, (ax_main, ax_delta) = plt.subplots(
            2, 1, figsize=(12, 8), sharex=True,
            gridspec_kw={'height_ratios': [3, 1], 'hspace': 0.08}
        )

        markers = {'rtic_independent': 'o', 'ada_independent': 's', 'rtic_offset': 'o', 'ada_offset': 's'}
        linestyles = {'rtic_independent': '-', 'ada_independent': '--', 'rtic_offset': '-', 'ada_offset': '--'}

        for sheet_name in available_models:
            if sheet_name not in series_data:
                continue
            xs, ys = series_data[sheet_name]
            ax_main.plot(
                xs,
                ys,
                marker=markers.get(sheet_name, 'o'),
                linestyle=linestyles.get(sheet_name, '-'),
                linewidth=2.5,
                markersize=7,
                label=sheet_name,
            )

        ax_main.set_ylabel('RP max response time (s)', fontsize=12, fontweight='bold')
        ax_main.set_title(f'RP max response-time comparison: {family.capitalize()} Models', fontsize=14, fontweight='bold')
        ax_main.legend(fontsize=11, loc='best')
        ax_main.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)

        rtic_name = f'rtic_{family}'
        ada_name = f'ada_{family}'
        if rtic_name in series_data and ada_name in series_data:
            xs_r, ys_r = series_data[rtic_name]
            xs_a, ys_a = series_data[ada_name]
            ks, rtic_y, ada_y = _align_by_x(xs_r, ys_r, xs_a, ys_a)
            if ks:
                delta = [r - a for r, a in zip(rtic_y, ada_y)]
                ax_delta.plot(ks, delta, marker='d', color='purple', linewidth=2.0, markersize=5,
                              label='Δ RTIC − Ada')
                ax_delta.axhline(y=0, color='black', linewidth=1)
                ax_delta.grid(True, alpha=0.3)
                ax_delta.legend(fontsize=10, loc='best')

        ax_delta.set_xlabel('K-Factor (WCET Scaling)', fontsize=12, fontweight='bold')
        ax_delta.set_ylabel('Δ RP response time (s)', fontsize=11, fontweight='bold')

        fig.subplots_adjust(top=0.94, bottom=0.09, left=0.08, right=0.98, hspace=0.08)

        graph_name = f'rp_max_response_time_comparison_{family}.png'
        graph_file = graphs_dir / graph_name
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: {graph_name}")

    # =========================================================================
    # FINAL Graphs: Per-transaction multigraph (RP/OCP/ALR), split by family
    # =========================================================================
    print(f"\nGenerating final per-transaction response-time multigraphs (independent/offset)...")

    for family in ['independent', 'offset']:
        rtic_sheet = f'rtic_{family}'
        ada_sheet = f'ada_{family}'
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue
        if rtic_sheet not in models or ada_sheet not in models:
            continue

        tx_defs = [
            ('RP', ['rp_transaction', 'rp_transaction_standalone']),
            ('OCP', ['ocp_transaction']),
            ('ALR', ['alr_transaction']),
        ]

        fig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True)
        for ax, (tx_name, keys) in zip(axes, tx_defs):
            xs_r, ys_r = _transaction_rmax_series(wb[rtic_sheet], x_col='k_factor', transaction_keys=keys)
            xs_a, ys_a = _transaction_rmax_series(wb[ada_sheet], x_col='k_factor', transaction_keys=keys)

            if xs_r and ys_r:
                ax.plot(xs_r, ys_r, marker='o', linewidth=2.2, markersize=6, label=rtic_sheet)
            if xs_a and ys_a:
                ax.plot(xs_a, ys_a, marker='s', linestyle='--', linewidth=2.2, markersize=6, label=ada_sheet)

            ax.set_ylabel(f'{tx_name} response (s)', fontsize=11, fontweight='bold')
            ax.set_title(f'{tx_name} response-time comparison ({family})', fontsize=12, fontweight='bold')
            ax.grid(True, alpha=0.35)
            ax.legend(fontsize=9, loc='best')

        axes[-1].set_xlabel('K-Factor (WCET Scaling)', fontsize=12, fontweight='bold')
        fig.suptitle(f'Experiment I (Final): RP/OCP/ALR response-time multigraph ({family})', fontsize=14, fontweight='bold')
        fig.subplots_adjust(top=0.92, bottom=0.08, left=0.08, right=0.98, hspace=0.30)

        graph_name = f'experiment_i_transaction_response_multigraph_{family}.png'
        plt.savefig(graphs_dir / graph_name, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: {graph_name}")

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

    # Comparison-focused graphs (RTIC vs Ada)
    generate_comparative_graphs_experiment_i(excel_file, out_dir)


def generate_comparative_graphs_experiment_i(excel_file: Path, out_dir: Path) -> None:
    """Extra comparison-focused graphs for Experiment I (RTIC vs Ada)."""
    if not excel_file.exists():
        return

    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError:
        return
    try:
        from matplotlib import pyplot as plt  # type: ignore
    except ImportError:
        return

    graphs_dir = out_dir / 'reports' / 'graphs'
    graphs_dir.mkdir(parents=True, exist_ok=True)

    wb = load_workbook(excel_file)

    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    # 1) Threshold bar chart (first failing k)
    labels = []
    rtic_vals = []
    ada_vals = []
    for kind, rtic_sheet, ada_sheet in pairs:
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue
        rtic_k = _first_failure_from_sheet(wb[rtic_sheet], sweep_col='k_factor')
        ada_k = _first_failure_from_sheet(wb[ada_sheet], sweep_col='k_factor')
        labels.append(kind)
        rtic_vals.append(rtic_k)
        ada_vals.append(ada_k)

    if labels:
        x = list(range(len(labels)))
        width = 0.35
        plt.figure(figsize=(10, 5))
        plt.bar([i - width/2 for i in x], [v if v is not None else 0 for v in rtic_vals], width, label='RTIC')
        plt.bar([i + width/2 for i in x], [v if v is not None else 0 for v in ada_vals], width, label='Ada')
        plt.xticks(x, labels)
        plt.ylabel('First failing k (any slack < 0)')
        plt.title('Experiment I: Failure threshold (lower is worse)')
        plt.legend()
        plt.tight_layout()
        plt.savefig(graphs_dir / 'experiment_i_failure_threshold.png', dpi=300, bbox_inches='tight')
        plt.close()

    # 2) Delta system slack vs k
    for kind, rtic_sheet, ada_sheet in pairs:
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue
        xs_r, ys_r = _series(wb[rtic_sheet], x_col='k_factor', y_col='system_slack_%')
        xs_a, ys_a = _series(wb[ada_sheet], x_col='k_factor', y_col='system_slack_%')
        ks, rtic_y, ada_y = _align_by_x(xs_r, ys_r, xs_a, ys_a)
        if not ks:
            continue
        delta = [r - a for r, a in zip(rtic_y, ada_y)]
        plt.figure(figsize=(10, 5))
        plt.plot(ks, delta, marker='o')
        plt.axhline(y=0, color='black', linewidth=1)
        plt.xlabel('k')
        plt.ylabel('Δ system slack (RTIC − Ada) [%]')
        plt.title(f'Experiment I: Δ system slack vs k ({kind})')
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(graphs_dir / f'experiment_i_delta_system_slack_{kind}.png', dpi=300, bbox_inches='tight')
        plt.close()

        # 3) Parity plot (system slack)
        plt.figure(figsize=(6, 6))
        plt.scatter(ada_y, rtic_y, c=ks, cmap='viridis', s=30)
        mn = min(min(ada_y), min(rtic_y))
        mx = max(max(ada_y), max(rtic_y))
        plt.plot([mn, mx], [mn, mx], 'k--', linewidth=1)
        plt.xlabel('Ada system slack [%]')
        plt.ylabel('RTIC system slack [%]')
        plt.title(f'Experiment I: Parity (system slack) ({kind})')
        plt.colorbar(label='k')
        plt.tight_layout()
        plt.savefig(graphs_dir / f'experiment_i_parity_system_slack_{kind}.png', dpi=300, bbox_inches='tight')
        plt.close()

        # 4) Delta CPU utilization vs k
        xs_r_u, ys_r_u = _series(wb[rtic_sheet], x_col='k_factor', y_col='cpu_utilization_%')
        xs_a_u, ys_a_u = _series(wb[ada_sheet], x_col='k_factor', y_col='cpu_utilization_%')
        ks_u, rtic_u, ada_u = _align_by_x(xs_r_u, ys_r_u, xs_a_u, ys_a_u)
        if ks_u:
            delta_u = [r - a for r, a in zip(rtic_u, ada_u)]
            plt.figure(figsize=(10, 5))
            plt.plot(ks_u, delta_u, marker='o')
            plt.axhline(y=0, color='black', linewidth=1)
            plt.xlabel('k')
            plt.ylabel('Δ CPU util (RTIC − Ada) [%]')
            plt.title(f'Experiment I: Δ CPU utilization vs k ({kind})')
            plt.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_i_delta_cpu_util_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

            plt.figure(figsize=(6, 6))
            plt.scatter(ada_u, rtic_u, c=ks_u, cmap='viridis', s=30)
            mn = min(min(ada_u), min(rtic_u))
            mx = max(max(ada_u), max(rtic_u))
            plt.plot([mn, mx], [mn, mx], 'k--', linewidth=1)
            plt.xlabel('Ada CPU utilization [%]')
            plt.ylabel('RTIC CPU utilization [%]')
            plt.title(f'Experiment I: Parity (CPU util) ({kind})')
            plt.colorbar(label='k')
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_i_parity_cpu_util_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

        # 5) Delta min-transaction slack vs k
        xs_r_m, ys_r_m = _min_slack_series(wb[rtic_sheet], x_col='k_factor')
        xs_a_m, ys_a_m = _min_slack_series(wb[ada_sheet], x_col='k_factor')
        ks_m, rtic_m, ada_m = _align_by_x(xs_r_m, ys_r_m, xs_a_m, ys_a_m)
        if ks_m:
            delta_m = [r - a for r, a in zip(rtic_m, ada_m)]
            plt.figure(figsize=(10, 5))
            plt.plot(ks_m, delta_m, marker='o')
            plt.axhline(y=0, color='black', linewidth=1)
            plt.xlabel('k')
            plt.ylabel('Δ min transaction slack (RTIC − Ada) [%]')
            plt.title(f'Experiment I: Δ min-transaction slack vs k ({kind})')
            plt.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_i_delta_min_slack_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

            plt.figure(figsize=(6, 6))
            plt.scatter(ada_m, rtic_m, c=ks_m, cmap='viridis', s=30)
            mn = min(min(ada_m), min(rtic_m))
            mx = max(max(ada_m), max(rtic_m))
            plt.plot([mn, mx], [mn, mx], 'k--', linewidth=1)
            plt.xlabel('Ada min transaction slack [%]')
            plt.ylabel('RTIC min transaction slack [%]')
            plt.title(f'Experiment I: Parity (min slack) ({kind})')
            plt.colorbar(label='k')
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_i_parity_min_slack_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

    wb.close()


def generate_comparative_graphs_experiment_iii(excel_file: Path, out_dir: Path) -> None:
    """Extra comparison-focused graphs for Experiment III (RTIC vs Ada)."""
    if not excel_file.exists():
        return
    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError:
        return
    try:
        from matplotlib import pyplot as plt  # type: ignore
    except ImportError:
        return

    graphs_dir = out_dir / 'reports' / 'graphs'
    graphs_dir.mkdir(parents=True, exist_ok=True)

    wb = load_workbook(excel_file)
    pairs = [
        ('independent', 'rtic_independent', 'ada_independent'),
        ('offset', 'rtic_offset', 'ada_offset'),
    ]

    # Threshold bar: minimum safe period (first failing period)
    labels = []
    rtic_vals = []
    ada_vals = []
    for kind, rtic_sheet, ada_sheet in pairs:
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue
        rtic_fail = _first_failure_from_sheet(wb[rtic_sheet], sweep_col='period_s')
        ada_fail = _first_failure_from_sheet(wb[ada_sheet], sweep_col='period_s')
        labels.append(kind)
        rtic_vals.append(rtic_fail)
        ada_vals.append(ada_fail)

    if labels:
        x = list(range(len(labels)))
        width = 0.35
        plt.figure(figsize=(10, 5))
        plt.bar([i - width/2 for i in x], [v if v is not None else 0 for v in rtic_vals], width, label='RTIC')
        plt.bar([i + width/2 for i in x], [v if v is not None else 0 for v in ada_vals], width, label='Ada')
        plt.xticks(x, labels)
        plt.ylabel('First failing period (any slack < 0) [s]')
        plt.title('Experiment III: Failure threshold (lower is better)')
        plt.legend()
        plt.tight_layout()
        plt.savefig(graphs_dir / 'experiment_iii_failure_threshold.png', dpi=300, bbox_inches='tight')
        plt.close()

    # Delta system slack vs frequency (1/period)
    for kind, rtic_sheet, ada_sheet in pairs:
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue
        xs_r, ys_r = _series(wb[rtic_sheet], x_col='period_s', y_col='system_slack_%')
        xs_a, ys_a = _series(wb[ada_sheet], x_col='period_s', y_col='system_slack_%')
        ps, rtic_y, ada_y = _align_by_x(xs_r, ys_r, xs_a, ys_a)
        if not ps:
            continue
        freq = [1.0 / p for p in ps if p != 0]
        delta = [r - a for r, a in zip(rtic_y, ada_y)]

        plt.figure(figsize=(10, 5))
        plt.plot(freq, delta, marker='o')
        plt.axhline(y=0, color='black', linewidth=1)
        plt.xscale('log')
        plt.xlabel('Frequency [Hz]')
        plt.ylabel('Δ system slack (RTIC − Ada) [%]')
        plt.title(f'Experiment III: Δ system slack vs frequency ({kind})')
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(graphs_dir / f'experiment_iii_delta_system_slack_{kind}.png', dpi=300, bbox_inches='tight')
        plt.close()

        plt.figure(figsize=(6, 6))
        plt.scatter(ada_y, rtic_y, c=freq, cmap='viridis', s=30)
        mn = min(min(ada_y), min(rtic_y))
        mx = max(max(ada_y), max(rtic_y))
        plt.plot([mn, mx], [mn, mx], 'k--', linewidth=1)
        plt.xlabel('Ada system slack [%]')
        plt.ylabel('RTIC system slack [%]')
        plt.title(f'Experiment III: Parity (system slack) ({kind})')
        plt.colorbar(label='Frequency [Hz]')
        plt.tight_layout()
        plt.savefig(graphs_dir / f'experiment_iii_parity_system_slack_{kind}.png', dpi=300, bbox_inches='tight')
        plt.close()

        # 4) Delta CPU utilization vs frequency
        xs_r_u, ys_r_u = _series(wb[rtic_sheet], x_col='period_s', y_col='cpu_utilization_%')
        xs_a_u, ys_a_u = _series(wb[ada_sheet], x_col='period_s', y_col='cpu_utilization_%')
        ps_u, rtic_u, ada_u = _align_by_x(xs_r_u, ys_r_u, xs_a_u, ys_a_u)
        if ps_u:
            freq_u = [1.0 / p for p in ps_u if p != 0]
            delta_u = [r - a for r, a in zip(rtic_u, ada_u)]
            plt.figure(figsize=(10, 5))
            plt.plot(freq_u, delta_u, marker='o')
            plt.axhline(y=0, color='black', linewidth=1)
            plt.xscale('log')
            plt.xlabel('Frequency [Hz]')
            plt.ylabel('Δ CPU util (RTIC − Ada) [%]')
            plt.title(f'Experiment III: Δ CPU utilization vs frequency ({kind})')
            plt.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_iii_delta_cpu_util_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

            plt.figure(figsize=(6, 6))
            plt.scatter(ada_u, rtic_u, c=freq_u, cmap='viridis', s=30)
            mn = min(min(ada_u), min(rtic_u))
            mx = max(max(ada_u), max(rtic_u))
            plt.plot([mn, mx], [mn, mx], 'k--', linewidth=1)
            plt.xlabel('Ada CPU utilization [%]')
            plt.ylabel('RTIC CPU utilization [%]')
            plt.title(f'Experiment III: Parity (CPU util) ({kind})')
            plt.colorbar(label='Frequency [Hz]')
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_iii_parity_cpu_util_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

        # 5) Delta min-transaction slack vs frequency
        xs_r_m, ys_r_m = _min_slack_series(wb[rtic_sheet], x_col='period_s')
        xs_a_m, ys_a_m = _min_slack_series(wb[ada_sheet], x_col='period_s')
        ps_m, rtic_m, ada_m = _align_by_x(xs_r_m, ys_r_m, xs_a_m, ys_a_m)
        if ps_m:
            freq_m = [1.0 / p for p in ps_m if p != 0]
            delta_m = [r - a for r, a in zip(rtic_m, ada_m)]
            plt.figure(figsize=(10, 5))
            plt.plot(freq_m, delta_m, marker='o')
            plt.axhline(y=0, color='black', linewidth=1)
            plt.xscale('log')
            plt.xlabel('Frequency [Hz]')
            plt.ylabel('Δ min transaction slack (RTIC − Ada) [%]')
            plt.title(f'Experiment III: Δ min-transaction slack vs frequency ({kind})')
            plt.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_iii_delta_min_slack_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

            plt.figure(figsize=(6, 6))
            plt.scatter(ada_m, rtic_m, c=freq_m, cmap='viridis', s=30)
            mn = min(min(ada_m), min(rtic_m))
            mx = max(max(ada_m), max(rtic_m))
            plt.plot([mn, mx], [mn, mx], 'k--', linewidth=1)
            plt.xlabel('Ada min transaction slack [%]')
            plt.ylabel('RTIC min transaction slack [%]')
            plt.title(f'Experiment III: Parity (min slack) ({kind})')
            plt.colorbar(label='Frequency [Hz]')
            plt.tight_layout()
            plt.savefig(graphs_dir / f'experiment_iii_parity_min_slack_{kind}.png', dpi=300, bbox_inches='tight')
            plt.close()

    wb.close()


def generate_graphs_experiment_ii(excel_file: Path, out_dir: Path, models: list[str] | None = None) -> None:
    """Generate RP max response-time comparison graphs for Experiment II (round-based sweep)."""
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

    if models is None:
        models = ['rtic_independent', 'ada_independent', 'rtic_offset', 'ada_offset']

    graphs_dir = out_dir / 'reports' / 'graphs'
    graphs_dir.mkdir(parents=True, exist_ok=True)

    wb = load_workbook(excel_file)

    print(f"\nGenerating Experiment II RP max response-time comparison graphs...")

    model_pairs = [
        ('independent', ['rtic_independent', 'ada_independent']),
        ('offset', ['rtic_offset', 'ada_offset']),
    ]

    # Grouped bar chart: max CPU utilization reached before first deadline miss
    labels = []
    rtic_safe_utils = []
    ada_safe_utils = []
    for family, family_models in model_pairs:
        rtic_name = f'rtic_{family}'
        ada_name = f'ada_{family}'
        if rtic_name not in wb.sheetnames or ada_name not in wb.sheetnames:
            continue

        rtic_safe, _, _ = _max_safe_utilization_from_sheet(wb[rtic_name], sweep_col='round')
        ada_safe, _, _ = _max_safe_utilization_from_sheet(wb[ada_name], sweep_col='round')

        labels.append(family)
        rtic_safe_utils.append(rtic_safe if rtic_safe is not None else 0.0)
        ada_safe_utils.append(ada_safe if ada_safe is not None else 0.0)

    if labels:
        x = list(range(len(labels)))
        width = 0.35
        plt.figure(figsize=(10, 5))
        plt.bar([i - width / 2 for i in x], rtic_safe_utils, width, label='RTIC')
        plt.bar([i + width / 2 for i in x], ada_safe_utils, width, label='Ada')
        plt.xticks(x, labels)
        plt.ylabel('Max sustainable CPU utilization before miss (%)')
        plt.title('Experiment II: Breaking point CPU utilization')
        plt.ylim(bottom=0)
        plt.grid(True, axis='y', alpha=0.25)
        plt.legend()
        plt.tight_layout()
        plt.savefig(graphs_dir / 'experiment_ii_breaking_utilization.png', dpi=300, bbox_inches='tight')
        plt.close()
        print("✓ Saved: experiment_ii_breaking_utilization.png")

    for family, family_models in model_pairs:
        available_models = [m for m in family_models if m in wb.sheetnames and m in models]
        if not available_models:
            continue

        series_data: dict[str, tuple[list[str], list[float]]] = {}
        rp_keys = ['rp_transaction', 'rp_transaction_standalone']
        for sheet_name in available_models:
            ws = wb[sheet_name]
            labels, ys = _transaction_rmax_categorical(ws, x_col='round', transaction_keys=rp_keys)
            if labels and ys:
                series_data[sheet_name] = (labels, ys)

        if not series_data:
            continue

        fig, (ax_main, ax_delta) = plt.subplots(
            2, 1, figsize=(13, 8), sharex=True,
            gridspec_kw={'height_ratios': [3, 1], 'hspace': 0.08}
        )

        markers = {'rtic_independent': 'o', 'ada_independent': 's', 'rtic_offset': 'o', 'ada_offset': 's'}
        linestyles = {'rtic_independent': '-', 'ada_independent': '--', 'rtic_offset': '-', 'ada_offset': '--'}

        all_labels: list[str] = []
        for labels, _ in series_data.values():
            for lbl in labels:
                if lbl not in all_labels:
                    all_labels.append(lbl)

        label_to_idx = {label: i for i, label in enumerate(all_labels)}

        for sheet_name in available_models:
            if sheet_name not in series_data:
                continue
            labels, ys = series_data[sheet_name]
            xs = [label_to_idx[lbl] for lbl in labels if lbl in label_to_idx]
            ax_main.plot(
                xs,
                ys,
                marker=markers.get(sheet_name, 'o'),
                linestyle=linestyles.get(sheet_name, '-'),
                linewidth=2.5,
                markersize=7,
                label=sheet_name,
            )

        ax_main.set_ylabel('RP max response time (s)', fontsize=12, fontweight='bold')
        ax_main.set_title(f'Experiment II: RP max response-time comparison ({family})', fontsize=14, fontweight='bold')
        ax_main.legend(fontsize=11, loc='best')
        ax_main.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)

        rtic_name = f'rtic_{family}'
        ada_name = f'ada_{family}'
        if rtic_name in series_data and ada_name in series_data:
            labels_r, ys_r = series_data[rtic_name]
            labels_a, ys_a = series_data[ada_name]
            map_r = {k: v for k, v in zip(labels_r, ys_r)}
            map_a = {k: v for k, v in zip(labels_a, ys_a)}
            common = [lbl for lbl in all_labels if lbl in map_r and lbl in map_a]
            if common:
                xs = [label_to_idx[lbl] for lbl in common]
                delta = [map_r[lbl] - map_a[lbl] for lbl in common]
                ax_delta.plot(xs, delta, marker='d', color='purple', linewidth=2.0, markersize=5,
                              label='Δ RTIC − Ada')
                ax_delta.axhline(y=0, color='black', linewidth=1)
                ax_delta.grid(True, alpha=0.3)
                ax_delta.legend(fontsize=10, loc='best')

        tick_positions = list(range(len(all_labels)))
        ax_delta.set_xticks(tick_positions)
        ax_delta.set_xticklabels(all_labels, rotation=35, ha='right')
        ax_delta.set_xlabel('Round', fontsize=12, fontweight='bold')
        ax_delta.set_ylabel('Δ RP response time (s)', fontsize=11, fontweight='bold')

        fig.subplots_adjust(top=0.94, bottom=0.18, left=0.08, right=0.98, hspace=0.08)

        graph_file = graphs_dir / f'experiment_ii_rp_max_response_time_comparison_{family}.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: experiment_ii_rp_max_response_time_comparison_{family}.png")

    # FINAL Graphs: Per-transaction multigraph (RP/OCP/ALR), split by family
    print(f"\nGenerating final per-transaction response-time multigraphs (Experiment II)...")
    for family in ['independent', 'offset']:
        rtic_sheet = f'rtic_{family}'
        ada_sheet = f'ada_{family}'
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue

        tx_defs = [
            ('RP', ['rp_transaction', 'rp_transaction_standalone']),
            ('OCP', ['ocp_transaction']),
            ('ALR', ['alr_transaction']),
        ]

        fig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True)

        for ax, (tx_name, keys) in zip(axes, tx_defs):
            labels_r, ys_r = _transaction_rmax_categorical(wb[rtic_sheet], x_col='round', transaction_keys=keys)
            labels_a, ys_a = _transaction_rmax_categorical(wb[ada_sheet], x_col='round', transaction_keys=keys)

            all_labels: list[str] = []
            for lbl in labels_r + labels_a:
                if lbl not in all_labels:
                    all_labels.append(lbl)
            idx = {label: i for i, label in enumerate(all_labels)}

            xr = [idx[lbl] for lbl in labels_r if lbl in idx]
            xa = [idx[lbl] for lbl in labels_a if lbl in idx]

            if xr and ys_r:
                ax.plot(xr, ys_r, marker='o', linewidth=2.2, markersize=6, label=rtic_sheet)
            if xa and ys_a:
                ax.plot(xa, ys_a, marker='s', linestyle='--', linewidth=2.2, markersize=6, label=ada_sheet)

            ax.set_ylabel(f'{tx_name} response (s)', fontsize=11, fontweight='bold')
            ax.set_title(f'{tx_name} response-time comparison ({family})', fontsize=12, fontweight='bold')
            ax.grid(True, alpha=0.35)
            ax.legend(fontsize=9, loc='best')

            axes[-1].set_xticks(list(range(len(all_labels))))
            axes[-1].set_xticklabels(all_labels, rotation=35, ha='right')

        axes[-1].set_xlabel('Round', fontsize=12, fontweight='bold')
        fig.suptitle(f'Experiment II (Final): RP/OCP/ALR response-time multigraph ({family})', fontsize=14, fontweight='bold')
        fig.subplots_adjust(top=0.92, bottom=0.14, left=0.08, right=0.98, hspace=0.30)

        graph_name = f'experiment_ii_transaction_response_multigraph_{family}.png'
        plt.savefig(graphs_dir / graph_name, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: {graph_name}")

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
    # Graph 1b-2b: Transaction slack vs frequency (per transaction, per family, with delta panels)
    # =========================================================================
    print(f"\nGenerating: experiment_iii_transaction_slack_vs_frequency_[independent|offset].png")

    family_pairs = [
        ('independent', ['rtic_independent', 'ada_independent']),
        ('offset', ['rtic_offset', 'ada_offset']),
    ]

    tx_defs = [
        ('RP', ['rp_transaction', 'rp_transaction_standalone', 'rpo']),
        ('OCP', ['ocp_transaction', 'on_call', 'ocpo']),
        ('ALR', ['alr_transaction', 'regular_alr_chain', 'alro']),
    ]

    for family, family_models in family_pairs:
        available_models = [m for m in family_models if m in wb.sheetnames and m in models]
        if not available_models:
            continue

        # Helper to extract slack series for a specific transaction.
        def _transaction_slack_series(ws, x_col: str, transaction_keys: list[str]) -> tuple[list[float], list[float]]:
            """Extract x and slack for a specific transaction."""
            header_map = _header_index(ws)
            if x_col not in header_map:
                return [], []
            x_idx = header_map[x_col]
            
            # Find column indices for matching transaction keys.
            keys = [k.lower() for k in transaction_keys]
            slack_cols = {}
            for key in header_map:
                if key.endswith('_slack_%'):
                    tx_name = key.replace('_slack_%', '')
                    if any(k in tx_name for k in keys):
                        slack_cols[tx_name] = header_map[key]
            
            if not slack_cols:
                return [], []
            
            xs, slacks = [], []
            for row in ws.iter_rows(min_row=2, values_only=True):
                x_val = to_float(row[x_idx])
                if x_val is None:
                    continue
                
                # Collect slack values for matching transactions.
                tx_slacks = []
                for col_idx in slack_cols.values():
                    slack_val = to_float(row[col_idx])
                    if slack_val is not None:
                        tx_slacks.append(slack_val)
                
                if tx_slacks:
                    xs.append(x_val)
                    slacks.append(min(tx_slacks))  # Use minimum slack across transaction variants.
            
            return xs, slacks

        fig, axes = plt.subplots(3, 2, figsize=(14, 11), sharex='col', gridspec_kw={'wspace': 0.25, 'hspace': 0.35})

        for i, (tx_name, tx_keys) in enumerate(tx_defs):
            ax_main = axes[i][0]
            ax_delta = axes[i][1]

            rtic_name = f'rtic_{family}'
            ada_name = f'ada_{family}'

            # Get slack data for RTIC and Ada.
            ps_r, slacks_r = [], []
            ps_a, slacks_a = [], []
            
            if rtic_name in available_models:
                ps_r, slacks_r = _transaction_slack_series(wb[rtic_name], x_col='period_s', transaction_keys=tx_keys)
            if ada_name in available_models:
                ps_a, slacks_a = _transaction_slack_series(wb[ada_name], x_col='period_s', transaction_keys=tx_keys)

            # Convert to frequencies.
            freqs_r = [1.0 / p for p in ps_r if p != 0]
            freqs_a = [1.0 / p for p in ps_a if p != 0]
            slacks_r = slacks_r[:len(freqs_r)]
            slacks_a = slacks_a[:len(freqs_a)]

            # Plot main slack vs frequency.
            main_has_data = False
            if freqs_r and slacks_r:
                safe_x = [x for x, y in zip(freqs_r, slacks_r) if y >= 0]
                safe_y = [y for x, y in zip(freqs_r, slacks_r) if y >= 0]
                slope_r = _linear_regression_slope(safe_x, safe_y)
                slope_txt = f" (slope={slope_r:.3f})" if slope_r is not None else ""
                ax_main.plot(freqs_r, slacks_r, marker='o', linewidth=2.0, markersize=5, label=f'{rtic_name}{slope_txt}')
                main_has_data = True

            if freqs_a and slacks_a:
                safe_x = [x for x, y in zip(freqs_a, slacks_a) if y >= 0]
                safe_y = [y for x, y in zip(freqs_a, slacks_a) if y >= 0]
                slope_a = _linear_regression_slope(safe_x, safe_y)
                slope_txt = f" (slope={slope_a:.3f})" if slope_a is not None else ""
                ax_main.plot(freqs_a, slacks_a, marker='s', linestyle='--', linewidth=2.0, markersize=5, label=f'{ada_name}{slope_txt}')
                main_has_data = True

            ax_main.axhline(y=0, color='red', linestyle='--', linewidth=1.5, alpha=0.7)
            ax_main.set_xscale('log')
            ax_main.set_ylabel(f'{tx_name} Slack (%)', fontsize=10, fontweight='bold')
            ax_main.set_title(f'{tx_name}: Slack vs Frequency', fontsize=11, fontweight='bold')
            ax_main.grid(True, alpha=0.35)
            if main_has_data:
                ax_main.legend(fontsize=8, loc='best')
            else:
                ax_main.text(0.5, 0.5, 'No matching slack data', transform=ax_main.transAxes,
                             ha='center', va='center', fontsize=9, alpha=0.75)

            # Compute and plot delta (RTIC - Ada).
            delta_has_data = False
            if ps_r and ps_a and slacks_r and slacks_a:
                # Align by period.
                ks, aligned_r, aligned_a = _align_by_x(ps_r, slacks_r, ps_a, slacks_a)
                if ks:
                    freqs_k = [1.0 / p for p in ks if p != 0]
                    delta = [r - a for r, a in zip(aligned_r, aligned_a)]
                    delta = delta[:len(freqs_k)]

                    ax_delta.plot(freqs_k, delta, marker='d', color='purple', linewidth=1.8, markersize=4, label='Δ (RTIC − Ada)')
                    delta_has_data = True

                    # Annotate max delta.
                    if delta:
                        max_delta = max(abs(d) for d in delta)
                        ax_delta.text(0.98, 0.95, f'Max |Δ|: {max_delta:.2f}%', transform=ax_delta.transAxes,
                                     fontsize=9, fontweight='bold', verticalalignment='top', horizontalalignment='right',
                                     bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.65))

            ax_delta.axhline(y=0, color='black', linewidth=1)
            ax_delta.set_xscale('log')
            ax_delta.set_ylabel(f'Δ {tx_name} Slack (%)', fontsize=10, fontweight='bold')
            ax_delta.set_title(f'{tx_name}: Delta (RTIC − Ada)', fontsize=11, fontweight='bold')
            ax_delta.grid(True, alpha=0.35)
            if delta_has_data:
                ax_delta.legend(fontsize=8, loc='upper left')
            else:
                ax_delta.text(0.5, 0.5, 'No aligned data for Δ', transform=ax_delta.transAxes,
                              ha='center', va='center', fontsize=9, alpha=0.75)

        axes[-1][0].set_xlabel('System Frequency (Hz)', fontsize=11, fontweight='bold')
        axes[-1][1].set_xlabel('System Frequency (Hz)', fontsize=11, fontweight='bold')
        fig.suptitle(f'Experiment III: Transaction Slack vs Frequency + Delta ({family})', fontsize=14, fontweight='bold')
        fig.subplots_adjust(top=0.93, bottom=0.07, left=0.08, right=0.98)

        graph_file = graphs_dir / f'experiment_iii_transaction_slack_vs_frequency_{family}.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: experiment_iii_transaction_slack_vs_frequency_{family}.png")

    # =========================================================================
    # Graph 1b-2b: RP max response-time comparison split by model family
    # =========================================================================
    print(f"\nGenerating: experiment_iii_rp_max_response_time_comparison_[independent|offset].png")

    model_pairs = [
        ('independent', ['rtic_independent', 'ada_independent']),
        ('offset', ['rtic_offset', 'ada_offset']),
    ]

    for family, family_models in model_pairs:
        available_models = [m for m in family_models if m in wb.sheetnames and m in models]
        if not available_models:
            continue

        series_data: dict[str, tuple[list[float], list[float]]] = {}
        rp_keys = ['rp_transaction', 'rp_transaction_standalone']
        for sheet_name in available_models:
            ws = wb[sheet_name]
            xs, ys = _transaction_rmax_series(ws, x_col='period_s', transaction_keys=rp_keys)
            if xs and ys:
                series_data[sheet_name] = (xs, ys)

        if not series_data:
            continue

        fig, (ax_main, ax_delta) = plt.subplots(
            2, 1, figsize=(12, 8), sharex=True,
            gridspec_kw={'height_ratios': [3, 1], 'hspace': 0.08}
        )

        markers = {'rtic_independent': 'o', 'ada_independent': 's', 'rtic_offset': 'o', 'ada_offset': 's'}
        linestyles = {'rtic_independent': '-', 'ada_independent': '--', 'rtic_offset': '-', 'ada_offset': '--'}

        for sheet_name in available_models:
            if sheet_name not in series_data:
                continue
            xs, ys = series_data[sheet_name]
            ax_main.plot(
                xs,
                ys,
                marker=markers.get(sheet_name, 'o'),
                linestyle=linestyles.get(sheet_name, '-'),
                linewidth=2.5,
                markersize=7,
                label=sheet_name,
            )

        ax_main.set_xscale('log')
        ax_main.set_ylabel('RP max response time (s)', fontsize=12, fontweight='bold')
        ax_main.set_title(f'Experiment III: RP max response-time comparison ({family})', fontsize=14, fontweight='bold')
        ax_main.legend(fontsize=11, loc='best')
        ax_main.grid(True, alpha=0.4, linestyle='-', linewidth=0.5)

        rtic_name = f'rtic_{family}'
        ada_name = f'ada_{family}'
        if rtic_name in series_data and ada_name in series_data:
            xs_r, ys_r = series_data[rtic_name]
            xs_a, ys_a = series_data[ada_name]
            ps, rtic_y, ada_y = _align_by_x(xs_r, ys_r, xs_a, ys_a)
            if ps:
                delta = [r - a for r, a in zip(rtic_y, ada_y)]
                ax_delta.plot(ps, delta, marker='d', color='purple', linewidth=2.0, markersize=5,
                              label='Δ RTIC − Ada')
                ax_delta.axhline(y=0, color='black', linewidth=1)
                ax_delta.set_xscale('log')
                ax_delta.grid(True, alpha=0.3)
                ax_delta.legend(fontsize=10, loc='best')

        ax_delta.set_xlabel('Period (seconds)', fontsize=12, fontweight='bold')
        ax_delta.set_ylabel('Δ RP response time (s)', fontsize=11, fontweight='bold')

        fig.subplots_adjust(top=0.94, bottom=0.09, left=0.08, right=0.98, hspace=0.08)

        graph_file = graphs_dir / f'experiment_iii_rp_max_response_time_comparison_{family}.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: experiment_iii_rp_max_response_time_comparison_{family}.png")

    # FINAL Graphs: Per-transaction multigraph (RP/OCP/ALR) + delta panel, split by family
    print(f"\nGenerating final per-transaction response-time multigraphs with delta (Experiment III)...")
    for family in ['independent', 'offset']:
        rtic_sheet = f'rtic_{family}'
        ada_sheet = f'ada_{family}'
        if rtic_sheet not in wb.sheetnames or ada_sheet not in wb.sheetnames:
            continue
        if rtic_sheet not in models or ada_sheet not in models:
            continue

        tx_defs = [
            ('RP', ['rp_transaction', 'rp_transaction_standalone']),
            ('OCP', ['ocp_transaction']),
            ('ALR', ['alr_transaction']),
        ]

        fig, axes = plt.subplots(3, 2, figsize=(14, 10), sharex='col', gridspec_kw={'wspace': 0.2, 'hspace': 0.35})
        for i, (tx_name, keys) in enumerate(tx_defs):
            ax_main = axes[i][0]
            ax_delta = axes[i][1]

            ps_r, ys_r = _transaction_rmax_series(wb[rtic_sheet], x_col='period_s', transaction_keys=keys)
            ps_a, ys_a = _transaction_rmax_series(wb[ada_sheet], x_col='period_s', transaction_keys=keys)
            ks, rtic_y, ada_y = _align_by_x(ps_r, ys_r, ps_a, ys_a)

            freq_r = [1.0 / p for p in ps_r if p != 0]
            freq_a = [1.0 / p for p in ps_a if p != 0]

            if freq_r and ys_r:
                ax_main.plot(freq_r, ys_r[:len(freq_r)], marker='o', linewidth=2.0, markersize=5, label=rtic_sheet)
            if freq_a and ys_a:
                ax_main.plot(freq_a, ys_a[:len(freq_a)], marker='s', linestyle='--', linewidth=2.0, markersize=5, label=ada_sheet)

            if ks:
                freq_k = [1.0 / p for p in ks if p != 0]
                delta = [r - a for r, a in zip(rtic_y, ada_y)]
                ax_delta.plot(freq_k, delta[:len(freq_k)], marker='d', color='purple', linewidth=1.8, markersize=4,
                              label='Δ RTIC − Ada')

            ax_main.set_xscale('log')
            ax_delta.set_xscale('log')
            ax_main.set_ylabel(f'{tx_name} response (s)', fontsize=10, fontweight='bold')
            ax_delta.set_ylabel(f'Δ {tx_name} (s)', fontsize=10, fontweight='bold')
            ax_main.set_title(f'{tx_name}: response', fontsize=11, fontweight='bold')
            ax_delta.set_title(f'{tx_name}: delta', fontsize=11, fontweight='bold')
            ax_main.grid(True, alpha=0.35)
            ax_delta.grid(True, alpha=0.35)
            ax_delta.axhline(y=0, color='black', linewidth=1)
            ax_main.legend(fontsize=8, loc='best')
            ax_delta.legend(fontsize=8, loc='best')

        axes[-1][0].set_xlabel('System Frequency (Hz)', fontsize=11, fontweight='bold')
        axes[-1][1].set_xlabel('System Frequency (Hz)', fontsize=11, fontweight='bold')
        fig.suptitle(f'Experiment III (Final): RP/OCP/ALR response-time multigraph + delta ({family})', fontsize=14, fontweight='bold')
        fig.subplots_adjust(top=0.92, bottom=0.08, left=0.08, right=0.98)

        graph_name = f'experiment_iii_transaction_response_multigraph_{family}.png'
        plt.savefig(graphs_dir / graph_name, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"✓ Saved: {graph_name}")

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
    # Graph 5: Min Sustainable Period by R_max vs Deadlines (Independent/Offset)
    # =========================================================================
    print(f"\nGenerating: experiment_iii_min_sustainable_period_rmax.png")

    family_model_pairs = [
        ('independent', ['rtic_independent', 'ada_independent']),
        ('offset', ['rtic_offset', 'ada_offset']),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6), sharey=True)
    any_family_data = False

    for ax, (family, model_pair) in zip(axes, family_model_pairs):
        values: list[float] = []
        labels: list[str] = []
        raw_periods: list[float | None] = []

        for model_name in model_pair:
            if model_name not in wb.sheetnames or model_name not in models:
                continue
            min_period = _min_sustainable_period_by_rmax(wb[model_name], x_col='period_s')
            labels.append('RTIC' if model_name.startswith('rtic_') else 'Ada')
            raw_periods.append(min_period)
            values.append(min_period if min_period is not None else 0.0)

        if labels:
            any_family_data = True
            colors = ['#2ca02c' if lbl == 'RTIC' else '#1f77b4' for lbl in labels]
            bars = ax.bar(labels, values, color=colors, alpha=0.85, edgecolor='black', linewidth=1.2)
            for bar, p in zip(bars, raw_periods):
                label = f'{p:.4f}s' if p is not None else 'N/A'
                height = bar.get_height()
                y = height + (max(values) * 0.02 if max(values) > 0 else 0.01)
                ax.text(bar.get_x() + bar.get_width() / 2, y, label, ha='center', va='bottom', fontsize=10, fontweight='bold')
        else:
            ax.text(0.5, 0.5, 'No data', transform=ax.transAxes, ha='center', va='center', fontsize=10)

        ax.set_title(f'{family.capitalize()} models', fontsize=12, fontweight='bold')
        ax.grid(True, axis='y', alpha=0.3)
        ax.set_xlabel('Framework', fontsize=11, fontweight='bold')

    axes[0].set_ylabel('Min sustainable period (s)', fontsize=12, fontweight='bold')
    fig.suptitle('Experiment III: Min Sustainable Period from R_max vs Deadlines\n(Lower period = better overhead efficiency)',
                 fontsize=13, fontweight='bold')
    fig.subplots_adjust(top=0.84, bottom=0.12, left=0.08, right=0.98, wspace=0.20)

    if any_family_data:
        graph_file = graphs_dir / 'experiment_iii_min_sustainable_period_rmax.png'
        plt.savefig(graph_file, dpi=300, bbox_inches='tight')
        print(f"✓ Saved: experiment_iii_min_sustainable_period_rmax.png")
    plt.close()

    wb.close()
    print(f"\n✓ All Experiment III graphs saved to: {graphs_dir}")

    # Comparison-focused graphs (RTIC vs Ada)
    generate_comparative_graphs_experiment_iii(excel_file, out_dir)
