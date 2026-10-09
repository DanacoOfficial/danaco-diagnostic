#!/usr/bin/env python3
"""Nakłada odstępstwa asystenta (`nakladka.json`) na wynik generatora profili (`baza/asystent-kod.*`).

Wynik: `ustawienia.json` (plik `--settings`) i `zmienne.txt` (zmienne procesu CLI). Format nakładki jak w Nexusie
(`ustaw`, `usun`, `deny_dodaj`, `zmienne_ustaw`, `zmienne_usun`, `uzasadnienia`); każde odstępstwo ma uzasadnienie.
"""

import json
from pathlib import Path

TU = Path(__file__).resolve().parent


def nalozyc(baza: dict, nakladka: dict) -> dict:
    wynik = json.loads(json.dumps(baza))
    wynik.update(nakladka.get("ustaw", {}))
    for sciezka in nakladka.get("usun", []):
        czesci = sciezka.split(".")
        wezel = wynik
        for czesc in czesci[:-1]:
            wezel = wezel.get(czesc, {})
        wezel.pop(czesci[-1], None)
    deny = wynik.setdefault("permissions", {}).setdefault("deny", [])
    deny += [regula for regula in nakladka.get("deny_dodaj", []) if regula not in deny]
    if not deny:
        wynik["permissions"].pop("deny")
    return wynik


def zmienne(baza: list[str], nakladka: dict) -> list[str]:
    zostaja = [w for w in baza if w.strip() and w.split("=", 1)[0] not in nakladka.get("zmienne_usun", [])]
    ustawiane = nakladka.get("zmienne_ustaw", {})
    return [w for w in zostaja if w.split("=", 1)[0] not in ustawiane] + [f"{k}={v}" for k, v in ustawiane.items()]


def main() -> None:
    nakladka = json.loads((TU / "nakladka.json").read_text(encoding="utf-8"))
    baza = json.loads((TU / "baza" / "asystent-kod.settings.json").read_text(encoding="utf-8"))
    (TU / "ustawienia.json").write_text(json.dumps(nalozyc(baza, nakladka), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    wiersze = zmienne((TU / "baza" / "asystent-kod.zmienne.txt").read_text(encoding="utf-8").splitlines(), nakladka)
    (TU / "zmienne.txt").write_text("\n".join(wiersze) + "\n", encoding="utf-8")
    print(f"asystent: nałożono {len(nakladka.get('uzasadnienia', {}))} odstępstw")


if __name__ == "__main__":
    main()
