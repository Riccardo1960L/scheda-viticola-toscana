#!/usr/bin/env python3
# confronta_suolo_vigneti.py
# Confronta i vigneti con le altre superfici agricole di una zona, carattere per carattere
# (suolo, calcare, pH, quota, pendenza, esposizione), usando i raster a 10 m già preparati.
# Uso:      python3 confronta_suolo_vigneti.py NOME [stabili]
# Esempio:  python3 confronta_suolo_vigneti.py montalcino
#
# Servono, in zone/NOME: uso_2007.tif, uso_2013.tif, uso_2019.tif (prepara_usosuolo.sh),
# i suolo_*.tif (prepara_suolo.sh), dem_30m.tif, slope_s30.tif, aspect_s30.tif (prepara_zona2.sh).
#
# Come si legge:
# - "Vigneto" = celle con codice 221 nel 2019. Con l'opzione "stabili": solo i vigneti presenti
#   nel 2007, nel 2013 e nel 2019; in quel caso i vigneti impiantati dopo il 2007 non vengono
#   contati fra le "altre superfici agricole".
# - Il confronto è fra i vigneti e le altre superfici agricole (codici 2xx), NON con il bosco
#   o l'abitato: così non si scambia per vocazione la differenza fra terreni coltivati e no.
# - "% vigneto" = quota di vigneto dentro la classe; "indice" = % vigneto della classe diviso
#   la % vigneto media: 1,0 = nella media, 2,0 = il doppio della media.
# - "variazione spiegata" (eta quadro) = quanto della distribuzione dei vigneti il carattere
#   riesce a descrivere, da 0 a 1. Serve solo a ordinare i caratteri, non è una prova.
# Questi numeri dicono DOVE si trova la vite oggi, non dove cresce meglio: pesano anche
# la storia, i disciplinari, il valore dei terreni e le scelte dei produttori.

import csv
import os
import sys

import numpy as np

NODATO = -9999
HA_CELLA = 0.01  # una cella da 10 m = 0,01 ettari
ETICHETTA_PICCOLA = 100  # ettari agricoli sotto i quali la classe è segnata con *

SUOLO = ["lcc", "profond", "drenag", "ciottoli", "rocciosita", "fertilita_", "erosione",
         "interf_cli", "deficit", "sab", "arg", "awc", "calc_max", "ph_max"]


def leggi(percorso):
    from osgeo import gdal
    gdal.UseExceptions()
    ds = gdal.Open(percorso)
    matrice = ds.GetRasterBand(1).ReadAsArray()
    ds = None
    return matrice


def carica(cartella):
    dati = {}
    for anno in ("2007", "2013", "2019"):
        dati["uso" + anno] = leggi(os.path.join(cartella, f"uso_{anno}.tif"))
    forma = dati["uso2019"].shape
    for nome in SUOLO:
        dati[nome] = leggi(os.path.join(cartella, f"suolo_{nome}.tif"))
    dati["pend"] = leggi(os.path.join(cartella, "slope_s30.tif"))
    dati["esp"] = leggi(os.path.join(cartella, "aspect_s30.tif"))
    dem = leggi(os.path.join(cartella, "dem_30m.tif"))
    fy, fx = forma[0] // dem.shape[0], forma[1] // dem.shape[1]
    if fy * dem.shape[0] != forma[0] or fx * dem.shape[1] != forma[1]:
        raise SystemExit("Il DEM a 30 m non si sovrappone esattamente alla griglia a 10 m.")
    dati["quota"] = np.repeat(np.repeat(dem, fy, axis=0), fx, axis=1)
    for nome, m in dati.items():
        if m.shape != forma:
            raise SystemExit(f"Il raster {nome} ha una forma diversa dagli altri: {m.shape} contro {forma}")
    return dati


def a_classi(valori, etichette):
    """Classi con valori esatti: etichette è un dizionario valore -> testo."""
    idx = np.full(valori.shape, -1, dtype=np.int16)
    testi = []
    for i, (val, testo) in enumerate(sorted(etichette.items())):
        idx[valori == val] = i
        testi.append(testo)
    return idx, testi


def a_soglie(valori, tagli, testi, validi):
    idx = np.digitize(valori, tagli).astype(np.int16)
    idx[~validi] = -1
    return idx, testi


