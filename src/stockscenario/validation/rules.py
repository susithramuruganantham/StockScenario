"""ERP business rule validators for StockScenario models and results."""

from __future__ import annotations

from stockscenario.core.results import ScenarioResult
from stockscenario.models.inventory import InventoryState
from stockscenario.models.production import ProductionOrder
from stockscenario.models.quality import QualityBatch
from stockscenario.models.supplier import Supplier

_VALID_BATCH_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"pending", "passed", "failed", "quarantined"},
    "quarantined": {"quarantined", "passed", "failed"},
    "failed": {"failed", "quarantined"},
    "passed": {"passed", "quarantined"},
}

_VALID_MODULES: set[str] = {"inventory", "supplier", "production", "quality", "general"}


class ValidationRules:
    """Collection of domain validation checks across ERP modules."""

    @staticmethod
    def validate_inventory(state: InventoryState) -> list[str]:
        """Validate inventory quantities, reorder points, and safety stock levels."""
        violations: list[str] = []
        for item_id, item in state.items.items():
            if item.quantity_on_hand < 0:
                violations.append(
                    f"Inventory[{item_id}]: quantity_on_hand ({item.quantity_on_hand}) must be >= 0."
                )
            if item.reorder_point <= 0:
                violations.append(
                    f"Inventory[{item_id}]: reorder_point ({item.reorder_point}) must be > 0."
                )
            if item.safety_stock < 0:
                violations.append(
                    f"Inventory[{item_id}]: safety_stock ({item.safety_stock}) must be >= 0."
                )
            if item.unit_cost < 0:
                violations.append(
                    f"Inventory[{item_id}]: unit_cost ({item.unit_cost}) must be >= 0."
                )
            if item.lead_time_days < 0:
                violations.append(
                    f"Inventory[{item_id}]: lead_time_days ({item.lead_time_days}) must be >= 0."
                )
        return violations

    @staticmethod
    def validate_supplier(supplier: Supplier) -> list[str]:
        """Validate supplier reliability score and lead time parameters."""
        violations: list[str] = []
        sid = supplier.supplier_id
        if not (0.0 <= supplier.reliability_score <= 1.0):
            violations.append(
                f"Supplier[{sid}]: reliability_score ({supplier.reliability_score}) must be in [0, 1]."
            )
        if supplier.avg_lead_time_days <= 0:
            violations.append(
                f"Supplier[{sid}]: avg_lead_time_days ({supplier.avg_lead_time_days}) must be > 0."
            )
        if supplier.lead_time_variance_days < 0:
            violations.append(
                f"Supplier[{sid}]: lead_time_variance_days ({supplier.lead_time_variance_days}) must be >= 0."
            )
        if supplier.min_order_quantity < 0:
            violations.append(
                f"Supplier[{sid}]: min_order_quantity ({supplier.min_order_quantity}) must be >= 0."
            )
        return violations

    @staticmethod
    def validate_production(order: ProductionOrder) -> list[str]:
        """Validate production schedule ordering, quantities, and defect rate bounds."""
        violations: list[str] = []
        oid = order.order_id
        if order.start_date > order.end_date:
            violations.append(
                f"ProductionOrder[{oid}]: start_date ({order.start_date}) must be <= end_date ({order.end_date})."
            )
        if not (0.0 <= order.defect_rate <= 1.0):
            violations.append(
                f"ProductionOrder[{oid}]: defect_rate ({order.defect_rate}) must be in [0, 1]."
            )
        if order.quantity <= 0:
            violations.append(
                f"ProductionOrder[{oid}]: quantity ({order.quantity}) must be > 0."
            )
        if order.actual_output < 0:
            violations.append(
                f"ProductionOrder[{oid}]: actual_output ({order.actual_output}) must be >= 0."
            )
        return violations

    @staticmethod
    def validate_quality(
        batch: QualityBatch,
        previous_status: str | None = None,
    ) -> list[str]:
        """Validate batch defect rate threshold (< 5%) and status transitions."""
        violations: list[str] = []
        bid = batch.batch_id

        if batch.quantity <= 0:
            violations.append(
                f"QualityBatch[{bid}]: quantity ({batch.quantity}) must be > 0."
            )
        if batch.defect_quantity < 0 or batch.defect_quantity > batch.quantity:
            violations.append(
                f"QualityBatch[{bid}]: defect_quantity ({batch.defect_quantity}) must be between 0 and quantity ({batch.quantity})."
            )
        if batch.defect_rate >= 0.05:
            violations.append(
                f"QualityBatch[{bid}]: defect_rate ({batch.defect_rate:.2%}) exceeds 5% threshold (< 0.05)."
            )
        if batch.status == "passed" and batch.defect_rate >= 0.05:
            violations.append(
                f"QualityBatch[{bid}]: batch cannot have status 'passed' with defect_rate >= 5%."
            )
        if previous_status is not None:
            allowed_next = _VALID_BATCH_TRANSITIONS.get(previous_status, set())
            if batch.status not in allowed_next:
                violations.append(
                    f"QualityBatch[{bid}]: invalid status transition '{previous_status}' -> '{batch.status}'."
                )
        return violations

    @staticmethod
    def validate_scenario_result(result: ScenarioResult) -> list[str]:
        """Validate structural and logical integrity of a ScenarioResult."""
        violations: list[str] = []
        if not result.scenario_name or not result.scenario_name.strip():
            violations.append("ScenarioResult: scenario_name must be non-empty.")
        if result.module.lower() not in _VALID_MODULES:
            violations.append(
                f"ScenarioResult[{result.scenario_name}]: unknown module '{result.module}'."
            )
        if result.simulation_days <= 0:
            violations.append(
                f"ScenarioResult[{result.scenario_name}]: simulation_days ({result.simulation_days}) must be > 0."
            )
        if result.execution_time_ms < 0:
            violations.append(
                f"ScenarioResult[{result.scenario_name}]: execution_time_ms ({result.execution_time_ms}) must be >= 0."
            )
        if result.status == "success" and result.violations:
            violations.append(
                f"ScenarioResult[{result.scenario_name}]: status cannot be 'success' when domain violations exist."
            )
        for idx, event in enumerate(result.events):
            if event.timestamp < 0:
                violations.append(
                    f"ScenarioResult[{result.scenario_name}]: event[{idx}] has negative timestamp ({event.timestamp})."
                )
        return violations
