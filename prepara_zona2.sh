#!/bin/zsh
# I dati vengono cercati nella cartella in cui si trova questo script.
QUI=${0:A:h}
# prepara_zona2.sh
# Prepara i dati di una zona per il confronto locale: DEM lisciato a 30 m, pendenza,
# esposizione, vigneti, boschi ed edificato (OpenStreetMap), tutti su una griglia da 10 m.
# Uso:      prepara_zona2.sh NOME LONGITUDINE LATITUDINE LATO_KM
# Esempio:  prepara_zona2.sh langhe 7.98 44.58 24
# I file vengono scritti in zone/NOME
# Servono le tessere TINITALY in dem (cartelle come w49040_s10). Il file
# osm/nord-ovest.osm.pbf e' facoltativo. Vale per le zone a ovest di 12 gradi di longitudine.
# La finestra di lavoro è calcolata in Python, quindi non dipende dalla lingua del Mac.
#
# Novità: se in OpenStreetMap non ci sono vigneti nella finestra (succede fuori dal
# Nord-Ovest, per esempio in Toscana), lo script NON si ferma: salta vigneti, boschi ed
# edificato e prepara comunque rilievo (quota, pendenza, esposizione) e zona.json.

DEMDIR=$QUI/dem
PBF=$QUI/osm/nord-ovest.osm.pbf

for STRUMENTO in gdalwarp gdaldem gdalbuildvrt ogr2ogr ogrinfo gdal_rasterize python3; do
  if ! command -v $STRUMENTO > /dev/null 2>&1; then
    echo "Manca il programma: $STRUMENTO"
    exit 1
  fi
done

