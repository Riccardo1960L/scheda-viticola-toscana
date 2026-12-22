#!/usr/bin/env python3
# prova_filtro.py  (versione 2, 19/12/2026: aggiunge --dentro e --fuori)
# Prova un filtro a quattro criteri su una o più zone e dice se, dove il filtro è soddisfatto,
# i vigneti sono davvero più frequenti che nelle altre superfici agricole.
#
# Uso:
#   python3 prova_filtro.py ZONA1 [ZONA2 ...] [stabili]
#   python3 prova_filtro.py ZONA [stabili] --dentro NOME
#   python3 prova_filtro.py ZONA [stabili] --fuori NOME
# Esempi:
#   python3 prova_filtro.py montalcino chianti_suolo
#   python3 prova_filtro.py montalcino --dentro brunello
#   python3 prova_filtro.py montepulciano --dentro vino_nobile
#
# --dentro NOME  considera solo le celle DENTRO la denominazione (maschera denom_NOME.tif,
#                creata da prepara_denominazione.sh in zone/ZONA/)
# --fuori NOME   considera solo le celle FUORI dalla denominazione
# Con --dentro o --fuori conviene lanciare una zona alla volta, perché NOME vale per quella zona.
#
# Servono gli stessi raster di confronta_suolo_vigneti.py, che deve stare nella stessa cartella.
#
# IL FILTRO (fissato il 19/12/2026, soglie ricavate dagli indici di Montalcino):
#   1. acqua disponibile (awc) sotto 200
#   2. quota fra 200 e 500 m
#   3. pendenza fra 3 e 10 gradi
#   4. versante a Sud, Sud-Ovest o Ovest
# ATTENZIONE: i quattro caratteri sono stati scelti guardando i risultati di Montalcino E del
# Chianti (sono quelli che andavano nello stesso verso in entrambe le zone). Perciò il confronto
# Montalcino-Chianti NON è una prova pulita: è un controllo di coerenza. Una prova pulita si fa su
# una terza zona mai guardata prima, senza cambiare né criteri né soglie.
#
# Come si legge:
# - "indice" = % di vigneto nel gruppo diviso la % di vigneto media della zona (1,0 = media).
# - "vigneti catturati" = quota dei vigneti della zona che cade dove il filtro è soddisfatto;
#   "agricole segnalate" = quota dei terreni agricoli in quella condizione.
# - Controllo a blocchi: la zona è divisa in 16 quadrati di 6 km; si conta in quanti il vigneto
#   è più frequente dove il filtro è soddisfatto. Serve perché le celle vicine non sono
#   indipendenti: un vantaggio che c'è in quasi tutti i blocchi è più credibile.
# - Con --dentro/--fuori il confronto si fa solo fra superfici agricole della stessa area:
#   si toglie così l'effetto "dentro la denominazione c'è più vite che fuori".
#   I bordi della maschera vengono dal servizio WMS della Regione Toscana (immagine disegnata dal
#   server): vanno bene per un confronto dentro/fuori, non per misurare l'area esatta.

import os
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import confronta_suolo_vigneti as base  # noqa: E402

HA = base.HA_CELLA
NODATO = base.NODATO

CRITERI = [
    ("acqua disponibile (awc) < 200", lambda d: (d["awc"] > 0) & (d["awc"] < 200)),
    ("quota 200-500 m", lambda d: (d["quota"] >= 200) & (d["quota"] < 500)),
    ("pendenza 3-10°", lambda d: (d["pend"] >= 3) & (d["pend"] < 10)),
    ("versante S, SO, O", lambda d: (d["pend"] >= 3) & (d["esp"] >= 157.5) & (d["esp"] < 292.5)),
]


def quota_di(n_vig, n_tot):
    return n_vig / n_tot if n_tot else float("nan")


