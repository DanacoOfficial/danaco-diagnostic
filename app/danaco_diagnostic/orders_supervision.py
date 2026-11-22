# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Nadzór Centrum zleceń: alarmy z odczytu stanu silnika zespołu (budżet 80 %/100 %, brak postępu, sprawy czekające na Danaco Official).

Moduł niczego nie egzekwuje i nie podejmuje decyzji o zespole (budżety, tury i warunki stopu pilnuje zespół agentów); co 5 sekund sprawdza odciski plików stanu
(czas modyfikacji i rozmiar) i dopiero przy zmianie liczy alarmy. Wynik trafia do pliku monitora aplikacji `data/checks/orders.json` (format wersji 1 z `kontrole_zewnetrzne`),
z którego istniejący tor alarmów robi alarm krytyczny/ostrzeżenie, e-mail i push. Plik jest odświeżany co najmniej co 30 s, żeby nie wygasł (`waznosc_s`).
"""

import os
import time
from pathlib import Path
from typing import Any

from . import external_checks as kontrole_zewnetrzne, orders

PROG_BUDZETU = 0.8
BRAK_POSTEPU_S = 600
ODSWIEZANIE_PLIKU_S = 30
WAZNOSC_S = 180
MAKS_KONTROLI = 40
NAZWA_PLIKU = "orders.json"


def odcisk(cache: Path) -> tuple[Any, ...]:
    """Odcisk plików, od których zależą alarmy: agent.json i przebieg.jsonl agentów, eksporty zleceń i spraw."""
    wynik: list[Any] = []
    for konto in orders.KONTA:
        try:
            for sesja in os.scandir(orders.katalog_agentow(cache, konto)):
                if not sesja.is_dir() or sesja.name == "profil-cli":
                    continue
                for nr in os.scandir(sesja.path):
                    for nazwa in ("agent.json", "przebieg.jsonl"):
                        try:
                            info = os.stat(os.path.join(nr.path, nazwa))
                        except OSError:
                            continue
                        wynik.append((nr.path, nazwa, info.st_mtime_ns, info.st_size))
        except OSError:
            continue
    for podkatalog in ("work-orders", "work-decisions"):
        try:
            for plik in os.scandir(cache / "system" / podkatalog):
                info = plik.stat()
                wynik.append((plik.path, info.st_mtime_ns, info.st_size))
        except OSError:
            continue
    return tuple(sorted(wynik, key=str))


def kontrole(dane: dict[str, Any], teraz: float) -> list[dict[str, Any]]:
    """Alarmy z widoku `orders.lista`: 80 % i 100 % budżetu agenta, brak postępu pracującego agenta, otwarte sprawy; bez problemów jedna kontrola „ok”."""
    od = orders.teraz_iso(teraz)
    wynik: list[dict[str, Any]] = []
    for a in dane.get("agenci", []):
        if a["stan"] in orders.STANY_KONCOWE and a["stan"] != "blad":
            continue
        if a["budzet_usd"]:
            udzial = a["koszt_usd"] / a["budzet_usd"]
            if udzial >= PROG_BUDZETU and a["stan"] in orders.STANY_PRACY:
                wynik.append({"klucz": f"orders-budget-{a['konto']}-{a['sesja'][:8]}-{a['nr']}", "nazwa": f"Budżet agenta {a['nr']} ({a['typ']})", "stan": "blad" if udzial >= 1 else "uwaga",
                              "tekst": f"Agent {a['nr']} ({a['typ']}, sesja {a['sesja'][:8]}) zużył {udzial * 100:.0f} % budżetu: {a['koszt_usd']:.2f} z {a['budzet_usd']:.2f} USD.",
                              "rada": "Silnik zatrzyma agenta przy 100 % budżetu; w Centrum zleceń można go zatrzymać wcześniej.", "od": od})
        zmiana = orders.sekundy(a["ostatnia_aktywnosc"])
        if a["stan"] in orders.STANY_PRACY and zmiana is not None and teraz - zmiana > BRAK_POSTEPU_S:
            wynik.append({"klucz": f"orders-stall-{a['konto']}-{a['sesja'][:8]}-{a['nr']}", "nazwa": f"Brak postępu agenta {a['nr']}", "stan": "uwaga",
                          "tekst": f"Agent {a['nr']} ({a['typ']}, sesja {a['sesja'][:8]}) pracuje, ale od {int((teraz - zmiana) // 60)} min nie zapisał żadnego kroku.",
                          "rada": "Sprawdź przebieg w Centrum zleceń; w razie potrzeby wyślij wiadomość albo zatrzymaj agenta.", "od": od})
    otwarte = [s for s in dane.get("sprawy", []) if s["otwarta"]]
    for s in otwarte[:10]:
        wynik.append({"klucz": "orders-decision-" + "".join(c if c.isalnum() else "-" for c in s["id"].lower())[:40], "nazwa": "Sprawa czeka na Danaco Official", "stan": "uwaga",
                      "tekst": f"{s['tytul']} (sesja {str(s['sesja'] or '—')[:8]}).", "rada": "Rozstrzygnięcie wpisuje Danaco Official w oknie sesji (/nadzor-decyzje); panel w wersji 1 tylko pokazuje sprawę.", "od": od})
    if not wynik:
        wynik.append({"klucz": "orders", "nazwa": "Centrum zleceń", "stan": "ok", "tekst": "Budżety poniżej 80 %, agenci robią postępy, nic nie czeka na rozstrzygnięcie.", "rada": None, "od": od})
    return wynik[:MAKS_KONTROLI]


class Nadzor:
    """Jeden przebieg nadzoru: wołany co 5 s przez wątek usługi; liczy tylko przy zmianie odcisku lub po `ODSWIEZANIE_PLIKU_S`."""

    def __init__(self, cache: Path, katalog_danych: Path) -> None:
        self.cache = cache
        self.plik = katalog_danych / "checks" / NAZWA_PLIKU
        self.odcisk: tuple[Any, ...] | None = None
        self.zapisano = 0.0
        self.ostatnie: dict[str, Any] | None = None

    def krok(self, teraz: float | None = None) -> bool:
        """Zwraca prawdę, gdy zapisał plik kontroli."""
        teraz = time.time() if teraz is None else teraz
        if not orders.dostepne(self.cache):
            return False
        nowy = odcisk(self.cache)
        if nowy == self.odcisk and teraz - self.zapisano < ODSWIEZANIE_PLIKU_S:
            return False
        self.odcisk = nowy
        dane = orders.lista(self.cache, None, teraz)
        orders.zapisz_json_atomowo(self.plik, kontrole_zewnetrzne.jako_plik("orders", "Centrum zleceń", orders.teraz_iso(teraz), WAZNOSC_S, kontrole(dane, teraz)))
        self.zapisano = teraz
        self.ostatnie = dane
        return True
