# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Opróżnianie kosza, sesje i dzienniki kopii oraz wstrzymanie pakietów i historia instalacji w prawdziwej przeglądarce.

Odpowiedzi odczytów serwera próbnego (starsze sesje kopii, dziennik sesji, historia apt) powstają tu z prawdziwego kodu usługi,
na mocku agenta Veeam i na prawdziwych plikach dziennika apt w katalogu tymczasowym, i trafiają do pliku obok stanu.
"""

import gzip
import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import updates, backups
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.page import wygeneruj

from .base import ustawienia_probne
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "trash-backups-updates.cjs"
PLIK_DANYCH = "kopie-aktualizacje.json"
LICZBA_SESJI = 60
NUMER_NIEUDANEJ = 0
NUMER_UDANEJ = 1
NUMER_Z_OSTRZEZENIEM = 3
LICZBA_WIERSZY_INFORMACJI = 420
LICZBA_WPISOW_HISTORII = 70
KOMENDY_HISTORII = ("apt-get install -y -q jq", "apt-get remove -y mkvtoolnix", "apt-get purge -y -q sl", "apt-get upgrade -y")


def identyfikator_sesji(numer: int) -> str:
    return f"{numer:08x}-b5d7-4b6c-a88a-f50f3e5e66c4"


def tabela_sesji() -> str:
    wiersze = ["Job name  Type  ID  State  Created at  Started at  Finished at"]
    poczatek = datetime(2026, 10, 9, 22, 0)
    for numer in range(LICZBA_SESJI):
        start = poczatek - timedelta(hours=6 * numer)
        stan = "Failed" if numer == NUMER_NIEUDANEJ else ("Warning" if numer == NUMER_Z_OSTRZEZENIEM else "Success")
        czas = start.strftime("%Y-%m-%d %H:%M")
        koniec = (start + timedelta(minutes=40)).strftime("%Y-%m-%d %H:%M")
        wiersze.append(f"vspc-danaco-nexus-14d_retention  Backup  {{{identyfikator_sesji(numer)}}}  {stan}  {czas}  {czas}  {koniec}")
    return "\n".join(wiersze) + f"\nTotal amount: {LICZBA_SESJI}\n"


def dziennik_sesji(numer: int) -> str:
    if numer == NUMER_NIEUDANEJ:
        informacje = [f"2026-10-09 22:{n % 60:02d}:00 UTC [info] Backing up md5 {n} GB at 29.4 MB/s" for n in range(LICZBA_WIERSZY_INFORMACJI)]
        return "\n".join([*informacje, "2026-10-09 22:20:00 UTC [warning] Slow disk response", "2026-10-09 22:21:16 UTC [error] Failed to perform backup",
                          "2026-10-09 22:21:16 UTC [error] Snapshot overflow", "2026-10-09 22:21:16 UTC [error] Processing finished with errors"]) + "\n"
    if numer == NUMER_Z_OSTRZEZENIEM:
        return "2026-10-09 04:00:01 UTC [info] Backup started\n2026-10-09 04:10:00 UTC [warning] Skipped locked file /var/lib/x\n2026-10-09 04:30:00 UTC [info] Backup finished\n"
    return "2026-10-09 16:00:01 UTC [info] Backup started\n2026-10-09 16:30:00 UTC [info] Backup finished\n"


def zapisz_historie_apt(katalog: Path) -> None:
    apt = katalog / updates.KATALOG_HISTORII_APT
    apt.mkdir(parents=True)
    poczatek = datetime(2026, 10, 9, 6, 0, 0)

    def blok(numer: int) -> str:
        start = poczatek - timedelta(hours=7 * numer)
        koniec = start + timedelta(seconds=9)
        znaczniki = f"Start-Date: {start:%Y-%m-%d  %H:%M:%S}\n"
        if numer % 3 == 0:
            tresc = f"Commandline: /usr/bin/unattended-upgrade\nUpgrade: libcares{numer}:amd64 (1.0-{numer}, 1.1-{numer}), openssl:amd64 (3.5.5-1, 3.5.5-2)\n"
        else:
            polecenie = KOMENDY_HISTORII[numer % len(KOMENDY_HISTORII)]
            rodzaj = "Install" if "install" in polecenie else ("Remove" if "remove" in polecenie else ("Purge" if "purge" in polecenie else "Upgrade"))
            pakiet = {"jq": "jq", "mkvtoolnix": "mkvtoolnix", "sl": "sl"}.get(polecenie.split()[-1], f"pakiet{numer}")
            tresc = f"Commandline: {polecenie}\nRequested-By: admin (1001)\n{rodzaj}: {pakiet}:amd64 (1.{numer})\n"
        if numer == 4:
            tresc += "Error: Sub-process /usr/bin/dpkg returned an error code (1)\n"
        return znaczniki + tresc + f"End-Date: {koniec:%Y-%m-%d  %H:%M:%S}\n"

    (apt / "history.log").write_text("\n".join(blok(n) for n in range(40)), encoding="utf-8")
    with gzip.open(apt / "history.log.1.gz", "wb") as plik:
        plik.write("\n".join(blok(n) for n in range(40, LICZBA_WPISOW_HISTORII)).encode("utf-8"))


def przygotuj_dane(katalog: Path) -> dict[str, Any]:
    """Odczyty z prawdziwego kodu: sesje i dzienniki kopii na mocku agenta, historia z plików dziennika apt."""
    def agent(argv: list[str], _czas_s: float) -> tuple[int, str]:
        polecenie = argv[argv.index("veeamconfig"):]
        if polecenie[1:3] == ["session", "list"]:
            return 0, tabela_sesji()
        numer = int(polecenie[polecenie.index("--id") + 1].strip("{}")[:8], 16)
        return 0, dziennik_sesji(numer)

    k = Kontekst(ustawienia_probne(katalog), korzen=katalog, wykonawca=agent)
    with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig"):
        sesje = backups.odczytaj_sesje(k, {"ilosc": backups.MAKS_LICZBA_SESJI})["sesje"]
        dzienniki = {}
        for numer in (NUMER_NIEUDANEJ, NUMER_UDANEJ, 2, NUMER_Z_OSTRZEZENIEM):
            identyfikator = identyfikator_sesji(numer)
            dzienniki[identyfikator] = {tryb: backups.odczytaj_dziennik_sesji(k, {"id": identyfikator, "tylko_problemy": tryb == "problemy"}) for tryb in ("wszystko", "problemy")}
    zapisz_historie_apt(katalog)
    historia = updates.odczytaj_historie(k, {"ilosc": updates.MAKS_LICZBA_WPISOW_HISTORII})["wpisy"]
    return {"sesje": sesje, "dzienniki": dzienniki, "historia": historia, "numery": {"nieudana": identyfikator_sesji(NUMER_NIEUDANEJ), "udana": identyfikator_sesji(NUMER_UDANEJ),
                                                                                   "ostrzezenie": identyfikator_sesji(NUMER_Z_OSTRZEZENIEM), "inna": identyfikator_sesji(2)}}


class TestDanychPrzegladarkowych(unittest.TestCase):
    def test_dane_maja_oczekiwany_ksztalt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dane = przygotuj_dane(Path(tmp))
        self.assertEqual(len(dane["sesje"]), LICZBA_SESJI)
        self.assertEqual(dane["sesje"][NUMER_NIEUDANEJ]["stan"], "failed")
        nieudana = dane["dzienniki"][identyfikator_sesji(NUMER_NIEUDANEJ)]
        self.assertEqual(nieudana["wszystko"]["razem"], LICZBA_WIERSZY_INFORMACJI + 4)
        self.assertEqual([w["tekst"] for w in nieudana["problemy"]["wiersze"]][-2], "Snapshot overflow")
        self.assertEqual(len(dane["historia"]), LICZBA_WPISOW_HISTORII)
        self.assertIn("openssl", {p["nazwa"] for w in dane["historia"] for d in w["dzialania"] for p in d["pakiety"]})
        self.assertTrue(any(w["blad"] for w in dane["historia"]))


class TestKoszaKopiiIAktualizacjiWPrzegladarce(unittest.TestCase):
    def test_scenariusze_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        if "AXE_CORE" not in srodowisko:
            for kandydat in (Path(moduly) / "axe-core" / "axe.min.js", Path(moduly) / "@axe-core" / "cli" / "node_modules" / "axe-core" / "axe.min.js"):
                if kandydat.is_file():
                    srodowisko["AXE_CORE"] = str(kandydat)
                    break
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory() as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            (katalog / PLIK_DANYCH).write_text(json.dumps(przygotuj_dane(katalog / "dzienniki-apt"), ensure_ascii=False), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
