from __future__ import annotations

import atexit
import logging
import queue
import re
import threading
import time
import weakref
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal
from uuid import uuid4

import relate

from app.schemas.events import EventDecisionResponse
from app.services.manifest_lineage import ManifestLineageResolver

logger = logging.getLogger(__name__)

_MUTATING_CYPHER_RE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|ALTER|LOAD\s+CSV)\b",
    re.IGNORECASE,
)

PRESET_QUERIES: dict[str, dict[str, str]] = {
    "rejected_lessons": {
        "label": "Reddedilen onarım dersleri",
        "cypher": (
            "MATCH (f:Feedback)-[:REVIEWED]->(p:Patch)-[:MODIFIES]->(m:Model) "
            "WHERE f.verdict = 'REJECTED' "
            "RETURN m.name AS model, p.file_path AS file_path, f.reason AS reason, "
            "p.summary AS rejected_summary, f.created_at AS created_at "
            "ORDER BY f.created_at DESC LIMIT 20"
        ),
    },
    "high_blast_radius": {
        "label": "En yüksek etki yarıçaplı modeller",
        "cypher": (
            "MATCH path = (s:Model)-[:FEEDS*1..6]->(d:Model) "
            "RETURN s.name AS model, s.node_type AS node_type, "
            "COUNT(DISTINCT d) AS downstream_count, "
            "SUM(d.breach_cost_per_hour) AS total_exposure_usd_hr "
            "ORDER BY total_exposure_usd_hr DESC LIMIT 20"
        ),
    },
    "policy_governed": {
        "label": "YAML politikalarına bağlı modeller",
        "cypher": (
            "MATCH (pol:Policy)-[:GOVERNS]->(m:Model) "
            "RETURN pol.id AS policy_id, pol.override_action AS override_action, "
            "m.name AS model, m.domain AS domain, m.tier AS tier "
            "ORDER BY pol.id, m.name LIMIT 30"
        ),
    },
    "recent_repairs": {
        "label": "Tüm onarım yamaları ve sandbox durumu",
        "cypher": (
            "MATCH (p:Patch)-[:MODIFIES]->(m:Model) "
            "RETURN m.name AS model, p.status AS status, p.repair_provider AS provider, "
            "p.sandbox_passed AS sandbox_passed, p.summary AS summary, p.created_at AS created_at "
            "ORDER BY p.created_at DESC LIMIT 20"
        ),
    },
}


