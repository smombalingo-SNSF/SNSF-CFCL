#!/usr/bin/env python3
"""Nombre d'alertes de perturbation (GLAD-L, GLAD-S2, RADD) par CFCL -> data/alertes.json

Dépendance : shapely >= 2. CRS : WGS 84 (EPSG:4326) ; dates en UTC.
Source : jeu gfw_integrated_alerts, API de données de Global Forest Watch (UMD/GLAD et WUR, CC BY 4.0),
https://data-api.globalforestwatch.org/ : une requête par CFCL, avec le polygone simplifié de l'instantané GeoCFCL.
Unité : une alerte = un pixel d'environ 10 m signalé comme perturbé (GLAD-L rééchantillonné depuis 30 m).
Ce n'est ni un événement, ni une surface déboisée, ni une perturbation confirmée sur le terrain.
Périodes : comme sur la carte, de (aujourd'hui - n jours) à aujourd'hui, bornes comprises.
Une CFCL dont la requête échoue est inscrite dans « echecs » : jamais de zéro par défaut.
Sécurité : la clé est lue dans la variable GFW_API_KEY (secret GitHub) et n'est jamais affichée.
En cas d'échec général, aucun fichier n'est écrit : le site garde la dernière version publiée.
Variables : GFW_API_KEY, GFW_ORIGINE (domaine déclaré avec la clé), ALERTES_API, ALERTES_OUT, CFCL_OUT.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from shapely.geometry import MultiPolygon, mapping, shape
from shapely.ops import unary_union

API = os.environ.get("ALERTES_API", "https://data-api.globalforestwatch.org/dataset/gfw_integrated_alerts")
ORIGINE = os.environ.get("GFW_ORIGINE", "https://smombalingo-snsf.github.io")
CAT = os.environ.get("CFCL_OUT", "data/cfcl_api.json")
OUT = os.environ.get("ALERTES_OUT", "data/alertes.json")
PERIODES = [30, 90, 180, 365]
CONF = ["nominal", "high", "highest"]  # niveaux de confiance du jeu intégré, du plus faible au plus élevé
J, C = "gfw_integrated_alerts__date", "gfw_integrated_alerts__confidence"
ECHECS_MAX = 0.2  # au-delà de cette part de CFCL en échec, rien n'est publié


class CleRefusee(Exception):
    pass


class EnTete(str):
    """Nom d'en-tête envoyé tel quel : urllib écrit « X-Api-Key », alors que l'API GFW n'accepte que « x-api-key »."""
    def capitalize(self):
        return self

    title = capitalize


def appel(url, cle, corps=None, essais=3):
    """Appel de l'API ; renvoie le champ « data ». La clé n'est transmise que dans l'en-tête."""
    h = {"User-Agent": "SNSF-CFCL-snapshot/1.0", "Content-Type": "application/json", EnTete("x-api-key"): cle, "Origin": ORIGINE}
    for i in range(essais):
        try:
            req = urllib.request.Request(url, headers=h, data=None if corps is None else json.dumps(corps).encode())
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)["data"]
        except urllib.error.HTTPError as e:
            msg = " ".join(e.read()[:300].decode("utf-8", "replace").replace(cle, "***").split())
            err = f"HTTP {e.code} {msg}"
            if e.code == 401 or (e.code == 403 and "api key" in msg.lower()):
                raise CleRefusee(err) from None
            if e.code in (400, 403, 422):  # requête refusée : la répéter ne sert à rien
                break
        except Exception as e:  # réseau, délai dépassé, JSON inattendu
            err = type(e).__name__
        if i < essais - 1:
            time.sleep(5 * (i + 1))
    raise RuntimeError(err)


def refus(cle, e):
    """Aide au diagnostic : forme et empreinte (SHA-256 tronqué) de la clé reçue, réponse du service ; jamais la valeur."""
    forme = "attendu" if re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", cle) else "inattendu"
    print(f"Clé GFW refusée : vérifier le secret GFW_API_KEY. Format {forme}, {len(cle)} caractères (36 attendus), "
          f"empreinte {hashlib.sha256(cle.encode()).hexdigest()[:8]}. Réponse : {e}")


