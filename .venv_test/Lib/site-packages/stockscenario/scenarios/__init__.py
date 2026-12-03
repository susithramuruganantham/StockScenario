"""Built-in ERP disruption scenarios across inventory, supplier, production, and quality."""

from stockscenario.scenarios.inventory import DemandSpikeScenario, StockShortageScenario
from stockscenario.scenarios.production import MachineFailureScenario, ProductionDelayScenario
from stockscenario.scenarios.quality import BatchRejectionScenario, DamagedGoodsScenario
from stockscenario.scenarios.supplier import DeliveryDelayScenario, OrderCancellationScenario

ALL_SCENARIO_CLASSES = [
    StockShortageScenario,
    DemandSpikeScenario,
    DeliveryDelayScenario,
    OrderCancellationScenario,
    MachineFailureScenario,
    ProductionDelayScenario,
    DamagedGoodsScenario,
    BatchRejectionScenario,
]

__all__ = [
    "ALL_SCENARIO_CLASSES",
    "BatchRejectionScenario",
    "DamagedGoodsScenario",
    "DeliveryDelayScenario",
    "DemandSpikeScenario",
    "MachineFailureScenario",
    "OrderCancellationScenario",
    "ProductionDelayScenario",
    "StockShortageScenario",
]
