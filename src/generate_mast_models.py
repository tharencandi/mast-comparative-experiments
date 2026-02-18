#!/usr/bin/env python3
"""
MAST Model Generator
====================
Generates real-time system models for RTIC and Ada frameworks.

Loads WCET values from wcet_values.json and substitutes them into
template files to generate complete MAST models.

Templates are stored in templates/ directory for easy editing.

Supports WCET scaling for experiments - can scale workload operations
by a factor k while keeping system operations constant.
"""

import json
import os
import sys
import argparse
import logging
import re
from pathlib import Path
from copy import deepcopy
from typing import Optional


def load_wcet_values(script_dir):
    """Load WCET configuration from JSON file."""

    wcet_file = Path(script_dir).parent / 'wcet_values.json'
    with open(wcet_file, 'r') as f:
        data = json.load(f)
    return data


def load_template(script_dir, template_name):
    """Load a template file from templates/ directory."""
    template_path = os.path.join(script_dir, 'templates', f'{template_name}.mst')
    with open(template_path, 'r') as f:
        return f.read()


def setup_logging(script_dir):
    """Configure logging to console and file."""
    project_dir = Path(script_dir).parent
    log_dir = project_dir / 'out' / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / 'generate_mast_models.log'

    logger = logging.getLogger("mast.generate")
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


def find_template_placeholders(template_text):
    """Return list of (kind, key) placeholders like {ops['key']} or {pr['key']}"""
    pattern = re.compile(r"\{(pr|ops)\['([^']+)'\]\}")
    return pattern.findall(template_text)


def validate_template_placeholders(template_text, wcet_dict, template_name, logger):
    """Validate all placeholders exist in wcet_dict, raise on missing."""
    missing = []
    placeholders = find_template_placeholders(template_text)
    for kind, key in placeholders:
        if kind == 'pr' and key not in wcet_dict['processing_resources']:
            missing.append(f"pr['{key}']")
        if kind == 'ops' and key not in wcet_dict['operations']:
            missing.append(f"ops['{key}']")

    if missing:
        logger.error(
            "Missing WCET keys for template %s: %s",
            template_name,
            ", ".join(sorted(set(missing)))
        )
        raise ValueError(
            f"Missing WCET keys in template {template_name}: {', '.join(sorted(set(missing)))}"
        )


def scale_wcet_data(wcet_data, scale_factor=1.0):
    """
    Scale workload operation WCETs by a factor while keeping system operations constant.
    
    Workload operations are identified by containing 'small_whetstone' (Ada) or
    'workload' (RTIC) or specific k factors ('_rp_', '_ocp_', '_alr_') in their name.
    System operations (communication, interrupts, context switches) remain unchanged.
    
    Args:
        wcet_data: Original WCET configuration
        scale_factor: Multiplicative factor for workload operations (e.g., 2.0 doubles WCET)
    
    Returns:
        Scaled WCET configuration (deep copy)
    """
    if scale_factor == 1.0:
        return wcet_data
    
    scaled_data = deepcopy(wcet_data)
    
    # Identify workload operation keywords:
    # - 'small_whetstone' for Ada
    # - 'workload' for RTIC
    workload_keywords = ['small_whetstone', 'workload']
    
    for framework in ['rtic', 'RTIC_Ada_workloads', 'ada']:
        if framework not in scaled_data:
            continue
            
        operations = scaled_data[framework]['operations']
        
        for op_name, op_value in operations.items():
            # Check if this is a workload operation
            is_workload = any(keyword in op_name.lower() for keyword in workload_keywords)
            
            if is_workload:
                # Scale the WCET value
                original_value = float(op_value)
                scaled_value = original_value * scale_factor
                operations[op_name] = f"{scaled_value:.6E}"
    
    return scaled_data


