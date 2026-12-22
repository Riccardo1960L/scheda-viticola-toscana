#!/usr/bin/env python3
# Scheda del SUOLO per un punto (latitudine, longitudine) dentro le zone preparate
# in zone (montalcino, chianti_suolo, montepulciano).   Versione 2.
#
# Per ogni voce: valore del punto, testo di legenda (progetto QGIS e PDF della Regione Toscana)
# e posizione rispetto ai vigneti 2019 (codice 221) della stessa zona.
# Scheda di screening: NON e' un verdetto e non sostituisce un'analisi del suolo.
#
# Uso:
#   python3 suolo_punto.py LAT LON        (gradi decimali, punto come separatore: 43.05 11.49)
# Da altri script:
#   from suolo_punto import scheda_suolo, trova_zona

import math
import os
import sys
import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()
osr.UseExceptions()

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone")
ZONE = ["montalcino", "chianti_suolo", "montepulciano"]
CODICE_VIGNETO = 221
SOGLIA_RARO = 1.0          # percentuale: sotto questa frequenza tra i vigneti, il valore e' "raro"

VARIABILI = ["sab", "arg", "lim", "drenag", "profond", "awc", "fertilita_",
             "calc_min", "calc_max", "ph_min", "ph_max"]

LEGENDA_DRENAGGIO = {
    1: "ben drenati",
    2: "moderatamente ben drenati o talvolta eccessivamente drenati",
    3: "piuttosto mal drenati",
    4: "mal drenati o eccessivamente drenati",
    5: "molto mal drenati",
}
LEGENDA_PROFONDITA = {
    1: "molto elevata (>100 cm)",
    2: "elevata (75-100 cm)",
    3: "moderatamente elevata (50-75 cm)",
    4: "scarsa (25-50 cm)",
    7: "molto scarsa (10-25 cm)",
    8: "molto scarsa (<10 cm)",
}
LEGENDA_FERTILITA = {
    1: "buona",
    2: "parzialmente buona",
    3: "moderata",
    4: "bassa",
}
CLASSI_AWC = [(50, "molto bassa"), (100, "bassa"), (150, "moderata"),
              (200, "elevata"), (400, "molto elevata")]

_geometrie = {}
_cache = {}


def geometria(zona):
    if zona not in _geometrie:
        ds = gdal.Open(os.path.join(BASE, zona, "uso_2019.tif"))
        _geometrie[zona] = (ds.GetGeoTransform(), ds.RasterXSize, ds.RasterYSize, ds.GetProjection())
        ds = None
    return _geometrie[zona]


def trova_zona(lat, lon):
    # Restituisce (zona, riga, colonna) della zona che contiene il punto (la piu' centrale se
    # il punto sta in due riquadri sovrapposti), oppure None.
    migliore = None
    for zona in ZONE:
        gt, colonne, righe, wkt = geometria(zona)
        src = osr.SpatialReference()
        src.ImportFromEPSG(4326)
        dst = osr.SpatialReference()
        dst.ImportFromWkt(wkt)
        src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        x, y, _ = osr.CoordinateTransformation(src, dst).TransformPoint(lon, lat)
        col = math.floor((x - gt[0]) / gt[1])
        riga = math.floor((y - gt[3]) / gt[5])
        if 0 <= col < colonne and 0 <= riga < righe:
            distanza = (col - colonne / 2) ** 2 + (riga - righe / 2) ** 2
            if migliore is None or distanza < migliore[0]:
                migliore = (distanza, zona, riga, col)
    return None if migliore is None else migliore[1:]


