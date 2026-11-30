# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pakiety pracy dla agentów konfigurujących serwery: dla każdego serwera i miejsca różnice między obecną wartością
a zaleceniem z wykazu konfiguracji Code CLI.

Użycie: python3 -I buduj-pakiety.py <wykaz.json> <katalog-wyjsciowy>
Wynik: `pakiet-<serwer>.tsv` (jeden wiersz na różnicę) i `pakiety-podsumowanie.json` (liczby dla dokumentu podziału pracy).
"""
import csv
import json
import sys
from pathlib import Path

KATALOG = Path(__file__).resolve().parent
SERWERY = ("danaco-server", "danaco-nexus")
RODZAJE_Z_WARTOSCIA = ("zmienna", "ustawienie", "flaga")
BEZ_WARTOSCI = ("", "brak", "(nie ustawiać)", "—", "-")
POLA = ("serwer", "miejsce", "rodzaj_miejsca", "czynnosc", "rodzaj", "nazwa", "obecnie", "docelowo", "decyzja", "warstwa", "uzasadnienie")


def jako_tekst(wartosc) -> str:
    if wartosc is None:
        return ""
    if isinstance(wartosc, bool):
        return "true" if wartosc else "false"
    if isinstance(wartosc, (dict, list)):
        return json.dumps(wartosc, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return str(wartosc)


PRAWDA = ("true", "tak", "1", "obecna", "włączona")


def normalizuj(tekst: str) -> str:
    """Porównanie wartości niezależne od zapisu JSON, wielkości liter i zapisu flag bez wartości (`tak` = obecna)."""
    goly = tekst.strip()
    if goly.lower() in PRAWDA:
        return "true"
    if goly in ("[]", '""'):
        return ""
    try:
        return jako_tekst(json.loads(goly))
    except (ValueError, TypeError):
        return goly.lower() if goly.lower() == "false" else goly


def opisowa(wartosc: str) -> bool:
    """Zalecenie opisowe zależne od miejsca (np. `wg miejsca (...)`, `tak (miejsca pełne); brak (Hub)`): agent rozstrzyga sam."""
    return wartosc.startswith("wg ") or " (" in wartosc or ";" in wartosc


def docelowo(zalecenie: dict, wlasciciela: bool) -> str | None:
    """Wartość docelowa w miejscu albo None, gdy pozycja ma zostać nieustawiona."""
    if zalecenie["decyzja"] not in ("ustawic", "do_decyzji"):
        return None
    wartosc, aplikacji = zalecenie["wartosc"], zalecenie["wartosc_aplikacji"]
    if wlasciciela:
        return None if wartosc in BEZ_WARTOSCI else wartosc
    if aplikacji == "(nie ustawiać)":
        return None
    if aplikacji not in BEZ_WARTOSCI:
        return aplikacji
    return None if wartosc in BEZ_WARTOSCI else wartosc


def main() -> None:
    wykaz = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    cel = Path(sys.argv[2])
    cel.mkdir(parents=True, exist_ok=True)
    stany = {s: json.loads((KATALOG / f"stan-{s}.json").read_text(encoding="utf-8")) for s in SERWERY}
    podsumowanie: dict = {}
    for serwer in SERWERY:
        wiersze = []
        miejsca = sorted(stany[serwer]["miejsca"])
        for p in wykaz["pozycje"]:
            z = p.get("zalecenie")
            if p["rodzaj"] not in RODZAJE_Z_WARTOSCIA or not z:
                continue
            obecne = p.get("obecnie", {}).get(serwer, {})
            for miejsce in miejsca:
                wlasciciela = miejsce.startswith("wlasciciel/")
                teraz = obecne.get(miejsce)
                if not wlasciciela and "polityka_zarzadzana" in obecne:
                    # Miejsca aplikacji widzą politykę zarządzaną serwera, a ona ma pierwszeństwo przed ustawieniami miejsca.
                    teraz = obecne["polityka_zarzadzana"]
                teraz_tekst = None if teraz is None else jako_tekst(teraz)
                cel_wartosc = docelowo(z, wlasciciela)
                if cel_wartosc is None and teraz_tekst is None:
                    continue
                if cel_wartosc is not None and teraz_tekst is not None and normalizuj(cel_wartosc) == normalizuj(teraz_tekst):
                    continue
                if z["decyzja"] == "do_decyzji":
                    czynnosc = "decyzja_wlasciciela"
                elif cel_wartosc is not None and opisowa(cel_wartosc):
                    czynnosc = "wg_miejsca"
                elif cel_wartosc is None and z["decyzja"] == "zabronione":
                    czynnosc = "usunac"
                elif cel_wartosc is None:
                    czynnosc = "przejrzec"  # dziś ustawione, zalecenie nie przewiduje: sprawdzić, czy to celowe
                elif teraz_tekst is None:
                    czynnosc = "ustawic"
                else:
                    czynnosc = "zmienic"
                wiersze.append({
                    "serwer": serwer, "miejsce": miejsce, "rodzaj_miejsca": "wlasciciel" if wlasciciela else "aplikacja",
                    "czynnosc": czynnosc, "rodzaj": p["rodzaj"], "nazwa": p["nazwa"], "obecnie": teraz_tekst or "",
                    "docelowo": cel_wartosc or "", "decyzja": z["decyzja"], "warstwa": z["warstwa"], "uzasadnienie": z["uzasadnienie"],
                })
            polityka = p.get("obecnie", {}).get(serwer, {}).get("polityka_zarzadzana")
            if polityka is not None and z["decyzja"] == "zabronione":
                wiersze.append({"serwer": serwer, "miejsce": "polityka_zarzadzana", "rodzaj_miejsca": "polityka", "czynnosc": "usunac",
                                "rodzaj": p["rodzaj"], "nazwa": p["nazwa"], "obecnie": jako_tekst(polityka), "docelowo": "",
                                "decyzja": z["decyzja"], "warstwa": z["warstwa"], "uzasadnienie": z["uzasadnienie"]})
        with (cel / f"pakiet-{serwer}.tsv").open("w", encoding="utf-8", newline="") as plik:
            zapis = csv.DictWriter(plik, fieldnames=POLA, delimiter="\t", lineterminator="\n")
            zapis.writeheader()
            for w in wiersze:
                zapis.writerow({k: str(v).replace("\t", " ").replace("\n", " ") for k, v in w.items()})
        liczby: dict = {}
        for w in wiersze:
            liczby.setdefault(w["czynnosc"], 0)
            liczby[w["czynnosc"]] += 1
        unikalne = sorted({(w["czynnosc"], w["rodzaj"], w["nazwa"]) for w in wiersze})
        podsumowanie[serwer] = {"miejsc": len(miejsca), "wierszy": len(wiersze), "czynnosci": liczby,
                                "pozycji_unikalnych": len(unikalne)}
        print(serwer, podsumowanie[serwer])
    (cel / "pakiety-podsumowanie.json").write_text(json.dumps(podsumowanie, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
