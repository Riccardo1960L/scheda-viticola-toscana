# Scheda di screening viticolo di un punto (v0.1)

Dato un punto in tre zone della Toscana, lo script produce una scheda con **rilievo, clima e suolo**,
voce per voce, con fonti e limiti. **Non dà punteggi né verdetti.** La frequenza dei vigneti indica dove
la vite c’è, non dove cresce meglio.

> **Versione non validata con dati di campo.** Critiche, correzioni e discordanze sono benvenute.

## Dove funziona

| Zona | Centro (lon, lat) | Riquadro |
|---|---|---|
| montalcino | 11.49, 43.05 | 24 km |
| chianti_suolo | 11.32, 43.50 | 24 km |
| montepulciano | 11.78, 43.09 | 24 km |

Fuori da queste zone il punto viene rifiutato. Il clima viene rifiutato se la quota del punto dista
oltre 300 m da quella usata per la zona (soglia arbitraria).

## Uso

    python3 scheda_punto.py LATITUDINE LONGITUDINE
    python3 scheda_punto.py 43.101801 11.800872

Due esempi: `scheda_prova_montalcino_centro.txt` e `scheda_prova_montepulciano.txt`.

## Installazione

Provato su macOS con Python 3, numpy e GDAL (modulo `osgeo`), installati con Homebrew.
I dati **non** sono nel repository: vanno scaricati. Tutto viene cercato nella cartella degli script.

1. Tessere TINITALY in `dem/` (se ne manca una, lo script dice quale e dove scaricarla).
2. Database Pedologico e Uso e copertura del suolo della Regione Toscana.
3. Per ogni zona, per esempio Montalcino:

        ./prepara_zona2.sh montalcino 11.49 43.05 24
        SHP=/percorso/DBPEDOLOGICO.shp ./prepara_suolo.sh montalcino
        SHP=/percorso/UCS_07_19.shp ./prepara_usosuolo.sh montalcino

4. Clima: `python3 scarica_clima.py`
5. Facoltativo, confini delle denominazioni: `./prepara_denominazione.sh montalcino 4 brunello`

La prova in una cartella diversa ha riguardato la scheda con dati già preparati;
la preparazione da zero non è stata riprovata.

## Limiti

- Nessuna verifica in campo. La carta dei suoli dà un valore per unità cartografica, non per il punto.
- Calcare e pH derivano dalle parole della legenda, non da analisi.
- Azoto, potassio, microelementi e calcare attivo non sono valutati.
- Clima da rianalisi (temperature ERA5-Land, circa 10 km; pioggia ERA5, circa 25 km), non da stazioni.
  L’aria fredda dei fondovalle non è rappresentata; la pioggia è solo indicativa.
- Calcare e pH della carta hanno bassa affidabilità: il confronto con le analisi LUCAS (sotto) non mostra
  una relazione apprezzabile per il calcare.
- Siccità (indice DI) non calcolata.
- La risoluzione effettiva di pendenza ed esposizione è di circa 30 m.
- I confini WMS delle denominazioni sono approssimati.

## Controllo con LUCAS (18 punti, non è una validazione)

Il controllo di coerenza usa i campioni di suolo analizzati in laboratorio dall'indagine europea LUCAS
(`lucas_punti.py`, facoltativo). Nelle tre zone cadono **18 punti** (5 in Chianti, 7 a Montalcino,
6 a Montepulciano): 13 con tessitura, 10 con pH e calcare. Sono **pochi**, con coordinate teoriche
(il prelievo può essere a qualche decina o centinaio di metri) e riferiti allo strato superficiale;
la carta dà un valore per unità cartografica. I dati LUCAS non sono rappresentativi delle condizioni
locali né di campo.

| Voce | Differenza assoluta media | Mediana | LUCAS nell'intervallo della carta entro 150 m |
|---|---|---|---|
| Sabbia (%) | 14,4 | 17,0 | 5 su 13 |
| Argilla (%) | 7,5 | 7,9 | 10 su 13 |
| Limo (%) | 9,3 | 9,7 | 4 su 13 |

- **Argilla**: concordanza discreta. **Sabbia e limo**: scarti medi di 14 e 9 punti percentuali.
- **pH**: in LUCAS è sempre alcalino (circa 7-8,3), come suoli non acidi nella carta; i valori numerici
  non sono confrontabili con le classi della carta, ricavate dalle parole della legenda.
- **Calcare**: la correlazione di rango tra il calcare LUCAS e la classe della carta è circa 0,16
  su 10 punti, indistinguibile dal caso.

Non si pubblicano i dati puntuali (la licenza non lo consente); chi vuole ripetere il confronto
scarica LUCAS dal sito ESDAC con la propria registrazione.

## Un risultato negativo

Filtro fissato il 19/12/2026 guardando Montalcino e Chianti: awc < 200, quota 200-500 m,
pendenza 3-10°, versante S, SO, O. Provato su Montepulciano, **non si trasferisce**.

| Zona | Scarto del filtro (punti) |
|---|---|
| Montalcino | +31,3 |
| Chianti | +18,0 |
| Montepulciano (prova indipendente) | +7,5 |

Solo la pendenza 3-10° regge in tutte le zone, e potrebbe riflettere le scelte dei viticoltori
o la meccanizzabilità.

## Come criticare

Apri una segnalazione nella sezione **Issues**. Utili: zona, coordinate, cosa dice la scheda,
cosa risulta a te e da quale fonte (analisi, profilo, osservazione).

## Fonti e licenze dei dati

- Regione Toscana, Database Pedologico 1:10.000 (2017), Uso e copertura del suolo 2007-2019 e
  Geoscopio: CC BY 4.0. `suoli/uc_suolo.csv` è una **rielaborazione** della legenda del Database Pedologico.
- TINITALY (Tarquini et al., INGV), doi 10.13127/tinitaly/1.1: CC BY 4.0.
- LUCAS Topsoil (Commissione europea, JRC, European Soil Data Centre, https://esdac.jrc.ec.europa.eu/):
  dati usati solo per il controllo di coerenza, non inclusi qui e non ridistribuibili. Il dataset LUCAS
  usato in questo lavoro è stato messo a disposizione dalla Commissione europea tramite l'European Soil
  Data Centre, gestito dal Joint Research Centre (JRC). Riferimenti: Tóth, Jones, Montanarella (eds.) 2013,
  *LUCAS Topsoil Survey. Methodology, data and results*, JRC Technical Reports; Orgiazzi, Ballabio, Panagos,
  Jones, Fernández-Ugalde 2018, *LUCAS Soil, the largest expandable soil dataset for Europe: a review*,
  European Journal of Soil Science 69(1): 140-153, doi 10.1111/ejss.12499.
- Open-Meteo.com (CC BY 4.0), dati ERA5 ed ERA5-Land del Copernicus Climate Change Service / ECMWF.
  Verificare le condizioni del servizio gratuito, destinato all’uso non commerciale.

Il codice è distribuito con licenza MIT (file `LICENSE`).
