#!/usr/bin/env python3
# Scheda del RILIEVO per un punto (latitudine, longitudine) dentro le zone preparate:
# quota, pendenza ed esposizione, con confronto con i vigneti 2019 (codice 221) della zona.
# Scheda di screening: NON e' un verdetto.
#
# Dati: DEM TINITALY a 30 m (dem_30m.tif, ricampionato a 10 m con interpolazione bilineare);
#       pendenza ed esposizione da slope_s30.tif e aspect_s30.tif (griglia da 10 m,
#       risoluzione reale probabilmente 30 m).
#
# Uso:
#   python3 rilievo_punto.py LAT LON        (gradi decimali, con il punto: 43.05 11.49)
# Da altri script:
#   from rilievo_punto import leggi_rilievo
#   r = leggi_rilievo(43.05, 11.49)   # dizionario con zona, quota, pendenza, esposizione

import os
import sys
import numpy as np
from osgeo import gdal

from suolo_punto import trova_zona, ZONE, BASE, CODICE_VIGNETO

gdal.UseExceptions()

NODATA = -9999.0
OTTANTI = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]
NOMI_OTTANTI = {"N": "nord", "NE": "nord-est", "E": "est", "SE": "sud-est",
                "S": "sud", "SO": "sud-ovest", "O": "ovest", "NO": "nord-ovest"}
CLASSI_PENDENZA = [(3.0, "meno di 3 gradi"), (10.0, "3-10 gradi"),
                   (20.0, "10-20 gradi"), (1000.0, "oltre 20 gradi")]

_cache = {}


def carica(zona):
    if zona in _cache:
        return _cache[zona]
    cartella = os.path.join(BASE, zona)

    ds = gdal.Open(os.path.join(cartella, "uso_2019.tif"))
    codici = ds.GetRasterBand(1).ReadAsArray()
    gt = ds.GetGeoTransform()
    proiezione = ds.GetProjection()
    righe, colonne = codici.shape
    ds = None
    ovest = gt[0]
    nord = gt[3]
    est = ovest + colonne * gt[1]
    sud = nord + righe * gt[5]          # gt[5] e' negativo

    dem_mem = gdal.Warp(
        "", os.path.join(cartella, "dem_30m.tif"), format="MEM",
        outputBounds=(ovest, sud, est, nord), width=colonne, height=righe,
        dstSRS=proiezione, resampleAlg="bilinear",
        outputType=gdal.GDT_Float32, dstNodata=NODATA)
    quota = dem_mem.GetRasterBand(1).ReadAsArray().astype("float32")
    dem_mem = None

    letti = {}
    for nome in ("slope_s30", "aspect_s30"):
        ds = gdal.Open(os.path.join(cartella, nome + ".tif"))
        arr = ds.GetRasterBand(1).ReadAsArray().astype("float32")
        ds = None
        if arr.shape != codici.shape:
            raise ValueError(f"{nome}: griglia {arr.shape} diversa da quella dell'uso del suolo {codici.shape}")
        letti[nome] = arr

    quota[quota == NODATA] = np.nan
    pendenza = letti["slope_s30"]
    esposizione = letti["aspect_s30"]
    pendenza[pendenza == NODATA] = np.nan
    esposizione[esposizione == NODATA] = np.nan

    vigneti = codici == CODICE_VIGNETO
    _cache[zona] = (codici, quota, pendenza, esposizione, vigneti)
    return _cache[zona]


