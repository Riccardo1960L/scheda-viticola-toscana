#!/usr/bin/env python3
# Distribuzione delle variabili del suolo nelle celle di vigneto 2019 (codice 221), per zona.
# Se una variabile ha poche classi (<= 15 valori diversi) stampa la frequenza di ciascuna;
# altrimenti stampa i percentili. Nessun giudizio: serve solo a vedere cosa contengono i raster.

import os
import numpy as np
from osgeo import gdal

gdal.UseExceptions()

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone")
ZONE = ["montalcino", "chianti_suolo", "montepulciano"]
CODICE_VIGNETO = 221
MAX_CLASSI = 15

VARIABILI = [
    ("suolo_sab", "sabbia (%)"),
    ("suolo_arg", "argilla (%)"),
    ("suolo_lim", "limo (%)"),
    ("suolo_drenag", "drenaggio (classe)"),
    ("suolo_calc_min", "calcare minimo (0-6, dalla legenda)"),
    ("suolo_calc_max", "calcare massimo (0-6, dalla legenda)"),
    ("suolo_ph_min", "pH minimo (-4/+4, dalla legenda)"),
    ("suolo_ph_max", "pH massimo (-4/+4, dalla legenda)"),
    ("suolo_awc", "awc (acqua disponibile)"),
    ("suolo_profond", "profondita' (classe)"),
    ("suolo_fertilita_", "fertilita' (classe, significato da verificare)"),
]


def leggi(percorso):
    ds = gdal.Open(percorso)
    banda = ds.GetRasterBand(1)
    return banda.ReadAsArray(), banda.GetNoDataValue()


for zona in ZONE:
    cartella = os.path.join(BASE, zona)
    codici, _ = leggi(os.path.join(cartella, "uso_2019.tif"))
    maschera = codici == CODICE_VIGNETO
    n_vigneto = int(maschera.sum())
    print("=" * 78)
    print(f"{zona}: celle di vigneto {n_vigneto} ({n_vigneto / 100:.0f} ha)")
    print("=" * 78)

    for nome, descrizione in VARIABILI:
        percorso = os.path.join(cartella, nome + ".tif")
        print()
        print(f"--- {nome}: {descrizione} ---")
        if not os.path.exists(percorso):
            print("  file non trovato")
            continue
        matrice, nodata = leggi(percorso)
        if matrice.shape != codici.shape:
            print(f"  griglia diversa ({matrice.shape} contro {codici.shape}): salto")
            continue
        valori = matrice[maschera]
        mancanti = np.zeros(valori.shape, dtype=bool)
        if valori.dtype.kind == "f":
            mancanti |= np.isnan(valori)
        if nodata is not None and not (isinstance(nodata, float) and np.isnan(nodata)):
            mancanti |= valori == nodata
        validi = valori[~mancanti]
        print(f"  tipo {valori.dtype}, nodata dichiarato: {nodata}, "
              f"celle senza dato: {100 * mancanti.sum() / len(valori):.1f}%")
        if len(validi) == 0:
            print("  nessun valore valido")
            continue
        distinti, conteggi = np.unique(validi, return_counts=True)
        if len(distinti) <= MAX_CLASSI:
            print("  valori (frequenza tra i vigneti):")
            for v, c in zip(distinti, conteggi):
                print(f"    {v:>8}: {100 * c / len(validi):5.1f}%")
        else:
            p = np.percentile(validi, [10, 25, 50, 75, 90])
            print(f"  valori diversi: {len(distinti)}; min {validi.min():.1f}  p10 {p[0]:.1f}  "
                  f"p25 {p[1]:.1f}  mediana {p[2]:.1f}  p75 {p[3]:.1f}  p90 {p[4]:.1f}  "
                  f"max {validi.max():.1f}")
    print()