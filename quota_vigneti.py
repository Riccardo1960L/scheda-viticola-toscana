#!/usr/bin/env python3
# Quota dei vigneti 2019 (codice 221) in ciascuna zona, usando GDAL (osgeo) e numpy.
# Il DEM da 30 m viene ricampionato (bilineare) sulla griglia da 10 m del raster uso_2019.

import os
import numpy as np
from osgeo import gdal

gdal.UseExceptions()

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone")
ZONE = ["montalcino", "chianti_suolo", "montepulciano"]
CODICE_VIGNETO = 221
NODATA_DEM = -9999.0

for zona in ZONE:
    cartella = os.path.join(BASE, zona)

    # 1) Raster uso del suolo: codici e geometria della griglia
    uso = gdal.Open(os.path.join(cartella, "uso_2019.tif"))
    codici = uso.GetRasterBand(1).ReadAsArray()
    gt = uso.GetGeoTransform()
    righe, colonne = codici.shape
    cella = abs(gt[1])
    ovest = gt[0]
    nord = gt[3]
    est = ovest + colonne * gt[1]
    sud = nord + righe * gt[5]          # gt[5] è negativo
    proiezione = uso.GetProjection()
    uso = None

    # 2) DEM ricampionato sulla stessa griglia (in memoria, nessun file creato)
    dem_mem = gdal.Warp(
        "",
        os.path.join(cartella, "dem_30m.tif"),
        format="MEM",
        outputBounds=(ovest, sud, est, nord),
        width=colonne,
        height=righe,
        dstSRS=proiezione,
        resampleAlg="bilinear",
        outputType=gdal.GDT_Float32,
        dstNodata=NODATA_DEM,
    )
    dem = dem_mem.GetRasterBand(1).ReadAsArray().astype("float32")
    dem_mem = None

    # 3) Quote nelle celle di vigneto
    maschera = (codici == CODICE_VIGNETO) & (dem != NODATA_DEM) & np.isfinite(dem)
    n = int(maschera.sum())
    print(f"=== {zona} ===")
    print(f"  griglia {colonne} x {righe}, cella {cella:.0f} m")
    print(f"  celle vigneto: {n}, area: {n * cella * cella / 10000:.0f} ha")

    if n == 0:
        valori, conteggi = np.unique(codici, return_counts=True)
        print(f"  Nessuna cella con codice {CODICE_VIGNETO}. Valori presenti nel raster:")
        for v, c in list(zip(valori, conteggi))[:15]:
            print("   ", v, c)
        continue

    quote = dem[maschera]
    p = np.percentile(quote, [10, 25, 50, 75, 90])
    print(f"  quota vigneti (m): min {quote.min():.0f}  p10 {p[0]:.0f}  p25 {p[1]:.0f}"
          f"  mediana {p[2]:.0f}  p75 {p[3]:.0f}  p90 {p[4]:.0f}  max {quote.max():.0f}")
    print(f"  media {quote.mean():.0f} m")