#!/usr/bin/env python3
"""Instantané des CFCL depuis l'API GeoCFCL -> data/cfcl_api.json (affichage, géométries simplifiées)
et data/cfcl_gee.csv (géométries complètes, prêt à importer dans Google Earth Engine)

Dépendance : shapely (pip install shapely).
CRS : coordonnées en WGS 84 (EPSG:4326, lon/lat), telles que fournies par l'API.
Traitement : simplification topologique à 0,0003° (≈ 33 m à l'équateur) et arrondi à 5 décimales (≈ 1 m)
pour alléger le fichier ; ces géométries servent à l'affichage, pas au calcul de surfaces.
Variables d'environnement : CFCL_API, CFCL_OUT, CFCL_GEE_OUT, CFCL_SOURCE_FILE (test hors ligne).
"""
import csv
import datetime
import json
import os
import sys
import urllib.request

from shapely.geometry import mapping, shape
from shapely.ops import unary_union

API = os.environ.get("CFCL_API", "https://rdc.geocfcl.org/api/applications/?format=json")
OUT = os.environ.get("CFCL_OUT", "data/cfcl_api.json")
GEE_OUT = os.environ.get("CFCL_GEE_OUT", os.path.join(os.path.dirname(OUT) or ".", "cfcl_gee.csv"))
SRC_FILE = os.environ.get("CFCL_SOURCE_FILE")
TOL = 0.0003  # degrés
KEEP = ["id", "name", "province", "territory", "sector", "group", "supporting_org",
        "supporting_org_2", "supporting_org_3", "application_stage", "status",
        "approval_date", "area", "smp_approved", "year_of_approval", "concession_status"]


def rnd(c):
    if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
        return [round(c[0], 5), round(c[1], 5)]
    return [rnd(x) for x in c]


def slim(geom):
    g = shape(geom)
    if not g.is_valid:
        g = g.buffer(0)
    s = g.simplify(TOL, preserve_topology=True)
    if s.is_empty:
        s = g
    m = mapping(s)
    return {"type": m["type"], "coordinates": rnd(m["coordinates"])}


def rnd6(c):
    if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
        return [round(c[0], 6), round(c[1], 6)]
    return [rnd6(x) for x in c]


def categorie(a):
    if a.get("status") == "Accordé":
        return "Attribuée, PSG approuvé" if a.get("smp_approved") else "Attribuée, sans PSG approuvé"
    if "traitement" in (a.get("status") or "").lower():
        return "En cours (IFC)"
    return "Autre statut"


def write_gee_csv(data):
    """CSV pour Earth Engine : une ligne par CFCL ayant au moins un polygone, géométrie GeoJSON complète (WGS 84)."""
    cols = ["id", "nom", "province", "territoire", "secteur", "groupement", "statut_api", "categorie",
            "annee_attribution", "date_approbation", "psg_approuve", "date_psg", "superficie_ha",
            "plan_gestion", "mode_exploitation", "geometry"]
    n, sans = 0, 0
    os.makedirs(os.path.dirname(GEE_OUT) or ".", exist_ok=True)
    with open(GEE_OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for a in data:
            gs = []
            for ft in (a.get("locations") or {}).get("features", []):
                if ft.get("geometry"):
                    g = shape(ft["geometry"])
                    gs.append(g if g.is_valid else g.buffer(0))
            if not gs:
                sans += 1
                continue
            g = gs[0] if len(gs) == 1 else unary_union(gs)
            m = mapping(g)
            w.writerow({"id": a.get("id"), "nom": a.get("name"), "province": a.get("province"),
                        "territoire": a.get("territory"), "secteur": a.get("sector"), "groupement": a.get("group"),
                        "statut_api": a.get("status"), "categorie": categorie(a),
                        "annee_attribution": a.get("year_of_approval") or (a.get("approval_date") or "")[:4],
                        "date_approbation": a.get("approval_date") or "",
                        "psg_approuve": 1 if a.get("smp_approved") else 0,
                        "date_psg": a.get("smp_approval_date") or "", "superficie_ha": a.get("area"),
                        "plan_gestion": a.get("management_plan_approval") or "",
                        "mode_exploitation": a.get("operating_mode") or "",
                        "geometry": json.dumps({"type": m["type"], "coordinates": rnd6(m["coordinates"])},
                                               separators=(",", ":"))})
            n += 1
    print(f"CSV Earth Engine : {n} CFCL avec polygone, {sans} sans polygone -> {GEE_OUT}")


def main():
    try:
        if SRC_FILE:
            with open(SRC_FILE, encoding="utf-8") as f:
                data = json.load(f)
        else:
            req = urllib.request.Request(API, headers={"User-Agent": "SNSF-CFCL-snapshot/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.load(r)
    except Exception as e:  # réseau, JSON invalide, etc.
        print("Échec de lecture de l'API :", e)
        return 1
    if not isinstance(data, list) or not data or not all(isinstance(a, dict) and "name" in a for a in data):
        print("Réponse inattendue : liste d'applications avec champ 'name' attendue.")
        return 1
    apps = []
    for a in data:
        b = {k: a.get(k) for k in KEEP}
        feats = []
        for f in (a.get("locations") or {}).get("features", []):
            if f.get("geometry"):
                feats.append({"type": "Feature", "geometry": slim(f["geometry"]), "properties": {}})
        b["locations"] = {"type": "FeatureCollection", "features": feats}
        apps.append(b)
    if os.path.exists(OUT):  # garde-fou : ne pas écraser par un jeu très réduit
        try:
            old = len(json.load(open(OUT, encoding="utf-8")).get("applications", []))
            if old and len(apps) < 0.5 * old:
                print(f"Refus : {len(apps)} entrées reçues contre {old} dans l'instantané existant.")
                return 1
        except Exception:
            pass
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    payload = {"generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "source": "https://rdc.geocfcl.org/api/applications/", "count": len(apps), "applications": apps}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(apps)} entrées, {sum(len(a['locations']['features']) for a in apps)} polygones -> {OUT}")
    write_gee_csv(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
