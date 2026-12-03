# Architecture Overview

StockScenario follows a layered, modular architecture designed around Pydantic v2 domain models, SimPy discrete-event simulation, and cross-module ERP impact analysis.

## System Diagram

```
+-------------------------------------------------------------------+
|                     CLI (Click) / Streamlit UI                    |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                        ScenarioEngine                             |
|  - Settings (Pydantic)     - ScenarioRegistry                     |
|  - ValidationRules         - ImpactAnalyzer                       |
+---------------------------------+---------------------------------+
                                  |
         +------------------------+------------------------+
         |                                                 |
         v                                                 v
+------------------------+                       +------------------+
|    Scenario Plugins    |                       |    Adapters      |
|  - Inventory           |---------------------->|  - SimpyAdapter  |
|  - Supplier            |                       |  - StockpylAdpt  |
|  - Production          |                       +------------------+
|  - Quality             |
+------------------------+
         |
         v
+------------------------+      +-----------------------------------+
|   Domain Models        |      |     Reporting & Export            |
|  - InventoryItem/State |      |  - Reporter (Rich Tables/Panels)  |
|  - Supplier            |      |  - Exporter (JSON/CSV/XLSX/MD/HTML|
|  - ProductionOrder/Mch |      |  - ScenarioComparator             |
|  - QualityBatch        |      +-----------------------------------+
+------------------------+
```

## Cross-Module Cascade Graph

`WorkflowDependencies` models how disruptions propagate across ERP subsystems:

- **Supplier** -> `inventory` (0.90), `production` (0.75)
- **Inventory** -> `production` (0.85), `quality` (0.55)
- **Production** -> `quality` (0.80), `inventory` (0.70)
- **Quality** -> `inventory` (0.85), `production` (0.75)

## Core Execution Lifecycle

1. `ScenarioEngine.run()` resolves the scenario class from `ScenarioRegistry`.
2. State is normalized and isolated via `normalize_erp_state()`.
3. The scenario invokes `SimpyAdapter.run_simulation()` with a `simpy.Environment` process.
4. Discrete `ScenarioEvent` records are emitted with severity and `cascades_to` metadata.
5. `ValidationRules` validates post-simulation ERP entities and the `ScenarioResult`.
6. `ImpactAnalyzer` aggregates cross-module risk scores (0-100), critical path, and mitigation recommendations.
