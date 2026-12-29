#!/usr/bin/env python3
"""Feux actifs NASA FIRMS (VIIRS 375 m) dans les CFCL et à moins de 5 km -> data/feux.json

Dépendance : shapely >= 2 (installe aussi numpy). CRS : WGS 84 (EPSG:4326) ; heures en UTC.
Source : https://firms.modaps.eosdis.nasa.gov/api/area/ (données en temps quasi réel, satellites
NOAA-20 et NOAA-21 ; 5 jours au plus par requête, donc 6 requêtes par satellite).
Traitement : distance de chaque détection (centre du pixel) au polygone simplifié de l'instantané
GeoCFCL, en projection locale équirectangulaire. Aucune détection n'est inventée ni complétée.
Limite : une détection est une anomalie thermique, pas forcément un feu de forêt.
Sécurité : la clé est lue dans la variable FIRMS_MAP_KEY (secret GitHub) et n'est jamais affichée.
En cas d'échec, aucun fichier n'est écrit : le site garde la dernière version publiée.
Variables : FIRMS_MAP_KEY, FEUX_API, FEUX_OUT, CFCL_OUT (instantané du catalogue).
"""
import csv
import datetime as dt
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

import numpy as np
import shapely
from shapely.geometry import shape

API = os.environ.get("FEUX_API", "https://firms.modaps.eosdis.nasa.gov/api/area/csv")
CAT = os.environ.get("CFCL_OUT", "data/cfcl_api.json")
OUT = os.environ.get("FEUX_OUT", "data/feux.json")
# Suomi NPP n'est plus lu : la NASA a arrêté sa diffusion dans FIRMS au début de novembre 2026
SATS = [("VIIRS_NOAA20_NRT", "NOAA-20"), ("VIIRS_NOAA21_NRT", "NOAA-21")]
JOURS, PAS, TAMPON_KM = 30, 5, 5.0
CHAMPS = ("latitude", "longitude", "acq_date", "acq_time", "confidence", "frp")


class CleRefusee(Exception):
    pass


def lire(cle, sat, zone, debut, essais=3):
    """Une requête FIRMS ; renvoie les lignes du CSV. Les messages n'affichent jamais l'adresse (elle contient la clé)."""
    url = f"{API}/{cle}/{sat}/{zone}/{PAS}/{debut.isoformat()}"
    for i in range(essais):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SNSF-CFCL-snapshot/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                txt = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            txt, err = e.read().decode("utf-8", "replace"), f"HTTP {e.code}"
        except Exception as e:  # réseau, délai dépassé
            txt, err = "", type(e).__name__
        else:
            err = "réponse inattendue"
        if "invalid" in txt[:300].lower() and "map_key" in txt[:300].lower():
            raise CleRefusee
        R = csv.DictReader(io.StringIO(txt))
        if R.fieldnames and all(c in R.fieldnames for c in CHAMPS):
            return list(R)
        print(f"{sat}, {debut} : tentative {i + 1}/{essais}, {err}")
        if i < essais - 1:
            time.sleep(10 * (i + 1))
    return None


def polygones():
    with open(CAT, encoding="utf-8") as f:
        apps = json.load(f)["applications"]
    L = []
    for a in apps:
        for ft in (a.get("locations") or {}).get("features", []):
            g = shape(ft["geometry"])
            if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty:
                L.append((a["id"], g if g.is_valid else g.buffer(0)))
    return L


