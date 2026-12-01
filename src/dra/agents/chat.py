"""Structured 7-part operational query engine with Verifier gate and optional Gemini paraphrasing."""

from __future__ import annotations

import os
import re

from dra.agents.tools import ArtifactToolkit, normalize_resource
from dra.agents.verifier import VerifierAgent
from dra.common.schemas import ChatResponse, Claim

_DISPATCH_RE = re.compile(r"\b(dispatch|send|deploy|assign)\b", re.IGNORECASE)
_SECTOR_RE = re.compile(r"\b(?:sector|zone)\s*[-_#]?\s*(\d+)\b", re.IGNORECASE)
_PEOPLE_RE = re.compile(r"\b(\d+)\s*(?:people|persons|civilians|trapped|residents)\b", re.IGNORECASE)
_RESOURCE_RE = re.compile(
    r"\b(helicopters?|choppers?|boats?|rescue[\s_-]?teams?|medical[\s_-]?units?|supply[\s_-]?trucks?)\b",
    re.IGNORECASE,
)


class ChatEngine:
    """Answers operational queries with 7 structured audit fields, strictly gated by VerifierAgent."""

    def __init__(self, toolkit: ArtifactToolkit) -> None:
        self.toolkit = toolkit
        self.verifier = VerifierAgent()

    def answer(self, query: str) -> ChatResponse:
        q = query.strip()
        ql = q.lower()

        if _DISPATCH_RE.search(q) or (_RESOURCE_RE.search(q) and not any(k in ql for k in ("available", "inventory"))):
            return self._handle_dispatch(q)
        if any(k in ql for k in ("road", "route", "blocked", "accessible")):
            return self._handle_roads(q)
        if any(k in ql for k in ("inventory", "available", "resource", "depot")):
            return self._handle_inventory(q)
        if any(k in ql for k in ("explain", "why", "priority", "highest", "worst", "sector", "zone", "plan")):
            return self._handle_zones(q)
        if any(k in ql for k in ("flood", "sar", "ndwi", "iou", "water", "area", "situation")):
            return self._handle_flood(q)
        return self._handle_summary(q)

    def _handle_dispatch(self, query: str) -> ChatResponse:
        claims: list[Claim] = []
        sector_match = _SECTOR_RE.search(query)
        res_match = _RESOURCE_RE.search(query)
        people_match = _PEOPLE_RE.search(query)

        zone_name = f"Sector {sector_match.group(1)}" if sector_match else "Sector 1"
        zone = self.toolkit.resolve_zone(zone_name)
        res_raw = res_match.group(1) if res_match else "rescue_team"
        res_key = normalize_resource(res_raw)

        claims.extend(
            [
                Claim(claim_id="chat_zone", text=f"Target zone {zone_name}", type="entity", value=zone_name, source_tool="zones", source_ref="zone"),
                Claim(claim_id="chat_res", text=f"Requested resource {res_key}", type="entity", value=res_key, source_tool="get_resources", source_ref="resource"),
                Claim(claim_id="chat_alloc", text=f"Allocate 1 {res_key}", type="allocation", value=1, unit=res_key, source_tool="get_resources", source_ref=res_key),
            ]
        )
        if people_match and zone is not None:
            claimed_people = int(people_match.group(1))
            claims.append(
                Claim(
                    claim_id="chat_people",
                    text=f"{claimed_people} people in {zone['name']}",
                    type="count",
                    value=claimed_people,
                    unit="people",
                    source_tool="zones",
                    source_ref=f"{zone['zone_id']}:exposed_population",
                )
            )

        ver = self.verifier.verify_claims(claims, self.toolkit)
        inv = self.toolkit.get_resources()["totals"]
        avail_summary = ", ".join(f"{k}={v}" for k, v in inv.items())
        true_count = zone["exposed_population"] if zone is not None else "unknown"
        true_res = inv.get(res_key, 0)

        steps = [
            f"Parsed dispatch request: resource={res_key}, target={zone_name}",
            f"Queried zones.json for {zone_name} (exposed_population={true_count})",
            f"Queried resources.json for {res_key} (available={true_res})",
            f"Executed VerifierAgent ({ver.claims_verified}/{ver.claims_total} claims passed)",
        ]
        findings = [
            f"{zone_name} exposed population: {true_count}",
            f"Inventory for {res_key}: {true_res} ({avail_summary})",
        ]

        if ver.status == "REFUSED":
            msg = (
                f"REFUSED: Cannot recommend dispatch of {res_key} to {zone_name}. "
                f"True exposed count in {zone_name} is {true_count} people. "
                f"Inventory for '{res_key}' is {true_res} (available: {avail_summary}). "
                f"Reasons: {'; '.join(ver.reasons)}"
            )
            return ChatResponse(
                query=query,
                status="REFUSED",
                answer=msg,
                parsed_intent="resource_dispatch_request",
                data_retrieved=["zones.json", "data/resources.json"],
                agents_invoked=["Resource Planning Agent", "Verification Agent"],
                processing_steps=steps,
                findings=findings,
                claims_verified=ver.claims_verified,
                claims_total=ver.claims_total,
                reasons=ver.reasons,
                used_llm=False,
                claims=claims,
            )

        det_answer = (
            f"Decision-support recommendation: 1 {res_key} is eligible for {zone['name']} "
            f"(available {res_key}: {true_res}, exposed population: {true_count})."
        )
        final_text, used_llm = self._maybe_paraphrase(det_answer, claims)
        return ChatResponse(
            query=query,
            status="VERIFIED",
            answer=final_text,
            parsed_intent="resource_dispatch_request",
            data_retrieved=["zones.json", "data/resources.json"],
            agents_invoked=["Resource Planning Agent", "Verification Agent"],
            processing_steps=steps,
            findings=findings,
            claims_verified=ver.claims_verified,
            claims_total=ver.claims_total,
            used_llm=used_llm,
            claims=claims,
        )

    def _handle_roads(self, query: str) -> ChatResponse:
        graph = self.toolkit.get_road_network()
        blocked = [d.get("name", d.get("edge_id")) for _, _, d in graph.edges(data=True) if d.get("blocked")]
        open_cnt = sum(1 for _, _, d in graph.edges(data=True) if not d.get("blocked"))
        claims = [
            Claim(claim_id="roads_zone", text="Sector 1 exists", type="entity", value="sector_1", source_tool="get_accessibility", source_ref="zone")
        ]
        ver = self.verifier.verify_claims(claims, self.toolkit)
        det = f"Road network status: {len(blocked)} blocked segments ({', '.join(blocked[:5])}), {open_cnt} accessible segments."
        final_text, used_llm = self._maybe_paraphrase(det, claims)
        return ChatResponse(
            query=query,
            status=ver.status,
            answer=final_text,
            parsed_intent="road_accessibility_query",
            data_retrieved=["artifacts/road_graph.json", "artifacts/roads.geojson"],
            agents_invoked=["Geospatial Analysis Agent", "Verification Agent"],
            processing_steps=["Loaded road graph", f"Filtered blocked edges ({len(blocked)})", "Verified spatial references"],
            findings=[f"Blocked segments: {len(blocked)}", f"Accessible segments: {open_cnt}"],
            claims_verified=ver.claims_verified,
            claims_total=ver.claims_total,
            used_llm=used_llm,
            claims=claims,
        )

    def _handle_zones(self, query: str) -> ChatResponse:
        zones = sorted(self.toolkit.get_zones(), key=lambda z: float(z.get("priority_score", 0.0)), reverse=True)
        if not zones:
            return ChatResponse(query=query, status="REFUSED", answer="REFUSED: No zone records available.", parsed_intent="zone_priority_query", reasons=["no_zones"])

        sec_m = _SECTOR_RE.search(query)
        target = self.toolkit.resolve_zone(f"Sector {sec_m.group(1)}") if sec_m else zones[0]
        target = target or zones[0]
        bd = target.get("priority_breakdown", {})

        claims = [
            Claim(
                claim_id=f"z_pop_{target['zone_id']}",
                text=f"{target['name']} exposed_population={target['exposed_population']}",
                type="count",
                value=int(target["exposed_population"]),
                unit="people",
                source_tool="zones",
                source_ref=f"{target['zone_id']}:exposed_population",
            )
        ]
        ver = self.verifier.verify_claims(claims, self.toolkit)
        det = (
            f"{target['name']} priority score is {target['priority_score']:.3f} "
            f"(exposed={target['exposed_population']} [{target.get('population_source', 'PROXY')}], "
            f"flood={target['flood_fraction']*100:.1f}%, damage={bd.get('damage_severity', 0):.2f}, "
            f"inaccessibility={bd.get('inaccessibility', 0):.2f}). "
            f"Top ranked overall: {zones[0]['name']} ({zones[0]['priority_score']:.3f})."
        )
        final_text, used_llm = self._maybe_paraphrase(det, claims)
        return ChatResponse(
            query=query,
            status=ver.status,
            answer=final_text,
            parsed_intent="zone_priority_explanation",
            data_retrieved=["artifacts/zones.json", "artifacts/plan.json"],
            agents_invoked=["Priority Assessment Agent", "Verification Agent"],
            processing_steps=[f"Selected {target['name']}", "Extracted 4-factor priority breakdown", "Verified exposed population against zones.json"],
            findings=[f"Score: {target['priority_score']:.3f}", f"Exposed pop: {target['exposed_population']}", f"Flood fraction: {target['flood_fraction']:.3f}"],
            claims_verified=ver.claims_verified,
            claims_total=ver.claims_total,
            used_llm=used_llm,
            claims=claims,
        )

    def _handle_flood(self, query: str) -> ChatResponse:
        stats = self.toolkit.get_flood_stats()
        area = float(stats.get("flooded_area_km2", 0.0))
        iou = float(stats.get("iou", 0.0))
        claims = [
            Claim(claim_id="fl_area", text=f"Flooded area {area:.4f} km2", type="area", value=area, unit="km2", source_tool="get_flood_stats", source_ref="flooded_area_km2", tolerance=0.01),
            Claim(claim_id="fl_iou", text=f"SAR/NDWI IoU {iou:.4f}", type="area", value=iou, unit="iou", source_tool="get_flood_stats", source_ref="iou", tolerance=0.01),
        ]
        ver = self.verifier.verify_claims(claims, self.toolkit)
        det = f"Flood situation ({stats.get('source', 'UNKNOWN')}): {area:.4f} km2 inundated across Guwahati AOI, SAR/NDWI agreement IoU={iou:.4f}."
        final_text, used_llm = self._maybe_paraphrase(det, claims)
        return ChatResponse(
            query=query,
            status=ver.status,
            answer=final_text,
            parsed_intent="flood_situation_analysis",
            data_retrieved=["artifacts/flood_stats.json", "artifacts/flood_mask.geojson"],
            agents_invoked=["Flood Assessment Agent", "Verification Agent"],
            processing_steps=["Loaded flood_stats.json", "Checked SAR vs NDWI IoU", "Verified area claims"],
            findings=[f"Flooded area: {area:.4f} km2", f"SAR/NDWI IoU: {iou:.4f}"],
            claims_verified=ver.claims_verified,
            claims_total=ver.claims_total,
            used_llm=used_llm,
            claims=claims,
        )

    def _handle_inventory(self, query: str) -> ChatResponse:
        inv = self.toolkit.get_resources()["totals"]
        claims = [
            Claim(claim_id=f"inv_{k}", text=f"{k}={v}", type="count", value=v, unit=k, source_tool="get_resources", source_ref=k)
            for k, v in inv.items()
        ]
        ver = self.verifier.verify_claims(claims, self.toolkit)
        summary = ", ".join(f"{k}: {v}" for k, v in inv.items())
        det = f"Available SYNTHETIC inventory across depots — {summary}."
        final_text, used_llm = self._maybe_paraphrase(det, claims)
        return ChatResponse(
            query=query,
            status=ver.status,
            answer=final_text,
            parsed_intent="inventory_lookup",
            data_retrieved=["data/resources.json"],
            agents_invoked=["Resource Planning Agent", "Verification Agent"],
            processing_steps=["Read depot inventory totals", "Verified all resource counts"],
            findings=[f"{k}: {v}" for k, v in inv.items()],
            claims_verified=ver.claims_verified,
            claims_total=ver.claims_total,
            used_llm=used_llm,
            claims=claims,
        )

    def _handle_summary(self, query: str) -> ChatResponse:
        dets = self.toolkit.get_detections()
        stats = self.toolkit.get_flood_stats()
        area = float(stats.get("flooded_area_km2", 0.0))
        claims = [
            Claim(claim_id="sum_dets", text=f"Detections: {len(dets)}", type="count", value=len(dets), unit="detections", source_tool="get_detections", source_ref="total"),
            Claim(claim_id="sum_area", text=f"Flooded area: {area}", type="area", value=area, unit="km2", source_tool="get_flood_stats", source_ref="flooded_area_km2", tolerance=0.01),
        ]
        ver = self.verifier.verify_claims(claims, self.toolkit)
        det = f"Operational status: {len(dets)} detections logged, {area:.4f} km2 flooded."
        final_text, used_llm = self._maybe_paraphrase(det, claims)
        return ChatResponse(
            query=query,
            status=ver.status,
            answer=final_text,
            parsed_intent="operational_summary",
            data_retrieved=["artifacts/detections.json", "artifacts/flood_stats.json"],
            agents_invoked=["Image Interpretation Agent", "Flood Assessment Agent", "Verification Agent"],
            processing_steps=["Aggregated detection count", "Loaded flood area stats", "Verified summary claims"],
            findings=[f"Total detections: {len(dets)}", f"Flooded area: {area:.4f} km2"],
            claims_verified=ver.claims_verified,
            claims_total=ver.claims_total,
            used_llm=used_llm,
            claims=claims,
        )

    def _maybe_paraphrase(self, deterministic_text: str, claims: list[Claim]) -> tuple[str, bool]:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            return deterministic_text, False
        try:
            import google.generativeai as genai

            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            prompt = (
                "Rewrite the following emergency operations status concisely without changing, "
                "adding, or removing ANY number, sector ID, or resource name:\n\n"
                f"{deterministic_text}"
            )
            resp = model.generate_content(prompt)
            candidate = (resp.text or "").strip()
            if candidate and self.verifier.verify_text_against_claims(candidate, claims, self.toolkit):
                return candidate, True
        except Exception:
            pass
        return deterministic_text, False
