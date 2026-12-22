#!/usr/bin/env python3
# Scheda di SCREENING per un punto: rilievo + clima alla quota del punto + suolo.
# Versione 0.1. NON e' un verdetto di vocazionalita' e non sostituisce sopralluogo,
# analisi del suolo e parere di un agronomo.
#
# Uso:
#   python3 scheda_punto.py LAT LON        (gradi decimali, con il punto: 43.10 11.80)
# Da altri script:
#   from scheda_punto import scheda_punto

import io
import sys
from contextlib import redirect_stdout
from datetime import date

from rilievo_punto import leggi_rilievo, scheda_rilievo
from suolo_punto import scheda_suolo, ZONE
from clima_punto import indici_punto, stampa as stampa_clima

VERSIONE = "0.1"


def corpo(righe):
    # Toglie l'intestazione (fino alla riga "Riferimento:") e il blocco finale "LIMITI"
    inizio = 0
    for i, r in enumerate(righe):
        if r.startswith("Riferimento:"):
            inizio = i + 1
            break
    fine = len(righe)
    for i, r in enumerate(righe):
        if r == "LIMITI":
            fine = i
    return righe[inizio:fine]


def blocco_clima(zona, quota):
    righe = ["CLIMA ALLA QUOTA DEL PUNTO (rianalisi ERA5-Land a circa 10 km, 1996-2025; NON stazioni)"]
    if quota is None:
        righe.append("  clima non calcolato: quota del punto non disponibile")
        return righe
    try:
        r = indici_punto(zona, quota)
    except (ValueError, FileNotFoundError) as errore:
        righe.append(f"  clima non calcolato: {errore}")
        return righe
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        stampa_clima(r)
    righe.extend(buffer.getvalue().rstrip("\n").split("\n"))
    return righe


def scheda_punto(lat, lon):
    if not (35 <= lat <= 48):
        return [f"RIFIUTATO: latitudine {lat} fuori dall'Italia. Ordine corretto: prima latitudine, poi longitudine."]
    r = leggi_rilievo(lat, lon)
    if r is None:
        return [f"RIFIUTATO: il punto ({lat}, {lon}) e' fuori dalle zone preparate "
                f"({', '.join(ZONE)}). Non calcolo."]
    zona = r["zona"]

    out = []
    out.append("=" * 78)
    out.append(f"SCHEDA DI SCREENING - VOCAZIONALITA' VITICOLA - versione {VERSIONE}")
    out.append("=" * 78)
    out.append(f"Punto: latitudine {lat}, longitudine {lon}  ->  zona di riferimento: {zona}")
    if r["uso"] == 221:
        out.append("Uso del suolo 2019 nel punto: vigneto (codice 221)")
    else:
        out.append(f"Uso del suolo 2019 nel punto: codice {r['uso']} (NON classificato come vigneto)")
    out.append(f"Data di generazione: {date.today().isoformat()}")

    out.append("")
    out.append("-" * 78)
    out.extend(corpo(scheda_rilievo(lat, lon)))

    out.append("-" * 78)
    out.append("")
    out.extend(blocco_clima(zona, r["quota"]))

    out.append("")
    out.append("-" * 78)
    out.extend(corpo(scheda_suolo(lat, lon)))

    out.append("")
    out.append("-" * 78)
    out.append("NON ANCORA VALUTATO IN QUESTA VERSIONE")
    out.append("  - indice di siccita' (DI) e bilancio idrico del suolo")
    out.append("  - litologia (carta geologica)")
    out.append("  - classe di tessitura USDA calcolata da sabbia, argilla e limo")
    out.append("")
    out.append("LIMITI (da leggere prima dei numeri)")
    out.append("  1. E' una scheda di screening: descrive il punto voce per voce, non da' un giudizio")
    out.append("     complessivo e non sostituisce sopralluogo, analisi del suolo e parere di un agronomo.")
    out.append("  2. Il confronto con i vigneti descrive dove la vite c'e' oggi (uso del suolo 2019), non")
    out.append("     dove cresce meglio. I criteri non sono stati validati contro qualita' o resa.")
    out.append("  3. Vale solo per tre riquadri toscani di 24 km (Montalcino, Chianti, Montepulciano);")
    out.append("     fuori da questi lo script rifiuta di rispondere.")
    out.append("  4. Suolo: dato per unita' cartografica (1:10.000, anno 2017), non misura nel punto;")
    out.append("     calcare e pH derivano dalle parole della legenda, non da analisi; la fertilita'")
    out.append("     chimica ha un metodo di calcolo non documentato.")
    out.append("  5. Rilievo: DEM a 30 m; pendenza ed esposizione non vedono i tratti ripidi e brevi.")
    out.append("  6. Clima: rianalisi a circa 10 km, non stazioni; un solo punto griglia per zona,")
    out.append("     con temperature spostate di 0,65 gradi ogni 100 m di quota (gradiente applicato dal")
    out.append("     servizio, non verificato localmente). Le minime (CI) risentono dell'aria fredda dei")
    out.append("     fondovalle, che questo metodo non rappresenta. Classi di Tonietto e Carbonneau (2004).")
    out.append("     Il clima non viene calcolato se la quota del punto dista oltre 300 m da quella della zona.")
    out.append("  7. Fonti: Regione Toscana (Database Pedologico 2017, Uso e copertura del suolo 2007-2019,")
    out.append("     CC BY 4.0), Open-Meteo (ERA5-Land e ERA5, CC BY 4.0), DEM TINITALY (INGV, CC BY 4.0).")
    return out


if __name__ == "__main__":
    testi = " ".join(sys.argv[1:]).replace(",", " ").split()
    try:
        if len(testi) != 2:
            raise ValueError
        lat, lon = float(testi[0]), float(testi[1])
    except ValueError:
        print("Uso: scheda_punto.py LAT LON   (gradi decimali, con il punto: 43.10 11.80)")
        sys.exit(1)
    print("\n".join(scheda_punto(lat, lon)))