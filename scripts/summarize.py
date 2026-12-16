#!/usr/bin/env python3
"""Create a dated, neutral weekly digest from collected RSS records."""
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LABELS = {"reglementaire": "Réglementaire", "economique": "Économique", "concurrentielle": "Concurrentielle", "technologique": "Technologique"}
now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
start = now - dt.timedelta(days=7)
try:
    articles = json.loads((DATA / "articles.json").read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    articles = []
try:
    status = json.loads((DATA / "status.json").read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    status = {"categories": {}}
recent = [a for a in articles if a.get("collected_at") and start.isoformat()[:10] <= a["collected_at"][:10] <= now.isoformat()[:10]]
categories = {key: [a for a in recent if a.get("category") == key] for key in LABELS}
sources = sorted({c.get("feed_name", "Flux RSS") for c in status.get("categories", {}).values() if c.get("last_success") and c.get("sources_consulted")})
watch_list = sorted(recent, key=lambda a: a.get("collected_at") or "", reverse=True)[:10]
note = {"generated_at": now.isoformat().replace("+00:00", "Z"), "period_start": start.date().isoformat(), "period_end": now.date().isoformat(), "categories": categories, "sources_consulted": sources, "watch_list": watch_list, "notice": "Aucune nouveauté pertinente identifiée dans les éléments collectés." if not recent else "Nouveautés à vérifier dans les publications originales ; aucun classement stratégique n’est effectué.", "limits": ["Période calculée à partir des métadonnées collectées.", "Google Actualités RSS est un agrégateur ; contenu intégral et origine vérifiés manuellement requis.", "La synthèse est une mise en forme factuelle, sans préconisation."]}
(DATA / "weekly-summary.json").write_text(json.dumps(note, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
lines = ["# Synthèse hebdomadaire — AZAÉ INTELLIGENCE", "", f"Période : {note['period_start']} – {note['period_end']} (UTC)", f"Générée : {note['generated_at']}", "", "> Résumé automatique de métadonnées RSS uniquement ; ce document n’est pas une analyse stratégique.", ""]
for key, label in LABELS.items():
    lines.extend([f"## {label}", ""])
    items = categories[key]
    if not items:
        lines.extend(["Aucune nouveauté pertinente identifiée dans les éléments collectés pour cette catégorie.", ""])
    for item in items:
        lines.extend([f"- [{item.get('title','Titre non indiqué')}]({item.get('url','#')}) — {item.get('publisher') or 'éditeur non indiqué'}; publié le {item.get('published_at') or 'date non indiquée'}."])
    if items:
        lines.append("")
lines.extend(["## À surveiller", "", "Nouveautés à vérifier dans les publications originales (non priorisées) : " + (", ".join(item.get("title", "Titre non indiqué") for item in watch_list) if watch_list else "aucune nouveauté pertinente identifiée dans les éléments collectés."), "", "## Sources et limites", "", "Sources consultées : " + (", ".join(sources) if sources else "aucune collecte réussie dans la période"), "", *[f"- {limit}" for limit in note["limits"]], ""])
(ROOT / "notes").mkdir(exist_ok=True)
(ROOT / "notes" / "latest-weekly.md").write_text("\n".join(lines), encoding="utf-8")
print(f"Synthèse produite : {len(recent)} éléments récents")