if [ $# -ne 4 ]; then
  echo "Uso: $0 NOME LONGITUDINE LATITUDINE LATO_KM"
  echo "Esempio: $0 langhe 7.98 44.58 24"
  exit 1
fi

NOME=$1
LON=${2//,/.}
LAT=${3//,/.}
LATO_KM=${4//,/.}

case $NOME in
  ""|*[!A-Za-z0-9_]*)
    echo "Il nome deve contenere solo lettere, numeri e trattino basso."
    exit 1
    ;;
esac

# --- Finestra di lavoro: coordinate UTM 32N, finestra in gradi, tessere necessarie ---
GEOM=$(python3 - "$LON" "$LAT" "$LATO_KM" << 'PY'
import sys
from osgeo import osr

osr.UseExceptions()
try:
    lon, lat, lato_km = (float(x) for x in sys.argv[1:4])
except ValueError:
    print("Longitudine, latitudine e lato devono essere numeri (per esempio 7.98 44.58 24).",
          file=sys.stderr)
    sys.exit(1)
if not (6 <= lon < 12):
    print("Questo script vale per longitudini tra 6 e 12 gradi (fuso UTM 32).", file=sys.stderr)
    sys.exit(1)
wgs84 = osr.SpatialReference()
wgs84.ImportFromEPSG(4326)
wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
utm = osr.SpatialReference()
utm.ImportFromEPSG(32632)
utm.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
avanti = osr.CoordinateTransformation(wgs84, utm)
indietro = osr.CoordinateTransformation(utm, wgs84)

e, n, _ = avanti.TransformPoint(lon, lat)
e = int(round(e / 10.0)) * 10
n = int(round(n / 10.0)) * 10
lato = int(round(lato_km * 1000 / 600.0)) * 600
if lato < 6000 or lato > 40000:
    print("Il lato deve essere tra 6 e 40 km.", file=sys.stderr)
    sys.exit(1)
meta = lato // 2
ovest, est, sud, nord = e - meta, e + meta, n - meta, n + meta
angoli = [(ovest, sud), (est, sud), (ovest, nord), (est, nord)]
lons, lats = [], []
for x, y in angoli:
    lo, la, _ = indietro.TransformPoint(x, y)
    lons.append(lo)
    lats.append(la)
spat = "%.4f %.4f %.4f %.4f" % (min(lons) - 0.01, min(lats) - 0.01,
                                 max(lons) + 0.01, max(lats) + 0.01)
if not (max(lons) - min(lons) > 0.05 and max(lats) - min(lats) > 0.05):
    print("Errore nel calcolo della finestra in gradi: " + spat, file=sys.stderr)
    sys.exit(1)
tessere = sorted({"w%03d%02d" % (int(y // 50000) * 5, int(x // 50000) * 5) for x, y in angoli})
print("LATO=%d" % lato)
print("OVEST=%d" % ovest)
print("EST=%d" % est)
print("SUD=%d" % sud)
print("NORD=%d" % nord)
print("SPAT='%s'" % spat)
print("TESSERE='%s'" % " ".join(tessere))
PY
) || { echo "Errore nel calcolo della finestra di lavoro (vedi il messaggio sopra)."; exit 1; }
eval "$GEOM"
echo "Zona $NOME: lato $((LATO/1000)) km; finestra UTM 32N: est $OVEST-$EST, nord $SUD-$NORD"
echo "Finestra in gradi (con margine): $SPAT"

# --- Tessere TINITALY necessarie ---
MANCANTI=""
for T in $(echo "$TESSERE"); do
  if [ ! -f "$DEMDIR/${T}_s10/${T}_s10.tif" ]; then
    MANCANTI="$MANCANTI $T"
  fi
done
echo "Tessere necessarie: $TESSERE"
if [ -n "$MANCANTI" ]; then
  echo "Mancano queste tessere:$MANCANTI"
  echo "Scaricale da https://tinitaly.pi.ingv.it/Download_Area1_1.html e mettile in $DEMDIR,"
  echo "ognuna nella propria cartella (per esempio w49040_s10, con dentro w49040_s10.tif)."
  exit 1
fi

DIR=$QUI/zone/$NOME
mkdir -p "$DIR"
GPKG=$DIR/osm.gpkg

# --- Rilievo: mosaico delle tessere, DEM a 30 m, pendenza ed esposizione ---
echo "== DEM, pendenza ed esposizione =="
gdalbuildvrt -overwrite -srcnodata -9999 -vrtnodata -9999 "$DIR/mosaico.vrt" $DEMDIR/*/w*_s10.tif > /dev/null
gdalwarp -q -overwrite -r average -te $OVEST $SUD $EST $NORD -tr 30 30 -dstnodata -9999 -co COMPRESS=DEFLATE "$DIR/mosaico.vrt" "$DIR/dem_30m.tif"
gdaldem slope "$DIR/dem_30m.tif" "$DIR/slope_30m.tif" -compute_edges -co COMPRESS=DEFLATE
gdaldem aspect "$DIR/dem_30m.tif" "$DIR/aspect_30m.tif" -compute_edges -co COMPRESS=DEFLATE
gdalwarp -q -overwrite -r near -te $OVEST $SUD $EST $NORD -tr 10 10 -co COMPRESS=DEFLATE "$DIR/slope_30m.tif" "$DIR/slope_s30.tif"
gdalwarp -q -overwrite -r near -te $OVEST $SUD $EST $NORD -tr 10 10 -co COMPRESS=DEFLATE "$DIR/aspect_30m.tif" "$DIR/aspect_s30.tif"

# --- OpenStreetMap: vigneti, boschi, edificato ---
OSM_OK=0
if [ -f "$PBF" ]; then
read -r S1 S2 S3 S4 <<< "$SPAT"
echo "== OpenStreetMap: vigneti =="
ogr2ogr -overwrite -f GPKG -t_srs EPSG:32632 -nln vigneti -spat $S1 $S2 $S3 $S4 "$GPKG" "$PBF" multipolygons -where "landuse='vineyard'"
CONTO=$(ogrinfo -so "$GPKG" vigneti | grep 'Feature Count')
echo "   $CONTO"
NV=$(echo "$CONTO" | sed 's/[^0-9]//g')
if [ -z "$NV" ] || [ "$NV" -eq 0 ]; then
  OSM_OK=0
  echo "AVVISO: nessun vigneto in OpenStreetMap per questa finestra (il file copre il Nord-Ovest)."
  echo "        Salto vigneti, boschi ed edificato e proseguo: la regola usa solo il rilievo."
  # Tolgo eventuali raster OSM vecchi, per non confonderli con questa zona
  rm -f "$DIR/vigneti.tif" "$DIR/bosco.tif" "$DIR/edificato.tif"
else
  OSM_OK=1
fi

else
  echo "File OpenStreetMap assente: salto vigneti, boschi ed edificato."
  rm -f "$DIR/vigneti.tif" "$DIR/bosco.tif" "$DIR/edificato.tif"
fi

if [ "$OSM_OK" -eq 1 ]; then
  echo "== OpenStreetMap: boschi =="
  ogr2ogr -update -overwrite -f GPKG -t_srs EPSG:32632 -nln bosco -spat $S1 $S2 $S3 $S4 "$GPKG" "$PBF" multipolygons -where "natural='wood' OR landuse='forest'"
  echo "   $(ogrinfo -so "$GPKG" bosco | grep 'Feature Count')"
  echo "== OpenStreetMap: edificato =="
  ogr2ogr -update -overwrite -f GPKG -t_srs EPSG:32632 -nln edificato -spat $S1 $S2 $S3 $S4 "$GPKG" "$PBF" multipolygons -where "landuse IN ('residential','industrial','commercial','retail')"
  echo "   $(ogrinfo -so "$GPKG" edificato | grep 'Feature Count')"
  for STRATO in vigneti bosco edificato; do
    gdal_rasterize -q -l $STRATO -burn 1 -init 0 -ot Byte -tr 10 10 -te $OVEST $SUD $EST $NORD -co COMPRESS=DEFLATE "$GPKG" "$DIR/$STRATO.tif"
  done
fi

# --- Descrizione della zona (servirà ai programmi di analisi) ---
cat > "$DIR/zona.json" << JSON
{
  "nome": "$NOME",
  "longitudine_centro": $LON,
  "latitudine_centro": $LAT,
  "lato_m": $LATO,
  "finestra_utm32n": [$OVEST, $SUD, $EST, $NORD]
}
JSON

# --- Riepilogo ---
python3 - "$DIR" << 'PY'
import os
import sys
import numpy as np
from osgeo import gdal

gdal.UseExceptions()
cartella = sys.argv[1]


def leggi(nome):
    ds = gdal.Open(os.path.join(cartella, nome))
    matrice = ds.GetRasterBand(1).ReadAsArray()
    ds = None
    return matrice


pend = leggi("slope_s30.tif")
valide = pend >= 0
print(f"\nRIEPILOGO: celle {pend.shape[1]} x {pend.shape[0]} (da 10 m); "
      f"con pendenza valida {100 * valide.mean():.1f}%")
if valide.mean() < 0.98:
    print("ATTENZIONE: parte del riquadro non ha dati di quota (mare, estero o tessera mancante).")
print(f"Pendenza mediana: {np.median(pend[valide]):.1f} gradi")
for nome in ("vigneti", "bosco", "edificato"):
    if not os.path.exists(os.path.join(cartella, f"{nome}.tif")):
        print(f"  {nome:<10}non disponibile (nessun dato OpenStreetMap per questa zona)")
        continue
    celle = leggi(f"{nome}.tif") == 1
    print(f"  {nome:<10}{100 * celle.mean():5.1f}% del riquadro (circa {celle.sum() * 0.01:.0f} ha)")
print(f"\nI file sono in {cartella}")
PY