def polygones():
    """Un seul (multi)polygone valide par CFCL : les parties superposées d'une même CFCL ne sont comptées qu'une fois."""
    with open(CAT, encoding="utf-8") as f:
        apps = json.load(f)["applications"]
    P = {}
    for a in apps:
        gs = [shape(ft["geometry"]) for ft in (a.get("locations") or {}).get("features", [])]
        gs = [g if g.is_valid else g.buffer(0) for g in gs if g.geom_type in ("Polygon", "MultiPolygon")]
        g = unary_union(gs) if gs else None
        if g is not None and g.geom_type == "GeometryCollection":
            g = MultiPolygon([x for x in g.geoms if x.geom_type == "Polygon"])
        if g is not None and not g.is_empty:
            P[str(a["id"])] = mapping(g)
    return P


def resumer(lignes, debut, fin, mois):
    """Lignes (date, confiance, nombre) -> nombres par période et confiance, et par mois."""
    p, m = [[0, 0, 0] for _ in PERIODES], [0] * len(mois)
    for r in lignes:
        d, k, n = dt.date.fromisoformat(str(r[J])[:10]), CONF.index(r[C]), int(r["count"])
        if not debut <= d <= fin:
            continue
        m[mois.index(d.isoformat()[:7])] += n
        for i, nj in enumerate(PERIODES):
            if d >= fin - dt.timedelta(days=nj):
                p[i][k] += n
    return {"p": p, "m": m}


def main():
    cle = os.environ.get("GFW_API_KEY", "").strip()
    if not cle:
        print("Secret GFW_API_KEY absent : alertes non mises à jour.")
        return 1
    P = polygones()
    if not P:
        print("Aucun polygone dans l'instantané du catalogue.")
        return 1
    fin = dt.datetime.now(dt.timezone.utc).date()
    debut = dt.date(fin.year - 1, fin.month, 1)  # 12 mois civils complets et le mois en cours
    mois = [f"{debut.year + (debut.month - 1 + i) // 12}-{(debut.month - 1 + i) % 12 + 1:02d}" for i in range(13)]
    sql = (f"SELECT {J}, {C}, COUNT(*) FROM results WHERE {J} >= '{debut}' AND {J} <= '{fin}' GROUP BY {J}, {C}")
    try:  # version figée : toutes les CFCL sont lues dans la même édition du jeu de données
        version = appel(f"{API}/latest", cle)["version"]
    except CleRefusee as e:
        refus(cle, e)
        return 1
    except (RuntimeError, KeyError, TypeError) as e:
        print("Version du jeu d'alertes illisible :", e)
        return 1

    def une(kv):
        try:
            r = appel(f"{API}/{version}/query/json", cle, {"geometry": kv[1], "sql": sql})
            return kv[0], resumer(r, debut, fin, mois), None
        except CleRefusee:
            raise
        except Exception as e:  # réponse inattendue comprise : CFCL signalée, jamais mise à zéro
            return kv[0], None, f"{type(e).__name__} {e}"

    try:
        with ThreadPoolExecutor(4) as ex:
            R = list(ex.map(une, P.items()))
    except CleRefusee as e:
        refus(cle, e)
        return 1
    ko = [(i, e) for i, r, e in R if r is None]
    for i, e in ko[:10]:
        print(f"CFCL {i} : {e}")
    if len(ko) > ECHECS_MAX * len(P):
        print(f"{len(ko)} échecs sur {len(P)} CFCL : alertes non mises à jour.")
        return 1
    res = {"generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "source": "Global Forest Watch, gfw_integrated_alerts (UMD/GLAD et WUR), CC BY 4.0", "version": version,
           "debut": debut.isoformat(), "fin": fin.isoformat(), "periodes_jours": PERIODES, "confiances": CONF,
           "mois": mois, "echecs": [i for i, _ in ko], "cfcl": {i: r for i, r, _ in R if r is not None}}
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT + ".tmp", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(OUT + ".tmp", OUT)
    print(f"{len(res['cfcl'])} CFCL dénombrées, {len(ko)} échec(s), "
          f"{sum(sum(r['p'][1]) for r in res['cfcl'].values())} alertes sur 90 jours (version {version}) -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