def scale_wcet_data_with_workload_factors(wcet_data, workload_scales, frameworks=None):
    """
    Scale workload WCETs by independent factors for RP/OCP/ALR.

    Args:
        wcet_data: Original WCET configuration
        workload_scales: dict with keys 'rp', 'ocp', 'alr' and numeric factors
        frameworks: list of frameworks to apply (default: rtic, RTIC_Ada_workloads, ada)

    Returns:
        Scaled WCET configuration (deep copy)
    """
    if not workload_scales:
        return wcet_data

    if frameworks is None:
        frameworks = ['rtic', 'RTIC_Ada_workloads', 'ada']

    scaled_data = deepcopy(wcet_data)

    # Map workload operations: RTIC uses '_workload' suffix, Ada uses '_small_whetstone' suffix
    workload_map = {
        'rp_workload': workload_scales.get('rp', 1.0),
        'rp_small_whetstone': workload_scales.get('rp', 1.0),
        'ocp_workload': workload_scales.get('ocp', 1.0),
        'ocp_small_whetstone': workload_scales.get('ocp', 1.0),
        'alr_workload': workload_scales.get('alr', 1.0),
        'alr_small_whetstone': workload_scales.get('alr', 1.0),
    }

    for framework in frameworks:
        if framework not in scaled_data:
            continue

        operations = scaled_data[framework]['operations']
        for op_key, factor in workload_map.items():
            if op_key in operations and factor is not None:
                original_value = float(operations[op_key])
                scaled_value = original_value * float(factor)
                operations[op_key] = f"{scaled_value:.6E}"

    return scaled_data


def apply_same_whetstone_wcet(
        wcet_data,
        *,
        source_profile: str = 'ada',
        target_profiles: list[str] | None = None,
):
        """Force a consistent *workload* WCET across RTIC and Ada.

        Motivation:
            The RTIC and Ada implementations can have different measured Whetstone WCET
            due to differing math/runtime libraries. For experiments focused on
            *runtime overhead* differences, we want the computational workload to be
            identical so it is not a confounding factor.

        Policy implemented here:
            Use Ada's measured Whetstone WCET values as the canonical workload, and
            overwrite the RTIC workload operations (rp/ocp/alr) with those values.

        Notes:
            - This function does not scale anything; it only harmonizes baseline
                workload WCETs.
            - It returns a deep-copied dict.
        """

        if target_profiles is None:
            target_profiles = ['rtic']

        if source_profile not in wcet_data:
                raise ValueError(f"Source WCET profile '{source_profile}' not found")

        scaled_data = deepcopy(wcet_data)
        src_ops = scaled_data[source_profile].get('operations', {})

        # Map RTIC workload keys -> Ada whetstone keys
        mapping = {
                'rp_workload': 'rp_small_whetstone',
                'ocp_workload': 'ocp_small_whetstone',
                'alr_workload': 'alr_small_whetstone',
        }

        for profile in target_profiles:
                if profile not in scaled_data:
                        continue
                tgt_ops = scaled_data[profile].get('operations', {})
                for rtic_key, ada_key in mapping.items():
                        if ada_key in src_ops and rtic_key in tgt_ops:
                                tgt_ops[rtic_key] = src_ops[ada_key]

        return scaled_data


def substitute_values(template, wcet_dict):
    """
    Substitute WCET values into template.
    
    Template uses placeholder style: {pr['key']} and {ops['key']}
    """
    pr = wcet_dict['processing_resources']
    ops = wcet_dict['operations']
    
    result = template
    
    # Substitute processing_resources
    for key, value in pr.items():
        result = result.replace(f"{{pr['{key}']}}", str(value))
    
    # Substitute operations
    for key, value in ops.items():
        result = result.replace(f"{{ops['{key}']}}", str(value))
    
    return result


