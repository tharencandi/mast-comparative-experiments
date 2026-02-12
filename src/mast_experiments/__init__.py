"""Experiment runners for the MAST project.

This package exists to keep the top-level scripts small and make it easy to add
new experiments without growing a single mega-script.
"""

from .cli import main  # re-export
