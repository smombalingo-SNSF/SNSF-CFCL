#!/usr/bin/env python3
"""Instantané des CFCL depuis l'API GeoCFCL -> data/cfcl_api.json

Dépendance : shapely (pip install shapely).
CRS : coordonnées en WGS 84 (EPSG:4326, lon/lat), telles que fournies par l'API.
Traitement : simplification topologique à 0,0003° (≈ 33 m à l'équateur) et arrondi à 5 décimales (≈ 1 m)
pour alléger le fichier ; ces géométries servent à l'affichage, pas au calcul de surfaces.
Variables d'environnement : CFCL_API, CFCL_OUT, CFCL_SOURCE_FILE (test hors ligne).
"""
import datetime
import json
import os
import sys
import urllib.request

from shapely.geometry import mapping, shape

API = os.environ.get("CFCL_API", "https://rdc.geocfcl.org/api/applications/?format=json")
OUT = os.environ.get("CFCL_OUT", "data/cfcl_api.json")
SRC_FILE = os.environ.get("CFCL_SOURCE_FILE")
TOL = 0.0003  # degrés
KEEP = ["id", "name", "province", "territory", "sector", "group", "supporting_org",
        "supporting_org_2", "supporting_org_3", "application_stage", "status",
        "approval_date", "area", "smp_approved", "year_of_approval"]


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
    return 0


if __name__ == "__main__":
    sys.exit(main())