class RelateGraphStore:
    """Thread-safe embedded Neo4j Relate (`relate-db`) graph store for blast radius & episodic agent memory.

    Relate connections are strictly thread-affine (DB-API threadsafety=1), so a dedicated
    worker thread owns the connection and services requests via a FIFO queue.
    """

    def __init__(self, store_path: str = ":memory:") -> None:
        self.store_path = store_path.strip() or ":memory:"
        if self.store_path != ":memory:":
            Path(self.store_path).parent.mkdir(parents=True, exist_ok=True)
        self._queue: queue.Queue[tuple[Callable[[], Any] | None, queue.Queue[tuple[bool, Any]]]] = queue.Queue()
        self.connected = False
        self._conn: Any = None
        ready: queue.Queue[tuple[bool, Any]] = queue.Queue()
        self._thread = threading.Thread(
            target=self._worker_loop,
            args=(ready,),
            name="relate-db-owner",
            daemon=True,
        )
        self._thread.start()
        ok, payload = ready.get()
        if not ok:
            raise payload
        self.connected = True
        self._ref = weakref.ref(self)
        atexit.register(self._atexit_close, self._ref)

    def _worker_loop(self, ready: queue.Queue[tuple[bool, Any]]) -> None:
        try:
            self._conn = relate.connect(self.store_path)
            ready.put((True, None))
        except Exception as exc:
            ready.put((False, exc))
            return

        while True:
            fn, reply = self._queue.get()
            if fn is None:
                try:
                    if self.store_path != ":memory:":
                        self._conn.flush()
                    self._conn.close()
                    reply.put((True, None))
                except Exception as exc:
                    reply.put((False, exc))
                return
            try:
                reply.put((True, fn()))
            except Exception as exc:
                reply.put((False, exc))

    @staticmethod
    def _atexit_close(ref: weakref.ReferenceType[RelateGraphStore]) -> None:
        inst = ref()
        if inst is not None:
            inst.close()

    def close(self) -> None:
        if not self.connected:
            return
        self.connected = False
        reply: queue.Queue[tuple[bool, Any]] = queue.Queue()
        self._queue.put((None, reply))
        ok, payload = reply.get(timeout=5.0)
        self._thread.join(timeout=2.0)
        if not ok:
            logger.warning("Failed closing Relate store cleanly: %s", payload)

    def _run(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
        *,
        write: bool = False,
    ) -> tuple[list[dict[str, Any]], float]:
        if not self.connected:
            return [], 0.0

        def _exec_on_owner() -> tuple[list[dict[str, Any]], float]:
            t0 = time.perf_counter()
            cur = self._conn.execute(cypher, params or {})
            rows = [dict(r) for r in cur.fetchall()]
            summary = cur.consume()
            if write:
                self._conn.commit()
                if self.store_path != ":memory:":
                    self._conn.flush()
            exec_ms = getattr(summary, "execute_ms", None)
            elapsed_ms = (
                round(float(exec_ms), 2)
                if exec_ms is not None
                else round((time.perf_counter() - t0) * 1000.0, 2)
            )
            return rows, elapsed_ms

        reply: queue.Queue[tuple[bool, Any]] = queue.Queue()
        self._queue.put((_exec_on_owner, reply))
        ok, payload = reply.get()
        if not ok:
            raise payload
        return payload

    def sync_lineage(self, resolver: ManifestLineageResolver) -> dict[str, int]:
        models_synced = 0
        edges_synced = 0
        model_uids = {
            uid: node
            for uid, node in resolver._nodes.items()
            if node.get("resource_type") in {"model", "seed"}
        }

        for uid, node in model_uids.items():
            name = str(node["name"])
            meta = resolver.resolve_model(name)
            node_type = (
                "source"
                if node["resource_type"] == "seed"
                else ("staging" if name.startswith("stg_") else "mart")
            )
            self._run(
                """
                MERGE (m:Model {name: $name})
                SET m.node_type = $node_type,
                    m.tier = $tier,
                    m.breach_cost_per_hour = $cost,
                    m.domain = $domain,
                    m.sla = $sla,
                    m.inherited_from = $inherited_from
                """,
                {
                    "name": name,
                    "node_type": node_type,
                    "tier": meta.tier,
                    "cost": float(meta.breach_cost_per_hour),
                    "domain": meta.domain,
                    "sla": meta.sla or "",
                    "inherited_from": meta.inherited_from or "",
                },
                write=True,
            )
            models_synced += 1

        for uid, node in model_uids.items():
            src_name = str(node["name"])
            for child_uid in resolver._child_map.get(uid, []):
                if child_uid in model_uids:
                    dst_name = str(model_uids[child_uid]["name"])
                    self._run(
                        """
                        MATCH (a:Model {name: $src}), (b:Model {name: $dst})
                        MERGE (a)-[:FEEDS]->(b)
                        """,
                        {"src": src_name, "dst": dst_name},
                        write=True,
                    )
                    edges_synced += 1

        return {"models": models_synced, "feeds_edges": edges_synced}

    def sync_policies(self, policies: list[dict[str, Any]]) -> int:
        count = 0
        models, _ = self._run("MATCH (m:Model) RETURN m.name AS name, m.domain AS domain")
        for rule in policies:
            pol_id = str(rule.get("id", "unnamed_policy"))
            when = rule.get("when") or {}
            then = rule.get("then") or {}
            self._run(
                """
                MERGE (p:Policy {id: $id})
                SET p.description = $desc,
                    p.override_action = $override_action,
                    p.proposed_action = $proposed_action,
                    p.active = true
                """,
                {
                    "id": pol_id,
                    "desc": str(rule.get("description", pol_id)),
                    "override_action": str(then.get("override_action", "RUN_NOW")),
                    "proposed_action": str(when.get("proposed_action", "")),
                },
                write=True,
            )
            include_domains = set(when.get("domains") or [])
            exclude_domains = set(when.get("exclude_domains") or [])
            for m in models:
                dom = str(m.get("domain", "core_etl"))
                if include_domains and dom not in include_domains:
                    continue
                if exclude_domains and dom in exclude_domains:
                    continue
                self._run(
                    """
                    MATCH (p:Policy {id: $pid}), (m:Model {name: $mname})
                    MERGE (p)-[:GOVERNS]->(m)
                    """,
                    {"pid": pol_id, "mname": m["name"]},
                    write=True,
                )
            count += 1
        return count

    def record_event_decision(self, record: EventDecisionResponse) -> None:
        ev = record.event
        dec = record.decision
        self._run(
            """
            MERGE (i:Incident {event_id: $event_id})
            SET i.dag_id = $dag_id,
                i.task_id = $task_id,
                i.event_type = $event_type,
                i.hook_phase = $hook_phase,
                i.domain = $domain,
                i.error_class = $error_class,
                i.occurred_at = $occurred_at
            MERGE (d:Decision {decision_id: $decision_id})
            SET d.action = $action,
                d.execution_status = $status,
                d.confidence = $confidence,
                d.sla_risk_score = $risk,
                d.cost_delta_usd = $delta,
                d.decision_provider = $provider,
                d.created_at = $created_at
            MERGE (i)-[:PRODUCED]->(d)
            """,
            {
                "event_id": str(ev.event_id),
                "dag_id": ev.dag_id,
                "task_id": ev.task_id,
                "event_type": ev.event_type,
                "hook_phase": ev.hook_phase,
                "domain": ev.domain,
                "error_class": ev.error_context.error_class if ev.error_context else "",
                "occurred_at": ev.timestamp.isoformat(),
                "decision_id": str(dec.decision_id),
                "action": dec.action,
                "status": dec.execution_status,
                "confidence": float(dec.confidence),
                "risk": float(dec.sla_risk_score),
                "delta": float(dec.estimated_cost_delta_usd),
                "provider": dec.decision_provider,
                "created_at": dec.created_at.isoformat(),
            },
            write=True,
        )
        if ev.dbt_model:
            self._run(
                """
                MERGE (m:Model {name: $model})
                WITH m
                MATCH (i:Incident {event_id: $event_id})
                MERGE (i)-[:TARGETS]->(m)
                """,
                {"model": ev.dbt_model, "event_id": str(ev.event_id)},
                write=True,
            )
        if dec.policy_override:
            self._run(
                """
                MERGE (p:Policy {id: $pid})
                WITH p
                MATCH (d:Decision {decision_id: $did})
                MERGE (p)-[:APPLIED_TO]->(d)
                """,
                {"pid": dec.policy_override.policy_id, "did": str(dec.decision_id)},
                write=True,
            )

    def record_patch(self, patch: dict[str, Any], dbt_model: str | None = None) -> None:
        sandbox = patch.get("sandbox_verification") or {}
        safety = patch.get("safety_checks") or {}
        warnings_list = safety.get("warnings") or []
        self._run(
            """
            MERGE (p:Patch {patch_id: $patch_id})
            SET p.file_path = $file_path,
                p.repair_provider = $provider,
                p.status = $status,
                p.root_cause = $root_cause,
                p.summary = $summary,
                p.sandbox_passed = $sandbox_passed,
                p.row_diff_pct = $row_diff_pct,
                p.warnings = $warnings,
                p.created_at = $created_at
            """,
            {
                "patch_id": str(patch["patch_id"]),
                "file_path": str(patch.get("file_path", "")),
                "provider": str(patch.get("repair_provider", "")),
                "status": str(patch.get("status", "PR_READY")),
                "root_cause": str(patch.get("root_cause", "")),
                "summary": str(patch.get("summary", "")),
                "sandbox_passed": bool(sandbox.get("passed", False)),
                "row_diff_pct": float(sandbox.get("row_diff_pct", 0.0)),
                "warnings": "; ".join(str(w) for w in warnings_list),
                "created_at": str(patch.get("created_at") or datetime.now(timezone.utc).isoformat()),
            },
            write=True,
        )
        if patch.get("decision_id"):
            self._run(
                """
                MATCH (d:Decision {decision_id: $did}), (p:Patch {patch_id: $pid})
                MERGE (d)-[:SPAWNED]->(p)
                """,
                {"did": str(patch["decision_id"]), "pid": str(patch["patch_id"])},
                write=True,
            )
        model_name = dbt_model or patch.get("_dbt_model") or Path(str(patch.get("file_path", ""))).stem
        if model_name:
            self._run(
                """
                MERGE (m:Model {name: $model})
                WITH m
                MATCH (p:Patch {patch_id: $pid})
                MERGE (p)-[:MODIFIES]->(m)
                """,
                {"model": str(model_name), "pid": str(patch["patch_id"])},
                write=True,
            )

    def record_feedback(
        self,
        *,
        target_type: Literal["patch", "decision"],
        target_id: str,
        verdict: Literal["APPROVED", "REJECTED"],
        reason: str = "",
        actor: str = "operator",
    ) -> dict[str, Any]:
        feedback_id = str(uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_reason = reason.strip() or ("Operatör tarafından onaylandı" if verdict == "APPROVED" else "Operatör tarafından reddedildi")

        if target_type == "patch":
            self._run(
                """
                MATCH (p:Patch {patch_id: $tid})
                CREATE (f:Feedback {
                    id: $fid,
                    verdict: $verdict,
                    reason: $reason,
                    actor: $actor,
                    created_at: $created_at
                })
                MERGE (f)-[:REVIEWED]->(p)
                SET p.status = $new_status
                """,
                {
                    "tid": target_id,
                    "fid": feedback_id,
                    "verdict": verdict,
                    "reason": clean_reason,
                    "actor": actor,
                    "created_at": now_iso,
                    "new_status": "PR_OPENED" if verdict == "APPROVED" else "REJECTED",
                },
                write=True,
            )
        else:
            self._run(
                """
                MATCH (d:Decision {decision_id: $tid})
                CREATE (f:Feedback {
                    id: $fid,
                    verdict: $verdict,
                    reason: $reason,
                    actor: $actor,
                    created_at: $created_at
                })
                MERGE (f)-[:REVIEWED]->(d)
                SET d.execution_status = $verdict
                """,
                {
                    "tid": target_id,
                    "fid": feedback_id,
                    "verdict": verdict,
                    "reason": clean_reason,
                    "actor": actor,
                    "created_at": now_iso,
                },
                write=True,
            )

        return {
            "id": feedback_id,
            "target_type": target_type,
            "target_id": target_id,
            "verdict": verdict,
            "reason": clean_reason,
            "actor": actor,
            "created_at": now_iso,
        }

    def get_blast_radius(self, model_name: str) -> dict[str, Any]:
        cypher = (
            "MATCH path = (m:Model {name: $name})-[:FEEDS*1..6]->(d:Model) "
            "RETURN d.name AS model, d.node_type AS node_type, d.tier AS tier, "
            "d.breach_cost_per_hour AS breach_cost_per_hour, d.domain AS domain, "
            "length(path) AS hops"
        )
        rows, query_ms = self._run(cypher, {"name": model_name})

        by_model: dict[str, dict[str, Any]] = {}
        for row in rows:
            name = str(row["model"])
            hops = int(row["hops"])
            if name not in by_model or hops < by_model[name]["hops"]:
                by_model[name] = {
                    "model": name,
                    "node_type": str(row.get("node_type") or "mart"),
                    "tier": str(row.get("tier") or "low"),
                    "breach_cost_per_hour": float(row.get("breach_cost_per_hour") or 0.0),
                    "domain": str(row.get("domain") or "core_etl"),
                    "hops": hops,
                }
        downstream = sorted(by_model.values(), key=lambda x: (x["hops"], -x["breach_cost_per_hour"], x["model"]))

        self_rows, _ = self._run(
            "MATCH (m:Model {name: $name}) RETURN m.breach_cost_per_hour AS cost, m.node_type AS node_type",
            {"name": model_name},
        )
        downstream_sum = sum(d["breach_cost_per_hour"] for d in downstream)
        if downstream_sum > 0:
            total_exposure = round(downstream_sum, 2)
        elif self_rows:
            total_exposure = round(float(self_rows[0].get("cost") or 0.0), 2)
        else:
            total_exposure = 0.0

        inc_rows, _ = self._run(
            "MATCH (i:Incident)-[:TARGETS]->(m:Model {name: $name}) RETURN COUNT(i) AS cnt",
            {"name": model_name},
        )
        rej_rows, _ = self._run(
            "MATCH (f:Feedback {verdict: 'REJECTED'})-[:REVIEWED]->(:Patch)-[:MODIFIES]->(m:Model {name: $name}) "
            "RETURN COUNT(f) AS cnt",
            {"name": model_name},
        )
        return {
            "model": model_name,
            "downstream": downstream,
            "downstream_count": len(downstream),
            "total_blast_radius_usd_per_hr": total_exposure,
            "recent_incidents": int(inc_rows[0]["cnt"]) if inc_rows else 0,
            "recent_rejections": int(rej_rows[0]["cnt"]) if rej_rows else 0,
            "cypher": cypher,
            "query_ms": query_ms,
        }

    def get_repair_memory(self, model_name: str, limit: int = 5) -> dict[str, Any]:
        # Gather model + immediate upstream/downstream neighbors so lessons propagate across connected tables
        neighbor_rows, ms1 = self._run(
            "MATCH (m:Model {name: $name})-[:FEEDS*1..2]-(n:Model) RETURN DISTINCT n.name AS name",
            {"name": model_name},
        )
        scope_models = [model_name] + [str(r["name"]) for r in neighbor_rows if r.get("name")]

        fb_cypher = (
            "MATCH (f:Feedback)-[:REVIEWED]->(p:Patch)-[:MODIFIES]->(m:Model) "
            "WHERE m.name IN $models "
            "RETURN f.verdict AS verdict, f.reason AS reason, f.actor AS actor, "
            "p.patch_id AS patch_id, p.file_path AS file_path, p.summary AS summary, "
            "p.warnings AS warnings, m.name AS model, f.created_at AS created_at "
            "ORDER BY f.created_at DESC LIMIT $limit"
        )
        fb_rows, ms2 = self._run(fb_cypher, {"models": scope_models, "limit": limit})

        verified_rows, ms3 = self._run(
            "MATCH (p:Patch)-[:MODIFIES]->(m:Model) "
            "WHERE m.name IN $models AND p.sandbox_passed = true AND p.status <> 'REJECTED' "
            "RETURN p.patch_id AS patch_id, m.name AS model, p.root_cause AS root_cause, "
            "p.summary AS summary, p.status AS status, p.created_at AS created_at "
            "ORDER BY p.created_at DESC LIMIT $limit",
            {"models": scope_models, "limit": limit},
        )

        downstream_rows, ms4 = self._run(
            "MATCH (m:Model {name: $name})-[:FEEDS*1..4]->(d:Model) "
            "RETURN DISTINCT d.name AS model, d.tier AS tier, d.breach_cost_per_hour AS breach_cost_per_hour",
            {"name": model_name},
        )

        return {
            "model": model_name,
            "scope_models": scope_models,
            "operator_feedback": fb_rows,
            "verified_repairs": verified_rows,
            "downstream_dependents": downstream_rows,
            "cypher": fb_cypher,
            "query_ms": round(ms1 + ms2 + ms3 + ms4, 2),
        }

    def get_model_context(self, model_name: str) -> dict[str, Any]:
        blast = self.get_blast_radius(model_name)
        memory = self.get_repair_memory(model_name)
        policies, pol_ms = self._run(
            "MATCH (p:Policy)-[:GOVERNS]->(m:Model {name: $name}) "
            "RETURN p.id AS id, p.description AS description, p.override_action AS override_action",
            {"name": model_name},
        )
        return {
            "model": model_name,
            "blast_radius": blast,
            "policies": policies,
            "repair_memory": memory,
            "total_query_ms": round(blast["query_ms"] + memory["query_ms"] + pol_ms, 2),
        }

    def get_overview(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        counts: dict[str, int] = {}
        for label, key in (
            ("Model", "models"),
            ("Policy", "policies"),
            ("Incident", "incidents"),
            ("Decision", "decisions"),
            ("Patch", "patches"),
            ("Feedback", "feedbacks"),
        ):
            r, _ = self._run(f"MATCH (n:{label}) RETURN COUNT(n) AS cnt")
            counts[key] = int(r[0]["cnt"]) if r else 0

        rel_r, _ = self._run("MATCH ()-[r]->() RETURN COUNT(r) AS cnt")
        counts["relationships"] = int(rel_r[0]["cnt"]) if rel_r else 0

        model_rows, _ = self._run(
            "MATCH (m:Model) RETURN m.name AS id, m.node_type AS node_type, m.tier AS tier, "
            "m.breach_cost_per_hour AS breach_cost_per_hour, m.domain AS domain, m.inherited_from AS inherited_from "
            "ORDER BY m.node_type, m.name"
        )
        feeds_rows, _ = self._run(
            "MATCH (a:Model)-[:FEEDS]->(b:Model) RETURN a.name AS source, b.name AS target, 'FEEDS' AS rel_type"
        )
        patch_edges, _ = self._run(
            "MATCH (p:Patch)-[:MODIFIES]->(m:Model) "
            "RETURN p.patch_id AS patch_id, p.status AS status, m.name AS model, p.summary AS summary "
            "ORDER BY p.created_at DESC LIMIT 20"
        )
        feedback_rows, _ = self._run(
            "MATCH (f:Feedback)-[:REVIEWED]->(p:Patch)-[:MODIFIES]->(m:Model) "
            "RETURN f.id AS id, f.verdict AS verdict, f.reason AS reason, m.name AS model, "
            "p.patch_id AS patch_id, f.created_at AS created_at "
            "ORDER BY f.created_at DESC LIMIT 20"
        )

        query_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "engine": "neo4j-relate",
            "store_path": self.store_path,
            "connected": self.connected,
            "counts": counts,
            "nodes": model_rows,
            "edges": feeds_rows,
            "recent_patches": patch_edges,
            "recent_feedback": feedback_rows,
            "presets": [{"id": k, "label": v["label"]} for k, v in PRESET_QUERIES.items()],
            "query_ms": query_ms,
        }

    def ask(self, question: str, preset_id: str | None = None) -> dict[str, Any]:
        raw_q = question.strip()
        chosen_preset = preset_id

        if chosen_preset and chosen_preset in PRESET_QUERIES:
            cypher = PRESET_QUERIES[chosen_preset]["cypher"]
        elif raw_q.upper().startswith(("MATCH ", "RETURN ", "WITH ")):
            if _MUTATING_CYPHER_RE.search(raw_q):
                return {
                    "question": raw_q,
                    "preset_id": None,
                    "cypher": raw_q,
                    "columns": [],
                    "rows": [],
                    "query_ms": 0.0,
                    "error": "Yalnızca salt-okunur Cypher sorgularına izin verilir.",
                }
            cypher = raw_q
        else:
            lower = raw_q.lower()
            if any(k in lower for k in ("red", "reject", "ders", "lesson", "feedback", "geri bildirim")):
                chosen_preset = "rejected_lessons"
            elif any(k in lower for k in ("politika", "policy", "yaml", "kural", "hafta sonu")):
                chosen_preset = "policy_governed"
            elif any(k in lower for k in ("yama", "patch", "onar", "repair")):
                chosen_preset = "recent_repairs"
            else:
                chosen_preset = "high_blast_radius"
            cypher = PRESET_QUERIES[chosen_preset]["cypher"]

        try:
            rows, query_ms = self._run(cypher)
            columns = list(rows[0].keys()) if rows else []
            return {
                "question": raw_q or PRESET_QUERIES.get(chosen_preset or "", {}).get("label", ""),
                "preset_id": chosen_preset,
                "cypher": cypher,
                "columns": columns,
                "rows": rows,
                "query_ms": query_ms,
                "error": None,
            }
        except Exception as exc:
            return {
                "question": raw_q,
                "preset_id": chosen_preset,
                "cypher": cypher,
                "columns": [],
                "rows": [],
                "query_ms": 0.0,
                "error": str(exc),
            }
