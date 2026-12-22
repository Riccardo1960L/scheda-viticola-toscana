#!/usr/bin/env python3
# Test di omogeneita' della serie Open-Meteo: stesso punto, stessa quota,
# tre modelli a confronto (default del servizio, era5_land, era5), 1996-2025.
# Punto: Montalcino (lon 11.49, lat 43.05, quota 258 m).
# Indici: HI aprile-settembre (K = 1,03), CI (media minime di settembre),
#         pioggia aprile-ottobre.

import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request

URL = "https://archive-api.open-meteo.com/v1/archive"
LAT = 43.05
LON = 11.49
QUOTA = 258
K = 1.03
MODELLI = [None, "era5_land", "era5"]          # None = default del servizio
NOMI = {None: "default", "era5_land": "era5_land", "era5": "era5"}


def chiedi(modello):
    parametri = {
        "latitude": LAT,
        "longitude": LON,
        "elevation": QUOTA,
        "start_date": "1996-01-01",
        "end_date": "2025-12-31",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "timezone": "Europe/Rome",
    }
    if modello is not None:
        parametri["models"] = modello
    indirizzo = URL + "?" + urllib.parse.urlencode(parametri)
    for tentativo in range(1, 9):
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
        attesa = 30 * tentativo
        print(f"  {motivo}: tentativo {tentativo} di 8, attendo {attesa} secondi")
        time.sleep(attesa)
    raise RuntimeError("Troppi tentativi falliti")


def serie(dati, nome):
    # Con un solo modello le chiavi sono quelle semplici; se avessero un suffisso le cerchiamo comunque
    d = dati["daily"]
    for chiave in d:
        if chiave.startswith(nome):
            return d[chiave]
    raise KeyError(nome)


def indici_annuali(dati):
    date = dati["daily"]["time"]
    tmax = serie(dati, "temperature_2m_max")
    tmin = serie(dati, "temperature_2m_min")
    pioggia = serie(dati, "precipitation_sum")
    anni = {}
    for i, data in enumerate(date):
        if tmax[i] is None or tmin[i] is None:
            continue
        anno, mese = int(data[0:4]), int(data[5:7])
        a = anni.setdefault(anno, {"hi": 0.0, "ci": [], "p": 0.0, "giorni": 0})
        if 4 <= mese <= 9:
            tmed = (tmax[i] + tmin[i]) / 2
            h = ((tmed + tmax[i]) / 2) - 10
            if h > 0:
                a["hi"] += h
            a["giorni"] += 1
        if mese == 9:
            a["ci"].append(tmin[i])
        if 4 <= mese <= 10 and pioggia[i] is not None:
            a["p"] += pioggia[i]
    risultato = {}
    for anno, a in anni.items():
        risultato[anno] = {
            "HI": a["hi"] * K,
            "CI": sum(a["ci"]) / len(a["ci"]),
            "P": a["p"],
        }
    return risultato


risultati = {}
for modello in MODELLI:
    print(f"=== modello: {NOMI[modello]} ===")
    dati = chiedi(modello)
    print(f"  quota usata dal servizio: {dati.get('elevation')} m; "
          f"punto griglia: lat {dati.get('latitude')} lon {dati.get('longitude')}")
    risultati[modello] = indici_annuali(dati)
    print(f"  anni: {len(risultati[modello])}")
    time.sleep(10)

anni = sorted(risultati[None])

print()
print("=" * 86)
print("INDICI PER ANNO (HI = aprile-settembre, CI = media minime settembre, P = pioggia apr-ott)")
print("=" * 86)
print(f"{'anno':<6}|{'HI def':>8}{'HI el':>8}{'HI e5':>8} |{'CI def':>7}{'CI el':>7}{'CI e5':>7} |"
      f"{'P def':>7}{'P el':>7}{'P e5':>7}")
for a in anni:
    r = [risultati[m][a] for m in MODELLI]
    print(f"{a:<6}|{r[0]['HI']:8.0f}{r[1]['HI']:8.0f}{r[2]['HI']:8.0f} |"
          f"{r[0]['CI']:7.1f}{r[1]['CI']:7.1f}{r[2]['CI']:7.1f} |"
          f"{r[0]['P']:7.0f}{r[1]['P']:7.0f}{r[2]['P']:7.0f}")
print("(def = default del servizio, el = era5_land, e5 = era5)")

print()
print("=" * 86)
print("DIFFERENZE RISPETTO AL DEFAULT (modello - default), anno per anno")
print("=" * 86)
periodi = [("1996-2005", range(1996, 2006)),
           ("2006-2015", range(2006, 2016)),
           ("2016-2025", range(2016, 2026))]
for modello in ("era5_land", "era5"):
    print()
    print(f"--- {modello} - default ---")
    print(f"  {'indice':<6}{'media':>9}{'dev.st.':>9}{'max |diff|':>12}   media per periodo")
    for ind, unita in (("HI", ""), ("CI", "C"), ("P", "mm")):
        diff = [risultati[modello][a][ind] - risultati[None][a][ind] for a in anni]
        per = []
        for nome, intervallo in periodi:
            d = [risultati[modello][a][ind] - risultati[None][a][ind] for a in intervallo]
            per.append(f"{nome}: {statistics.mean(d):+.1f}")
        print(f"  {ind:<6}{statistics.mean(diff):9.1f}{statistics.stdev(diff):9.1f}"
              f"{max(abs(x) for x in diff):12.1f}   " + "  ".join(per) + f"  {unita}")

print()
print("Medie 1996-2025 per modello:")
for modello in MODELLI:
    hi = statistics.mean(risultati[modello][a]["HI"] for a in anni)
    ci = statistics.mean(risultati[modello][a]["CI"] for a in anni)
    p = statistics.mean(risultati[modello][a]["P"] for a in anni)
    print(f"  {NOMI[modello]:<10} HI {hi:7.0f}   CI {ci:5.1f}   P apr-ott {p:5.0f} mm")