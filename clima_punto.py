#!/usr/bin/env python3
# Indici climatici di un PUNTO: HI (Huglin, 1 aprile-30 settembre) e CI (minime di settembre)
# alla quota del punto, a partire dai CSV giornalieri di una zona (clima).
#
# Metodo: le temperature giornaliere della zona (calcolate alla quota del CSV) vengono
# spostate di 0,65 °C ogni 100 m di scarto tra la quota del punto e quella del CSV,
# poi si ricalcolano gli indici anno per anno (1996-2025).
#
# Dati: Open-Meteo, temperature ERA5-Land (~10 km), rianalisi, NON stazioni.
# Limiti: gradiente costante (nessuna inversione termica, nessun effetto di versante o di
# aria fredda nelle valli); un solo punto griglia per zona.
#
# Uso da Terminale:
#   python3 clima_punto.py                      -> prova: montalcino a 150, 258 e 430 m
#   python3 clima_punto.py ZONA QUOTA [QUOTA...] -> una zona, una o piu' quote
# Uso da altri script:
#   from clima_punto import indici_punto
#   r = indici_punto("montalcino", 300)

import csv
import os
import statistics
import sys

CARTELLA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clima")
GRADIENTE = 0.0065      # gradi per metro (0,65 ogni 100 m), verificato con prova_quota_clima.py
LIMITE_SCARTO = 300     # oltre questo scarto di quota rispetto al CSV il calcolo e' rifiutato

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
    a = abs(lat)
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


_cache = {}


def carica_zona(zona):
    # Legge il CSV una sola volta: tiene solo aprile-settembre, che serve a HI e CI
    if zona in _cache:
        return _cache[zona]
    percorso = os.path.join(CARTELLA, f"{zona}_giornaliero.csv")
    if not os.path.exists(percorso):
        raise FileNotFoundError(f"Manca il file {percorso}")
    anni = {}
    quota = None
    fonte = None
    with open(percorso, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            mese = int(r["data"][5:7])
            quota = float(r["quota_m"])
            fonte = r["fonte"]
            if 4 <= mese <= 9:
                anno = int(r["data"][0:4])
                anni.setdefault(anno, []).append((mese, float(r["tmax"]), float(r["tmin"])))
    _cache[zona] = {"anni": anni, "quota": quota, "fonte": fonte}
    return _cache[zona]


def conta_classi(valori, soglie, nomi):
    # Numero di anni per classe, nell'ordine delle classi (non della frequenza)
    conteggio = {n: 0 for n in nomi}
    for v in valori:
        conteggio[classe(v, soglie, nomi)] += 1
    return {n: c for n, c in conteggio.items() if c > 0}


def indici_punto(zona, quota_punto):
    if zona not in ZONE:
        raise ValueError(f"Zona sconosciuta: {zona}. Zone disponibili: {', '.join(ZONE)}")
    dati = carica_zona(zona)
    scarto = quota_punto - dati["quota"]
    if abs(scarto) > LIMITE_SCARTO:
        raise ValueError(
            f"Quota {quota_punto:.0f} m troppo lontana dalla quota del CSV ({dati['quota']:.0f} m): "
            f"scarto {scarto:+.0f} m, oltre il limite di {LIMITE_SCARTO} m. Non calcolo.")
    spostamento = GRADIENTE * scarto      # gradi da sottrarre alle temperature
    k = coefficiente_lat(ZONE[zona])

    hi_anni = []
    ci_anni = []
    for anno in sorted(dati["anni"]):
        giorni = dati["anni"][anno]
        hi = k * sum(h_giorno(tx - spostamento, tn - spostamento) for _, tx, tn in giorni)
        minime_sett = [tn - spostamento for m, _, tn in giorni if m == 9]
        hi_anni.append(hi)
        ci_anni.append(sum(minime_sett) / len(minime_sett))

    hi_m = statistics.mean(hi_anni)
    ci_m = statistics.mean(ci_anni)
    return {
        "zona": zona,
        "quota_punto": quota_punto,
        "quota_csv": dati["quota"],
        "fonte": dati["fonte"],
        "anni": len(hi_anni),
        "K": k,
        "spostamento_C": spostamento,
        "HI_medio": hi_m,
        "HI_dev_st": statistics.stdev(hi_anni),
        "HI_min": min(hi_anni),
        "HI_max": max(hi_anni),
        "HI_classe_media": classe(hi_m, SOGLIE_HI, NOMI_HI),
        "HI_margine": margine(hi_m, SOGLIE_HI),
        "HI_anni_per_classe": conta_classi(hi_anni, SOGLIE_HI, NOMI_HI),
        "CI_medio": ci_m,
        "CI_dev_st": statistics.stdev(ci_anni),
        "CI_min": min(ci_anni),
        "CI_max": max(ci_anni),
        "CI_classe_media": classe(ci_m, SOGLIE_CI, NOMI_CI),
        "CI_margine": margine(ci_m, SOGLIE_CI),
        "CI_anni_per_classe": conta_classi(ci_anni, SOGLIE_CI, NOMI_CI),
    }


def testo_classi(conteggio, totale):
    return ", ".join(f"{n} {c}/{totale}" for n, c in conteggio.items())


def stampa(r):
    print(f"--- {r['zona']}, punto a {r['quota_punto']:.0f} m "
          f"(CSV a {r['quota_csv']:.0f} m, scarto {r['quota_punto'] - r['quota_csv']:+.0f} m, "
          f"temperature {r['spostamento_C'] * -1:+.2f} °C) ---")
    print(f"  fonte: {r['fonte']}; anni: {r['anni']}; K = {r['K']}")
    print(f"  HI: media {r['HI_medio']:.0f} (dev.st. {r['HI_dev_st']:.0f}, "
          f"min {r['HI_min']:.0f}, max {r['HI_max']:.0f})")
    print(f"      classe della media: {r['HI_classe_media']}, a {r['HI_margine']:.0f} punti dal confine")
    print(f"      anni per classe: {testo_classi(r['HI_anni_per_classe'], r['anni'])}")
    print(f"  CI: media {r['CI_medio']:.1f} °C (dev.st. {r['CI_dev_st']:.1f}, "
          f"min {r['CI_min']:.1f}, max {r['CI_max']:.1f})")
    print(f"      classe della media: {r['CI_classe_media']}, a {r['CI_margine']:.1f} °C dal confine")
    print(f"      anni per classe: {testo_classi(r['CI_anni_per_classe'], r['anni'])}")


if __name__ == "__main__":
    argomenti = sys.argv[1:]
    if not argomenti:
        richieste = [("montalcino", 150), ("montalcino", 258), ("montalcino", 430)]
    else:
        try:
            richieste = [(argomenti[0], float(q)) for q in argomenti[1:]]
        except ValueError:
            print("Uso: clima_punto.py ZONA QUOTA [QUOTA ...]   (le quote sono numeri, in metri)")
            sys.exit(1)
        if not richieste:
            print("Uso: clima_punto.py ZONA QUOTA [QUOTA ...]")
            sys.exit(1)
    for zona, quota in richieste:
        try:
            stampa(indici_punto(zona, quota))
        except (ValueError, FileNotFoundError) as errore:
            print(f"--- {zona} a {quota:.0f} m ---")
            print(f"  RIFIUTATO: {errore}")
        print()