"""Re-export: the model-A European quadrature moved to amopt.validation.model_a_reference in
Phase 2 (used by the synthetic market generator); tests keep importing it from here."""

from amopt.validation.model_a_reference import european_model_a

__all__ = ["european_model_a"]