def modify_periods_and_deadlines(template_text, period_scale_factor):
    """
    Modify period and deadline values in the template by a scaling factor.
    
    For Experiment III: Decreasing periods to test overhead efficiency.
    The period_scale_factor decreases the period (e.g., 0.5 = half the original period).
    Deadlines are maintained proportionally (e.g., if deadline was 50% of period, it stays 50%).
    
    Args:
        template_text: Original template text
        period_scale_factor: Multiplicative factor for periods (< 1.0 decreases period)
    
    Returns:
        Modified template text with scaled periods and proportional deadlines
    """
    import re
    
    result = template_text
    
    # Pattern to match Period lines: Period => <value>,
    period_pattern = r'(Period\s*=>\s*)([0-9]+\.[0-9]+)(\s*,)'
    
    def scale_period(match):
        prefix = match.group(1)
        original_period = float(match.group(2))
        suffix = match.group(3)
        new_period = original_period * period_scale_factor
        return f"{prefix}{new_period:.6f}{suffix}"
    
    result = re.sub(period_pattern, scale_period, result, flags=re.IGNORECASE)
    
    # Pattern to match Deadline lines: Deadline => <value>,
    deadline_pattern = r'(Deadline\s*=>\s*)([0-9]+\.[0-9]+)(\s*,)'
    
    def scale_deadline(match):
        prefix = match.group(1)
        original_deadline = float(match.group(2))
        suffix = match.group(3)
        new_deadline = original_deadline * period_scale_factor
        return f"{prefix}{new_deadline:.6f}{suffix}"
    
    result = re.sub(deadline_pattern, scale_deadline, result, flags=re.IGNORECASE)
    
    # Pattern to match Min_Interarrival lines: Min_Interarrival => <value>
    interarrival_pattern = r'(Min_Interarrival\s*=>\s*)([0-9]+\.[0-9]+)(\s*[,\)])'
    
    def scale_interarrival(match):
        prefix = match.group(1)
        original_value = float(match.group(2))
        suffix = match.group(3)
        new_value = original_value * period_scale_factor
        return f"{prefix}{new_value:.6f}{suffix}"
    
    result = re.sub(interarrival_pattern, scale_interarrival, result, flags=re.IGNORECASE)
    
    return result


