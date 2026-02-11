# MAST Model Templates

Template files for generating MAST real-time system models with substituted WCET values.

## Files

- **rtic_independent.mst** - RTIC independent transaction model (simplified, no precedence constraints)
- **rtic_offset.mst** - RTIC offset-based model with precedence-constrained task activation
- **ada_independent.mst** - Ada Ravenscar independent transaction model
- **ada_offset.mst** - Ada Ravenscar offset-based model with precedence constraints

## Template Syntax

Templates use placeholder syntax for WCET value substitution:

```
{pr['key']}  - Processing resource parameters (e.g., worst_isr_switch, system_timer_worst_overhead)
{ops['key']} - Operation WCET values (e.g., rp_small_whetstone, rb_deposit)
```

Example:
```
Worst_ISR_Switch => {pr['worst_isr_switch']},
Worst_Case_Execution_Time => {ops['rp_small_whetstone']},
```

## Editing Models

To modify a model:
1. Edit the corresponding `.mst` file directly (pure MAST syntax)
2. Run `python3 generate_mast_models.py` to regenerate with current WCET values
3. Check `generated_*.txt` files in parent and ada/ directories

## WCET Values

All WCET values are loaded from `wcet_values.json` and organized by framework:
- `wcet_data['rtic']['processing_resources']` → `{pr['key']}`
- `wcet_data['rtic']['operations']` → `{ops['key']}`
- `wcet_data['ada']['processing_resources']` → `{pr['key']}` (for Ada templates)
- `wcet_data['ada']['operations']` → `{ops['key']}` (for Ada templates)

To change WCET values, update `wcet_values.json`, not the templates.
