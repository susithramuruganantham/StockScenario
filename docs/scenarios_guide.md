# Scenarios Guide

StockScenario ships with 8 built-in disruption scenarios across 4 ERP modules.

## Inventory Scenarios

### 1. `stock_shortage` (`StockShortageScenario`)
- **Parameters**: `shortage_count: int = 2`, `affected_item_ids: list[str]`, `emergency_premium_rate: float = 0.35`, `lost_sales_margin: float = 0.25`
- **Key Metrics**: `stockout_items_count`, `total_financial_impact`, `recovery_days`, `affected_production_orders`

### 2. `demand_spike` (`DemandSpikeScenario`)
- **Parameters**: `spike_multiplier: float = 2.5` (typically 1.5-5.0), `target_items: list[str]`
- **Key Metrics**: `spike_multiplier`, `days_until_stockout`, `emergency_orders_triggered`, `total_additional_cost`

## Supplier Scenarios

### 3. `delivery_delay` (`DeliveryDelayScenario`)
- **Parameters**: `delay_days: int = 7`, `supplier_id: str`
- **Key Metrics**: `delay_days`, `affected_items`, `production_impact_days`, `financial_impact`

### 4. `order_cancellation` (`OrderCancellationScenario`)
- **Parameters**: `supplier_id: str`, `cancel_all: bool = False`
- **Key Metrics**: `cancelled_orders`, `sourcing_gap_units`, `alternative_found`, `cost_premium`

## Production Scenarios

### 5. `machine_failure` (`MachineFailureScenario`)
- **Parameters**: `down_days: int = 5`, `machine_count: int = 1`, `machine_ids: list[str]`
- **Key Metrics**: `machines_failed`, `capacity_loss_percent`, `affected_orders`, `repair_cost_estimate`

### 6. `production_delay` (`ProductionDelayScenario`)
- **Parameters**: `delay_days: int = 4`, `order_ids: list[str]`, `sla_buffer_days: float = 2.0`
- **Key Metrics**: `delayed_orders`, `avg_delay_days`, `sla_breaches`, `customer_impact_score`

## Quality Scenarios

### 7. `damaged_goods` (`DamagedGoodsScenario`)
- **Parameters**: `damage_percent: float = 15.0`, `quarantine_days: int = 5`, `target_items: list[str]`
- **Key Metrics**: `damaged_units`, `damage_percent`, `claim_value`, `quarantine_days`

### 8. `batch_rejection` (`BatchRejectionScenario`)
- **Parameters**: `rejected_count: int = 2`, `defect_rate: float = 0.12`, `rework_ratio: float = 0.6`, `batch_ids: list[str]`
- **Key Metrics**: `rejected_batches`, `rework_cost`, `scrap_value`, `supply_gap`
