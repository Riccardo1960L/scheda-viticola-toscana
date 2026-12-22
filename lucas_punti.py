#!/usr/bin/env python3
# Confronto tra i campioni di suolo LUCAS (analisi di laboratorio) e la carta dei suoli
# della Regione Toscana usata dalla scheda, nelle tre zone preparate.
#
# Uso:    python3 lucas_punti.py
# Legge:  lucas/ (tessitura: LUCAS_Texture_all.shp; pH e calcare: LUCAS-SOIL-2018.csv)
#         zone/  (raster preparati con prepara_zona2.sh e prepara_suolo.sh)
# Scrive: lucas_confronto.csv (una riga per punto) e stampa una tabella.
#
# ATTENZIONE: le coordinate LUCAS sono quelle TEORICHE del punto; il campione puo' essere
# stato prelevato a qualche decina o centinaio di metri. Per questo, accanto al valore della
# carta nella cella del punto, si riporta l'intervallo nel raggio di RAGGIO_M metri.
# E' un controllo di coerenza su pochi punti, non una validazione statistica.
# DATI LUCAS: non fanno parte di questo repository e non vanno ridistribuiti (licenza ESDAC,
# personale e non trasferibile). Chi vuole ripetere il confronto li scarica dal sito ESDAC
# (https://esdac.jrc.ec.europa.eu/) con la propria registrazione e li mette nella cartella lucas/.
# I file prodotti da questo script (lucas_confronto.csv e simili) contengono dati LUCAS puntuali:
# restano sul proprio computer e non si pubblicano. Si possono pubblicare solo risultati
# aggregati, che non permettano di identificare i singoli punti.

import csv
import glob
import math
import os
import sys
import numpy as np
from osgeo import ogr, osr, gdal

gdal.UseExceptions()
ogr.UseExceptions()
osr.UseExceptions()

from suolo_punto import trova_zona, carica

QUI = os.path.dirname(os.path.abspath(__file__))
CARTELLA_LUCAS = os.path.join(QUI, "lucas")
RAGGIO_M = 150
CELLA_M = 10
USCITA = os.path.join(QUI, "lucas_confronto.csv")


def trova_file(modello):
    trovati = glob.glob(os.path.join(CARTELLA_LUCAS, "**", modello), recursive=True)
    if not trovati:
        sys.exit(f"Non trovo il file {modello} in {CARTELLA_LUCAS}")
    return trovati[0]


def leggi_layer(percorso):
    # Restituisce (elenco di dizionari con i campi e le coordinate lon/lat, nomi dei campi)
    ds = ogr.Open(percorso)
    lyr = ds.GetLayer(0)
    srs = lyr.GetSpatialRef()
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(srs, wgs)
    defn = lyr.GetLayerDefn()
    nomi = [defn.GetFieldDefn(i).GetName() for i in range(defn.GetFieldCount())]
    righe = []
    for f in lyr:
        g = f.GetGeometryRef()
        lon, lat, _ = tr.TransformPoint(g.GetX(), g.GetY())
        d = {n: f.GetField(n) for n in nomi}
        d["_lon"], d["_lat"] = lon, lat
        righe.append(d)
    return righe, nomi


def campo(d, *candidati):
    minuscoli = {k.lower(): k for k in d}
    for c in candidati:
        if c.lower() in minuscoli:
            return d[minuscoli[c.lower()]]
    return None


def finestra(arr, riga, col):
    r = int(RAGGIO_M / CELLA_M)
    sub = arr[max(0, riga - r):riga + r + 1, max(0, col - r):col + r + 1]
    sub = sub[np.isfinite(sub)]
    if sub.size == 0:
        return None, None
    return float(sub.min()), float(sub.max())


def fmt(v, dec=0):
    try:
        return f"{float(v):.{dec}f}"
    except (TypeError, ValueError):
        return "" if v is None else str(v)


def riepilogo(risultati):
    # Sabbia e argilla: differenza tra LUCAS e la cella del punto; LUCAS dentro/fuori
    # dall'intervallo della carta nel raggio indicato.
    for nome, k_l, k_c in (("sabbia", "lucas_sabbia", "carta_sab"),
                           ("argilla", "lucas_argilla", "carta_arg"),
                           ("limo", "lucas_limo", "carta_lim")):
        diff, dentro, n = [], 0, 0
        for r in risultati:
            try:
                lu = float(r[k_l])
            except (TypeError, ValueError):
                continue
            ca, mn, mx = r[k_c], r[f"{k_c}_min{RAGGIO_M}m"], r[f"{k_c}_max{RAGGIO_M}m"]
            if ca is None or mn is None:
                continue
            n += 1
            diff.append(abs(lu - ca))
            dentro += mn <= lu <= mx
        if n:
            print(f"{nome}: {n} punti; differenza assoluta media {np.mean(diff):.1f}, "
                  f"mediana {np.median(diff):.1f}; LUCAS dentro l'intervallo di {RAGGIO_M} m: {dentro}")


