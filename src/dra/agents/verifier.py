"""Evidence-locked VerifierAgent checking every claim, allocation, route, and LLM paraphrase."""

from __future__ import annotations

import math
import re
from typing import Any

from dra.agents.tools import ArtifactToolkit, normalize_id, normalize_resource
from dra.common.schemas import AllocationRecord, Claim, RouteRecord, VerificationResult
from dra.geo.routing import validate_route_edges

_NUM_RE = re.compile(r"(?<![A-Za-z_])\d+(?:\.\d+)?")
_SECTOR_RE = re.compile(r"\b(?:sector|zone)\s*[-_#]?\s*(\d+)\b", re.IGNORECASE)


class VerifierAgent:
    """Strictly verifies structured Claims, Allocations, Routes, and optional LLM paraphrases."""

    def verify_claims(
        self,
        claims: list[Claim],
        toolkit: ArtifactToolkit,
        allocations: list[AllocationRecord] | None = None,
        routes: list[RouteRecord] | None = None,
    ) -> VerificationResult:
        reasons: list[str] = []
        verified_count = 0

        for claim in claims:
            ok, reason = self._check_claim(claim, toolkit)
            if ok:
                verified_count += 1
            else:
                reasons.append(reason)

        if allocations is not None:
            ok_alloc, alloc_reasons = self._check_allocations(allocations, toolkit)
            if not ok_alloc:
                reasons.extend(alloc_reasons)

        if routes is not None:
            ok_routes, route_reasons = self._check_routes(routes, toolkit)
            if not ok_routes:
                reasons.extend(route_reasons)

        status = "VERIFIED" if (not reasons and verified_count == len(claims)) else "REFUSED"
        return VerificationResult(
            status=status,
            claims_verified=verified_count,
            claims_total=len(claims),
            reasons=reasons,
        )

    def _check_claim(self, claim: Claim, toolkit: ArtifactToolkit) -> tuple[bool, str]:
        if claim.type in ("count", "area"):
            truth = self._lookup_numeric_truth(claim.source_tool, claim.source_ref, toolkit)
            if truth is None:
                return False, f"Claim '{claim.claim_id}': unable to resolve reference '{claim.source_ref}' via {claim.source_tool}."
            try:
                claimed_val = float(claim.value)
            except (TypeError, ValueError):
                return False, f"Claim '{claim.claim_id}': non-numeric value '{claim.value}'."
            tol = max(0.0, float(claim.tolerance))
            if not math.isclose(claimed_val, float(truth), abs_tol=tol, rel_tol=0.0):
                return (
                    False,
                    f"Claim '{claim.claim_id}' mismatch: claimed {claim.value} {claim.unit}, "
                    f"actual from {claim.source_tool} ({claim.source_ref}) is {truth} {claim.unit}.".strip(),
                )
            return True, ""

        if claim.type == "entity":
            ref = claim.source_ref.lower()
            val_str = str(claim.value)
            if "zone" in ref or "sector" in ref:
                z = toolkit.resolve_zone(val_str)
                if z is None:
                    return False, f"Claim '{claim.claim_id}': zone/sector '{val_str}' does not exist."
                return True, ""
            if "resource" in ref:
                inv = toolkit.get_resources()["totals"]
                res_key = normalize_resource(val_str)
                available = inv.get(res_key, 0)
                if res_key not in inv or available <= 0:
                    return (
                        False,
                        f"Claim '{claim.claim_id}': resource '{res_key}' unavailable in inventory (available={available}).",
                    )
                return True, ""
            return False, f"Claim '{claim.claim_id}': unsupported entity ref '{claim.source_ref}'."

        if claim.type == "allocation":
            inv = toolkit.get_resources()["totals"]
            res_key = normalize_resource(claim.source_ref)
            qty = int(claim.value)
            available = inv.get(res_key, 0)
            if qty <= 0 or qty > available:
                return (
                    False,
                    f"Claim '{claim.claim_id}': requested {qty} '{res_key}' exceeds available inventory ({available}).",
                )
            return True, ""

        if claim.type == "route":
            edge_ids = claim.value if isinstance(claim.value, list) else []
            graph = toolkit.get_road_network()
            valid, bad = validate_route_edges(graph, edge_ids)
            if not valid:
                return False, f"Claim '{claim.claim_id}': invalid or blocked route edges {bad}."
            return True, ""

        return False, f"Claim '{claim.claim_id}': unknown claim type '{claim.type}'."

    def _lookup_numeric_truth(self, source_tool: str, source_ref: str, toolkit: ArtifactToolkit) -> float | None:
        ref = source_ref.strip()
        if source_tool == "get_detections":
            dets = toolkit.get_detections()
            if ref == "total":
                return float(len(dets))
            if ref.startswith("class:"):
                cls = ref.split(":", 1)[1].lower()
                return float(sum(1 for d in dets if str(d.get("class_name", "")).lower() == cls))

        if source_tool == "get_flood_stats":
            stats = toolkit.get_flood_stats()
            if ref in stats:
                return float(stats[ref])

        if source_tool == "get_resources":
            inv = toolkit.get_resources()["totals"]
            res_key = normalize_resource(ref)
            return float(inv.get(res_key, 0))

        if source_tool in ("get_accessibility", "get_building_damage", "zones"):
            if ":" in ref:
                zone_key, field = ref.split(":", 1)
                z = toolkit.resolve_zone(zone_key)
                if z is not None and field in z:
                    return float(z[field])
            if ref == "total_exposed_population":
                return float(sum(int(z.get("exposed_population", 0)) for z in toolkit.get_zones()))
            if ref == "total_damaged_buildings":
                return float(sum(int(z.get("damaged_buildings", 0)) for z in toolkit.get_zones()))

        return None

    def _check_allocations(
        self, allocations: list[AllocationRecord], toolkit: ArtifactToolkit
    ) -> tuple[bool, list[str]]:
        inv = toolkit.get_resources()["totals"]
        totals_used: dict[str, int] = {}
        reasons: list[str] = []
        for a in allocations:
            if toolkit.resolve_zone(a.zone_id) is None:
                reasons.append(f"Allocation references unknown zone '{a.zone_id}'.")
            rk = normalize_resource(a.resource_type)
            totals_used[rk] = totals_used.get(rk, 0) + int(a.quantity)
        for rk, used in totals_used.items():
            avail = inv.get(rk, 0)
            if used > avail:
                reasons.append(
                    f"Over-allocation for '{rk}': allocated {used} > available inventory {avail}."
                )
        return len(reasons) == 0, reasons

    def _check_routes(self, routes: list[RouteRecord], toolkit: ArtifactToolkit) -> tuple[bool, list[str]]:
        graph = toolkit.get_road_network()
        reasons: list[str] = []
        for r in routes:
            if r.has_blocked_edge:
                reasons.append(f"Route '{r.route_id}' is flagged as containing a blocked edge.")
                continue
            valid, bad = validate_route_edges(graph, r.edge_ids)
            if not valid:
                reasons.append(f"Route '{r.route_id}' failed road-graph verification: {bad}.")
        return len(reasons) == 0, reasons

    def verify_text_against_claims(
        self, text: str, claims: list[Claim], toolkit: ArtifactToolkit
    ) -> bool:
        """Gate optional LLM paraphrasing: reject if any number or sector ID is ungrounded."""
        allowed_nums: set[str] = set()
        for c in claims:
            for match in _NUM_RE.findall(str(c.value)):
                allowed_nums.add(str(float(match)))
            for match in _NUM_RE.findall(c.text):
                allowed_nums.add(str(float(match)))

        for num_str in _NUM_RE.findall(text):
            if str(float(num_str)) not in allowed_nums:
                return False

        valid_zones = {normalize_id(z["zone_id"]) for z in toolkit.get_zones()}
        for sec_num in _SECTOR_RE.findall(text):
            if f"sector_{sec_num}" not in valid_zones:
                return False
        return True