def carica(zona):
    if zona in _cache:
        return _cache[zona]
    cartella = os.path.join(BASE, zona)
    ds = gdal.Open(os.path.join(cartella, "uso_2019.tif"))
    codici = ds.GetRasterBand(1).ReadAsArray()
    ds = None
    dati = {}
    for v in VARIABILI:
        ds = gdal.Open(os.path.join(cartella, f"suolo_{v}.tif"))
        banda = ds.GetRasterBand(1)
        arr = banda.ReadAsArray().astype("float32")
        nodata = banda.GetNoDataValue()
        if nodata is not None:
            arr[arr == nodata] = np.nan
        dati[v] = arr
        ds = None
    # Zero = dato mancante (awc: dalla legenda; tessitura: tre zeri insieme; classi: 0 = non classificato)
    nulle = (dati["sab"] == 0) & (dati["arg"] == 0) & (dati["lim"] == 0)
    for v in ("sab", "arg", "lim"):
        dati[v][nulle] = np.nan
    for v in ("awc", "drenag", "profond", "fertilita_"):
        dati[v][dati[v] == 0] = np.nan
    vigneti = codici == CODICE_VIGNETO
    _cache[zona] = (codici, dati, vigneti)
    return _cache[zona]


def valore(arr, riga, col):
    v = arr[riga, col]
    return float(v) if np.isfinite(v) else None


def riga_continua(nome, arr, vigneti, v, tolleranza, decimali=0, unita=""):
    # Confronto con i vigneti della zona: quanti hanno valori piu' bassi, simili, piu' alti.
    # (Il dato e' per unita' cartografica, quindi a gradini: il percentile sarebbe fuorviante.)
    if v is None:
        return f"  {nome}: non disponibile"
    ref = arr[vigneti]
    ref = ref[np.isfinite(ref)]
    p10, p50, p90 = np.percentile(ref, [10, 50, 90])
    piu_bassi = 100 * np.mean(ref < v - tolleranza)
    simili = 100 * np.mean(np.abs(ref - v) <= tolleranza)
    piu_alti = 100 * np.mean(ref > v + tolleranza)
    return (f"  {nome}: {v:.{decimali}f}{unita}   | vigneti della zona: mediana {p50:.{decimali}f}, "
            f"p10-p90 {p10:.{decimali}f}-{p90:.{decimali}f}; valori piu' bassi {piu_bassi:.0f}%, "
            f"simili (+-{tolleranza:g}) {simili:.0f}%, piu' alti {piu_alti:.0f}%")


def frequenza(arr, vigneti, v):
    ref = arr[vigneti]
    ref = ref[np.isfinite(ref)]
    return 100 * np.mean(ref == v)


def nota_raro(freq):
    if freq < SOGLIA_RARO:
        return f"  [RARO tra i vigneti: {freq:.1f}%]"
    return f"  [{freq:.0f}% dei vigneti della zona]"


def classe_awc(v):
    for limite, nome in CLASSI_AWC:
        if v <= limite:
            return nome
    return "oltre la legenda"


