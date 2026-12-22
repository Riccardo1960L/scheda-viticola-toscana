#!/usr/bin/env python3
# Prova: quanto cambia la temperatura di Open-Meteo al variare del parametro "elevation"?
# Punto: Montalcino. Periodo: luglio 2020 (un solo mese, poche richieste).

import json
import time
import urllib.parse
import urllib.request
import urllib.error

LAT = 43.057995
LON = 11.517857
URL = "https://archive-api.open-meteo.com/v1/archive"

# None = nessun parametro (comportamento standard del servizio)
QUOTE = [None, 300, 450, 600, 750]


def scarica(quota):
    parametri = {
        "latitude": LAT,
        "longitude": LON,
        "start_date": "2020-07-01",
        "end_date": "2020-07-31",
        "daily": "temperature_2m_max,temperature_2m_min",
        "timezone": "Europe/Rome",
    }
    if quota is not None:
        parametri["elevation"] = quota
    indirizzo = URL + "?" + urllib.parse.urlencode(parametri)
    for tentativo in range(4):
        try:
            with urllib.request.urlopen(indirizzo, timeout=60) as risposta:
                return json.loads(risposta.read().decode("utf-8"))
        except urllib.error.HTTPError as errore:
            if errore.code == 429:
                print("  (429: attendo 20 secondi e riprovo)")
                time.sleep(20)
            else:
                raise
    raise RuntimeError("Troppi tentativi falliti")


def media(valori):
    pulita = [v for v in valori if v is not None]
    return sum(pulita) / len(pulita)


print("quota richiesta | quota nella risposta | tmax media | tmin media")
risultati = []
for q in QUOTE:
    dati = scarica(q)
    tmax = media(dati["daily"]["temperature_2m_max"])
    tmin = media(dati["daily"]["temperature_2m_min"])
    etichetta = "(standard)" if q is None else str(q)
    print(f"{etichetta:>15} | {dati.get('elevation')!s:>20} | {tmax:10.2f} | {tmin:10.2f}")
    if q is not None:
        risultati.append((q, tmax, tmin))
    time.sleep(2)

# Gradiente: differenza tra la quota più bassa e quella più alta, per 100 m
q1, tmax1, tmin1 = risultati[0]
q2, tmax2, tmin2 = risultati[-1]
metri = q2 - q1
print()
print(f"Gradiente tmax: {(tmax1 - tmax2) / metri * 100:.2f} °C ogni 100 m")
print(f"Gradiente tmin: {(tmin1 - tmin2) / metri * 100:.2f} °C ogni 100 m")