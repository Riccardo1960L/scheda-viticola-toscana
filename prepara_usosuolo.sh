#!/bin/zsh
# I dati vengono cercati nella cartella in cui si trova questo script.
QUI=${0:A:h}
# prepara_usosuolo.sh
# Ritaglia l'Uso e Copertura del Suolo della Regione Toscana (UCS 2007-2019) su una zona
# già preparata con prepara_zona2.sh e crea tre raster a 10 m con il codice di uso del suolo
# (livello 3, tipo CORINE) per gli anni 2007, 2013 e 2019, sulla stessa griglia degli altri strati.
# Uso:      prepara_usosuolo.sh NOME
# Esempio:  prepara_usosuolo.sh montalcino
# Servono:
#   - la zona: zone/NOME/zona.json (lo crea prepara_zona2.sh)
#   - il disco DATI_1 collegato (oppure: SHP=/percorso/UCS_07_19.shp prima del comando)
#
# Fonte dei dati: Regione Toscana, Uso e Copertura del Suolo, licenza CC BY 4.0.
#
# SIGNIFICATO DEI VALORI
# - uso_2007.tif, uso_2013.tif, uso_2019.tif: codice di livello 3, per esempio
#   221 = vigneti, 223 = oliveti, 311 = boschi di latifoglie, 0 = nessun dato.
#   La descrizione di ogni codice è nella tabella LEGENDA/LEGUCS.DBF.

SHP=${SHP:-/Volumes/DATI_1/USO_E_COPERTURA_DEL_SUOLO_REGIONE_TOSCANA/SHP/UCS_07_19.shp}
LEG=${LEG:-$(dirname "$(dirname "$SHP")")/LEGENDA/LEGUCS.DBF}

for STRUMENTO in ogr2ogr ogrinfo gdal_rasterize python3; do
  if ! command -v $STRUMENTO > /dev/null 2>&1; then
    echo "Manca il programma: $STRUMENTO"
    exit 1
  fi
done

if [ $# -ne 1 ]; then
  echo "Uso: $0 NOME"
  echo "Esempio: $0 montalcino"
  exit 1
fi

NOME=$1
DIR=$QUI/zone/$NOME
case $NOME in
  ""|*[!A-Za-z0-9_]*)
    echo "Il nome deve contenere solo lettere, numeri e trattino basso."
    exit 1
    ;;
esac
if [ ! -f "$DIR/zona.json" ]; then
  echo "Non trovo $DIR/zona.json"
  echo "Prepara prima la zona con: $QUI/prepara_zona2.sh $NOME LONGITUDINE LATITUDINE LATO_KM"
  exit 1
fi
if [ ! -f "$SHP" ]; then
  echo "Non trovo lo shapefile: $SHP"
  echo "Controlla che il disco DATI_1 sia collegato."
  exit 1
fi

# --- Finestra della zona: UTM 32N (per i raster) e Gauss-Boaga (per il filtro sullo shapefile) ---
FINESTRA=$(python3 - "$DIR/zona.json" << 'PY'
import json
import sys
from osgeo import osr

osr.UseExceptions()
with open(sys.argv[1]) as f:
    zona = json.load(f)
ovest, sud, est, nord = zona["finestra_utm32n"]

utm = osr.SpatialReference()
utm.ImportFromEPSG(32632)
utm.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
gb = osr.SpatialReference()
gb.ImportFromEPSG(3003)
gb.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
tr = osr.CoordinateTransformation(utm, gb)

xs, ys = [], []
for e, n in [(ovest, sud), (est, sud), (ovest, nord), (est, nord)]:
    x, y, _ = tr.TransformPoint(e, n)
    xs.append(x)
    ys.append(y)
margine = 500
print("OVEST=%d" % ovest)
print("SUD=%d" % sud)
print("EST=%d" % est)
print("NORD=%d" % nord)
print("GB_MINX=%d" % (min(xs) - margine))
print("GB_MINY=%d" % (min(ys) - margine))
print("GB_MAXX=%d" % (max(xs) + margine))
print("GB_MAXY=%d" % (max(ys) + margine))
PY
) || { echo "Errore nel calcolo della finestra (vedi il messaggio sopra)."; exit 1; }
eval "$FINESTRA"
echo "Zona $NOME: UTM 32N $OVEST $SUD $EST $NORD"
echo "Filtro sullo shapefile (Gauss-Boaga, EPSG:3003): $GB_MINX $GB_MINY $GB_MAXX $GB_MAXY"

