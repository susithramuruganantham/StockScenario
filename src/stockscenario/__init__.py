"""StockScenario: ERP Disruption Testing & Business Scenario Validation Toolkit."""

from importlib import metadata as _metadata

from stockscenario.config import Settings
from stockscenario.core.engine import ScenarioEngine
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.registry import ScenarioRegistry
from stockscenario.core.results import ScenarioResult
from stockscenario.reporting.exporters import Exporter
from stockscenario.reporting.reporter import Reporter
from stockscenario.scenarios import (
    BatchRejectionScenario,
    DamagedGoodsScenario,
    DeliveryDelayScenario,
    DemandSpikeScenario,
    MachineFailureScenario,
    OrderCancellationScenario,
    ProductionDelayScenario,
    StockShortageScenario,
)
from stockscenario.validation.comparator import ScenarioComparator
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies
from stockscenario.workflows.impact_analyzer import ImpactAnalyzer

try:
    __version__ = _metadata.version("stockscenario")
except _metadata.PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.1.0"

__all__ = [
    "BatchRejectionScenario",
    "DamagedGoodsScenario",
    "DeliveryDelayScenario",
    "DemandSpikeScenario",
    "Exporter",
    "ImpactAnalyzer",
    "MachineFailureScenario",
    "OrderCancellationScenario",
    "ProductionDelayScenario",
    "Reporter",
    "ScenarioComparator",
    "ScenarioEngine",
    "ScenarioEvent",
    "ScenarioRegistry",
    "ScenarioResult",
    "Settings",
    "StockShortageScenario",
    "ValidationRules",
    "WorkflowDependencies",
    "__version__",
]