def main():
    tess, nomi_t = leggi_layer(trova_file("LUCAS_Texture_all.shp"))
    with open(trova_file("LUCAS-SOIL-2018.csv"), newline="", encoding="utf-8-sig") as f:
        suolo = list(csv.DictReader(f))
    print(f"Campi del file tessitura: {nomi_t}")
    print(f"Campi del file pH/calcare (CSV): {list(suolo[0].keys())}")
    profondita = sorted({str(campo(d, "Depth")) for d in suolo})
    print(f"Valori della colonna Depth (file 2018): {profondita}")
    for d in suolo:
        try:
            d["POINTID"] = int(d["POINTID"])
            d["_lat"], d["_lon"] = float(d["TH_LAT"]), float(d["TH_LONG"])
        except (ValueError, KeyError, TypeError):
            d["POINTID"] = None

    # Un punto LUCAS = POINTID. Per pH e calcare si tiene lo strato 0-20 cm.
    chim = {}
    for d in suolo:
        pid = campo(d, "POINTID")
        if pid is None:
            continue
        prof = str(campo(d, "Depth"))
        if pid not in chim or "0-20" in prof:
            chim[pid] = d
    punti = {}
    for d in tess:
        punti[campo(d, "POINTID")] = {"tess": d, "chim": chim.get(campo(d, "POINTID"))}
    for pid, d in chim.items():
        punti.setdefault(pid, {"tess": None, "chim": d})

    risultati = []
    for pid, p in punti.items():
        base = p["tess"] or p["chim"]
        lat, lon = base["_lat"], base["_lon"]
        if not (42.5 < lat < 44.0 and 10.5 < lon < 12.5):
            continue
        t = trova_zona(lat, lon)
        if t is None:
            continue
        zona, riga, col = t
        codici, dati, _ = carica(zona)
        tt, cc = p["tess"], p["chim"]
        r = {"POINTID": pid, "zona": zona, "lat": round(lat, 5), "lon": round(lon, 5),
             "uso_2019_carta": int(codici[riga, col]),
             "lucas_sabbia": campo(tt, "Sand") if tt else None,
             "lucas_argilla": campo(tt, "Clay") if tt else None,
             "lucas_limo": campo(tt, "Silt") if tt else None,
             "lucas_USDA": campo(tt, "USDA") if tt else None,
             "lucas_anno_tessitura": campo(tt, "TextureFromSurvey") if tt else None,
             "lucas_pH_H2O": campo(cc, "pH_H2O") if cc else None,
             "lucas_CaCO3_g_kg": campo(cc, "CaCO3") if cc else None}
        for v in ("sab", "arg", "lim", "calc_min", "calc_max", "ph_min", "ph_max",
                  "drenag", "profond", "awc"):
            val = dati[v][riga, col]
            r[f"carta_{v}"] = float(val) if np.isfinite(val) else None
            mn, mx = finestra(dati[v], riga, col)
            r[f"carta_{v}_min{RAGGIO_M}m"], r[f"carta_{v}_max{RAGGIO_M}m"] = mn, mx
        risultati.append(r)

    print(f"\nPunti LUCAS dentro le tre zone: {len(risultati)}")
    if not risultati:
        return
    for z in sorted({r["zona"] for r in risultati}):
        print(f"  {z}: {sum(1 for r in risultati if r['zona'] == z)}")
    print(f"\n{'POINTID':>10} {'zona':<14}{'uso':>4} | LUCAS sab/arg/lim  pH   CaCO3 | "
          f"CARTA sab/arg/lim   (intervallo {RAGGIO_M} m sab)")
    for r in sorted(risultati, key=lambda x: (x["zona"], x["POINTID"])):
        lu = "/".join(fmt(r[k]) for k in ("lucas_sabbia", "lucas_argilla", "lucas_limo"))
        ca = "/".join(fmt(r[f"carta_{k}"]) for k in ("sab", "arg", "lim"))
        iv = f"{fmt(r[f'carta_sab_min{RAGGIO_M}m'])}-{fmt(r[f'carta_sab_max{RAGGIO_M}m'])}"
        print(f"{r['POINTID']:>10} {r['zona']:<14}{r['uso_2019_carta']:>4} | {lu:<18} "
              f"{fmt(r['lucas_pH_H2O'], 1):>4} {str(r['lucas_CaCO3_g_kg'] or ''):>6} | {ca:<18} ({iv})")
    riepilogo(risultati)
    with open(USCITA, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(risultati[0].keys()))
        w.writeheader()
        w.writerows(risultati)
    print(f"\nTabella completa scritta in: {USCITA}")


if __name__ == "__main__":
    main()
