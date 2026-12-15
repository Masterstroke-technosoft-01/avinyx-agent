"""Add the SigLIP garbage verifier to an app folder that already has the SigLIP flood patch (runs/siglip_app/patch.py).
Usage: python patch_garbage.py <app_root>"""
import io, sys
from pathlib import Path
R = Path(sys.argv[1])
def patch(f, pairs):
    s = io.open(f, encoding="utf-8", newline="").read(); nl = "\r\n" if "\r\n" in s else "\n"
    for old, new in pairs:
        old, new = old.replace("\n", nl), new.replace("\n", nl)
        assert s.count(old) == 1, (f, old[:70]); s = s.replace(old, new)
    io.open(f, "w", encoding="utf-8", newline="").write(s); print("patched", f)

patch(R / "app/services/agents/sanitation_agent.py", [(
'''class ''', '''GARBAGE_SIGLIP_AGREE = 0.50   # YOLO / colour garbage is kept only if SigLIP gives garbage at least this
GARBAGE_SIGLIP_ALONE = 0.874  # SigLIP alone reports garbage from this (validation threshold keeping 97% of garbage)
_siglip_garbage_model = None
_siglip_garbage_failed = False


def get_siglip_garbage_model():
    """SigLIP garbage verifier (scripts/kaggle/garbage_siglip). None if missing -> YOLO-only garbage logic (backup)."""
    global _siglip_garbage_model, _siglip_garbage_failed
    if _siglip_garbage_model is None and not _siglip_garbage_failed:
        import os
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "garbage_siglip_best.pt"))
        try:
            from app.services.agents.water_drainage_agent import SiglipFloodClassifier  # generic SigLIP + linear head
            _siglip_garbage_model = SiglipFloodClassifier(path) if os.path.exists(path) else None
        except Exception as ex:
            print(f"SigLIP garbage model failed to load, using YOLO backup: {ex}")
        _siglip_garbage_failed = _siglip_garbage_model is None
    return _siglip_garbage_model


class ''')])

patch(R / "app/services/orchestrator.py", [(
'''        if source == "cctv":
            self._add_cctv_flood(confirmed_hazards, context, camera_id)
        else:
            self._add_average_flood(confirmed_hazards, context)
''', '''        confirmed_hazards = self._apply_siglip_garbage(confirmed_hazards, context)

        if source == "cctv":
            self._add_cctv_flood(confirmed_hazards, context, camera_id)
        else:
            self._add_average_flood(confirmed_hazards, context)
'''), (
'''    @staticmethod
    def _add_average_flood(''', '''    @staticmethod
    def _apply_siglip_garbage(hazards: List[HazardEvaluation], context: Dict[str, Any]) -> List[HazardEvaluation]:
        """Garbage = (YOLO / colour garbage AND SigLIP >= GARBAGE_SIGLIP_AGREE) or SigLIP >= GARBAGE_SIGLIP_ALONE.
        Without the SigLIP model the YOLO result is kept unchanged (backup)."""
        try:
            from app.services.agents.sanitation_agent import get_siglip_garbage_model, GARBAGE_SIGLIP_AGREE, GARBAGE_SIGLIP_ALONE
            m = get_siglip_garbage_model()
            if m is None or context.get("img") is None:
                return hazards
            r = m(context["img"])[0]
            p = float(r.probs.data[next(i for i, n in r.names.items() if n == "garbage")])
        except Exception as ex:
            logger.error(f"SigLIP garbage check failed: {ex}")
            return hazards
        context["siglip_garbage_prob"] = round(p, 4)
        garbage = [h for h in hazards if h.agent_id == "sanitation_agent"]
        if garbage and p < GARBAGE_SIGLIP_AGREE:
            logger.info(f"Garbage rejected by SigLIP verifier ({p:.2f})")
            return [h for h in hazards if h.agent_id != "sanitation_agent"]
        for h in garbage:
            h.tags = list(h.tags) + ["siglip_verified_garbage"]
            h.details = {**(h.details or {}), "siglip_garbage_prob": round(p, 3)}
        if not garbage and p >= GARBAGE_SIGLIP_ALONE:
            hazards = hazards + [HazardEvaluation(
                agent_id="sanitation_agent",
                detected=True,
                intent="sanitation_waste_overflow",
                department="Solid Waste & Sanitation",
                severity=6,
                confidence=round(p, 2),
                tags=["waste_overflow", "garbage_dump", "siglip_verified_garbage"],
                description=f"SigLIP vision model detected solid waste / garbage accumulation ({p:.1%} confidence).",
                is_emergency=False,
                details={"siglip_garbage_prob": round(p, 3)},
            )]
        return hazards

    @staticmethod
    def _add_average_flood(''')])

patch(R / "app/services/orchestrator.py", [(
"""                if not (det_box >= 0.5 or (det_box >= 0.35 and probs.get("garbage", 0) >= 0.6)
                        or (probs.get("garbage", 0) >= 0.85 and not is_ir)):""",
"""                # SigLIP garbage verifier sure on its own (GARBAGE_SIGLIP_ALONE) also counts as strong evidence
                siglip_sure = float(d.get("siglip_garbage_prob", 0) or 0) >= 0.874
                if not (det_box >= 0.5 or (det_box >= 0.35 and probs.get("garbage", 0) >= 0.6)
                        or (probs.get("garbage", 0) >= 0.85 and not is_ir) or siglip_sure):""")])
