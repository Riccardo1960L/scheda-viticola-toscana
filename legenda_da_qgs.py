#!/usr/bin/env python3
# Legge il progetto QGIS del Database Pedologico e stampa, per i campi che ci interessano,
# le etichette di legenda associate ai valori (categorie o intervalli).
# Sola lettura: non modifica nessun file.

import sys
import xml.etree.ElementTree as ET

# Il percorso si puo' indicare come argomento: python3 legenda_da_qgs.py FILE.qgs
PERCORSO = sys.argv[1] if len(sys.argv) > 1 else (
    "/Volumes/DATI_1/DBPedologico_Regione_Toscana_20170621/"
    "dbpedologico_rt_20170621.qgs")

CAMPI = {
    "drenag", "profond", "fertilita_", "rocciosita", "ciottoli", "sostorg",
    "deficit", "salinita", "sal_prof", "erosione", "franosita", "interf_cli",
    "inondaz", "lcc_classe", "lcc_sottoc", "gi", "awc", "cap", "mksat_30", "mksat_150", "grav",
}

radice = ET.parse(PERCORSO).getroot()
trovati = 0

for layer in radice.iter("maplayer"):
    nome = layer.findtext("layername")
    for rend in layer.iter("renderer-v2"):
        attr = rend.get("attr")
        if attr not in CAMPI:
            continue
        trovati += 1
        print("=" * 70)
        print(f"Strato: {nome}   campo: {attr}   tipo: {rend.get('type')}")
        for cat in rend.iter("category"):
            print(f"   valore {cat.get('value')!s:>6}  ->  {cat.get('label')}")
        for rng in rend.iter("range"):
            print(f"   da {rng.get('lower')} a {rng.get('upper')}  ->  {rng.get('label')}")

if trovati == 0:
    print("Nessuno strato con legenda per i campi richiesti.")
else:
    print()
    print(f"Strati trovati: {trovati}")