def generate_and_save_models(
    script_dir,
    wcet_data,
    experiment_id=None,
    rtic_profile='rtic',
    models_to_generate=None,
    period_scale_factor=1.0,
    models_root: Optional[Path] = None,
):
    """Generate models and save to output directories.
    
    Args:
        script_dir: Path to script directory
        wcet_data: WCET configuration data
        experiment_id: Identifier for output filename
        rtic_profile: RTIC profile to use from wcet_data
        models_to_generate: List of model names to generate, or None for all
                           Valid: ['rtic_independent', 'rtic_offset', 'ada_independent', 'ada_offset']
        period_scale_factor: Scaling factor for periods and deadlines (for Experiment III)
    """
    logger = setup_logging(script_dir)

    # Models folder is one level up from script_dir unless overridden.
    models_folder = models_root if models_root is not None else (Path(script_dir).parent / 'models')

    if rtic_profile not in wcet_data:
        raise ValueError(
            f"RTIC WCET profile '{rtic_profile}' not found in wcet_values.json"
        )
    
    # For Ada models: use 'ada' profile from wcet_data (which may already be scaled)
    # This ensures Ada models receive the same scaling as RTIC models
    if 'ada' not in wcet_data:
        raise ValueError("'ada' WCET profile not found in wcet_values.json")
    
    # Define all possible models with output paths
    all_models = {
        'rtic_independent': {
            'wcet_key': rtic_profile,
            'output_path': models_folder / 'rtic_independent' / (f'{experiment_id}.txt' if experiment_id else 'base.txt'),
        },
        'rtic_offset': {
            'wcet_key': rtic_profile,
            'output_path': models_folder / 'rtic_offset' / (f'{experiment_id}.txt' if experiment_id else 'base.txt'),
        },
        'ada_independent': {
            'wcet_key': 'ada',
            'output_path': models_folder / 'ada_independent' / (f'{experiment_id}.txt' if experiment_id else 'base.txt'),
        },
        'ada_offset': {
            'wcet_key': 'ada',
            'output_path': models_folder / 'ada_offset' / (f'{experiment_id}.txt' if experiment_id else 'base.txt'),
        },
    }
    
    # Filter to only requested models
    if models_to_generate is None:
        models = all_models
    else:
        models = {name: config for name, config in all_models.items() if name in models_to_generate}
        if not models:
            raise ValueError(f"No valid models specified. Got: {models_to_generate}")
    
    results = {}
    
    for template_name, config in models.items():
        # Load template
        template = load_template(script_dir, template_name)
        
        # Get appropriate WCET dictionary
        wcet_dict = {
            'processing_resources': wcet_data[config['wcet_key']]['processing_resources'],
            'operations': wcet_data[config['wcet_key']]['operations'],
        }
        
        # Validate placeholders before substitution
        validate_template_placeholders(template, wcet_dict, template_name, logger)

        # Substitute values
        model = substitute_values(template, wcet_dict)
        
        # Apply period scaling if requested (for Experiment III)
        if period_scale_factor != 1.0:
            model = modify_periods_and_deadlines(model, period_scale_factor)

        # Check for unresolved placeholders after substitution
        unresolved = find_template_placeholders(model)
        if unresolved:
            unresolved_keys = [f"{kind}['{key}']" for kind, key in unresolved]
            logger.error(
                "Unresolved placeholders after substitution for %s: %s",
                template_name,
                ", ".join(sorted(set(unresolved_keys)))
            )
            raise ValueError(
                f"Unresolved placeholders in {template_name}: {', '.join(sorted(set(unresolved_keys)))}"
            )
        
        # Save output
        output_path = config['output_path']
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, 'w') as f:
            f.write(model)

        logger.info(
            "Generated %s -> %s (%d bytes)",
            template_name,
            output_path,
            len(model),
        )
        
        results[template_name] = {
            'path': output_path,
            'size': len(model),
        }
    
    return results


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Generate MAST real-time system models with optional WCET scaling'
    )
    parser.add_argument(
        '--scale', '-s',
        type=float,
        default=1.0,
        help='Scaling factor for workload operations (default: 1.0)'
    )
    parser.add_argument(
        '--experiment-id', '-e',
        type=str,
        default=None,
        help='Experiment identifier for output files (e.g., "k1.5" or "baseline")'
    )
    parser.add_argument(
        '--quiet', '-q',
        action='store_true',
        help='Suppress detailed output'
    )
    parser.add_argument(
        '--rtic-profile',
        type=str,
        default='rtic',
        help='RTIC WCET profile to use (default: rtic)'
    )
    
    args = parser.parse_args()
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
   
    # Load WCET configuration
    wcet_data = load_wcet_values(script_dir)
    
    # Apply scaling if requested
    if args.scale != 1.0:
        wcet_data = scale_wcet_data(wcet_data, args.scale)
        if not args.quiet:
            print(f"Scaling workload operations by factor: {args.scale}")

    # Generate and save all models
    results = generate_and_save_models(
        script_dir,
        wcet_data,
        experiment_id=args.experiment_id,
        rtic_profile=args.rtic_profile,
    )
    
    if not args.quiet:
        # Print summary
        print("\n" + "="*80)
        print("MAST MODEL GENERATION COMPLETE")
        if args.scale != 1.0:
            print(f"Scaling Factor: {args.scale}")
        if args.experiment_id:
            print(f"Experiment ID: {args.experiment_id}")
        print("="*80)
        
        for template_name, info in results.items():
            print(f"\n{template_name.upper()}")
            print(f"  Output: {info['path']}")
            print(f"  Size:   {info['size']:,} bytes")
        
        print("\n" + "="*80)
    
    return results


if __name__ == "__main__":
    main()
