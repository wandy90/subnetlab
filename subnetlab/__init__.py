"""SubnetLab — a stress-testing simulator for Bittensor subnet incentive
mechanisms (Yuma Consensus), built for mechanism designers.

Standard library only. See the project README for the model notes.
"""

from .engine import Engine, EngineConfig, RunResult
from .scenarios import SCENARIOS, get_scenario
from .yuma import YumaParams, yuma_epoch

__version__ = "0.1.0"
__all__ = [
    "Engine",
    "EngineConfig",
    "RunResult",
    "SCENARIOS",
    "get_scenario",
    "YumaParams",
    "yuma_epoch",
]
