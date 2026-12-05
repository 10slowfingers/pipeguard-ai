from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TIER_RANK: dict[str, int] = {
    "deferrable": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


@dataclass(frozen=True)
class ModelPolicyMeta:
    model_name: str
    tier: str = "low"
    breach_cost_per_hour: float = 0.0
    sla: str | None = None
    window: str | None = None
    domain: str = "core_etl"
    inherited_from: str | None = None
    downstream_consumers: tuple[str, ...] = ()


class ManifestLineageResolver:
    """Reads dbt manifest.json and inherits downstream pipeguard meta for untagged models."""

    def __init__(self, manifest: dict[str, Any]) -> None:
        self._nodes: dict[str, dict[str, Any]] = manifest.get("nodes", {})
        self._child_map: dict[str, list[str]] = manifest.get("child_map", {})
        self._parent_map: dict[str, list[str]] = manifest.get("parent_map", {})
        self._by_name: dict[str, str] = {
            node["name"]: uid
            for uid, node in self._nodes.items()
            if node.get("resource_type") in {"model", "seed"}
        }

    @classmethod
    def from_manifest_file(cls, manifest_path: Path) -> ManifestLineageResolver:
        return cls(json.loads(manifest_path.read_text(encoding="utf-8")))

    @classmethod
    def from_dbt_project(
        cls,
        dbt_project_dir: Path,
        work_dir: Path = Path("/tmp/pipeguard-manifest"),
    ) -> ManifestLineageResolver:
        prebuilt = dbt_project_dir / "target" / "manifest.json"
        if prebuilt.exists():
            return cls.from_manifest_file(prebuilt)

        target_dir = work_dir / "target"
        log_dir = work_dir / "logs"
        target_dir.mkdir(parents=True, exist_ok=True)
        log_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = target_dir / "manifest.json"

        if not manifest_path.exists():
            dbt_bin = Path(sys.executable).parent / "dbt"
            env = {
                **os.environ,
                "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
                "DUCKDB_PATH": str(work_dir / "parse.duckdb"),
            }
            subprocess.run(
                [
                    str(dbt_bin),
                    "parse",
                    "--project-dir",
                    str(dbt_project_dir),
                    "--profiles-dir",
                    str(dbt_project_dir),
                    "--target-path",
                    str(target_dir),
                    "--log-path",
                    str(log_dir),
                ],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )

        return cls.from_manifest_file(manifest_path)

    def _explicit_meta(self, uid: str) -> dict[str, Any] | None:
        node = self._nodes.get(uid, {})
        meta = node.get("meta") or node.get("config", {}).get("meta") or {}
        pg = meta.get("pipeguard")
        return pg if isinstance(pg, dict) and pg else None

    def _downstream_model_uids(self, start_uid: str) -> list[str]:
        visited: set[str] = set()
        queue: deque[str] = deque(self._child_map.get(start_uid, []))
        result: list[str] = []
        while queue:
            uid = queue.popleft()
            if uid in visited:
                continue
            visited.add(uid)
            node = self._nodes.get(uid)
            if node and node.get("resource_type") == "model":
                result.append(uid)
            queue.extend(self._child_map.get(uid, []))
        return result

    def resolve_model(self, model_name: str) -> ModelPolicyMeta:
        uid = self._by_name.get(model_name)
        if not uid:
            return ModelPolicyMeta(model_name=model_name)

        downstream_uids = self._downstream_model_uids(uid)
        downstream_names = tuple(self._nodes[u]["name"] for u in downstream_uids)

        explicit = self._explicit_meta(uid)
        if explicit:
            return ModelPolicyMeta(
                model_name=model_name,
                tier=str(explicit.get("tier", "low")),
                breach_cost_per_hour=float(explicit.get("breach_cost_per_hour", 0.0)),
                sla=explicit.get("sla"),
                window=explicit.get("window"),
                domain=str(explicit.get("domain", "core_etl")),
                inherited_from=None,
                downstream_consumers=downstream_names,
            )

        # Untagged model: inherit highest tier and breach_cost_per_hour from downstream models
        best_uid: str | None = None
        best_meta: dict[str, Any] | None = None
        best_key = (-1, -1.0)
        for d_uid in downstream_uids:
            d_meta = self._explicit_meta(d_uid)
            if not d_meta:
                continue
            key = (
                TIER_RANK.get(str(d_meta.get("tier", "low")), 1),
                float(d_meta.get("breach_cost_per_hour", 0.0)),
            )
            if key > best_key:
                best_key = key
                best_uid = d_uid
                best_meta = d_meta

        if best_uid and best_meta:
            return ModelPolicyMeta(
                model_name=model_name,
                tier=str(best_meta.get("tier", "low")),
                breach_cost_per_hour=float(best_meta.get("breach_cost_per_hour", 0.0)),
                sla=best_meta.get("sla"),
                window=best_meta.get("window"),
                domain=str(best_meta.get("domain", "core_etl")),
                inherited_from=self._nodes[best_uid]["name"],
                downstream_consumers=downstream_names,
            )

        return ModelPolicyMeta(
            model_name=model_name,
            downstream_consumers=downstream_names,
        )

    def get_lineage(self, model_name: str) -> dict[str, Any]:
        uid = self._by_name.get(model_name)
        if not uid:
            return {"model": model_name, "nodes": [], "edges": []}

        # Walk both upstream and downstream for model/seed nodes
        related: set[str] = {uid}
        for adjacency in (self._parent_map, self._child_map):
            queue: deque[str] = deque([uid])
            while queue:
                curr = queue.popleft()
                for nxt in adjacency.get(curr, []):
                    node = self._nodes.get(nxt)
                    if node and node.get("resource_type") in {"model", "seed"} and nxt not in related:
                        related.add(nxt)
                        queue.append(nxt)

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        for n_uid in sorted(related):
            node = self._nodes[n_uid]
            name = node["name"]
            meta = self.resolve_model(name)
            nodes.append(
                {
                    "id": name,
                    "node_type": "source" if node["resource_type"] == "seed" else ("staging" if name.startswith("stg_") else "mart"),
                    "criticality": meta.tier,
                    "breach_cost_per_hour": meta.breach_cost_per_hour,
                    "inherited_from": meta.inherited_from,
                }
            )
            for child_uid in self._child_map.get(n_uid, []):
                if child_uid in related:
                    edges.append({"source_node": name, "target_node": self._nodes[child_uid]["name"]})

        return {"model": model_name, "nodes": nodes, "edges": edges}
