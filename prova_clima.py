#!/usr/bin/env python3
# Indici climatici per zona, anno per anno (1996-2025), dai CSV in clima.
# Dati: Open-Meteo, temperature ERA5-Land e pioggia ERA5 (rianalisi, NON stazioni).
#
#  HI         = indice di Huglin, 1 aprile -> 30 settembre (finestra standard), K per latitudine
#  CI         = media delle minime di settembre
#  P_apr_ott  = pioggia totale aprile-ottobre (mm)   [ERA5, ~25 km: dato poco dettagliato]
#  P_set      = pioggia di settembre (mm)
#
# Classi (Tonietto e Carbonneau 2004):
#  HI: <=1500 molto fresco, 1500-1800 fresco, 1800-2100 temperato,
#      2100-2400 temperato caldo, 2400-3000 caldo, >3000 molto caldo
#  CI: <=12 notti molto fresche, 12-14 fresche, 14-18 temperate, >18 calde
#
# Il DI (siccita') NON e' ancora calcolato: formula e soglie da verificare sulla fonte.

import csv
import os
import statistics

CARTELLA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clima")
GRADIENTE = 0.65   # gradi ogni 100 m, verificato con prova_quota_clima.py

# nome zona: latitudine (serve solo per il coefficiente K)
ZONE = {
    "montalcino": 43.05,
    "chianti_suolo": 43.50,
    "montepulciano": 43.09,
}

SOGLIE_HI = [1500, 1800, 2100, 2400, 3000]
NOMI_HI = ["molto fresco", "fresco", "temperato", "temperato caldo", "caldo", "molto caldo"]
SOGLIE_CI = [12, 14, 18]
NOMI_CI = ["notti molto fresche", "notti fresche", "notti temperate", "notti calde"]


def coefficiente_lat(lat):
    # Stessi passi usati in ric-huglin.html; per 42-44 gradi vale 1,03 (verificato sulle fonti)
    a = abs(lat)
    if a <= 40.0:
        return 1.02
    if a <= 42.0:
        return 1.02
    if a <= 44.0:
        return 1.03
    if a <= 46.0:
        return 1.04
    if a <= 48.0:
        return 1.05
    return 1.06


def classe(valore, soglie, nomi):
    for i, s in enumerate(soglie):
        if valore <= s:
            return nomi[i]
    return nomi[-1]


def margine(valore, soglie):
    return min(abs(valore - s) for s in soglie)


def h_giorno(tmax, tmin):
    tmed = (tmax + tmin) / 2
    h = ((tmed + tmax) / 2) - 10
    return h if h > 0 else 0.0


