#!/bin/zsh
# I dati vengono cercati nella cartella in cui si trova questo script.
QUI=${0:A:h}
# prepara_denominazione.sh ZONA CODICE [NOME_FILE]
#
# Ricava dal servizio WMS "Geoscopio_wms ZONE" della Regione Toscana la
# maschera (1 = dentro la denominazione, 0 = fuori) di una zona di produzione
# dei vini, sulla stessa griglia a 10 m della zona di lavoro.
#
#   ZONA       nome della zona di lavoro (montalcino, chianti_suolo, montepulciano)
#   CODICE     numero dello strato "Zone prod. vini" (vedi elenco sotto)
#   NOME_FILE  facoltativo: nome breve per i file (es. brunello)
#
# Codici utili (rt_zone.idzoneprodvini.00000000NN.rt):
#    1 Vino Nobile di Montepulciano     4 Brunello di Montalcino
#   34 Chianti                         49 Chianti Classico
#
# Esempi:
#   prepara_denominazione.sh montalcino 4 brunello
#   prepara_denominazione.sh montepulciano 1 vino_nobile
#
# Output in zone/ZONA/:
#   denom_NOME_FILE.tif        maschera a 10 m (Byte, 1 = dentro, 0 = fuori)
#   denom_NOME_FILE_anteprima.png   immagine per il controllo a occhio
#
# Dati: Regione Toscana, Geoscopio (servizio WMS). Citare la Regione come fonte.
# Il servizio e' un'immagine disegnata dal server: i bordi vanno bene per un
# confronto dentro/fuori, non per misurare l'area esatta della denominazione.

set -u

ZONA="${1:-}"
CODICE="${2:-}"
NOME="${3:-$CODICE}"

if [[ -z "$ZONA" || -z "$CODICE" ]]; then
  echo "Uso: $0 ZONA CODICE [NOME_FILE]"
  echo "Esempio: $0 montalcino 4 brunello"
  exit 1
fi

# Finestra UTM 32N (EPSG:32632) delle zone di lavoro: ovest sud est nord.
# Per una zona nuova aggiungere qui una riga con la finestra scritta da prepara_zona2.sh.
case "$ZONA" in
  montalcino)     OVEST=690800; SUD=4757380; EST=714800; NORD=4781380 ;;
  chianti_suolo)  OVEST=675560; SUD=4806960; EST=699560; NORD=4830960 ;;
  montepulciano)  OVEST=714270; SUD=4762560; EST=738270; NORD=4786560 ;;
  *)
    echo "ERRORE: zona '$ZONA' non presente nello script."
    echo "Aggiungere la sua finestra UTM nel blocco 'case' all'inizio dello script."
    exit 1
    ;;
esac

# Controllo che gli strumenti ci siano
for cmd in gdal_translate gdal_calc.py gdalinfo curl; do
  if ! command -v "$cmd" > /dev/null 2>&1; then
    echo "ERRORE: manca il comando '$cmd'."
    exit 1
  fi
done

CARTELLA="$QUI/zone/$ZONA"
if [[ ! -d "$CARTELLA" ]]; then
  echo "ERRORE: la cartella $CARTELLA non esiste."
  exit 1
fi

STRATO=$(printf "rt_zone.idzoneprodvini.%010d.rt" "$CODICE")
LATO_M=$(( EST - OVEST ))
CELLE=$(( LATO_M / 10 ))

echo "Zona di lavoro: $ZONA  (UTM 32N $OVEST $SUD $EST $NORD, $CELLE x $CELLE celle da 10 m)"
echo "Strato WMS:     $STRATO"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Descrizione del servizio per il driver WMS di GDAL.
# GDAL chiede il riquadro a blocchi da 1200 pixel (12 km) e li ricompone.
cat > "$TMP/wms.xml" <<EOF
<GDAL_WMS>
  <Service name="WMS">
    <Version>1.1.1</Version>
    <ServerUrl>https://www502.regione.toscana.it/wmsraster/com.rt.wms.RTmap/wms?map=wmszone&amp;language=ita&amp;</ServerUrl>
    <SRS>EPSG:32632</SRS>
    <ImageFormat>image/png</ImageFormat>
    <Layers>$STRATO</Layers>
    <Styles></Styles>
    <Transparent>TRUE</Transparent>
  </Service>
  <DataWindow>
    <UpperLeftX>$OVEST</UpperLeftX>
    <UpperLeftY>$NORD</UpperLeftY>
    <LowerRightX>$EST</LowerRightX>
    <LowerRightY>$SUD</LowerRightY>
    <SizeX>$CELLE</SizeX>
    <SizeY>$CELLE</SizeY>
  </DataWindow>
  <BandsCount>4</BandsCount>
  <BlockSizeX>1200</BlockSizeX>
  <BlockSizeY>1200</BlockSizeY>
  <ClampRequests>false</ClampRequests>
  <MaxConnections>2</MaxConnections>
</GDAL_WMS>
EOF

echo "== Scarico l'immagine dal servizio (puo' richiedere qualche decina di secondi) =="
if ! gdal_translate -q -of GTiff "$TMP/wms.xml" "$TMP/immagine.tif"; then
  echo "ERRORE: scarico dal servizio WMS non riuscito."
  echo "Provare a rilanciare fra qualche minuto; se persiste, incollare l'errore in chat."
  exit 1
fi

# L'immagine ha 4 bande (rosso, verde, blu, trasparenza): la banda 4 vale 0
# dove la zona non c'e' e piu' di 0 dove e' disegnata.
echo "== Maschera dentro/fuori (banda di trasparenza maggiore di 0) =="
OUT="$CARTELLA/denom_${NOME}.tif"
rm -f "$OUT"
gdal_calc.py -A "$TMP/immagine.tif" --A_band=4 --calc="A>0" \
  --type=Byte --NoDataValue=none --outfile="$OUT" --quiet
if [[ ! -s "$OUT" ]]; then
  echo "ERRORE: maschera non creata."
  exit 1
fi

# Anteprima per il controllo a occhio: bianco = fuori, nero = dentro
PNG="$CARTELLA/denom_${NOME}_anteprima.png"
gdal_translate -q -of PNG -ot Byte -scale 0 1 255 0 -outsize 800 800 "$OUT" "$PNG"

# Controllo di plausibilita': area dentro la denominazione nel riquadro
MEDIA=$(gdalinfo -stats "$OUT" 2>/dev/null | grep "STATISTICS_MEAN" | head -1 | sed 's/.*=//')
if [[ -n "$MEDIA" ]]; then
  AREA=$(awk -v m="$MEDIA" -v n="$CELLE" 'BEGIN { printf "%.0f", m * n * n * 0.01 }')
  PERC=$(awk -v m="$MEDIA" 'BEGIN { printf "%.1f", m * 100 }')
  echo
  echo "RIEPILOGO: dentro la denominazione $AREA ha, pari al $PERC% del riquadro (${CELLE}x${CELLE} celle)"
else
  echo "AVVISO: non sono riuscito a calcolare l'area (la maschera e' stata creata)."
fi

echo
echo "File creati:"
echo "  $OUT"
echo "  $PNG"
echo "Controllare l'anteprima: open \"$PNG\""
