#!/usr/bin/env python3
# leggi_legenda.py
# Legge il testo della "Legenda delle Unità Cartografiche dei suoli" (Regione Toscana, 2015)
# e scrive una tabella con calcare e pH del suolo principale di ogni unità cartografica.
# Uso: python3 leggi_legenda.py legenda.txt uc_suolo.csv
# legenda.txt si ottiene con: pdftotext -layout legenda.pdf legenda.txt
import csv
import re
import sys

RANGO_FREQ = {"molto frequenti": 4, "frequenti": 3, "poco frequenti": 2, "occasionali": 1}
CONNETTIVI = {"da", "a", "e", "ed", "ad", "in", "o"}


def gravita(parola):
    """Restituisce l'intensità di una parola (0 per 'non') oppure None."""
    p = parola.lower()
    if p == "non":
        return 0
    if p.startswith(("scars", "legger")):
        return 1
    if p.startswith("debol"):
        return 2
    if p.startswith(("mod", "medi")):
        return 3
    if p == "molto":
        return 4
    if p.startswith("fort"):
        return 5
    if p.startswith("estrem"):
        return 6
    return None


def analizza(descrizione):
    """Estrae gli estremi di calcare (0-6) e pH (-4..+4) dal testo di un suolo."""
    calcare, ph = [], []
    senza_grado = False
    in_attesa = []
    for tok in re.findall(r"[A-Za-zÀ-ÿ']+|,", descrizione):
        t = tok.lower()
        if tok == ",":
            in_attesa = []
            continue
        g = gravita(t)
        if g is not None:
            in_attesa.append(g)
            continue
        if t.startswith("calcar"):
            if in_attesa:
                calcare += in_attesa
            elif t in ("calcarei", "calcaree", "calcareo", "calcarea"):
                senza_grado = True
            in_attesa = []
        elif t.startswith("neutr"):
            ph.append(0)
            in_attesa = []
        elif t.startswith(("acid", "subacid")) or t.startswith(("alcalin", "subalcalin")):
            segno = -1 if "acid" in t[:6] else 1
            if t.startswith("sub"):
                valori = [1]
            else:
                # per il pH le scale sono più corte: debolmente 1, moderatamente 2, fortemente/molto 3
                valori = []
                for g2 in in_attesa:
                    valori.append({0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 3, 6: 4}[g2])
            ph += [segno * v for v in valori]
            in_attesa = []
        elif t not in CONNETTIVI:
            in_attesa = []
    return calcare, ph, senza_grado


def estremi(valori):
    return (min(valori), max(valori)) if valori else ("", "")


def main(percorso_txt, percorso_csv):
    righe = open(percorso_txt, encoding="utf-8").read().replace("\f", "\n").split("\n")
    unita = {}
    ordine = []
    corrente = None
    suolo = None
    pos_desc = pos_tax = None
    for r in righe:
        if not r.strip():
            continue
        if r.startswith(("Legenda delle", "Suoli", "UC ")) or r.lstrip().startswith(("Suoli  ", "UC  ")):
            continue
        # intestazione di unità cartografica: a inizio riga, senza spazi, contiene "_"
        if not r.startswith(" ") and re.fullmatch(r"\S+_\S*\s*", r):
            corrente = r.strip()
            if corrente not in unita:
                unita[corrente] = []
                ordine.append(corrente)
            suolo = None
            continue
        if corrente is None:
            continue
        m = re.match(r"^ {6,10}(\S.*?)\s+([A-Z]{2,5}\d[A-Z0-9]*)\s{2,}(molto|poco|frequenti|occasionali)\s{2,}(\S.*)$", r)
        if m:
            resto = m.group(4)
            celle = re.split(r"\s{3,}", resto)
            pos_desc = m.start(4)
            pos_tax = pos_desc + resto.find(celle[1]) if len(celle) >= 2 else len(r)
            suolo = {"nome": m.group(1).strip(), "sigla": m.group(2), "freq": m.group(3),
                     "desc": [celle[0]]}
            unita[corrente].append(suolo)
            continue
        if suolo is not None and pos_desc is not None:
            if r[:pos_desc].strip() in ("frequenti", "occasionali") and suolo["freq"] in ("molto", "poco"):
                suolo["freq"] = suolo["freq"] + " " + r[:pos_desc].strip()
            fetta = r[pos_desc:pos_tax].strip()
            if fetta:
                suolo["desc"].append(fetta)

    scrittore = csv.writer(open(percorso_csv, "w", newline="", encoding="utf-8"))
    scrittore.writerow(["cod_uc", "suolo", "sigla", "frequenza", "n_suoli", "calcare_min",
                        "calcare_max", "calcare_senza_grado", "ph_min", "ph_max", "descrizione"])
    senza_suoli, senza_calcare, senza_ph = [], [], []
    for uc in ordine:
        suoli = unita[uc]
        if not suoli:
            senza_suoli.append(uc)
            continue
        for s in suoli:
            s["freq"] = s["freq"] if s["freq"] in RANGO_FREQ else {"molto": "molto frequenti", "poco": "poco frequenti"}.get(s["freq"], s["freq"])
            s["testo"] = " ".join(s["desc"])
        massimo = max(RANGO_FREQ.get(s["freq"], 0) for s in suoli)
        principali = [s for s in suoli if RANGO_FREQ.get(s["freq"], 0) == massimo]
        calcare, ph = [], []
        senza_grado = False
        for s in principali:
            c, p, g = analizza(s["testo"])
            calcare += c
            ph += p
            senza_grado = senza_grado or g
        cmin, cmax = estremi(calcare)
        pmin, pmax = estremi(ph)
        if cmin == "" and not senza_grado:
            senza_calcare.append(uc)
        if pmin == "":
            senza_ph.append(uc)
        nomi = " + ".join(s["nome"] for s in principali)
        scrittore.writerow([uc, nomi, "+".join(s["sigla"] for s in principali),
                            principali[0]["freq"], len(suoli), cmin, cmax, 1 if (senza_grado and cmin == "") else 0, pmin, pmax,
                            " | ".join(s["testo"] for s in principali)])
    print(f"Unità cartografiche lette: {len(ordine)}")
    print(f"  senza suoli riconosciuti: {len(senza_suoli)} {senza_suoli[:10]}")
    print(f"  senza calcare riconosciuto: {len(senza_calcare)} {senza_calcare[:10]}")
    print(f"  senza pH riconosciuto: {len(senza_ph)} {senza_ph[:10]}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Uso: python3 leggi_legenda.py legenda.txt uc_suolo.csv")
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])
