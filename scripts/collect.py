#!/usr/bin/env python3
"""Collect public Google News RSS metadata; never invent or summarize articles."""
import argparse
import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FEED_NAME = "Google Actualités RSS (indexation publique)"
QUERIES = {
    "reglementaire": '("APA" OR "PCH" OR "crédit d’impôt" OR "IDCC 3127" OR "services autonomie à domicile" OR "droit du travail" OR "obligation employeur" OR "formation professionnelle" OR HAS) ("services à la personne" OR domicile OR aide)',
    "economique": '("services à la personne" OR "aide à domicile") (SMIC OR inflation OR recrutement OR vieillissement OR financement OR "pouvoir d’achat" OR "coûts salariaux" OR pénurie) (France OR Occitanie OR Hérault)',
    "concurrentielle": '(O2 OR Shiva OR ADMR OR Vitalliance OR "Petits-fils" OR APEF OR "Senior Compagnie") (agence OR tarif OR prestation OR partenariat OR domicile OR avis OR innovation OR ouverture OR fermeture)',
    "technologique": '("services à la personne" OR "aide à domicile") (télégestion OR téléassistance OR domotique OR "intelligence artificielle" OR autonomie OR logiciel OR digitalisation OR administratif)',
}
HEADERS = {"User-Agent": "AzaeIntelligenceVeille/1.0 (+public RSS feed reader)"}
DISCLAIMER = "Score indicatif établi à partir des métadonnées RSS consultées ; ne garantit pas la véracité et ne remplace pas la lecture ni le recoupement de la publication."

def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def parse_date(value):
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OverflowError):
        return None

def clean(value):
    value = html.unescape(re.sub(r"<[^>]*>", " ", value or ""))
    return " ".join(value.split())[:500]

def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def classify_source(url, publisher):
    host = urllib.parse.urlparse(url or "").hostname or ""
    official = (".gouv.fr", "legifrance.gouv.fr", "urssaf.fr", "cnsa.fr", "has-sante.fr", "insee.fr", "francetravail.fr", "herault.fr")
    gray = ("fedesap.org", "fesp.fr", "opcoep.fr", "pappers.fr", "o2.fr", "shiva.fr", "admr.org", "vitalliance.fr", "petits-fils.com", "apef.fr", "senior-compagnie.fr")
    if host.endswith(official):
        return "Blanche — officielle"
    if host.endswith(gray):
        return "Grise — organisation ou éditeur intéressé"
    if publisher:
        return "Médiatique — éditeur rapporté par le flux, à qualifier"
    return "Numérique — éditeur non identifié"

def score_item(publisher_url, publisher, author, published, title, summary):
    host = urllib.parse.urlparse(publisher_url or "").hostname or ""
    criteria = {
        "Auteur": {"score": 1 if author or publisher else 0, "reason": "Auteur ou éditeur nommé dans le flux ; compétence non vérifiée indépendamment." if author or publisher else "Aucun auteur ou éditeur identifiable dans les métadonnées."},
        "Date": {"score": 1 if published else 0, "reason": "Date fournie par le flux RSS ; date originale non vérifiée indépendamment." if published else "Aucune date de publication exploitable dans le flux."},
        "Sources d’origine": {"score": 1 if publisher_url and publisher else 0, "reason": "Nom et URL d’éditeur rapportés par le flux ; page de publication non vérifiée." if publisher_url and publisher else "Éditeur ou URL d’origine non identifiable dans les métadonnées."},
        "Cohérence": {"score": 1 if title and summary else (0 if not title else 1), "reason": "Titre et résumé présents dans le flux ; pas de recoupement indépendant ni de lecture intégrale." if title and summary else "Titre RSS seul ; cohérence du contenu non vérifiée."},
        "Intention": {"score": 1 if publisher else 0, "reason": "Éditeur nommé ; objectivité et conflits d’intérêts non évalués." if publisher else "Émetteur non identifiable ; intention non évaluable."},
    }
    return {"score": sum(x["score"] for x in criteria.values()), "criteria": criteria, "disclaimer": DISCLAIMER}

def normalize_territory_text(value):
    value = unicodedata.normalize("NFKD", value.lower())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value).split())


@lru_cache(maxsize=1)
def department_directory():
    return json.loads((ROOT / "data" / "departments.json").read_text(encoding="utf-8"))


def territory_from(*values):
    text = f" {normalize_territory_text(' '.join(value or '' for value in values))} "
    departments = department_directory()
    for department in sorted(departments, key=lambda item: len(item["name"]), reverse=True):
        name = f" {normalize_territory_text(department['name'])} "
        if name in text:
            return department["name"]
    return None

def feed_url_for(category):
    query = urllib.parse.quote(QUERIES[category])
    return f"https://news.google.com/rss/search?q={query}&hl=fr&gl=FR&ceid=FR:fr"

