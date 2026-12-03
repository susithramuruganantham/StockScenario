"""Interactive Streamlit dashboard for StockScenario ERP disruption testing."""

from __future__ import annotations

try:
    import streamlit as st
except ImportError:
    st = None


def main() -> None:
    """Launch the StockScenario Streamlit dashboard or display install instructions."""
    if st is None:
        print(
            "Streamlit is not installed.\n"
            "The dashboard ships in the source repository only (it is not part of the wheel).\n"
            "From a source checkout, install the dashboard dependencies with:\n"
            '    pip install -e ".[dashboard]"\n'
            "Then run:\n"
            "    streamlit run dashboard/app.py"
        )
        return

    import pandas as pd

    from stockscenario.config import Settings
    from stockscenario.core.engine import ScenarioEngine
    from stockscenario.models import create_default_state
    from stockscenario.validation.rules import ValidationRules

    st.set_page_config(
        page_title="StockScenario ERP Disruption Dashboard",
        layout="wide",
    )
    st.title("StockScenario - ERP Disruption & Scenario Validation")

    engine = ScenarioEngine()
    registry = engine.get_registry()
    available_scenarios = [item["name"] for item in registry.list_all()]

    with st.sidebar:
        st.header("Simulation Parameters")
        selected_scenario = st.selectbox("Select Scenario", available_scenarios)
        days = st.slider("Simulation Horizon (Days)", min_value=5, max_value=90, value=30)
        seed = st.number_input("Random Seed", min_value=0, max_value=100000, value=42)
        items_count = st.slider("Affected Items / Scope Count", min_value=1, max_value=6, value=2)
        run_all_flag = st.checkbox("Run All 8 Scenarios for Cross-Module Impact", value=False)
        run_button = st.button("Run Simulation", type="primary")

    cfg = Settings(simulation_days=int(days), random_seed=int(seed))
    run_engine = ScenarioEngine(config=cfg)

    if run_button or "last_results" not in st.session_state:
        if run_all_flag:
            results = run_engine.run_all()
        else:
            kwargs: dict[str, int] = {}
            if selected_scenario == "stock_shortage":
                kwargs["shortage_count"] = int(items_count)
            elif selected_scenario == "machine_failure":
                kwargs["machine_count"] = min(3, int(items_count))
            elif selected_scenario == "batch_rejection":
                kwargs["rejected_count"] = min(4, int(items_count))
            results = [run_engine.run(selected_scenario, **kwargs)]
        st.session_state["last_results"] = results

    results = st.session_state["last_results"]
    primary_result = results[0]
    analysis = run_engine.analyze_impact(results)

    tab_results, tab_timeline, tab_impact, tab_validation = st.tabs(
        ["Scenario Results", "Event Timeline", "Impact Analysis", "Validation Report"]
    )

    with tab_results:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Scenario", primary_result.scenario_name)
        col2.metric("Status", primary_result.status.upper())
        col3.metric("Events", len(primary_result.events))
        col4.metric("Risk Score", f"{analysis['risk_score']}/100")

        st.subheader("Scenario Metrics")
        metrics_df = pd.DataFrame(
            [{"Metric": k, "Value": str(v)} for k, v in primary_result.metrics.items()]
        )
        st.dataframe(metrics_df, use_container_width=True)

        numeric_metrics = {
            k: float(v)
            for k, v in primary_result.metrics.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        }
        if numeric_metrics:
            chart_df = pd.DataFrame.from_dict(numeric_metrics, orient="index", columns=["Value"])
            st.bar_chart(chart_df)

    with tab_timeline:
        st.subheader("Discrete Event Timeline")
        timeline_rows = []
        for res in results:
            for ev in res.events:
                timeline_rows.append(
                    {
                        "Scenario": res.scenario_name,
                        "Day": ev.timestamp,
                        "Module": ev.module,
                        "Event Type": ev.event_type,
                        "Severity": ev.severity,
                        "Affected Items": ", ".join(ev.affected_items),
                        "Cascades To": ", ".join(ev.cascades_to),
                    }
                )
        if timeline_rows:
            st.dataframe(pd.DataFrame(timeline_rows), use_container_width=True)
        else:
            st.info("No events recorded in the selected simulation.")

    with tab_impact:
        st.subheader("Cross-Module Impact Analysis")
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Financial Impact", f"${analysis['total_financial_impact']:,.2f}")
        c2.metric("Recovery Estimate", f"{analysis['recovery_time_estimate_days']} days")
        c3.metric("Critical Path", " -> ".join(analysis["critical_path"]) or "None")

        cross_df = pd.DataFrame.from_dict(analysis["cross_module_impact"], orient="index")
        st.dataframe(cross_df, use_container_width=True)
        if not cross_df.empty and "severity_score" in cross_df.columns:
            st.bar_chart(cross_df[["severity_score"]])

        st.subheader("Recommendations")
        for rec in analysis.get("recommendations", []):
            st.write(f"- {rec}")

    with tab_validation:
        st.subheader("Domain & Result Validation")
        sample_state = create_default_state(seed=int(seed))
        inv_violations = ValidationRules.validate_inventory(sample_state["inventory"])
        all_violations = list(inv_violations)
        for res in results:
            all_violations.extend(res.violations)

        if all_violations:
            for v in all_violations:
                st.error(v)
        else:
            st.success("All domain validation checks passed with zero violations.")


if __name__ == "__main__":
    main()