def scheda_suolo(lat, lon):
    if not (35 <= lat <= 48):
        return [f"RIFIUTATO: latitudine {lat} fuori dall'Italia. Ordine corretto: prima latitudine, poi longitudine."]
    trovata = trova_zona(lat, lon)
    if trovata is None:
        return [f"RIFIUTATO: il punto ({lat}, {lon}) e' fuori dalle zone preparate "
                f"({', '.join(ZONE)}). Non calcolo."]
    zona, riga, col = trovata
    codici, dati, vigneti = carica(zona)
    n_vigneto = int(vigneti.sum())

    out = []
    out.append("=" * 78)
    out.append(f"SCHEDA SUOLO - punto lat {lat}, lon {lon} -> zona {zona} (riga {riga}, colonna {col})")
    out.append("=" * 78)
    out.append(f"Uso del suolo 2019 nel punto: codice {int(codici[riga, col])} (221 = vigneto)")
    out.append(f"Riferimento: {n_vigneto} celle di vigneto 2019 della zona ({n_vigneto / 100:.0f} ha)")

    out.append("")
    out.append("TESSITURA")
    out.append(riga_continua("sabbia", dati["sab"], vigneti, valore(dati["sab"], riga, col), 3, 0, " %"))
    out.append(riga_continua("argilla", dati["arg"], vigneti, valore(dati["arg"], riga, col), 3, 0, " %"))
    out.append(riga_continua("limo", dati["lim"], vigneti, valore(dati["lim"], riga, col), 3, 0, " %"))

    out.append("")
    out.append("DRENAGGIO INTERNO")
    d = valore(dati["drenag"], riga, col)
    if d is None:
        out.append("  non disponibile")
    else:
        cl = int(round(d))
        testo = LEGENDA_DRENAGGIO.get(cl, "codice non in legenda")
        out.append(f"  classe {cl}: {testo}" + nota_raro(frequenza(dati["drenag"], vigneti, d)))

    out.append("")
    out.append("PROFONDITA' UTILE PER LE RADICI")
    p = valore(dati["profond"], riga, col)
    if p is None:
        out.append("  non disponibile")
    else:
        cl = int(round(p))
        testo = LEGENDA_PROFONDITA.get(cl, "codice non in legenda")
        out.append(f"  classe {cl}: {testo}" + nota_raro(frequenza(dati["profond"], vigneti, p)))

    out.append("")
    out.append("ACQUA DISPONIBILE (awc)")
    a = valore(dati["awc"], riga, col)
    if a is None:
        out.append("  non disponibile")
    else:
        out.append(f"  classe regionale: {classe_awc(a)}")
        out.append(riga_continua("awc", dati["awc"], vigneti, a, 10, 0, ""))

    out.append("")
    out.append("FERTILITA' CHIMICA (classificazione regionale; il metodo di calcolo non e' documentato)")
    f = valore(dati["fertilita_"], riga, col)
    if f is None:
        out.append("  non disponibile")
    else:
        cl = int(round(f))
        testo = LEGENDA_FERTILITA.get(cl, "codice non in legenda")
        out.append(f"  classe {cl}: {testo}" + nota_raro(frequenza(dati["fertilita_"], vigneti, f)))
        out.append("  Non e' una misura di azoto, potassio o microelementi.")

    out.append("")
    out.append("CALCARE (scala 0-6 ricavata dalle parole della legenda, NON da analisi)")
    cmin = valore(dati["calc_min"], riga, col)
    cmax = valore(dati["calc_max"], riga, col)
    if cmin is None or cmax is None:
        out.append("  non disponibile")
    else:
        out.append(f"  da {cmin:.0f} a {cmax:.0f}" + nota_raro(frequenza(dati["calc_max"], vigneti, cmax))
                   + " (frequenza riferita al valore massimo)")

    out.append("")
    out.append("pH (scala da -4 a +4 ricavata dalle parole della legenda, NON da analisi)")
    pmin = valore(dati["ph_min"], riga, col)
    pmax = valore(dati["ph_max"], riga, col)
    if pmin is None or pmax is None:
        out.append("  non disponibile")
    else:
        out.append(f"  minimo {pmin:+.0f}" + nota_raro(frequenza(dati["ph_min"], vigneti, pmin)))
        out.append(f"  massimo {pmax:+.0f}" + nota_raro(frequenza(dati["ph_max"], vigneti, pmax)))

    out.append("")
    out.append("NON VALUTABILE DA QUESTI DATI")
    out.append("  - azoto, potassio, microelementi, calcare attivo: servono analisi del suolo")
    out.append("")
    out.append("LIMITI")
    out.append("  Dato per unita' cartografica (scala 1:10.000, anno 2017), non misura nel punto.")
    out.append("  Il confronto con i vigneti descrive dove la vite c'e' oggi, non dove cresce meglio.")
    return out


if __name__ == "__main__":
    testi = " ".join(sys.argv[1:]).replace(",", " ").split()
    try:
        if len(testi) != 2:
            raise ValueError
        lat, lon = float(testi[0]), float(testi[1])
    except ValueError:
        print("Uso: suolo_punto.py LAT LON   (gradi decimali, con il punto: 43.05 11.49)")
        sys.exit(1)
    print("\n".join(scheda_suolo(lat, lon)))