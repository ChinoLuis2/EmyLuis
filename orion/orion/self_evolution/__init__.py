"""Orion self-evolution — bounded, human-gated recursive self-improvement.

Five subsystems, none of which can change code or promote a skill on their own:

- ``sandbox``            isolated validation of generated code
- ``skill_library``      propose / approve / load dynamic skills (Voyager/BabyAGI)
- ``reflective_memory``  errors -> preventive rules (autonomous, safe)
- ``code_evolver``       restore points, sandboxed patch validation, proposals
- ``rsi_controller``     frozen-evaluator gate + iteration budget + the loop

Code merges are always human-gated; see ``rsi_controller.SAFETY``.
"""

from .code_evolver import CodeEvolver, ValidationResult
from .reflective_memory import ReflectiveMemory
from .rsi_controller import FrozenEvaluators, RSIController, SAFETY
from .skill_library import SkillCandidate, SkillLibrary

__all__ = [
    "CodeEvolver", "ValidationResult",
    "ReflectiveMemory",
    "RSIController", "FrozenEvaluators", "SAFETY",
    "SkillLibrary", "SkillCandidate",
]