def ottante(gradi):
    return OTTANTI[int(((gradi + 22.5) % 360) // 45)]


def classe_pendenza(gradi):
    for limite, nome in CLASSI_PENDENZA:
        if gradi < limite:
            return nome
    return CLASSI_PENDENZA[-1][1]


def leggi_rilievo(lat, lon):
    # Restituisce un dizionario, oppure None se il punto e' fuori dalle zone preparate.
    trovata = trova_zona(lat, lon)
    if trovata is None:
        return None
    zona, riga, col = trovata
    codici, quota, pendenza, esposizione, vigneti = carica(zona)
    q = float(quota[riga, col])
    p = float(pendenza[riga, col])
    e = float(esposizione[riga, col])
    return {
        "zona": zona, "riga": riga, "colonna": col,
        "uso": int(codici[riga, col]),
        "quota": q if np.isfinite(q) else None,
        "pendenza": p if np.isfinite(p) else None,
        "esposizione": e if np.isfinite(e) else None,
    }


def scheda_rilievo(lat, lon):
    if not (35 <= lat <= 48):
        return [f"RIFIUTATO: latitudine {lat} fuori dall'Italia. Ordine corretto: prima latitudine, poi longitudine."]
    r = leggi_rilievo(lat, lon)
    if r is None:
        return [f"RIFIUTATO: il punto ({lat}, {lon}) e' fuori dalle zone preparate "
                f"({', '.join(ZONE)}). Non calcolo."]
    zona = r["zona"]
    codici, quota, pendenza, esposizione, vigneti = carica(zona)
    n_vigneto = int(vigneti.sum())

    out = []
    out.append("=" * 78)
    out.append(f"SCHEDA RILIEVO - punto lat {lat}, lon {lon} -> zona {zona} "
               f"(riga {r['riga']}, colonna {r['colonna']})")
    out.append("=" * 78)
    out.append(f"Uso del suolo 2019 nel punto: codice {r['uso']} (221 = vigneto)")
    out.append(f"Riferimento: {n_vigneto} celle di vigneto 2019 della zona ({n_vigneto / 100:.0f} ha)")

    # Quota
    out.append("")
    out.append("QUOTA")
    if r["quota"] is None:
        out.append("  non disponibile")
    else:
        ref = quota[vigneti]
        ref = ref[np.isfinite(ref)]
        p10, p50, p90 = np.percentile(ref, [10, 50, 90])
        pc = 100 * np.mean(ref <= r["quota"])
        out.append(f"  {r['quota']:.0f} m   | vigneti della zona: mediana {p50:.0f}, "
                   f"p10-p90 {p10:.0f}-{p90:.0f}; il punto sta al {pc:.0f}° percentile")

    # Pendenza
    out.append("")
    out.append("PENDENZA (gradi)")
    if r["pendenza"] is None:
        out.append("  non disponibile")
    else:
        ref = pendenza[vigneti]
        ref = ref[np.isfinite(ref)]
        quote_classi = []
        inizio = -1.0
        for limite, nome in CLASSI_PENDENZA:
            quote_classi.append((nome, 100 * np.mean((ref > inizio) & (ref < limite))))
            inizio = limite - 1e-9
        # il primo intervallo include lo zero: ricalcolo senza esclusione
        quote_classi[0] = (CLASSI_PENDENZA[0][1], 100 * np.mean(ref < CLASSI_PENDENZA[0][0]))
        mia = classe_pendenza(r["pendenza"])
        quota_mia = [q for n, q in quote_classi if n == mia][0]
        out.append(f"  {r['pendenza']:.1f} gradi -> classe \"{mia}\": {quota_mia:.0f}% dei vigneti della zona "
                   f"sta in questa classe")
        out.append("  distribuzione dei vigneti: " + ", ".join(f"{n} {q:.0f}%" for n, q in quote_classi))

    # Esposizione
    out.append("")
    out.append("ESPOSIZIONE")
    if r["esposizione"] is None:
        out.append("  non definita (terreno piano o dato mancante)")
    else:
        ref = esposizione[vigneti]
        ref = ref[np.isfinite(ref)]
        sigle = np.array([ottante(g) for g in ref[::10]])     # un campione ogni 10 celle: basta per le quote
        mia = ottante(r["esposizione"])
        quote_ott = {s: 100 * np.mean(sigle == s) for s in OTTANTI}
        out.append(f"  {r['esposizione']:.0f} gradi -> {mia} ({NOMI_OTTANTI[mia]}): "
                   f"{quote_ott[mia]:.0f}% dei vigneti della zona ha questa esposizione")
        out.append("  distribuzione dei vigneti: " + ", ".join(f"{s} {quote_ott[s]:.0f}%" for s in OTTANTI))

    out.append("")
    out.append("LIMITI")
    out.append("  DEM a 30 m: la quota ha errori di alcuni metri; pendenza ed esposizione a risoluzione")
    out.append("  di 30 m non vedono i tratti ripidi e brevi. Il confronto con i vigneti descrive dove")
    out.append("  la vite c'e' oggi, non dove cresce meglio.")
    return out


if __name__ == "__main__":
    testi = " ".join(sys.argv[1:]).replace(",", " ").split()
    try:
        if len(testi) != 2:
            raise ValueError
        lat, lon = float(testi[0]), float(testi[1])
    except ValueError:
        print("Uso: rilievo_punto.py LAT LON   (gradi decimali, con il punto: 43.05 11.49)")
        sys.exit(1)
    print("\n".join(scheda_rilievo(lat, lon)))