def a_esposizione(pend, esp):
    testi = ["N", "NE", "E", "SE", "S", "SO", "O", "NO", "pianeggiante (pend. < 3°)"]
    idx = np.full(pend.shape, -1, dtype=np.int16)
    valido = pend >= 0
    piano = valido & ((pend < 3) | (esp < 0))
    idx[valido] = 8
    versante = valido & ~piano
    idx[versante] = (((esp[versante] + 22.5) % 360) // 45).astype(np.int16)
    return idx, testi


def definisci(d):
    nc = "non classificato"
    var = []
    var.append(("Quota", *a_soglie(d["quota"], [100, 200, 300, 400, 500],
                ["< 100 m", "100-200 m", "200-300 m", "300-400 m", "400-500 m", ">= 500 m"],
                d["quota"] != NODATO)))
    var.append(("Pendenza", *a_soglie(d["pend"], [3, 6, 10, 15, 20],
                ["< 3°", "3-6°", "6-10°", "10-15°", "15-20°", ">= 20°"], d["pend"] >= 0)))
    var.append(("Esposizione", *a_esposizione(d["pend"], d["esp"])))
    var.append(("Drenaggio", *a_classi(d["drenag"], {
        0: nc, 1: "ben drenato", 2: "talvolta eccess. o moder. ben drenato",
        3: "piuttosto mal drenato", 4: "eccess. drenato o mal drenato", 5: "molto mal drenato"})))
    var.append(("Profondità utile", *a_classi(d["profond"], {
        0: nc, 1: "> 100 cm", 2: "75-100 cm", 3: "50-75 cm", 4: "25-50 cm", 7: "10-25 cm", 8: "< 10 cm"})))
    var.append(("Ciottoli superficiali", *a_classi(d["ciottoli"], {
        0: nc, 1: "< 1%", 2: "1-5%", 3: "5-15%", 4: "15-35%", 6: "35-70%", 7: "> 70%"})))
    var.append(("Rocciosità", *a_classi(d["rocciosita"], {
        0: nc, 1: "assente", 3: "< 2%", 4: "2-4%", 6: "4-10%", 7: "10-25%", 8: "> 25%"})))
    var.append(("Fertilità chimica", *a_classi(d["fertilita_"], {
        0: nc, 1: "buona", 2: "parzialmente buona", 3: "moderata", 4: "bassa"})))
    var.append(("Classe di capacità d'uso", *a_classi(d["lcc"], {
        0: nc, 1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"})))
    var.append(("Erosione potenziale", *a_classi(d["erosione"], {
        0: nc, 1: "0-5 t/ha", 2: "5-10 t/ha", 3: "10-20 t/ha", 4: "20-50 t/ha", 6: "50-150 t/ha", 7: "> 150 t/ha"})))
    var.append(("Interferenza climatica per quota", *a_classi(d["interf_cli"], {
        0: nc, 1: "assente", 2: "molto lieve", 3: "lieve", 4: "moderata", 6: "forte", 7: "molto forte"})))
    var.append(("Deficit idrico", *a_classi(d["deficit"], {
        0: nc, 1: "assente o lieve", 2: "moderato", 3: "forte", 4: "molto forte"})))
    var.append(("Argilla", *a_soglie(d["arg"], [20, 30, 40], ["< 20%", "20-30%", "30-40%", ">= 40%"], d["arg"] > 0)))
    var.append(("Sabbia", *a_soglie(d["sab"], [20, 35, 50], ["< 20%", "20-35%", "35-50%", ">= 50%"], d["sab"] > 0)))
    var.append(("Acqua disponibile (awc)", *a_soglie(d["awc"], [100, 150, 200],
                ["< 100", "100-150", "150-200", ">= 200"], d["awc"] > 0)))
    var.append(("Calcare, limite superiore (legenda)", *a_classi(d["calc_max"], {
        0: "non calcareo", 1: "scarsamente", 2: "debolmente", 3: "moderatamente",
        4: "molto", 5: "fortemente", 6: "estremamente"})))
    var.append(("pH, limite superiore (legenda)", *a_classi(d["ph_max"], {
        -3: "fortemente acido", -2: "moderatamente acido", -1: "debolmente acido", 0: "neutro",
        1: "debolmente alcalino", 2: "moderatamente alcalino", 3: "fortemente alcalino"})))
    return var


def analizza(d, stabili=False, percorso_csv=None, uscita=print):
    u07, u13, u19 = d["uso2007"], d["uso2013"], d["uso2019"]
    agricola = (u19 >= 200) & (u19 < 300)
    vigneto = u19 == 221
    if stabili:
        stabile = (u07 == 221) & (u13 == 221) & (u19 == 221)
        popolazione = agricola & ~(vigneto & ~stabile)
        vigneto = stabile
        titolo = "vigneti presenti nel 2007, 2013 e 2019"
    else:
        popolazione = agricola
        titolo = "vigneti del 2019"
    n_pop = int(popolazione.sum())
    n_vig = int((vigneto & popolazione).sum())
    if n_vig == 0 or n_pop == 0:
        raise SystemExit("Nessuna cella di vigneto o di superficie agricola: controlla i raster.")
    uscita(f"\nCONFRONTO: {titolo} contro le altre superfici agricole")
    uscita(f"Superfici agricole considerate: {n_pop * HA_CELLA:.0f} ha; vigneti: {n_vig * HA_CELLA:.0f} ha "
           f"({100 * n_vig / n_pop:.1f}%)")

    righe = []
    ordinamento = []
    for nome, idx, testi in definisci(d):
        valido = popolazione & (idx >= 0)
        i = idx[valido].astype(np.int64)
        v = vigneto[valido]
        k = len(testi)
        n_tot = np.bincount(i, minlength=k)
        n_v = np.bincount(i[v], minlength=k)
        totale = n_tot.sum()
        if totale == 0 or n_v.sum() == 0:
            uscita(f"\n== {nome}: nessun dato utile ==")
            continue
        p = n_v.sum() / totale
        uscita(f"\n== {nome} (celle valide: {100 * totale / n_pop:.0f}% delle agricole) ==")
        uscita(f"  {'classe':<40}{'ha agric.':>10}{'ha vigneto':>12}{'% vigneto':>11}{'indice':>8}")
        eta_num = 0.0
        for j in range(k):
            if n_tot[j] == 0:
                continue
            quota = n_v[j] / n_tot[j]
            eta_num += n_tot[j] * (quota - p) ** 2
            segno = " *" if n_tot[j] * HA_CELLA < ETICHETTA_PICCOLA else ""
            uscita(f"  {testi[j]:<40}{n_tot[j] * HA_CELLA:>10.0f}{n_v[j] * HA_CELLA:>12.0f}"
                   f"{100 * quota:>11.1f}{quota / p:>8.2f}{segno}")
            righe.append([nome, testi[j], round(n_tot[j] * HA_CELLA, 1), round(n_v[j] * HA_CELLA, 1),
                          round(100 * quota, 2), round(quota / p, 3)])
        eta2 = eta_num / (totale * p * (1 - p)) if 0 < p < 1 else 0.0
        ordinamento.append((eta2, nome))

    # Regola usata nelle prove precedenti: quota 250-450 m, versante S/SE/SO, pendenza >= 5°
    q, pend, esp = d["quota"], d["pend"], d["esp"]
    validi = popolazione & (q != NODATO) & (pend >= 0)
    favorevole = (q >= 250) & (q < 450) & (pend >= 5) & (esp >= 112.5) & (esp < 247.5)
    uscita("\n== Regola precedente (quota 250-450 m, versante S/SE/SO, pendenza >= 5°) ==")
    uscita(f"  {'giudizio':<40}{'ha agric.':>10}{'ha vigneto':>12}{'% vigneto':>11}{'indice':>8}")
    p_tot = (vigneto & validi).sum() / validi.sum()
    for testo, maschera in (("favorevole", validi & favorevole), ("tutti gli altri", validi & ~favorevole)):
        nt = int(maschera.sum())
        nv = int((maschera & vigneto).sum())
        if nt:
            uscita(f"  {testo:<40}{nt * HA_CELLA:>10.0f}{nv * HA_CELLA:>12.0f}{100 * nv / nt:>11.1f}{nv / nt / p_tot:>8.2f}")
            righe.append(["Regola precedente", testo, round(nt * HA_CELLA, 1), round(nv * HA_CELLA, 1),
                          round(100 * nv / nt, 2), round(nv / nt / p_tot, 3)])

    uscita("\n== Quali caratteri descrivono meglio dove sono i vigneti (variazione spiegata, 0-1) ==")
    for eta2, nome in sorted(ordinamento, reverse=True):
        uscita(f"  {eta2:5.3f}  {nome}")
    uscita("\nSe due caratteri hanno valori simili spesso descrivono la stessa cosa (per esempio quota e "
           "interferenza climatica per quota).")

    if percorso_csv:
        with open(percorso_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["carattere", "classe", "ha_agricoli", "ha_vigneto", "perc_vigneto", "indice"])
            w.writerows(righe)
        uscita(f"\nTabella salvata in {percorso_csv}")


def main():
    argomenti = [a for a in sys.argv[1:] if a != "stabili"]
    stabili = "stabili" in sys.argv[1:]
    if len(argomenti) != 1:
        print("Uso: python3 confronta_suolo_vigneti.py NOME [stabili]")
        sys.exit(1)
    nome = argomenti[0]
    cartella = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone", nome)
    if not os.path.isdir(cartella):
        print(f"Non trovo la cartella {cartella}")
        sys.exit(1)
    dati = carica(cartella)
    suffisso = "_stabili" if stabili else ""
    analizza(dati, stabili=stabili,
             percorso_csv=os.path.join(cartella, f"confronto_suolo_vigneti{suffisso}.csv"))


if __name__ == "__main__":
    main()