def fetch(category):
    feed_url = feed_url_for(category)
    request = urllib.request.Request(feed_url, headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                raw = response.read(2_000_001)
            break
        except urllib.error.HTTPError as exc:
            if (exc.code != 429 and not 500 <= exc.code < 600) or attempt == 2:
                raise
            retry_after = exc.headers.get("Retry-After", "")
            try:
                delay = float(retry_after)
            except ValueError:
                try:
                    retry_at = email.utils.parsedate_to_datetime(retry_after)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=dt.timezone.utc)
                    delay = (retry_at - dt.datetime.now(dt.timezone.utc)).total_seconds()
                except (TypeError, ValueError, OverflowError):
                    delay = 2 ** (attempt + 1)
            exc.close()
            time.sleep(min(max(delay, 1), 30))
    if len(raw) > 2_000_000:
        raise RuntimeError("Flux supérieur à la limite de 2 Mo")
    root = ET.fromstring(raw)
    entries = []
    for node in root.findall(".//item")[:50]:
        title = clean(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        if not title or urllib.parse.urlparse(link).scheme not in ("http", "https"):
            continue
        source = node.find("source")
        publisher = clean(source.text if source is not None else "")
        publisher_url = source.attrib.get("url", "") if source is not None else ""
        if urllib.parse.urlparse(publisher_url).scheme not in ("http", "https"):
            publisher_url = ""
        author = clean(node.findtext("author") or node.findtext("creator")) or None
        published = parse_date(node.findtext("pubDate"))
        summary = clean(node.findtext("description"))
        key = hashlib.sha256(link.encode("utf-8")).hexdigest()[:20]
        entries.append({"id": key, "category": category, "title": title, "summary": summary, "publisher": publisher or None, "author": author, "url": link, "publisher_url": publisher_url or None, "feed_url": feed_url, "feed_name": FEED_NAME, "source_type": classify_source(publisher_url, publisher), "territory": territory_from(title, summary), "published_at": published, "effective_date": None, "collected_at": now(), "audiences": None, "practical_consequences": None, "reliability": score_item(publisher_url, publisher, author, published, title, summary), "source_metadata_only": True})
    return feed_url, entries

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", choices=tuple(QUERIES), required=True)
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    articles_path, status_path = DATA / "articles.json", DATA / "status.json"
    articles = load_json(articles_path, [])
    status = load_json(status_path, {"last_success": None, "categories": {}, "limits": []})
    category_status = status.setdefault("categories", {}).setdefault(args.category, {"last_success": None, "sources_consulted": [], "errors": []})
    timestamp = now()
    try:
        feed_url, collected = fetch(args.category)
        existing = {a.get("id"): a for a in articles}
        changed = 0
        for item in collected:
            previous = existing.get(item["id"])
            if previous:
                is_changed = any(previous.get(key) != item.get(key) for key in ("title", "summary", "publisher", "publisher_url", "published_at", "territory", "reliability"))
                if is_changed:
                    item["changed"] = True
                    changed += 1
                else:
                    item["collected_at"] = previous.get("collected_at", item["collected_at"])
                item["first_collected_at"] = previous.get("first_collected_at", previous.get("collected_at"))
                existing[item["id"]] = item
            else:
                item["first_collected_at"] = timestamp
                existing[item["id"]] = item
                changed += 1
        for item in existing.values():
            item["territory"] = territory_from(item.get("title"), item.get("summary"))
        articles = sorted(existing.values(), key=lambda a: a.get("published_at") or "", reverse=True)[:1000]
        category_status.update({"last_success": timestamp, "feed_name": FEED_NAME, "sources_consulted": [feed_url], "errors": [], "items_received": len(collected), "new_or_changed": changed, "limit": "Le flux agrégateur fournit des métadonnées ; aucune vérification intégrale ou source sociale."})
        status["last_success"] = timestamp
        status["limits"] = ["Google Actualités RSS est l’unique point d’accès automatisé ; les éditeurs affichés sont ceux rapportés par le flux.", "Les résumés sont repris des flux, sans rédaction ou validation automatisée.", "Aucune collecte de LinkedIn/réseaux sociaux, aucun contournement de restriction d’accès."]
        articles_path.write_text(json.dumps(articles, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{args.category}: HTTP 200; {len(collected)} éléments lus; {changed} nouveaux ou modifiés")
    except (urllib.error.URLError, TimeoutError, ET.ParseError, RuntimeError, OSError) as exc:
        category_status["errors"] = [f"{FEED_NAME}: {type(exc).__name__}: {exc}"]
        category_status["attempted_at"] = timestamp
        category_status["sources_consulted"] = [feed_url_for(args.category)]
        category_status["attempted_at"] = timestamp
        status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Échec collecte {args.category}: {exc}", file=sys.stderr)
        raise

if __name__ == "__main__":
    main()
