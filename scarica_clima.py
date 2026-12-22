#!/usr/bin/env python3
# Scarica da Open-Meteo (rianalisi, NON stazioni) i dati giornalieri 1996-2025
# alla QUOTA indicata (parametro "elevation").
# Serie omogenea: temperature da ERA5-Land (models=era5_land),
#                 pioggia da ERA5 (models=era5).
# Motivo: il modello predefinito del servizio cambia fonte nel 2017 (verificato col test
# prova_modelli_clima.py): non va usato per medie e trend su 30 anni.
#
# Uso:
#   python3 scarica_clima.py                      -> le tre zone, con le quote dei vigneti
#                                                    (salta le zone gia' scaricate con questo metodo)
#   python3 scarica_clima.py --forza              -> riscarica anche le zone gia' presenti
#   python3 scarica_clima.py NOME LON LAT QUOTA   -> una zona a scelta (scarica sempre)
#
# Colonne del CSV: data,tmax,tmin,tmedia,pioggia,quota_m,fonte
# Fonte dati: Open-Meteo.com (CC BY 4.0), da citare; dati ERA5 / ERA5-Land del Copernicus
# Climate Change Service / ECMWF.

import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import urllib.error

URL = "https://archive-api.open-meteo.com/v1/archive"
INIZIO = "1996-01-01"
FINE = "2025-12-31"
CARTELLA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clima")
RIGHE_ATTESE = 10959          # 10958 giorni + intestazione
TENTATIVI = 8
FONTE = "T=era5_land;P=era5"

# nome: (lon, lat, quota mediana dei vigneti 2019 in metri)
ZONE = {
    "montalcino": (11.49, 43.05, 258),
    "chianti_suolo": (11.32, 43.50, 351),
    "montepulciano": (11.78, 43.09, 305),
}


def chiedi(lon, lat, quota, modello, variabili):
    parametri = {
        "latitude": lat,
        "longitude": lon,
        "elevation": quota,
        "start_date": INIZIO,
        "end_date": FINE,
        "daily": variabili,
        "models": modello,
        "timezone": "Europe/Rome",
    }
    indirizzo = URL + "?" + urllib.parse.urlencode(parametri)
    for tentativo in range(1, TENTATIVI + 1):
        attesa = 30 * tentativo
        try:
            with urllib.request.urlopen(indirizzo, timeout=120) as risposta:
                return json.loads(risposta.read().decode("utf-8"))
        except urllib.error.HTTPError as errore:
            if errore.code == 429 or errore.code >= 500:
                motivo = f"errore HTTP {errore.code}"
            else:
                print("  Risposta del servizio:", errore.read().decode("utf-8", "replace")[:300])
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as errore:
            motivo = f"errore di rete ({errore})"
        print(f"  {motivo}: tentativo {tentativo} di {TENTATIVI}, attendo {attesa} secondi")
        time.sleep(attesa)
    raise RuntimeError("Troppi tentativi falliti: riprova tra qualche minuto")


def colonna(dati, nome):
    d = dati["daily"]
    for chiave in d:
        if chiave.startswith(nome):
            return d[chiave]
    raise KeyError(nome)


def gia_scaricato(percorso):
    # Vale solo se il file ha 10959 righe E la colonna "fonte" (cioe' e' stato fatto con questo metodo)
    if not os.path.exists(percorso):
        return False
    with open(percorso, encoding="utf-8") as f:
        intestazione = f.readline()
        if "fonte" not in intestazione:
            return False
        return 1 + sum(1 for _ in f) == RIGHE_ATTESE


def conta_mancanti(valori):
    return sum(1 for v in valori if v is None)


def scarica(nome, lon, lat, quota):
    print(f"=== {nome}: lon {lon} lat {lat} quota {quota} m ===")

    dt = chiedi(lon, lat, quota, "era5_land",
                "temperature_2m_max,temperature_2m_min,temperature_2m_mean")
    print(f"  temperature (era5_land): quota usata {dt.get('elevation')} m, "
          f"punto griglia lat {dt.get('latitude')} lon {dt.get('longitude')}")
    time.sleep(10)

    dp = chiedi(lon, lat, quota, "era5", "precipitation_sum")
    print(f"  pioggia (era5): quota usata {dp.get('elevation')} m, "
          f"punto griglia lat {dp.get('latitude')} lon {dp.get('longitude')}")

    date = dt["daily"]["time"]
    if date != dp["daily"]["time"]:
        print("  ERRORE: le date delle due richieste non coincidono. Non scrivo nulla.")
        sys.exit(1)

    tmax = colonna(dt, "temperature_2m_max")
    tmin = colonna(dt, "temperature_2m_min")
    tmed = colonna(dt, "temperature_2m_mean")
    pioggia = colonna(dp, "precipitation_sum")

    mancanti = {
        "tmax": conta_mancanti(tmax),
        "tmin": conta_mancanti(tmin),
        "tmedia": conta_mancanti(tmed),
        "pioggia": conta_mancanti(pioggia),
    }
    print(f"  giorni: {len(date)}; valori mancanti: {mancanti}")
    if any(mancanti.values()):
        print("  ERRORE: ci sono valori mancanti. Non scrivo il file. Incolla questo messaggio.")
        sys.exit(1)

    giorni_pioggia = sum(1 for p in pioggia if p > 0)
    print(f"  controllo pioggia: totale {sum(pioggia):.0f} mm in 30 anni, "
          f"{giorni_pioggia} giorni con pioggia > 0")

    os.makedirs(CARTELLA, exist_ok=True)
    percorso = os.path.join(CARTELLA, f"{nome}_giornaliero.csv")
    with open(percorso, "w", newline="", encoding="utf-8") as f:
        scrittore = csv.writer(f)
        scrittore.writerow(["data", "tmax", "tmin", "tmedia", "pioggia", "quota_m", "fonte"])
        for i in range(len(date)):
            scrittore.writerow([date[i], tmax[i], tmin[i], tmed[i], pioggia[i], quota, FONTE])
    print(f"  scritto: {percorso}")


argomenti = sys.argv[1:]
forza = "--forza" in argomenti
argomenti = [a for a in argomenti if a != "--forza"]

if len(argomenti) == 4:
    scarica(argomenti[0], float(argomenti[1]), float(argomenti[2]), float(argomenti[3]))
elif len(argomenti) == 0:
    for nome, (lon, lat, quota) in ZONE.items():
        percorso = os.path.join(CARTELLA, f"{nome}_giornaliero.csv")
        if not forza and gia_scaricato(percorso):
            print(f"=== {nome}: gia' scaricato con questo metodo, salto ===")
            continue
        scarica(nome, lon, lat, quota)
        time.sleep(10)
else:
    print("Uso: scarica_clima.py [--forza]")
    print("     scarica_clima.py NOME LON LAT QUOTA")
    sys.exit(1)