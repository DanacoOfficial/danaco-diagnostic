"""Kontrakt jednostek systemd: szablony `app/systemd/*.szablon` (nazwy, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec`,
`MemoryMax` i pozostałe klucze z `KLUCZE`), zamrożone w `kontrakt/jednostki-systemd.json`.

Odświeżenie po zamierzonej zmianie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_jednostki_systemd --zapisz`."""

import json
import sys
import unittest
from pathlib import Path

KATALOG_APLIKACJI = Path(__file__).resolve().parents[2]
SZABLONY = KATALOG_APLIKACJI / "systemd"
PLIK = Path(__file__).resolve().parent / "kontrakt" / "jednostki-systemd.json"
ODSWIEZENIE = "cd app && /usr/bin/python3 -m testy.kontraktowe.test_jednostki_systemd --zapisz"
KLUCZE = (
    "Description", "Type", "ExecStart", "SyslogIdentifier", "WatchdogSec", "TimeoutStopSec", "TimeoutStartSec", "MemoryMax", "TasksMax",
    "RuntimeDirectory", "ReadWritePaths", "OnBootSec", "OnUnitActiveSec", "Unit", "WantedBy",
)
NAKLADKA = "/usr/local/sbin/danaco-diagnostic"


def opis_szablonu(plik: Path) -> dict:
    tekst = plik.read_text(encoding="utf-8")
    if tekst.startswith("#!"):
        polecenie = [w for w in tekst.splitlines() if w and not w.startswith("#")]
        return {"rodzaj": "skrypt", "polecenie": polecenie}
    pary = {}
    for wiersz in tekst.splitlines():
        if "=" in wiersz and not wiersz.startswith(("#", "[")):
            klucz, wartosc = wiersz.split("=", 1)
            if klucz in KLUCZE:
                pary[klucz] = wartosc
    return {"rodzaj": "jednostka", **pary}


def kontrakt_z_kodu() -> dict:
    szablony = {plik.name: opis_szablonu(plik) for plik in sorted(SZABLONY.glob("*.szablon"))}
    return {
        "opis": "Jednostki systemd programu: szablony z app/systemd/ (instalator podstawia @WYJSCIE@ i @MONTOWANIA@) i nakładka uruchamiająca program. "
                "Plik generowany z kodu: " + ODSWIEZENIE,
        "jednostki": sorted(nazwa.removesuffix(".szablon") for nazwa in szablony if ".nakladka." not in nazwa),
        "nakladka": NAKLADKA,
        "szablony": szablony,
    }


def tekst_kontraktu() -> str:
    return json.dumps(kontrakt_z_kodu(), indent=2, ensure_ascii=False) + "\n"


def zapisz() -> None:
    PLIK.write_text(tekst_kontraktu(), encoding="utf-8")


class TestKontraktuJednostek(unittest.TestCase):
    def test_szablony_zgadzaja_sie_z_zamrozonym_kontraktem(self) -> None:
        zamrozony = json.loads(PLIK.read_text(encoding="utf-8"))
        z_kodu = kontrakt_z_kodu()
        for nazwa in sorted(set(zamrozony["szablony"]) | set(z_kodu["szablony"])):
            self.assertEqual(zamrozony["szablony"].get(nazwa), z_kodu["szablony"].get(nazwa), f"szablon {nazwa} różni się od kontraktu; po zamierzonej zmianie: {ODSWIEZENIE}")
        self.assertEqual(PLIK.read_text(encoding="utf-8"), tekst_kontraktu(), f"plik kontraktu ma inny zapis niż generator; odśwież: {ODSWIEZENIE}")

    def test_uslugi_uruchamiaja_program_przez_nakladke(self) -> None:
        szablony = kontrakt_z_kodu()["szablony"]
        uslugi = {n: s for n, s in szablony.items() if n.endswith(".service.szablon")}
        self.assertEqual(sorted(uslugi), ["danaco-diagnostic-costs.service.szablon", "danaco-diagnostic.service.szablon"])
        for nazwa, szablon in uslugi.items():
            self.assertTrue(szablon["ExecStart"].startswith(NAKLADKA + " "), nazwa)
            self.assertIn("MemoryMax", szablon, nazwa)
            self.assertIn("SyslogIdentifier", szablon, nazwa)
        self.assertEqual(szablony["danaco-diagnostic.service.szablon"]["ExecStart"], f"{NAKLADKA} usluga")
        self.assertEqual(szablony["danaco-diagnostic-costs.timer.szablon"]["Unit"], "danaco-diagnostic-costs.service")

    def test_nakladka_uruchamia_pakiet_programu_bez_pakietow_konta(self) -> None:
        polecenie = kontrakt_z_kodu()["szablony"]["danaco-diagnostic.nakladka.szablon"]["polecenie"]
        self.assertEqual(len(polecenie), 1)
        self.assertIn('/usr/bin/python3 -s -m danaco_diagnostic "$@"', polecenie[0])
        self.assertIn("PYTHONPATH=@WYJSCIE@/app", polecenie[0])


if __name__ == "__main__":
    if sys.argv[1:] == ["--zapisz"]:
        zapisz()
        print(f"Zapisano {PLIK}")
    else:
        unittest.main()
