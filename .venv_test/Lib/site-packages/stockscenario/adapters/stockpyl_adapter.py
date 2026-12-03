"""Optional Stockpyl inventory optimization adapter for StockScenario."""

from __future__ import annotations

import logging
import math
from typing import Any

from stockscenario.adapters.base import BaseAdapter
from stockscenario.models.inventory import InventoryItem

logger = logging.getLogger(__name__)

try:
    import stockpyl
    from stockpyl import eoq as stockpyl_eoq
    from stockpyl import newsvendor as stockpyl_newsvendor

    HAS_STOCKPYL = True
except ImportError:
    stockpyl = None  # type: ignore[assignment]
    stockpyl_eoq = None  # type: ignore[assignment]
    stockpyl_newsvendor = None  # type: ignore[assignment]
    HAS_STOCKPYL = False


class StockpylAdapter(BaseAdapter):
    """Inventory optimization adapter integrating stockpyl when installed."""

    @staticmethod
    def is_available() -> bool:
        """Return True if optional dependency 'stockpyl' is installed."""
        return HAS_STOCKPYL

    def get_name(self) -> str:
        """Return adapter identifier."""
        return "stockpyl"

    def run_simulation(self, scenario: Any, state: Any, **kwargs: Any) -> dict[str, Any]:
        """Run inventory optimization checks on items in state."""
        items: list[InventoryItem] = []
        if isinstance(state, dict) and "inventory" in state:
            inv = state["inventory"]
            if hasattr(inv, "items") and isinstance(inv.items, dict):
                items = list(inv.items.values())
        elif hasattr(state, "items") and isinstance(state.items, dict):
            items = list(state.items.values())
        elif isinstance(state, list):
            items = [i for i in state if isinstance(i, InventoryItem)]

        recommendations = self.optimize_reorder_points(items)
        return {
            "backend": "stockpyl" if HAS_STOCKPYL else "analytical_fallback",
            "optimized_items": recommendations,
            "item_count": len(items),
        }

    def compute_eoq(
        self,
        item: InventoryItem,
        fixed_order_cost: float = 50.0,
        holding_cost_rate: float = 0.2,
    ) -> float:
        """Compute Economic Order Quantity (EOQ) for an inventory item.

        Uses ``stockpyl.eoq.economic_order_quantity`` when stockpyl is installed,
        otherwise falls back to the classic Wilson EOQ formula.
        """
        annual_demand = max(item.demand_rate, 0.0) * 365.0
        holding_cost = max(item.unit_cost * holding_cost_rate, 0.01)

        if annual_demand <= 0:
            return float(item.reorder_quantity)

        if HAS_STOCKPYL and stockpyl_eoq is not None:
            try:
                qty, _cost = stockpyl_eoq.economic_order_quantity(
                    fixed_cost=fixed_order_cost,
                    holding_cost=holding_cost,
                    demand_rate=annual_demand,
                )
                return round(float(qty), 2)
            except (AttributeError, TypeError, ValueError) as exc:
                logger.debug("stockpyl EOQ calculation failed, using analytical fallback: %s", exc)

        # Classic EOQ: sqrt(2 * K * D / h)
        eoq = math.sqrt((2.0 * fixed_order_cost * annual_demand) / holding_cost)
        return round(eoq, 2)

    def optimize_reorder_points(
        self,
        items: list[InventoryItem],
        service_level_z: float = 1.65,
    ) -> dict[str, dict[str, float]]:
        """Compute recommended reorder points, safety stocks, and EOQs for inventory items."""
        results: dict[str, dict[str, float]] = {}
        for item in items:
            daily_demand = max(item.demand_rate, 0.0)
            lead_time = max(float(item.lead_time_days), 1.0)
            demand_std = daily_demand * 0.25  # assume 25% CV when historical sigma not given
            recommended_safety = round(service_level_z * demand_std * math.sqrt(lead_time), 2)
            recommended_rop = round(daily_demand * lead_time + recommended_safety, 2)
            recommended_eoq = self.compute_eoq(item)

            results[item.item_id] = {
                "current_reorder_point": item.reorder_point,
                "recommended_reorder_point": recommended_rop,
                "recommended_safety_stock": recommended_safety,
                "recommended_eoq": recommended_eoq,
            }
        return results