# --- Ritaglio e conversione in UTM 32N (stessa trasformazione usata per il suolo) ---
GPKG=$DIR/usosuolo.gpkg
echo "== Uso del suolo: ritaglio dello shapefile (può richiedere un minuto) =="
ogr2ogr -overwrite -f GPKG -s_srs EPSG:3003 -t_srs EPSG:32632 \
  -spat $GB_MINX $GB_MINY $GB_MAXX $GB_MAXY -nlt PROMOTE_TO_MULTI -nln usosuolo \
  -sql "SELECT CAST(c3_07 AS integer) AS u07, CAST(c3_13 AS integer) AS u13, CAST(c3_19 AS integer) AS u19 FROM UCS_07_19" \
  "$GPKG" "$SHP"
if [ $? -ne 0 ]; then
  echo "Errore nel ritaglio dello shapefile."
  exit 1
fi
CONTO=$(ogrinfo -so "$GPKG" usosuolo | grep 'Feature Count' | sed 's/[^0-9]//g')
echo "   poligoni nella zona: $CONTO"
if [ -z "$CONTO" ] || [ "$CONTO" -eq 0 ]; then
  echo "Nessun poligono di uso del suolo in questa zona: mi fermo."
  exit 1
fi

# --- Raster a 10 m, uno per anno ---
echo "== Uso del suolo: raster a 10 m =="
for ANNO in 07 13 19; do
  case $ANNO in
    07) ANNO4=2007 ;;
    13) ANNO4=2013 ;;
    19) ANNO4=2019 ;;
  esac
  gdal_rasterize -q -l usosuolo -a u$ANNO -init 0 -a_nodata 0 -ot Int16 \
    -tr 10 10 -te $OVEST $SUD $EST $NORD -co COMPRESS=DEFLATE \
    "$GPKG" "$DIR/uso_$ANNO4.tif"
  if [ $? -ne 0 ]; then
    echo "Errore nella creazione di uso_$ANNO4.tif"
    exit 1
  fi
done

# --- Riepilogo ---
python3 - "$DIR" "$LEG" << 'PY'
import os
import sys
import numpy as np
from osgeo import gdal, ogr

gdal.UseExceptions()
cartella, legenda = sys.argv[1], sys.argv[2]

nomi = {}
if os.path.exists(legenda):
    ds = ogr.Open(legenda)
    lay = ds.GetLayer(0)
    for f in lay:
        cod = f.GetField("SUBCOD3")
        if cod and cod not in nomi:
            nomi[cod] = f.GetField("DESCRIZ3")
    ds = None


def leggi(anno):
    ds = gdal.Open(os.path.join(cartella, f"uso_{anno}.tif"))
    m = ds.GetRasterBand(1).ReadAsArray()
    ds = None
    return m


u07, u13, u19 = leggi(2007), leggi(2013), leggi(2019)
ha = 0.01  # una cella da 10 m è 0,01 ettari
print(f"\nRIEPILOGO USO DEL SUOLO (cella 10 m = {ha} ha), riquadro di {u19.size * ha:.0f} ha")
print(f"Celle con dato nel 2019: {100 * (u19 > 0).mean():.1f}%")

print("\nClassi principali nel 2019:")
valori, conta = np.unique(u19[u19 > 0], return_counts=True)
ordine = np.argsort(-conta)[:12]
for i in ordine:
    cod = str(valori[i])
    print(f"  {cod}  {conta[i] * ha:8.0f} ha  {nomi.get(cod, '?')}")

print("\nVigneti (codice 221):")
for anno, m in ((2007, u07), (2013, u13), (2019, u19)):
    print(f"  {anno}: {(m == 221).sum() * ha:7.0f} ha")
stabili = (u07 == 221) & (u13 == 221) & (u19 == 221)
print(f"  presenti in tutti e tre gli anni: {stabili.sum() * ha:7.0f} ha")
nuovi = (u19 == 221) & (u07 != 221)
print(f"  vigneti del 2019 che nel 2007 non lo erano: {nuovi.sum() * ha:7.0f} ha")
agricole = (u19 >= 200) & (u19 < 300)
print(f"\nSuperfici agricole nel 2019 (codici 2xx): {agricole.sum() * ha:.0f} ha; "
      f"di cui vigneti: {100 * ((u19 == 221) & agricole).sum() / max(agricole.sum(), 1):.0f}%")
print(f"\nI file sono in {cartella}")
PY