def leggi(nome):
    percorso = os.path.join(CARTELLA, f"{nome}_giornaliero.csv")
    righe = []
    with open(percorso, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            righe.append({
                "anno": int(r["data"][0:4]),
                "mese": int(r["data"][5:7]),
                "tmax": float(r["tmax"]),
                "tmin": float(r["tmin"]),
                "pioggia": float(r["pioggia"]),
                "quota": r["quota_m"],
                "fonte": r["fonte"],
            })
    return righe


def hi_anno(ra, k, spostamento=0.0):
    # spostamento: gradi da sottrarre alle temperature (per simulare piu' quota)
    aps = [r for r in ra if 4 <= r["mese"] <= 9]
    return k * sum(h_giorno(r["tmax"] - spostamento, r["tmin"] - spostamento) for r in aps)


def calcola_zona(nome, lat):
    righe = leggi(nome)
    k = coefficiente_lat(lat)
    anni = sorted({r["anno"] for r in righe})
    risultato = {}
    for anno in anni:
        ra = [r for r in righe if r["anno"] == anno]
        sett = [r for r in ra if r["mese"] == 9]
        aot = [r for r in ra if 4 <= r["mese"] <= 10]
        risultato[anno] = {
            "HI": hi_anno(ra, k),
            "HI_piu100": hi_anno(ra, k, GRADIENTE),
            "CI": sum(r["tmin"] for r in sett) / len(sett),
            "P_apr_ott": sum(r["pioggia"] for r in aot),
            "P_set": sum(r["pioggia"] for r in sett),
        }
    return risultato, k, righe[0]["quota"], righe[0]["fonte"]


INDICI = ["HI", "CI", "P_apr_ott", "P_set"]
UNITA = {"HI": "", "CI": "°C", "P_apr_ott": "mm", "P_set": "mm"}

dati = {}
print("=" * 78)
print("INDICI CLIMATICI PER ZONA - Open-Meteo rianalisi, 1996-2025")
print("=" * 78)

for nome, lat in ZONE.items():
    ris, k, quota, fonte = calcola_zona(nome, lat)
    dati[nome] = ris
    anni = sorted(ris)
    print()
    print(f"--- {nome}: quota {quota} m, lat {lat}, K {k}, fonte {fonte} ---")
    print(f"  anni: {len(anni)} ({anni[0]}-{anni[-1]})")
    print(f"  {'indice':<11}{'media':>9}{'dev.st.':>9}{'min':>9}{'max':>9}")
    for ind in INDICI:
        v = [ris[a][ind] for a in anni]
        print(f"  {ind:<11}{statistics.mean(v):9.1f}{statistics.stdev(v):9.1f}"
              f"{min(v):9.1f}{max(v):9.1f}  {UNITA[ind]}")

    hi_m = statistics.mean(ris[a]["HI"] for a in anni)
    ci_m = statistics.mean(ris[a]["CI"] for a in anni)
    sens = statistics.mean(ris[a]["HI"] - ris[a]["HI_piu100"] for a in anni)
    print(f"  Classe HI (media): {classe(hi_m, SOGLIE_HI, NOMI_HI)}, "
          f"a {margine(hi_m, SOGLIE_HI):.0f} punti dal confine piu' vicino")
    print(f"  Classe CI (media): {classe(ci_m, SOGLIE_CI, NOMI_CI)}, "
          f"a {margine(ci_m, SOGLIE_CI):.1f} °C dal confine piu' vicino")
    print(f"  Sensibilita': ogni 100 m in piu' l'HI scende di {sens:.0f} punti "
          f"e il CI di {GRADIENTE:.2f} °C")

    for etichetta, indice, soglie, nomi in (("HI", "HI", SOGLIE_HI, NOMI_HI),
                                            ("CI", "CI", SOGLIE_CI, NOMI_CI)):
        conteggio = {}
        for a in anni:
            c = classe(ris[a][indice], soglie, nomi)
            conteggio[c] = conteggio.get(c, 0) + 1
        testo = ", ".join(f"{c} {n}" for c, n in conteggio.items())
        print(f"  Anni per classe {etichetta}: {testo}")

print()
print("=" * 78)
print("CONFRONTO TRA ZONE (anno per anno)")
print("differenza media = media di (A - B) sui 30 anni")
print("dev.st. annuale  = quanto varia da un anno all'altro la differenza A - B")
print("anni A>B         = in quanti anni su 30 A supera B")
print("=" * 78)

nomi_zone = list(ZONE)
for i in range(len(nomi_zone)):
    for j in range(i + 1, len(nomi_zone)):
        a, b = nomi_zone[i], nomi_zone[j]
        print()
        print(f"--- {a} - {b} ---")
        print(f"  {'indice':<11}{'diff.media':>11}{'dev.st.ann.':>13}{'anni A>B':>10}")
        anni = sorted(dati[a])
        for ind in INDICI:
            diff = [dati[a][y][ind] - dati[b][y][ind] for y in anni]
            maggiori = sum(1 for d in diff if d > 0)
            print(f"  {ind:<11}{statistics.mean(diff):11.1f}{statistics.stdev(diff):13.1f}"
                  f"{maggiori:7d}/{len(diff)}  {UNITA[ind]}")

uscita = os.path.join(CARTELLA, "indici_annuali.csv")
with open(uscita, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["zona", "anno"] + INDICI)
    for nome in ZONE:
        for anno in sorted(dati[nome]):
            w.writerow([nome, anno] + [round(dati[nome][anno][i], 1) for i in INDICI])
print()
print(f"Tabella anno per anno scritta in: {uscita}")