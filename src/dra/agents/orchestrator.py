"""7-Agent State Machine with live execution monitor and SSE event emission."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import Field

from dra.agents.tools import ArtifactToolkit
from dra.agents.verifier import VerifierAgent
from dra.common.config import PriorityWeightsConfig
from dra.common.schemas import (
    AgentStateRecord,
    AllocationRecord,
    Claim,
    DraModel,
    RouteRecord,
    TraceEvent,
    VerificationResult,
)
from dra.geo.routing import find_nearest_node, find_safest_route


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class InterpretOutput(DraModel):
    total_detections: int
    person_count: int
    vehicle_count: int
    building_count: int
    claims: list[Claim] = Field(default_factory=list)


class FloodOutput(DraModel):
    flood_polygons: int
    flooded_area_km2: float
    flood_iou: float
    flood_fraction: float
    source: str
    claims: list[Claim] = Field(default_factory=list)


class DamageOutput(DraModel):
    total_damaged_buildings: int
    affected_zones: int
    claims: list[Claim] = Field(default_factory=list)


class SpatialOutput(DraModel):
    blocked_edges_count: int
    open_edges_count: int
    zone_accessibility: dict[str, float]
    claims: list[Claim] = Field(default_factory=list)


class PriorityOutput(DraModel):
    ranked_zones: list[dict[str, Any]]
    weights: dict[str, float]
    claims: list[Claim] = Field(default_factory=list)


class PlanOutput(DraModel):
    status: str
    allocations: list[AllocationRecord]
    routes: list[RouteRecord]
    verification: VerificationResult
    agent_states: list[AgentStateRecord] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)


class ImageInterpretationAgent:
    ALLOWED_TOOLS = ("get_detections",)

    def run(self, toolkit: ArtifactToolkit) -> InterpretOutput:
        scoped = toolkit.scoped(self.ALLOWED_TOOLS)
        dets = scoped.get_detections()
        p = sum(1 for d in dets if d.get("class_name") == "person")
        v = sum(1 for d in dets if d.get("class_name") == "vehicle")
        b = sum(1 for d in dets if d.get("class_name") == "building")
        claims = [
            Claim(
                claim_id="interp_total_dets",
                text=f"Total detections: {len(dets)}",
                type="count",
                value=len(dets),
                unit="detections",
                source_tool="get_detections",
                source_ref="total",
            ),
            Claim(
                claim_id="interp_person_dets",
                text=f"Detected persons: {p}",
                type="count",
                value=p,
                unit="persons",
                source_tool="get_detections",
                source_ref="class:person",
            ),
        ]
        return InterpretOutput(
            total_detections=len(dets),
            person_count=p,
            vehicle_count=v,
            building_count=b,
            claims=claims,
        )


class FloodAssessmentAgent:
    ALLOWED_TOOLS = ("get_flood_mask", "get_flood_stats")

    def run(self, toolkit: ArtifactToolkit) -> FloodOutput:
        scoped = toolkit.scoped(self.ALLOWED_TOOLS)
        mask = scoped.get_flood_mask()
        stats = scoped.get_flood_stats()
        area_km2 = float(stats.get("flooded_area_km2", 0.0))
        iou = float(stats.get("iou", 0.0))
        frac = float(stats.get("flood_fraction", 0.0))
        claims = [
            Claim(
                claim_id="flood_area",
                text=f"Flooded area is {area_km2:.4f} km2",
                type="area",
                value=area_km2,
                unit="km2",
                source_tool="get_flood_stats",
                source_ref="flooded_area_km2",
                tolerance=0.01,
            ),
            Claim(
                claim_id="flood_iou",
                text=f"SAR/NDWI agreement IoU is {iou:.4f}",
                type="area",
                value=iou,
                unit="iou",
                source_tool="get_flood_stats",
                source_ref="iou",
                tolerance=0.01,
            ),
        ]
        return FloodOutput(
            flood_polygons=len(mask.get("features", [])),
            flooded_area_km2=area_km2,
            flood_iou=iou,
            flood_fraction=frac,
            source=str(stats.get("source", "UNKNOWN")),
            claims=claims,
        )


class DamageAnalysisAgent:
    ALLOWED_TOOLS = ("get_building_damage", "get_flood_stats")

    def run(self, toolkit: ArtifactToolkit) -> DamageOutput:
        scoped = toolkit.scoped(self.ALLOWED_TOOLS)
        dmg = scoped.get_building_damage()
        total_dmg = sum(int(d.get("damaged_buildings", 0)) for d in dmg)
        affected = sum(1 for d in dmg if int(d.get("damaged_buildings", 0)) > 0)
        claims = [
            Claim(
                claim_id="dmg_buildings",
                text=f"Damaged buildings in flood footprint: {total_dmg}",
                type="count",
                value=total_dmg,
                unit="buildings",
                source_tool="get_building_damage",
                source_ref="total_damaged_buildings",
            ),
        ]
        return DamageOutput(
            total_damaged_buildings=total_dmg,
            affected_zones=affected,
            claims=claims,
        )


class SpatialReasoningAgent:
    ALLOWED_TOOLS = ("get_road_network", "get_accessibility")

    def run(self, toolkit: ArtifactToolkit) -> SpatialOutput:
        scoped = toolkit.scoped(self.ALLOWED_TOOLS)
        graph = scoped.get_road_network()
        acc = scoped.get_accessibility()
        blocked = sum(1 for _, _, d in graph.edges(data=True) if d.get("blocked", False))
        open_e = sum(1 for _, _, d in graph.edges(data=True) if not d.get("blocked", False))
        zone_acc = {zid: float(info.get("accessibility", 0.0)) for zid, info in acc.items()}
        claims = [
            Claim(
                claim_id=f"spatial_zone_{zid}",
                text=f"Zone {zid} exists in spatial index",
                type="entity",
                value=zid,
                source_tool="get_accessibility",
                source_ref="zone",
            )
            for zid in zone_acc
        ]
        return SpatialOutput(
            blocked_edges_count=blocked,
            open_edges_count=open_e,
            zone_accessibility=zone_acc,
            claims=claims,
        )


class PrioritisationAgent:
    def run(
        self,
        toolkit: ArtifactToolkit,
        weights: PriorityWeightsConfig | None = None,
    ) -> PriorityOutput:
        w = weights or PriorityWeightsConfig()
        zones = toolkit.get_zones()
        max_pop = max([int(z.get("exposed_population", 0)) for z in zones] + [1])

        ranked: list[dict[str, Any]] = []
        claims: list[Claim] = []
        for z in zones:
            pop_norm = float(z.get("exposed_population", 0)) / float(max_pop)
            dmg_sev = float(z.get("damage_severity", 0.0))
            flood_frac = float(z.get("flood_fraction", 0.0))
            inacc = 1.0 - float(z.get("accessibility", 0.0))

            score = (
                w.exposed_population * pop_norm
                + w.damage_severity * dmg_sev
                + w.flood_fraction * flood_frac
                + w.inaccessibility * inacc
            )
            z_out = dict(z)
            z_out["priority_score"] = round(score, 4)
            z_out["priority_breakdown"] = {
                "exposed_population_norm": round(pop_norm, 4),
                "damage_severity": round(dmg_sev, 4),
                "flood_fraction": round(flood_frac, 4),
                "inaccessibility": round(inacc, 4),
            }
            ranked.append(z_out)
            claims.append(
                Claim(
                    claim_id=f"prio_pop_{z['zone_id']}",
                    text=f"{z['name']} exposed population is {z['exposed_population']}",
                    type="count",
                    value=int(z["exposed_population"]),
                    unit="people",
                    source_tool="zones",
                    source_ref=f"{z['zone_id']}:exposed_population",
                )
            )

        ranked.sort(key=lambda item: item["priority_score"], reverse=True)
        for rank_idx, item in enumerate(ranked, start=1):
            item["rank"] = rank_idx

        return PriorityOutput(ranked_zones=ranked, weights=w.model_dump(), claims=claims)


class ResponsePlanningAgent:
    ALLOWED_TOOLS = ("get_road_network", "get_resources")

    def run(
        self,
        toolkit: ArtifactToolkit,
        ranked_zones: list[dict[str, Any]],
        repair_feedback: list[str] | None = None,
    ) -> tuple[list[AllocationRecord], list[RouteRecord], list[Claim]]:
        _ = repair_feedback
        scoped = toolkit.scoped(self.ALLOWED_TOOLS)
        graph = scoped.get_road_network()
        res_info = scoped.get_resources()
        depots = res_info.get("depots", [])

        depot_stock: dict[str, dict[str, int]] = {
            d["depot_id"]: {k: int(v) for k, v in d.get("resources", {}).items()}
            for d in depots
        }
        depot_names = {d["depot_id"]: d.get("name", d["depot_id"]) for d in depots}
        depot_nodes = {
            d["depot_id"]: find_nearest_node(graph, float(d["lon"]), float(d["lat"]))
            for d in depots
        }

        allocations: list[AllocationRecord] = []
        routes: list[RouteRecord] = []
        claims: list[Claim] = []
        alloc_idx = 0

        for z in ranked_zones:
            zid = z["zone_id"]
            z_node = z.get("node_id") or find_nearest_node(graph, float(z["centroid_lon"]), float(z["centroid_lat"]))
            if z_node is None:
                continue

            desired = ["rescue_team"]
            if float(z.get("flood_fraction", 0.0)) >= 0.15:
                desired.append("boat")
            if int(z.get("exposed_population", 0)) >= 8:
                desired.append("medical_unit")
            if float(z.get("priority_score", 0.0)) >= 0.30:
                desired.append("supply_truck")

            for rtype in desired:
                best_depot: str | None = None
                best_route: RouteRecord | None = None
                for did, stock in depot_stock.items():
                    if stock.get(rtype, 0) <= 0:
                        continue
                    d_node = depot_nodes.get(did)
                    if d_node is None:
                        continue
                    speed = 18.0 if rtype == "boat" else 30.0
                    rt = find_safest_route(
                        graph,
                        d_node,
                        z_node,
                        depot_id=did,
                        zone_id=zid,
                        route_id=f"route_{did}_{zid}_{rtype}",
                        speed_kmh=speed,
                    )
                    if rt is not None and (best_route is None or rt.eta_min < best_route.eta_min):
                        best_depot = did
                        best_route = rt

                if best_depot is not None and best_route is not None:
                    depot_stock[best_depot][rtype] -= 1
                    alloc_idx += 1
                    alloc = AllocationRecord(
                        allocation_id=f"alloc_{alloc_idx:03d}",
                        zone_id=zid,
                        resource_type=rtype,
                        quantity=1,
                        depot_id=best_depot,
                        depot_name=depot_names.get(best_depot, best_depot),
                        route_id=best_route.route_id,
                        eta_min=best_route.eta_min,
                        route_status="REROUTED" if best_route.flood_penalized else "OPEN",
                        evidence=[
                            f"priority_score={z['priority_score']}",
                            f"exposed_population={z['exposed_population']}",
                            f"flood_fraction={z['flood_fraction']}",
                            f"route={best_route.route_id}",
                        ],
                    )
                    allocations.append(alloc)
                    routes.append(best_route)
                    claims.append(
                        Claim(
                            claim_id=f"route_{best_route.route_id}",
                            text=f"Safe unblocked route {best_route.route_id} to {zid}",
                            type="route",
                            value=best_route.edge_ids,
                            source_tool="get_road_network",
                            source_ref=best_route.route_id,
                        )
                    )

        totals_by_type: dict[str, int] = {}
        for a in allocations:
            totals_by_type[a.resource_type] = totals_by_type.get(a.resource_type, 0) + a.quantity
        for rtype, qty in totals_by_type.items():
            claims.append(
                Claim(
                    claim_id=f"alloc_total_{rtype}",
                    text=f"Recommended allocation: {qty} {rtype}",
                    type="allocation",
                    value=qty,
                    unit=rtype,
                    source_tool="get_resources",
                    source_ref=rtype,
                )
            )

        return allocations, routes, claims


SEVEN_AGENTS_SPEC = [
    ("image_interpretation", "Image Interpretation Agent", "IMAGE INTERPRETATION"),
    ("flood_assessment", "Flood Assessment Agent", "FLOOD ASSESSMENT"),
    ("damage_assessment", "Damage Assessment Agent", "DAMAGE ASSESSMENT"),
    ("geospatial_analysis", "Geospatial Analysis Agent", "GEOSPATIAL ANALYSIS"),
    ("priority_assessment", "Priority Assessment Agent", "PRIORITY ASSESSMENT"),
    ("resource_planning", "Resource Planning Agent", "RESOURCE PLANNING"),
    ("verification", "Verification Agent", "VERIFICATION"),
]


class Orchestrator:
    """Executes all 7 specialized agents with live state transitions and trace logging."""

    def __init__(
        self,
        toolkit: ArtifactToolkit,
        weights: PriorityWeightsConfig | None = None,
        on_state_change: Callable[[list[AgentStateRecord]], None] | None = None,
    ) -> None:
        self.toolkit = toolkit
        self.weights = weights or PriorityWeightsConfig()
        self.verifier = VerifierAgent()
        self.on_state_change = on_state_change
        self.states: dict[str, AgentStateRecord] = {
            aid: AgentStateRecord(agent_id=aid, agent_name=name, stage=stage, state="IDLE")
            for aid, name, stage in SEVEN_AGENTS_SPEC
        }

    def _emit(self) -> None:
        if self.on_state_change is not None:
            self.on_state_change(list(self.states.values()))

    def _run_stage(
        self,
        agent_id: str,
        operation: str,
        input_summary: str,
        steps: list[str],
        fn: Callable[[], tuple[Any, VerificationResult, str]],
        trace: list[TraceEvent],
        tool_calls: list[str],
    ) -> Any:
        rec = self.states[agent_id]
        rec.state = "RUNNING"
        rec.current_operation = operation
        rec.input_summary = input_summary
        rec.started_at = _utc_now()
        rec.error = None
        self._emit()

        t0 = time.perf_counter()
        try:
            result, ver, out_summary = fn()
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            rec.completed_at = _utc_now()
            rec.duration_ms = dur_ms
            rec.steps = steps
            rec.output_summary = out_summary
            rec.claims_verified = ver.claims_verified
            rec.claims_total = ver.claims_total
            rec.state = "COMPLETED" if ver.status == "VERIFIED" else "BLOCKED"
            rec.current_operation = "Completed" if ver.status == "VERIFIED" else "; ".join(ver.reasons)
            self._emit()

            trace.append(
                TraceEvent(
                    timestamp_utc=rec.completed_at,
                    stage=rec.stage,
                    agent=rec.agent_name,
                    tool_calls=tool_calls,
                    status="OK" if ver.status == "VERIFIED" else "REFUSED",
                    claims_verified=ver.claims_verified,
                    claims_total=ver.claims_total,
                    duration_ms=dur_ms,
                    summary=out_summary,
                    details={"steps": steps, "reasons": ver.reasons},
                )
            )
            return result
        except Exception as exc:
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            rec.completed_at = _utc_now()
            rec.duration_ms = dur_ms
            rec.state = "FAILED"
            rec.error = str(exc)
            rec.current_operation = f"Failed: {exc}"
            self._emit()
            trace.append(
                TraceEvent(
                    timestamp_utc=rec.completed_at,
                    stage=rec.stage,
                    agent=rec.agent_name,
                    tool_calls=tool_calls,
                    status="ERROR",
                    duration_ms=dur_ms,
                    summary=f"Error: {exc}",
                )
            )
            raise

    def run(self) -> PlanOutput:
        trace: list[TraceEvent] = []

        # 1. Image Interpretation
        def _do_interp() -> tuple[InterpretOutput, VerificationResult, str]:
            out = ImageInterpretationAgent().run(self.toolkit)
            ver = self.verifier.verify_claims(out.claims, self.toolkit)
            return out, ver, f"{out.total_detections} detections ({out.person_count} person, {out.vehicle_count} vehicle, {out.building_count} building)"

        self._run_stage(
            "image_interpretation",
            "Analysing UAV detection records",
            "artifacts/detections.json",
            ["Reading UAV detection records", "Aggregating person/vehicle/building counts", "Validating detection claims"],
            _do_interp,
            trace,
            list(ImageInterpretationAgent.ALLOWED_TOOLS),
        )

        # 2. Flood Assessment
        def _do_flood() -> tuple[FloodOutput, VerificationResult, str]:
            out = FloodAssessmentAgent().run(self.toolkit)
            ver = self.verifier.verify_claims(out.claims, self.toolkit)
            return out, ver, f"{out.flooded_area_km2:.4f} km2 flooded ({out.flood_polygons} polygons, SAR/NDWI IoU={out.flood_iou:.3f})"

        self._run_stage(
            "flood_assessment",
            "Evaluating SAR/NDWI flood masks",
            "artifacts/flood_mask.geojson, flood_stats.json",
            ["Loading flood mask polygons", "Checking SAR vs NDWI agreement IoU", "Calculating flooded area km2"],
            _do_flood,
            trace,
            list(FloodAssessmentAgent.ALLOWED_TOOLS),
        )

        # 3. Damage Assessment
        def _do_damage() -> tuple[DamageOutput, VerificationResult, str]:
            out = DamageAnalysisAgent().run(self.toolkit)
            ver = self.verifier.verify_claims(out.claims, self.toolkit)
            return out, ver, f"{out.total_damaged_buildings} damaged buildings across {out.affected_zones} sectors"

        self._run_stage(
            "damage_assessment",
            "Estimating infrastructure damage severity",
            "zones building footprints + flood mask",
            ["Intersecting buildings with flood footprint", "Computing per-sector damage severity"],
            _do_damage,
            trace,
            list(DamageAnalysisAgent.ALLOWED_TOOLS),
        )

        # 4. Geospatial Analysis
        def _do_spatial() -> tuple[SpatialOutput, VerificationResult, str]:
            out = SpatialReasoningAgent().run(self.toolkit)
            ver = self.verifier.verify_claims(out.claims, self.toolkit)
            return out, ver, f"{out.open_edges_count} open roads, {out.blocked_edges_count} flood-blocked roads"

        self._run_stage(
            "geospatial_analysis",
            "Analysing road connectivity & accessibility",
            "artifacts/road_graph.json, zones.json",
            ["Loading GDAL-free road graph", "Identifying flood-blocked edges", "Evaluating sector accessibility"],
            _do_spatial,
            trace,
            list(SpatialReasoningAgent.ALLOWED_TOOLS),
        )

        # 5. Priority Assessment
        def _do_prio() -> tuple[PriorityOutput, VerificationResult, str]:
            out = PrioritisationAgent().run(self.toolkit, self.weights)
            ver = self.verifier.verify_claims(out.claims, self.toolkit)
            top = out.ranked_zones[0]["name"] if out.ranked_zones else "N/A"
            return out, ver, f"Ranked {len(out.ranked_zones)} sectors; highest priority: {top}"

        prio: PriorityOutput = self._run_stage(
            "priority_assessment",
            "Computing weighted priority scores",
            "0.35 POP + 0.25 DMG + 0.20 FLD + 0.20 INACC",
            ["Normalizing exposed population", "Combining damage, flood & inaccessibility", "Ranking affected sectors"],
            _do_prio,
            trace,
            ["zones"],
        )

        # 6. Resource Planning
        planner = ResponsePlanningAgent()
        allocations_holder: dict[str, Any] = {}

        def _do_plan() -> tuple[dict[str, Any], VerificationResult, str]:
            allocs, rts, p_claims = planner.run(self.toolkit, prio.ranked_zones)
            ver = self.verifier.verify_claims(p_claims, self.toolkit, allocations=allocs, routes=rts)
            if ver.status == "REFUSED":
                allocs, rts, p_claims = planner.run(self.toolkit, prio.ranked_zones, repair_feedback=ver.reasons)
                ver = self.verifier.verify_claims(p_claims, self.toolkit, allocations=allocs, routes=rts)
                ver.repaired = ver.status == "VERIFIED"
            allocations_holder.update({"allocations": allocs, "routes": rts, "claims": p_claims, "ver": ver})
            return allocations_holder, ver, f"Recommended {len(allocs)} allocations & {len(rts)} safe routes (decision support)"

        self._run_stage(
            "resource_planning",
            "Allocating inventory & computing safe routes",
            "data/resources.json + road_graph.json",
            ["Reading depot inventory limits", "Assigning units greedily by priority", "Computing unblocked shortest routes & ETAs"],
            _do_plan,
            trace,
            list(ResponsePlanningAgent.ALLOWED_TOOLS),
        )

        # 7. Final Verification Gate
        def _do_verify() -> tuple[VerificationResult, VerificationResult, str]:
            ver: VerificationResult = allocations_holder["ver"]
            return ver, ver, f"{ver.status}: Claims Verified {ver.claims_verified}/{ver.claims_total}"

        v_final: VerificationResult = self._run_stage(
            "verification",
            "Validating claims, inventory & route safety",
            f"{len(allocations_holder['claims'])} structured claims",
            ["Verifying counts against raw tool outputs", "Confirming allocations <= inventory", "Checking zero blocked edges on all routes"],
            _do_verify,
            trace,
            ["verify_claims"],
        )

        out_dir = self.toolkit.artifacts_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "zones.json").write_text(json.dumps(prio.ranked_zones, indent=2), encoding="utf-8")
        (out_dir / "trace.jsonl").write_text("\n".join(ev.model_dump_json() for ev in trace) + "\n", encoding="utf-8")

        routes: list[RouteRecord] = allocations_holder["routes"]
        allocations: list[AllocationRecord] = allocations_holder["allocations"]
        plan_claims: list[Claim] = allocations_holder["claims"]

        route_features = [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": r.coordinates},
                "properties": r.model_dump(exclude={"coordinates"}),
            }
            for r in routes
        ]
        (out_dir / "routes.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": route_features}, indent=2),
            encoding="utf-8",
        )

        plan_output = PlanOutput(
            status=v_final.status,
            allocations=allocations,
            routes=routes,
            verification=v_final,
            agent_states=list(self.states.values()),
            claims=plan_claims,
        )
        (out_dir / "plan.json").write_text(plan_output.model_dump_json(indent=2), encoding="utf-8")
        (out_dir / "agent_states.json").write_text(
            json.dumps([s.model_dump() for s in self.states.values()], indent=2),
            encoding="utf-8",
        )
        return plan_output