def main():
    cle = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not cle:
        print("Secret FIRMS_MAP_KEY absent : feux non mis à jour.")
        return 1
    P = polygones()
    if not P:
        print("Aucun polygone dans l'instantané du catalogue.")
        return 1
    b = np.array([g.bounds for _, g in P])
    zone = ",".join(f"{v:.2f}" for v in (b[:, 0].min() - .1, b[:, 1].min() - .1, b[:, 2].max() + .1, b[:, 3].max() + .1))
    fin = dt.datetime.now(dt.timezone.utc).date()
    debut = fin - dt.timedelta(days=JOURS - 1)
    pts, vus, sats_ok, sats_ko, etats = [], set(), [], [], []
    for s, (sat, nom) in enumerate(SATS):
        lignes, complet = [], True
        for d in range(0, JOURS, PAS):
            try:
                r = lire(cle, sat, zone, debut + dt.timedelta(days=d))
            except CleRefusee:
                print("Clé FIRMS refusée : vérifier le secret FIRMS_MAP_KEY.")
                return 1
            if r is None:
                complet = False
                break
            lignes += r
        if not complet:  # un satellite incomplet est écarté et signalé, jamais mélangé
            sats_ko.append(nom)
            continue
        sats_ok.append(nom)
        for r in lignes:
            try:
                j = (dt.date.fromisoformat(r["acq_date"]) - debut).days
                p = (float(r["longitude"]), float(r["latitude"]), j, int(r["acq_time"]), len(sats_ok) - 1,
                     r["confidence"].strip()[:1].lower(), float(r["frp"] or "nan"))
            except ValueError:
                continue
            if 0 <= j < JOURS and p[:5] not in vus:
                vus.add(p[:5])
                pts.append(p)
        # état du satellite : 0 détection dans toute la zone sur 30 jours est anormal, le site le signale
        etats.append({"nom": nom, "n": len(lignes), "dernier": max((r["acq_date"] for r in lignes), default=None)})
        print(f"{nom} : {len(lignes)} détections lues dans la zone"
              + ("" if lignes else " ; ATTENTION, aucune détection sur la période"))
    if not sats_ok:
        print("Aucun satellite complet : feux non mis à jour.")
        return 1
    dedans, proche = {}, {}
    if pts:
        X, Y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
        for ident, g in P:
            x0, y0, x1, y1 = g.bounds
            lat = (y0 + y1) / 2
            kx, ky = 111.320 * math.cos(math.radians(lat)), 110.574  # km par degré
            mx, my = TAMPON_KM / kx, TAMPON_KM / ky
            I = np.where((X >= x0 - mx) & (X <= x1 + mx) & (Y >= y0 - my) & (Y <= y1 + my))[0]
            if not len(I):
                continue
            gk = shapely.transform(g, lambda c: np.column_stack([c[:, 0] * kx, c[:, 1] * ky]))
            dist = shapely.distance(gk, shapely.points(X[I] * kx, Y[I] * ky))
            for i, km in zip(I.tolist(), dist.tolist()):
                if km == 0:
                    dedans.setdefault(i, set()).add(ident)
                elif km <= TAMPON_KM and km < proche.get(i, (1e9, 0))[0]:
                    proche[i] = (km, ident)
    F = []
    for i in sorted(set(dedans) | set(proche), key=lambda i: (pts[i][2], pts[i][3])):
        lon, lat, j, h, s, c, frp = pts[i]
        frp = None if math.isnan(frp) else round(frp, 1)
        ids = sorted(dedans[i]) if i in dedans else [proche[i][1]]
        F.append([round(lon, 5), round(lat, 5), j, h, s, c, frp, 0 if i in dedans else round(max(proche[i][0], .1), 1), ids])
    res = {"generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "source": "NASA FIRMS, VIIRS 375 m, temps quasi réel", "debut": debut.isoformat(), "fin": fin.isoformat(),
           "tampon_km": TAMPON_KM, "satellites": sats_ok, "satellites_absents": sats_ko, "satellites_etat": etats,
           "champs": ["lon", "lat", "jour", "heure_utc", "satellite", "confiance", "frp_mw", "distance_km", "cfcl"],
           "feux": F}
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT + ".tmp", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(OUT + ".tmp", OUT)
    print(f"{len(dedans)} détections dans une CFCL, {len(F) - len(dedans)} à moins de {TAMPON_KM:g} km, "
          f"du {debut} au {fin} -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
