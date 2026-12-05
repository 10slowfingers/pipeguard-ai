from pathlib import Path

import pytest

from app.services.manifest_lineage import ManifestLineageResolver

DBT_PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt_project"


@pytest.fixture(scope="module")
def resolver(tmp_path_factory: pytest.TempPathFactory) -> ManifestLineageResolver:
    work_dir = tmp_path_factory.mktemp("dbt-manifest")
    return ManifestLineageResolver.from_dbt_project(
        dbt_project_dir=DBT_PROJECT_DIR,
        work_dir=work_dir,
    )


def test_explicit_dbt_meta_is_resolved_directly(resolver: ManifestLineageResolver) -> None:
    fraud = resolver.resolve_model("fraud_features")
    assert fraud.tier == "critical"
    assert fraud.breach_cost_per_hour == 5000.0
    assert fraud.sla == "06:00"
    assert fraud.domain == "fraud"
    assert fraud.inherited_from is None

    marketing = resolver.resolve_model("marketing_weekly")
    assert marketing.tier == "deferrable"
    assert marketing.breach_cost_per_hour == 0.0
    assert marketing.window == "02:00-07:00"
    assert marketing.domain == "marketing"
    assert marketing.inherited_from is None


def test_untagged_model_inherits_highest_downstream_tier_and_cost(
    resolver: ManifestLineageResolver,
) -> None:
    stg = resolver.resolve_model("stg_orders")
    assert stg.tier == "critical"
    assert stg.breach_cost_per_hour == 5000.0
    assert stg.inherited_from == "fraud_features"
    assert set(stg.downstream_consumers) >= {"fraud_features", "fct_revenue"}
    assert not (DBT_PROJECT_DIR / "target").exists()


def test_unknown_model_falls_back_to_safe_default(resolver: ManifestLineageResolver) -> None:
    unknown = resolver.resolve_model("nonexistent_model")
    assert unknown.tier == "low"
    assert unknown.breach_cost_per_hour == 0.0
    assert unknown.inherited_from is None


def test_lineage_graph_includes_upstream_and_downstream_edges(
    resolver: ManifestLineageResolver,
) -> None:
    graph = resolver.get_lineage("fraud_features")
    edge_pairs = {(e["source_node"], e["target_node"]) for e in graph["edges"]}
    assert ("stg_orders", "fraud_features") in edge_pairs
    assert ("raw_orders", "stg_orders") in edge_pairs
