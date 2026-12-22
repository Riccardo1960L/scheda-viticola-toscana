#!/bin/zsh
# I dati vengono cercati nella cartella in cui si trova questo script.
QUI=${0:A:h}
# prepara_suolo.sh
# Ritaglia il Data Base Pedologico della Regione Toscana (1:10.000, 2017) su una zona
# già preparata con prepara_zona2.sh e crea dei raster a 10 m con i caratteri del suolo,
# sulla stessa griglia degli altri strati (UTM 32N).
# Uso:      prepara_suolo.sh NOME
# Esempio:  prepara_suolo.sh montalcino
# Servono:
#   - la zona: zone/NOME/zona.json (lo crea prepara_zona2.sh)
#   - il disco DATI_1 collegato (oppure: SHP=/percorso/DBPEDOLOGICO.shp prima del comando)
#   - la tabella suoli/uc_suolo.csv (calcare e pH per unità cartografica,
#     ricavata dalla legenda delle unità cartografiche con leggi_legenda.py)
#
# Fonte dei dati: Regione Toscana, Data Base Pedologico, licenza CC BY 4.0
# (citare la Regione Toscana come fonte; il testo preciso è nel PDF di licenza).
#
# SIGNIFICATO DEI VALORI
# - Campi "a classi" (profond, drenag, ciottoli, rocciosita, fertilita_, erosione, franosita,
#   interf_cli, deficit, salinita): sono CLASSI della capacità d'uso dei suoli
#   (vedi classi_CAPACITA_DI_USO_DEI_SUOLI.pdf); 0 = non classificato.
# - lcc: classe di capacità d'uso convertita da I-VIII in 1-8.
# - sab, arg, lim: percentuali di sabbia, argilla, limo; sostorg e awc: valori misurati o stimati.
# - calc_min, calc_max: calcare del suolo principale dell'unità, scala ordinale
#   0 non calcareo, 1 scarsamente, 2 debolmente, 3 moderatamente, 4 molto, 5 fortemente,
#   6 estremamente calcareo. Sono parole della legenda, non analisi di laboratorio.
# - ph_min, ph_max: reazione del suolo principale, da -4 (acido) a +4 (alcalino), 0 = neutro.
#   Anche questi derivano dalle parole della legenda.
# - Dove il dato manca il raster vale -9999.

SHP=${SHP:-/Volumes/DATI_1/DBPedologico_Regione_Toscana_20170621/DBPEDOLOGICO.shp}
UCTAB=${UCTAB:-$QUI/suoli/uc_suolo.csv}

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
if [ ! -f "$UCTAB" ]; then
  echo "Non trovo la tabella calcare/pH: $UCTAB"
  echo "Va creata dalla legenda delle unità cartografiche (file uc_suolo.csv)."
  exit 1
fi
LAYER_UC=$(basename "$UCTAB" .csv)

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

# --- Ritaglio, collegamento con la tabella calcare/pH e conversione in UTM 32N ---
GPKG=$DIR/suolo.gpkg
SQL="SELECT d.geometry, d.cod_uc, d.comune, d.awc, d.sab, d.arg, d.lim, d.sostorg, d.ciottoli, d.erosione, d.fertilita_, d.franosita, d.interf_cli, d.profond, d.rocciosita, d.salinita, d.drenag, d.deficit, CASE d.lcc_classe WHEN 'I' THEN 1 WHEN 'II' THEN 2 WHEN 'III' THEN 3 WHEN 'IV' THEN 4 WHEN 'V' THEN 5 WHEN 'VI' THEN 6 WHEN 'VII' THEN 7 WHEN 'VIII' THEN 8 ELSE NULL END AS lcc, CAST(NULLIF(c.calcare_min,'') AS REAL) AS calc_min, CAST(NULLIF(c.calcare_max,'') AS REAL) AS calc_max, CAST(NULLIF(c.ph_min,'') AS REAL) AS ph_min, CAST(NULLIF(c.ph_max,'') AS REAL) AS ph_max FROM DBPEDOLOGICO d LEFT JOIN \"$UCTAB\".$LAYER_UC c ON d.cod_uc = c.cod_uc"
echo "== Suolo: ritaglio dello shapefile (può richiedere un minuto) =="
ogr2ogr -overwrite -f GPKG -s_srs EPSG:3003 -t_srs EPSG:32632 \
  -spat $GB_MINX $GB_MINY $GB_MAXX $GB_MAXY -nlt PROMOTE_TO_MULTI -nln suolo \
  -dialect SQLite -sql "$SQL" "$GPKG" "$SHP"
