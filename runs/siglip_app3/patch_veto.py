"""Citizen-photo flood veto: drop water_drainage_issue when SigLIP flood probability < SIGLIP_FLOOD_CONF.
Applies on top of runs/siglip_app/patch.py (+ garbage patch). Usage: python patch_veto.py <app_root>"""
import io, sys
from pathlib import Path
f = Path(sys.argv[1]) / "app/services/orchestrator.py"
s = io.open(f, encoding="utf-8", newline="").read(); nl = "\r\n" if "\r\n" in s else "\n"
def rep(old, new):
    global s
    old, new = old.replace("\n", nl), new.replace("\n", nl); assert s.count(old) == 1, old[:60]; s = s.replace(old, new)
rep('''        else:
            self._add_average_flood(confirmed_hazards, context)
''', '''        else:
            self._add_average_flood(confirmed_hazards, context)
            confirmed_hazards = self._apply_siglip_flood_veto(confirmed_hazards, context)
''')
rep('''    @staticmethod
    def _add_average_flood(''', '''    @staticmethod
    def _apply_siglip_flood_veto(hazards: List[HazardEvaluation], context: Dict[str, Any]) -> List[HazardEvaluation]:
        """Citizen photos: SigLIP decides waterlogging. A YOLO / colour / unified flood is dropped when SigLIP's
        flooding probability is below SIGLIP_FLOOD_CONF. Without SigLIP nothing is vetoed (YOLO backup)."""
        if not any(h.intent == "water_drainage_issue" for h in hazards):
            return hazards
        try:
            from app.services.agents.water_drainage_agent import get_siglip_flood_model, _flood_prob, SIGLIP_FLOOD_CONF
            m = get_siglip_flood_model()
            if m is None or context.get("img") is None:
                return hazards
            p = _flood_prob(m, context["img"])
        except Exception as ex:
            logger.error(f"SigLIP flood veto failed: {ex}")
            return hazards
        context["siglip_flood_prob"] = round(p, 4)
        if p >= SIGLIP_FLOOD_CONF:
            return hazards
        logger.info(f"Waterlogging vetoed by SigLIP ({p:.2f})")
        return [h for h in hazards if h.intent != "water_drainage_issue"]

    @staticmethod
    def _add_average_flood(''')
io.open(f, "w", encoding="utf-8", newline="").write(s); print("patched", f)