def leggi_maschera(cartella, nome_denom, forma):
    """Legge denom_NOME.tif (1 = dentro la denominazione) e la restituisce come matrice vero/falso.
    Usa gdal_translate per convertire il file in dati grezzi, così servono solo numpy e GDAL."""
    percorso = os.path.join(cartella, f"denom_{nome_denom}.tif")
    if not os.path.isfile(percorso):
        return None, f"Non trovo la maschera {percorso} (si crea con prepara_denominazione.sh)"
    with tempfile.TemporaryDirectory() as tmp:
        grezzo = os.path.join(tmp, "maschera.raw")
        r = subprocess.run(["gdal_translate", "-q", "-of", "ENVI", "-ot", "Byte", percorso, grezzo],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(grezzo):
            return None, "gdal_translate non è riuscito a leggere la maschera: " + r.stderr.strip()
        dati = np.fromfile(grezzo, dtype=np.uint8)
    righe, colonne = forma
    if dati.size != righe * colonne:
        return None, (f"La maschera ha {dati.size} celle, i raster della zona {righe * colonne}: "
                      f"le griglie sono diverse")
    return dati.reshape(righe, colonne) > 0, ""


def valuta(d, nome, stabili=False, uscita=print, maschera=None, etichetta=""):
    u07, u13, u19 = d["uso2007"], d["uso2013"], d["uso2019"]
    agricola = (u19 >= 200) & (u19 < 300)
    vigneto = u19 == 221
    if stabili:
        stabile = (u07 == 221) & (u13 == 221) & (u19 == 221)
        pop = agricola & ~(vigneto & ~stabile)
        vigneto = stabile
    else:
        pop = agricola
    pop = pop & (d["awc"] > 0) & (d["pend"] >= 0) & (d["quota"] != NODATO)
    controllo = ""
    if maschera is not None:
        vig19 = u19 == 221
        if vig19.sum():
            controllo = (f"controllo: il {100 * (vig19 & maschera).sum() / vig19.sum():.0f}% "
                         f"dei vigneti del 2019 della zona cade in quest'area")
        pop = pop & maschera
    v = vigneto & pop
    n_pop, n_vig = int(pop.sum()), int(v.sum())
    if n_vig == 0 or n_pop == 0:
        uscita(f"\nZONA {nome}: nessun vigneto o nessuna superficie agricola valida.")
        return
    p = n_vig / n_pop
    uscita("\n" + "=" * 78)
    uscita(f"ZONA {nome}: superfici agricole valide {n_pop * HA:.0f} ha; vigneti {n_vig * HA:.0f} ha ({100 * p:.1f}%)")
    if etichetta:
        uscita(f"Area esaminata: {etichetta}")
        if controllo:
            uscita(f"  ({controllo})")

    cond = [f(d) for _, f in CRITERI]
    uscita("\nCriteri presi uno per uno (celle che lo soddisfano)")
    uscita(f"  {'criterio':<34}{'ha agric.':>10}{'ha vigneto':>12}{'% vigneto':>11}{'indice':>8}")
    for (testo, _), c in zip(CRITERI, cond):
        nt, nv = int((pop & c).sum()), int((v & c).sum())
        uscita(f"  {testo:<34}{nt * HA:>10.0f}{nv * HA:>12.0f}{100 * quota_di(nv, nt):>11.1f}{quota_di(nv, nt) / p:>8.2f}")

    k = sum(c.astype(np.int8) for c in cond)
    uscita("\nNumero di criteri soddisfatti")
    uscita(f"  {'criteri':<34}{'ha agric.':>10}{'ha vigneto':>12}{'% vigneto':>11}{'indice':>8}")
    for n in range(len(CRITERI) + 1):
        m = pop & (k == n)
        nt, nv = int(m.sum()), int((v & m).sum())
        if nt:
            uscita(f"  {str(n) + ' su ' + str(len(CRITERI)):<34}{nt * HA:>10.0f}{nv * HA:>12.0f}"
                   f"{100 * quota_di(nv, nt):>11.1f}{quota_di(nv, nt) / p:>8.2f}")

    tutti = k == len(CRITERI)
    sì, no = pop & tutti, pop & ~tutti
    n_si, n_no = int(sì.sum()), int(no.sum())
    v_si, v_no = int((v & sì).sum()), int((v & no).sum())
    uscita("\nFiltro completo (tutti e quattro i criteri)")
    uscita(f"  {'gruppo':<34}{'ha agric.':>10}{'ha vigneto':>12}{'% vigneto':>11}{'indice':>8}")
    for testo, nt, nv in (("soddisfatto", n_si, v_si), ("non soddisfatto", n_no, v_no)):
        if nt:
            uscita(f"  {testo:<34}{nt * HA:>10.0f}{nv * HA:>12.0f}{100 * nv / nt:>11.1f}{nv / nt / p:>8.2f}")
    if n_si and n_no:
        scarto = 100 * (quota_di(v_si, n_si) - quota_di(v_no, n_no))
        uscita(f"  scarto: {scarto:+.1f} punti percentuali")
        uscita(f"  vigneti catturati: {100 * v_si / n_vig:.0f}%   agricole segnalate: {100 * n_si / n_pop:.0f}%")

    # controllo a blocchi: 4 x 4 quadrati
    righe, colonne = pop.shape
    vinti = totali = 0
    for i in range(4):
        for j in range(4):
            s = (slice(i * righe // 4, (i + 1) * righe // 4), slice(j * colonne // 4, (j + 1) * colonne // 4))
            a_si, a_no = int(sì[s].sum()), int(no[s].sum())
            if a_si * HA < 30 or a_no * HA < 30:
                continue
            totali += 1
            if (v[s] & sì[s]).sum() / a_si > (v[s] & no[s]).sum() / a_no:
                vinti += 1
    uscita(f"\nControllo a blocchi: il vigneto è più frequente dove il filtro è soddisfatto in "
           f"{vinti} blocchi su {totali} (blocchi con almeno 30 ha in entrambi i gruppi)")


def main():
    argomenti = sys.argv[1:]
    stabili = False
    dentro = fuori = None
    zone = []
    i = 0
    while i < len(argomenti):
        a = argomenti[i]
        if a == "stabili":
            stabili = True
        elif a in ("--dentro", "--fuori"):
            if i + 1 >= len(argomenti):
                print(f"Dopo {a} serve il nome della denominazione (per esempio: {a} brunello)")
                sys.exit(1)
            if a == "--dentro":
                dentro = argomenti[i + 1]
            else:
                fuori = argomenti[i + 1]
            i += 1
        else:
            zone.append(a)
        i += 1
    if not zone:
        print("Uso: python3 prova_filtro.py ZONA1 [ZONA2 ...] [stabili] [--dentro NOME | --fuori NOME]")
        sys.exit(1)
    if dentro and fuori:
        print("Usare --dentro oppure --fuori, non tutti e due.")
        sys.exit(1)

    print("FILTRO: " + "; ".join(t for t, _ in CRITERI))
    print("Vigneti: " + ("presenti nel 2007, 2013 e 2019" if stabili else "del 2019"))
    if dentro:
        print(f"Area: solo DENTRO la denominazione '{dentro}'")
    if fuori:
        print(f"Area: solo FUORI dalla denominazione '{fuori}'")

    for nome in zone:
        cartella = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone", nome)
        if not os.path.isdir(cartella):
            print(f"\nNon trovo la cartella {cartella}")
            continue
        d = base.carica(cartella)
        maschera, etichetta = None, ""
        scelta = dentro or fuori
        if scelta:
            m, errore = leggi_maschera(cartella, scelta, d["awc"].shape)
            if m is None:
                print(f"\nZONA {nome}: {errore}")
                continue
            if dentro:
                maschera, etichetta = m, f"dentro la denominazione {dentro}"
            else:
                maschera, etichetta = ~m, f"fuori dalla denominazione {fuori}"
        valuta(d, nome, stabili=stabili, maschera=maschera, etichetta=etichetta)


if __name__ == "__main__":
    main()