if [ $? -ne 0 ]; then
  echo "Errore nel ritaglio dello shapefile."
  exit 1
fi
CONTO=$(ogrinfo -so "$GPKG" suolo | grep 'Feature Count' | sed 's/[^0-9]//g')
echo "   poligoni nella zona: $CONTO"
if [ -z "$CONTO" ] || [ "$CONTO" -eq 0 ]; then
  echo "Nessun poligono di suolo in questa zona: mi fermo."
  exit 1
fi
# Controllo del collegamento con la tabella calcare/pH
NOCALC=$(ogrinfo -q -geom=NO -dialect SQLite -sql "SELECT COUNT(*) AS n FROM suolo WHERE calc_max IS NULL AND ph_max IS NULL AND lcc IS NOT NULL" "$GPKG" | grep ' n (' | sed 's/.*= //')
echo "   poligoni con classe d'uso ma senza calcare né pH dalla legenda: $NOCALC"

# --- Raster a 10 m, uno per carattere ---
echo "== Suolo: raster a 10 m =="
for CAMPO in lcc profond drenag ciottoli rocciosita fertilita_ erosione franosita interf_cli deficit salinita sab arg lim sostorg awc calc_min calc_max ph_min ph_max; do
  gdal_rasterize -q -l suolo -a $CAMPO -init -9999 -a_nodata -9999 -ot Float32 \
    -tr 10 10 -te $OVEST $SUD $EST $NORD -co COMPRESS=DEFLATE \
    "$GPKG" "$DIR/suolo_$CAMPO.tif"
  if [ $? -ne 0 ]; then
    echo "Errore nella creazione di suolo_$CAMPO.tif"
    exit 1
  fi
done

# --- Riepilogo ---
python3 - "$DIR" << 'PY'
import os
import sys
import numpy as np
from osgeo import gdal

gdal.UseExceptions()
cartella = sys.argv[1]
classi = ["lcc", "profond", "drenag", "ciottoli", "rocciosita", "fertilita_", "erosione",
          "franosita", "interf_cli", "deficit", "salinita"]
scale = ["calc_min", "calc_max", "ph_min", "ph_max"]
continui = ["sab", "arg", "lim", "sostorg", "awc"]


def leggi(nome):
    ds = gdal.Open(os.path.join(cartella, f"suolo_{nome}.tif"))
    matrice = ds.GetRasterBand(1).ReadAsArray()
    ds = None
    return matrice


def distribuzione(nome):
    m = leggi(nome)
    valide = m != -9999
    if valide.sum() == 0:
        print(f"  {nome:<11} nessun dato")
        return
    valori, conta = np.unique(m[valide].astype(int), return_counts=True)
    parti = ", ".join(f"{v}: {100 * c / valide.sum():.0f}%" for v, c in zip(valori, conta))
    print(f"  {nome:<11} dati {100 * valide.mean():5.1f}% | {parti}")


print("\nRIEPILOGO SUOLO - classi di capacità d'uso (0 = non classificato)")
for nome in classi:
    distribuzione(nome)
print("\nCalcare (0-6) e pH (-4..+4) dalla legenda; mancante = -9999")
for nome in scale:
    distribuzione(nome)
print("\nCaratteri continui (solo celle con dato)")
for nome in continui:
    m = leggi(nome)
    valide = (m != -9999) & (m > 0)
    if valide.sum() == 0:
        print(f"  {nome:<11} nessun dato")
        continue
    print(f"  {nome:<11} mediana {np.median(m[valide]):7.1f}  minimo {m[valide].min():7.1f}  massimo {m[valide].max():7.1f}")
print(f"\nI file sono in {cartella}")
PY
