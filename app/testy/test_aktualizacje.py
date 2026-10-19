import fcntl
import gzip
import json
import os
import sys
import time
import unittest
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import aktualizacje, alarmy
from danaco_diagnostic.__main__ import zbuduj_parser
from danaco_diagnostic.domeny.aktualizacje import zadanie as zadanie_aktualizacji
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.kontekst import BladZrodla, iso
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import FalszywyProc, PrzypadekZKatalogiem
from .test_akcje import PodstawaAkcji
from .test_alarmy import stan_zdrowy

SYMULACJA_DOMYSLNA = """NOTE: This is only a simulation!
Reading package lists...
Calculating upgrade...
The following upgrades have been deferred due to phasing:
  openssh-client openssh-server
The following packages will be upgraded:
  alsa-ucm-conf librsvg2-2 linux-generic
3 upgraded, 1 newly installed, 0 to remove and 2 not upgraded.
Inst linux-image-7.0.0-38-generic (7.0.0-38.38 Ubuntu:26.04/resolute-updates, Ubuntu:26.04/resolute-security [amd64])
Inst linux-generic [7.0.0-34.34] (7.0.0-38.38 Ubuntu:26.04/resolute-updates, Ubuntu:26.04/resolute-security [amd64]) []
Inst alsa-ucm-conf [1.2.15.3-1ubuntu1.5] (1.2.15.3-1ubuntu1.7 Ubuntu:26.04/resolute-updates [all])
Inst librsvg2-2 [2.61.3+dfsg-3] (2.61.3+dfsg-3ubuntu0.1 Ubuntu:26.04/resolute-updates, Ubuntu:26.04/resolute-security [amd64])
Conf alsa-ucm-conf (1.2.15.3-1ubuntu1.7 Ubuntu:26.04/resolute-updates [all])
"""
SYMULACJA_ZE_WSTRZYMANYMI = SYMULACJA_DOMYSLNA.replace(
    "Conf alsa-ucm-conf",
    "Inst openssh-client [1:10.2p1-2ubuntu3.6] (1:10.2p1-2ubuntu3.7 Ubuntu:26.04/resolute-updates [amd64])\n"
    "Inst openssh-server [1:10.2p1-2ubuntu3.6] (1:10.2p1-2ubuntu3.7 Ubuntu:26.04/resolute-updates [amd64]) []\n"
    "Conf alsa-ucm-conf",
) + "The following packages have been kept back:\n  zfs-dkms zfsutils-linux\n"
DZIENNIK_PO_POLSKU = """2026-10-06 06:29:22,755 INFO Writing dpkg log to /var/log/unattended-upgrades/unattended-upgrades-dpkg.log
2026-10-06 06:29:33,754 INFO Wszystkie uaktualnienia zostały zainstalowane
2026-10-07 06:20:56,892 INFO Rozpoczynanie nienadzorowanego skryptu aktualizacji
2026-10-07 06:20:56,892 INFO Dozwolonymi miejscami są: o=Ubuntu,a=resolute, o=Ubuntu,a=resolute-security
2026-10-07 06:20:56,892 INFO Initial blacklist:
2026-10-07 06:20:56,892 INFO Initial whitelist (not strict):
2026-10-07 06:21:01,899 INFO Packages that will be upgraded: bpftool freerdp-x11 libfreetype6 linux-generic
2026-10-07 06:21:24,971 INFO Wszystkie uaktualnienia zostały zainstalowane
2026-10-07 10:04:57,244 INFO Rozpoczynanie nienadzorowanego skryptu aktualizacji
2026-10-07 10:04:57,244 INFO Initial blacklist:
2026-10-07 10:04:57,244 INFO Initial whitelist (not strict):
"""
DZIENNIK_Z_BLEDEM = DZIENNIK_PO_POLSKU + """2026-10-08 06:20:01,000 INFO Starting unattended upgrades script
2026-10-08 06:20:01,000 INFO Initial blacklist:
2026-10-08 06:20:03,000 INFO Packages that will be upgraded: libfoo
2026-10-08 06:20:09,000 ERROR Installing the upgrades failed!
"""


def wykonawca_symulacji(argv: list[str], czas_s: float) -> tuple[int, str]:
    assert argv[:3] == ["systemd-run", "--quiet", "--pipe"], argv
    if argv[-2:] == ["apt-mark", "showhold"]:
        return 0, "zfs-dkms\nlinux-image-generic:amd64\n"
    assert argv[argv.index("apt-get"):][:3] == ["apt-get", "-s", "-q"], argv
    return 0, SYMULACJA_ZE_WSTRZYMANYMI if "APT::Get::Always-Include-Phased-Updates=true" in argv else SYMULACJA_DOMYSLNA


class TestListyPoprawek(PrzypadekZKatalogiem):
    def test_rozpoznanie_poprawek_bezpieczenstwa_nowych_i_wstrzymanych(self) -> None:
        pakiety = {p["nazwa"]: p for p in aktualizacje.pakiety_z_symulacji(SYMULACJA_DOMYSLNA, SYMULACJA_ZE_WSTRZYMANYMI)}
        self.assertTrue(pakiety["librsvg2-2"]["bezpieczenstwa"])
        self.assertEqual(pakiety["librsvg2-2"]["archiwum"], "resolute-security")
        self.assertEqual((pakiety["librsvg2-2"]["obecna"], pakiety["librsvg2-2"]["nowa"]), ("2.61.3+dfsg-3", "2.61.3+dfsg-3ubuntu0.1"))
        self.assertFalse(pakiety["alsa-ucm-conf"]["bezpieczenstwa"])
        self.assertEqual(pakiety["alsa-ucm-conf"]["archiwum"], "resolute-updates")
        self.assertTrue(pakiety["linux-image-7.0.0-38-generic"]["nowy"])
        self.assertIsNone(pakiety["linux-image-7.0.0-38-generic"]["obecna"])
        self.assertTrue(pakiety["openssh-server"]["wstrzymany"])
        self.assertEqual(pakiety["openssh-server"]["powod_wstrzymania"], "etapowe")
        self.assertEqual(pakiety["openssh-server"]["nowa"], "1:10.2p1-2ubuntu3.7")
        self.assertFalse(pakiety["alsa-ucm-conf"]["wstrzymany"])

    def test_pakiety_wstrzymane_przez_zaleznosci_maja_nazwy_bez_wersji(self) -> None:
        pakiety = {p["nazwa"]: p for p in aktualizacje.pakiety_z_symulacji(SYMULACJA_DOMYSLNA, SYMULACJA_ZE_WSTRZYMANYMI)}
        self.assertEqual(pakiety["zfs-dkms"]["powod_wstrzymania"], "zaleznosci")
        self.assertIsNone(pakiety["zfs-dkms"]["nowa"])

    def test_kolejnosc_do_instalacji_najpierw_bezpieczenstwa_wstrzymane_na_koncu(self) -> None:
        nazwy = [p["nazwa"] for p in aktualizacje.pakiety_z_symulacji(SYMULACJA_DOMYSLNA, SYMULACJA_ZE_WSTRZYMANYMI)]
        self.assertEqual(nazwy, ["librsvg2-2", "linux-generic", "linux-image-7.0.0-38-generic", "alsa-ucm-conf",
                                 "openssh-client", "openssh-server", "zfs-dkms", "zfsutils-linux"])

    def test_archiwum_esm_to_bezpieczenstwo(self) -> None:
        wiersz = "Inst libx [1.0] (1.1 UbuntuESM:26.04/resolute-infra-security [amd64])\n"
        self.assertTrue(aktualizacje.pakiety_z_symulacji(wiersz, wiersz)[0]["bezpieczenstwa"])

    def test_pusta_symulacja(self) -> None:
        self.assertEqual(aktualizacje.pakiety_z_symulacji("Reading package lists...\n0 upgraded, 0 newly installed.\n", ""), [])

    def test_liczby_z_pomiaru(self) -> None:
        wynik = aktualizacje.zmierz_pakiety(wykonawca_symulacji)
        self.assertEqual(wynik["liczby"], {"wszystkie": 4, "bezpieczenstwa": 3, "wstrzymane": 4})
        self.assertFalse(wynik["obcieto"])

    def test_blad_apt_ma_powod_z_wiersza_e(self) -> None:
        with self.assertRaises(BladZrodla) as kontekst:
            aktualizacje.zmierz_pakiety(lambda argv, czas_s: (100, "E: Unmet dependencies. Try 'apt --fix-broken install'.\n"))
        self.assertIn("Unmet dependencies", str(kontekst.exception))

    def test_lista_jest_przycieta_do_limitu(self) -> None:
        wiersze = "".join(f"Inst pakiet{i:04d} [1.0] (1.1 Ubuntu:26.04/resolute-updates [amd64])\n" for i in range(aktualizacje.MAKS_PAKIETOW + 7))
        wynik = aktualizacje.zmierz_pakiety(lambda argv, czas_s: (0, wiersze))
        self.assertEqual((len(wynik["pakiety"]), wynik["obcieto"], wynik["liczby"]["wszystkie"]), (aktualizacje.MAKS_PAKIETOW, True, aktualizacje.MAKS_PAKIETOW + 7))


HISTORIA_BIEZACA = """Start-Date: 2026-10-01  06:50:09
Commandline: /usr/bin/unattended-upgrade
Upgrade: libcares2:amd64 (1.34.6-1, 1.34.6-1ubuntu0.1), libssl3t64:amd64 (3.5.5-1, 3.5.5-2)
End-Date: 2026-10-01  06:50:10

Start-Date: 2026-10-02  11:06:54
Commandline: apt-get install -y -q pv jq
Requested-By: danaco-diagnostic-agent (1018)
Install: pv:amd64 (1.10.3-1), jq:amd64 (1.8-1, automatic)
End-Date: 2026-10-02  11:06:56

Start-Date: 2026-10-03  09:00:00
Commandline: apt-get purge -y -q sl
Requested-By: danaco-diagnostic-agent (1018)
Purge: sl:amd64 (5.02-1)
Error: Sub-process /usr/bin/dpkg returned an error code (1)
End-Date: 2026-10-03  09:00:03

Start-Date: 2026-10-04  09:00:00 niepoprawna

Commandline: bez-daty
Install: x:amd64 (1)
"""
HISTORIA_OBROT = """Start-Date: 2026-09-20  07:00:00
Commandline: apt-get remove -y mkvtoolnix
Requested-By: danaco-diagnostic-agent (1018)
Remove: mkvtoolnix:amd64 (96.0-1)
End-Date: 2026-09-20  07:00:05
"""


class TestHistoriiInstalacji(PrzypadekZKatalogiem):
    def przygotuj_dzienniki(self, biezacy: str | None = HISTORIA_BIEZACA, obroty: dict[str, str] | None = None) -> Path:
        katalog = self.katalog / aktualizacje.KATALOG_HISTORII_APT
        katalog.mkdir(parents=True)
        if biezacy is not None:
            (katalog / "history.log").write_text(biezacy, encoding="utf-8")
        for nazwa, tresc in ({"history.log.1.gz": HISTORIA_OBROT} if obroty is None else obroty).items():
            if nazwa.endswith(".gz"):
                with gzip.open(katalog / nazwa, "wb") as plik:
                    plik.write(tresc.encode("utf-8"))
            else:
                (katalog / nazwa).write_text(tresc, encoding="utf-8")
        return katalog

    def historia(self, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
        return aktualizacje.odczytaj_historie(self.kontekst(korzen=self.katalog), parametry)

    def test_wpisy_od_najnowszego_z_obrotem_gz_i_bez_blokow_bez_daty(self) -> None:
        self.przygotuj_dzienniki()
        wynik = self.historia()
        self.assertEqual(wynik["razem"], 4)
        self.assertEqual([w["start"][:10] for w in wynik["wpisy"]], ["2026-10-03", "2026-10-02", "2026-10-01", "2026-09-20"])

    def test_rodzaje_dzialan_wersje_i_konto(self) -> None:
        self.przygotuj_dzienniki()
        wpisy = {w["start"][:10]: w for w in self.historia()["wpisy"]}
        instalacja = wpisy["2026-10-02"]
        self.assertEqual(instalacja["konto"], "danaco-diagnostic-agent (1018)")
        self.assertFalse(instalacja["automatyczne"])
        self.assertEqual(instalacja["dzialania"], [{"rodzaj": "instalacja", "liczba": 2, "pakiety": [{"nazwa": "pv", "wersja": "1.10.3-1"}, {"nazwa": "jq", "wersja": "1.8-1"}]}])
        automatyczna = wpisy["2026-10-01"]
        self.assertTrue(automatyczna["automatyczne"])
        self.assertEqual(automatyczna["dzialania"][0]["rodzaj"], "aktualizacja")
        self.assertEqual(automatyczna["dzialania"][0]["pakiety"][0], {"nazwa": "libcares2", "wersja": "1.34.6-1 → 1.34.6-1ubuntu0.1"})
        self.assertEqual(wpisy["2026-10-03"]["dzialania"][0]["rodzaj"], "usuniecie-z-ustawieniami")
        self.assertIn("dpkg returned an error", wpisy["2026-10-03"]["blad"])
        self.assertEqual(wpisy["2026-09-20"]["dzialania"][0]["rodzaj"], "usuniecie")

    def test_stronicowanie(self) -> None:
        self.przygotuj_dzienniki()
        pierwsza = self.historia({"ilosc": 3})
        druga = self.historia({"ilosc": 3, "przesuniecie": 3})
        self.assertEqual((len(pierwsza["wpisy"]), len(druga["wpisy"]), druga["razem"]), (3, 1, 4))
        self.assertEqual(druga["wpisy"][0]["start"][:10], "2026-09-20")

    def test_filtr_po_nazwie_pakietu_obejmuje_stare_obroty(self) -> None:
        self.przygotuj_dzienniki()
        self.assertEqual([w["start"][:10] for w in self.historia({"pakiet": "MKV"})["wpisy"]], ["2026-09-20"])
        self.assertEqual(self.historia({"pakiet": "pv"})["razem"], 1)
        self.assertEqual(self.historia({"pakiet": "nie-ma-takiego"})["razem"], 0)

    def test_lista_pakietow_we_wpisie_jest_ograniczona(self) -> None:
        wiele = "Start-Date: 2026-10-05  06:00:00\nCommandline: apt-get upgrade\nUpgrade: " + ", ".join(f"pkg{n}:amd64 (1, 2)" for n in range(100)) + "\nEnd-Date: 2026-10-05  06:01:00\n"
        self.przygotuj_dzienniki(wiele, {})
        dzialanie = self.historia()["wpisy"][0]["dzialania"][0]
        self.assertEqual((dzialanie["liczba"], len(dzialanie["pakiety"])), (100, aktualizacje.MAKS_PAKIETOW_W_DZIALANIU))

    def test_sekrety_w_poleceniu_sa_zaslaniane(self) -> None:
        tekst = "Start-Date: 2026-10-05  06:00:00\nCommandline: apt-get -o Acquire::http::Proxy=http://uzytkownik:haslo@proxy:3128 update\nEnd-Date: 2026-10-05  06:00:05\n"
        self.przygotuj_dzienniki(tekst, {})
        self.assertNotIn("haslo", self.historia()["wpisy"][0]["polecenie"])

    def test_uszkodzony_obrot_nie_psuje_reszty(self) -> None:
        katalog = self.przygotuj_dzienniki(obroty={})
        (katalog / "history.log.2.gz").write_bytes(b"to nie jest gzip")
        self.assertEqual(self.historia()["razem"], 3)

    def test_obroty_poza_limitem_i_obce_pliki_sa_pomijane(self) -> None:
        katalog = self.przygotuj_dzienniki(obroty={"history.log.99.gz": HISTORIA_OBROT, "inny.log": HISTORIA_OBROT})
        self.assertEqual([p.name for p in aktualizacje._pliki_historii(katalog)], ["history.log"])

    def test_brak_dziennika_to_blad_zrodla(self) -> None:
        with self.assertRaises(BladZrodla):
            self.historia()

    def test_zle_parametry(self) -> None:
        self.przygotuj_dzienniki()
        for parametry in ({"ilosc": 0}, {"ilosc": aktualizacje.MAKS_LICZBA_WPISOW_HISTORII + 1}, {"przesuniecie": -1}, {"ilosc": "5"}, {"pakiet": 5}, {"pakiet": "x" * 101}):
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji):
                self.historia(parametry)


class TestWstrzymanychRecznie(PrzypadekZKatalogiem):
    def pomiar(self, wstrzymane: str | None) -> dict[str, Any]:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[-2:] == ["apt-mark", "showhold"]:
                return (0, wstrzymane) if wstrzymane is not None else (1, "")
            return wykonawca_symulacji(argv, czas_s)
        return aktualizacje.zmierz_pakiety(wykonawca)

    def test_pakiety_wstrzymane_recznie_sa_oznaczone_i_maja_powod(self) -> None:
        wynik = self.pomiar("zfs-dkms\nlinux-image-generic:amd64\n")
        self.assertEqual((wynik["wstrzymane_recznie"], wynik["wstrzymane_odczytane"]), (["linux-image-generic", "zfs-dkms"], True))
        pakiety = {p["nazwa"]: p for p in wynik["pakiety"]}
        self.assertEqual((pakiety["zfs-dkms"]["reczne"], pakiety["zfs-dkms"]["powod_wstrzymania"]), (True, "reczne"))
        self.assertEqual((pakiety["zfsutils-linux"]["reczne"], pakiety["zfsutils-linux"]["powod_wstrzymania"]), (False, "zaleznosci"))
        self.assertFalse(pakiety["librsvg2-2"]["reczne"])

    def test_wstrzymany_ale_aktualny_pakiet_jest_na_liscie_recznych(self) -> None:
        self.assertEqual(self.pomiar("aktualny-pakiet\n")["wstrzymane_recznie"], ["aktualny-pakiet"])

    def test_brak_odpowiedzi_apt_mark_nie_psuje_listy_i_jest_zaznaczony(self) -> None:
        wynik = self.pomiar(None)
        self.assertEqual((wynik["wstrzymane_recznie"], wynik["wstrzymane_odczytane"]), ([], False))
        self.assertTrue(wynik["pakiety"])
        self.assertTrue(all(p["reczne"] is False for p in wynik["pakiety"]))


class TestPierwszegoWidzenia(PrzypadekZKatalogiem):
    def pakiet(self, nazwa: str, nowa: str, bezpieczenstwa: bool = True, wstrzymany: bool = False) -> dict[str, Any]:
        return {"nazwa": nazwa, "nowa": nowa, "bezpieczenstwa": bezpieczenstwa, "wstrzymany": wstrzymany}

    def test_zapamietuje_pierwszy_raz_i_nie_nadpisuje(self) -> None:
        plik = self.katalog / "widziane.json"
        pierwszy = aktualizacje.zapamietaj_widziane(plik, [self.pakiet("a", "1.1")], 1000.0)
        drugi = aktualizacje.zapamietaj_widziane(plik, [self.pakiet("a", "1.1"), self.pakiet("b", "2.0")], 5000.0)
        self.assertEqual(pierwszy, {"a=1.1": iso(1000.0)})
        self.assertEqual(drugi, {"a=1.1": iso(1000.0), "b=2.0": iso(5000.0)})
        self.assertEqual(json.loads(plik.read_text(encoding="utf-8")), drugi)

    def test_zainstalowana_nowa_wersja_i_pakiety_niebezpieczenstwa_znikaja(self) -> None:
        plik = self.katalog / "widziane.json"
        aktualizacje.zapamietaj_widziane(plik, [self.pakiet("a", "1.1")], 1000.0)
        wynik = aktualizacje.zapamietaj_widziane(plik, [self.pakiet("a", "1.2"), self.pakiet("c", "3", bezpieczenstwa=False), self.pakiet("d", "4", wstrzymany=True)], 9000.0)
        self.assertEqual(wynik, {"a=1.2": iso(9000.0)})

    def test_uszkodzony_plik_jest_zglaszany_i_zaczyna_od_nowa(self) -> None:
        plik = self.katalog / "widziane.json"
        plik.write_text("to nie jest json", encoding="utf-8")
        wpisy: list[str] = []
        with mock.patch("danaco_diagnostic.aktualizacje.dziennik", Dziennik(wyslij=lambda poziom, tekst: wpisy.append(tekst))):
            wynik = aktualizacje.zapamietaj_widziane(plik, [self.pakiet("a", "1")], 1000.0)
        self.assertEqual(wynik, {"a=1": iso(1000.0)})
        self.assertTrue(any("aktualizacje.widziane" in w for w in wpisy))


class TestRestartuIBlokady(PrzypadekZKatalogiem):
    def test_brak_pliku_reboot_required(self) -> None:
        self.assertEqual(aktualizacje.restart(self.kontekst(korzen=self.katalog)), {"potrzebny": False, "od": None, "pakiety": []})

    def test_restart_z_powodami_bez_powtorzen(self) -> None:
        (self.katalog / "var" / "run").mkdir(parents=True)
        (self.katalog / aktualizacje.SCIEZKA_RESTARTU).write_text("*** System restart required ***\n", encoding="utf-8")
        (self.katalog / aktualizacje.SCIEZKA_PAKIETOW_RESTARTU).write_text("linux-image-7.0.0-38-generic\nlinux-base\nlinux-base\n", encoding="utf-8")
        os.utime(self.katalog / aktualizacje.SCIEZKA_RESTARTU, (1_700_000_000, 1_700_000_000))
        wynik = aktualizacje.restart(self.kontekst(korzen=self.katalog))
        self.assertEqual(wynik, {"potrzebny": True, "od": iso(1_700_000_000), "pakiety": ["linux-base", "linux-image-7.0.0-38-generic"]})

    def test_restart_bez_listy_pakietow(self) -> None:
        (self.katalog / "var" / "run").mkdir(parents=True)
        (self.katalog / aktualizacje.SCIEZKA_RESTARTU).write_text("", encoding="utf-8")
        wynik = aktualizacje.restart(self.kontekst(korzen=self.katalog))
        self.assertEqual((wynik["potrzebny"], wynik["pakiety"]), (True, []))

    def test_wolny_apt(self) -> None:
        (self.katalog / "var" / "lib" / "dpkg").mkdir(parents=True)
        (self.katalog / aktualizacje.SCIEZKI_BLOKAD_APT[0]).write_text("", encoding="utf-8")
        self.assertEqual(aktualizacje.apt_zajety(self.kontekst(korzen=self.katalog)), {"zajety": False, "proces": None})

    def test_zajety_apt_prawdziwa_blokada_pokazuje_proces(self) -> None:
        (self.katalog / "var" / "lib" / "dpkg").mkdir(parents=True)
        plik = self.katalog / aktualizacje.SCIEZKI_BLOKAD_APT[0]
        plik.write_text("", encoding="utf-8")
        with plik.open("w", encoding="utf-8") as otwarty:
            fcntl.lockf(otwarty, fcntl.LOCK_EX | fcntl.LOCK_NB)
            wynik = aktualizacje.apt_zajety(self.kontekst(korzen=self.katalog))
        self.assertEqual(wynik, {"zajety": True, "proces": Path("/proc/self/comm").read_text(encoding="utf-8").strip()})
        self.assertFalse(aktualizacje.apt_zajety(self.kontekst(korzen=self.katalog))["zajety"])

    def test_zajety_apt_z_falszywych_blokad_i_oczekujacy_w_kolejce(self) -> None:
        (self.katalog / "var" / "lib" / "dpkg").mkdir(parents=True)
        plik = self.katalog / aktualizacje.SCIEZKI_BLOKAD_APT[1]
        plik.write_text("", encoding="utf-8")
        wlasciwosci = plik.stat()
        proc = FalszywyProc(self.katalog)
        proc.dodaj(4242, comm="unattended-upgr").joinpath("comm").write_text("unattended-upgr\n", encoding="utf-8")
        oznaczenie = f"{os.major(wlasciwosci.st_dev):02x}:{os.minor(wlasciwosci.st_dev):02x}:{wlasciwosci.st_ino}"
        proc.zapisz("locks", f"1: POSIX  ADVISORY  WRITE 99 00:00:7 0 EOF\n2: -> POSIX  ADVISORY  WRITE 4242 {oznaczenie} 0 EOF\n")
        wynik = aktualizacje.apt_zajety(self.kontekst(proc=proc, korzen=self.katalog))
        self.assertEqual(wynik, {"zajety": True, "proces": "unattended-upgr"})

    def test_brak_listy_blokad_to_blad_zrodla(self) -> None:
        with self.assertRaises(BladZrodla):
            aktualizacje.apt_zajety(self.kontekst(proc=FalszywyProc(self.katalog), korzen=self.katalog))


class TestAutomatycznychAktualizacji(PrzypadekZKatalogiem):
    def test_przebieg_tylko_pobierajacy_paczki_nie_jest_liczony(self) -> None:
        wynik = aktualizacje.przebiegi_automatycznych(DZIENNIK_PO_POLSKU)
        self.assertEqual((wynik["wynik"], wynik["pakietow"], wynik["blad"]), ("zainstalowano", 4, None))
        self.assertEqual(wynik["ostatni_przebieg"], iso(time.mktime(time.strptime("2026-10-07 06:20:56", "%Y-%m-%d %H:%M:%S"))))
        self.assertEqual(wynik["ostatnia_instalacja"], wynik["ostatni_przebieg"])

    def test_dziennik_po_polsku_ostatni_przebieg_bez_instalacji(self) -> None:
        wynik = aktualizacje.przebiegi_automatycznych(DZIENNIK_PO_POLSKU + (
            "2026-10-07 12:00:01,000 INFO Rozpoczynanie nienadzorowanego skryptu aktualizacji\n"
            "2026-10-07 12:00:01,000 INFO Initial blacklist:\n"
            "2026-10-07 12:00:02,000 INFO No packages found that can be upgraded unattended and no pending auto-removals\n"
        ))
        self.assertEqual((wynik["wynik"], wynik["pakietow"], wynik["blad"]), ("nic-do-zrobienia", 0, None))
        self.assertEqual(wynik["ostatnia_instalacja_pakietow"], 4)
        self.assertEqual(wynik["ostatni_przebieg"], iso(time.mktime(time.strptime("2026-10-07 12:00:01", "%Y-%m-%d %H:%M:%S"))))
        self.assertEqual(wynik["ostatnia_instalacja"], iso(time.mktime(time.strptime("2026-10-07 06:20:56", "%Y-%m-%d %H:%M:%S"))))

    def test_przebieg_z_bledem_nie_liczy_sie_jako_instalacja(self) -> None:
        wynik = aktualizacje.przebiegi_automatycznych(DZIENNIK_Z_BLEDEM)
        self.assertEqual((wynik["wynik"], wynik["blad"], wynik["pakietow"]), ("blad", "Installing the upgrades failed!", 1))
        self.assertEqual(wynik["ostatnia_instalacja_pakietow"], 4)

    def test_przebieg_z_instalacja(self) -> None:
        wynik = aktualizacje.przebiegi_automatycznych("\n".join(DZIENNIK_PO_POLSKU.splitlines()[:8]) + "\n")
        self.assertEqual((wynik["wynik"], wynik["pakietow"]), ("zainstalowano", 4))

    def test_pusty_dziennik(self) -> None:
        self.assertIsNone(aktualizacje.przebiegi_automatycznych("")["ostatni_przebieg"])
        self.assertIsNone(aktualizacje.przebiegi_automatycznych("śmieci bez znacznika czasu\n")["wynik"])

    def test_odczyt_z_pliku_i_pamiec_podreczna(self) -> None:
        plik = self.katalog / aktualizacje.SCIEZKA_DZIENNIKA_AUTOMATYCZNYCH
        plik.parent.mkdir(parents=True)
        plik.write_text(DZIENNIK_PO_POLSKU, encoding="utf-8")
        k = self.kontekst(korzen=self.katalog)
        stan = aktualizacje.StanAktualizacji()
        pierwszy = aktualizacje._automatyczne(k, stan)
        self.assertIs(aktualizacje._automatyczne(k, stan), pierwszy)
        plik.write_text(DZIENNIK_Z_BLEDEM, encoding="utf-8")
        self.assertEqual(aktualizacje._automatyczne(k, stan)["wynik"], "blad")

    def test_brak_pliku_dziennika(self) -> None:
        self.assertIsNone(aktualizacje._automatyczne(self.kontekst(korzen=self.katalog), aktualizacje.StanAktualizacji())["ostatni_przebieg"])


class PodstawaZadania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.polecenia: list[list[str]] = []
        self.jednostka_aktywna = False
        self.kod_systemd_run = 0
        self.u = self.kontekst().ustawienia
        self.u.katalog_stanu.mkdir(parents=True, exist_ok=True)
        self.wpisy: list[tuple[int, str]] = []
        dziennik = Dziennik(wyslij=lambda poziom, tekst: self.wpisy.append((poziom, tekst)))
        # Zbieracz (odczyt pliku zadania) i domena (wpis akcji po instalacji) mają własne odwołania do dziennika.
        for modul in ("danaco_diagnostic.aktualizacje.dziennik", "danaco_diagnostic.domeny.aktualizacje.zadanie.dziennik"):
            zalozenie = mock.patch(modul, dziennik)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if argv[:2] == ["systemctl", "show"]:
            return 0, "active\n" if self.jednostka_aktywna else "inactive\n"
        if argv[0] == "systemd-run":
            return self.kod_systemd_run, "Failed to start transient service unit.\n" if self.kod_systemd_run else ""
        return 1, ""

    def zapisz_zadanie(self, **pola: Any) -> None:
        dane = {"rodzaj": "wszystkie", "stan": "trwa", "start": "2026-10-07T10:00:00Z", "koniec": None, "kod": None, "przyczyna": None, **pola}
        (self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).write_text(json.dumps(dane), encoding="utf-8")


class TestZadania(PodstawaZadania):
    def test_brak_zadania(self) -> None:
        wynik = aktualizacje.zadanie(self.kontekst(wykonawca=self.wykonawca))
        self.assertEqual((wynik["stan"], wynik["wiersze"]), ("brak", []))
        self.assertEqual(self.polecenia, [])

    def test_zadanie_trwa_gdy_jednostka_aktywna(self) -> None:
        self.zapisz_zadanie()
        self.jednostka_aktywna = True
        (self.u.katalog_stanu / aktualizacje.PLIK_DZIENNIKA_ZADANIA).write_text("Get:1 http://x\n\x1b[1mUnpacking\x1b[0m libfoo\n\n" + "\n".join(f"w{i}" for i in range(20)), encoding="utf-8")
        k = self.kontekst(wykonawca=self.wykonawca)
        wynik = aktualizacje.zadanie(k)
        self.assertEqual((wynik["stan"], wynik["rodzaj"]), ("trwa", "wszystkie"))
        self.assertEqual(wynik["wiersze"], [f"w{i}" for i in range(8, 20)])
        self.assertTrue(aktualizacje.zadanie_trwa(k))
        self.assertIn(["systemctl", "show", "--property=ActiveState", "--value", "danaco-diagnostic-aktualizacja.service"], self.polecenia)

    def test_sterujace_znaki_znikaja_z_wierszy(self) -> None:
        self.zapisz_zadanie(stan="gotowe", koniec="2026-10-07T10:05:00Z", kod=0)
        (self.u.katalog_stanu / aktualizacje.PLIK_DZIENNIKA_ZADANIA).write_text("\x1b[1mUnpacking\x1b[0m libfoo\n", encoding="utf-8")
        self.assertEqual(aktualizacje.zadanie(self.kontekst(wykonawca=self.wykonawca))["wiersze"], ["Unpacking libfoo"])

    def test_przerwane_zadanie_to_blad(self) -> None:
        self.zapisz_zadanie()
        wynik = aktualizacje.zadanie(self.kontekst(wykonawca=self.wykonawca))
        self.assertEqual(wynik["stan"], "blad")
        self.assertIn("przerwana", wynik["przyczyna"])
        self.assertFalse(aktualizacje.zadanie_trwa(self.kontekst(wykonawca=self.wykonawca)))

    def test_zakonczone_zadanie_nie_pyta_systemd(self) -> None:
        self.zapisz_zadanie(stan="gotowe", koniec="2026-10-07T10:05:00Z", kod=0)
        self.assertEqual(aktualizacje.zadanie(self.kontekst(wykonawca=self.wykonawca))["stan"], "gotowe")
        self.assertEqual(self.polecenia, [])

    def test_uszkodzony_plik_zadania_to_brak(self) -> None:
        (self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).write_text("{", encoding="utf-8")
        self.assertEqual(aktualizacje.zadanie(self.kontekst(wykonawca=self.wykonawca))["stan"], "brak")
        self.assertTrue(any("aktualizacje.zadanie" in t for _, t in self.wpisy))

    def test_uruchomienie_zleca_osobna_jednostke_i_zapisuje_stan(self) -> None:
        zadanie_aktualizacji.uruchom_zadanie(self.kontekst(wykonawca=self.wykonawca), "bezpieczenstwa")
        polecenie = self.polecenia[0]
        self.assertEqual(polecenie[0], "systemd-run")
        self.assertIn("--unit=danaco-diagnostic-aktualizacja", polecenie)
        self.assertIn("--collect", polecenie)
        self.assertEqual(polecenie[-3:], ["/usr/local/sbin/danaco-diagnostic", "aktualizuj", "bezpieczenstwa"])
        dane = json.loads((self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).read_text(encoding="utf-8"))
        self.assertEqual((dane["stan"], dane["rodzaj"]), ("trwa", "bezpieczenstwa"))
        self.assertEqual((self.u.katalog_stanu / aktualizacje.PLIK_DZIENNIKA_ZADANIA).read_text(encoding="utf-8"), "")

    def test_nieudane_zlecenie_zostawia_blad(self) -> None:
        self.kod_systemd_run = 1
        with self.assertRaises(BladZrodla) as kontekst:
            zadanie_aktualizacji.uruchom_zadanie(self.kontekst(wykonawca=self.wykonawca), "wszystkie")
        self.assertIn("Failed to start", str(kontekst.exception))
        dane = json.loads((self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).read_text(encoding="utf-8"))
        self.assertEqual(dane["stan"], "blad")

    def test_mozna_zaczac_odmawia_w_trakcie_instalacji_i_przy_zajetym_apt(self) -> None:
        self.zapisz_zadanie()
        self.jednostka_aktywna = True
        with self.assertRaisesRegex(BladZrodla, "Trwa już instalacja aktualizacji"):
            zadanie_aktualizacji.sprawdz_czy_mozna_zaczac(self.kontekst(wykonawca=self.wykonawca, korzen=self.katalog))
        self.jednostka_aktywna = False
        (self.katalog / "var" / "lib" / "dpkg").mkdir(parents=True)
        plik = self.katalog / aktualizacje.SCIEZKI_BLOKAD_APT[0]
        plik.write_text("", encoding="utf-8")
        with plik.open("w", encoding="utf-8") as otwarty:
            fcntl.lockf(otwarty, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(BladZrodla, "Trwa inna instalacja, spróbuj za kilka minut."):
                zadanie_aktualizacji.sprawdz_czy_mozna_zaczac(self.kontekst(wykonawca=self.wykonawca, korzen=self.katalog))


class TestWykonaniaZadania(PodstawaZadania):
    def wykonaj(self, rodzaj: str, kod: str) -> int:
        self.zapisz_zadanie(rodzaj=rodzaj)
        return zadanie_aktualizacji.wykonaj_zadanie(self.u, rodzaj, [sys.executable, "-c", kod])

    def wynik(self) -> dict[str, Any]:
        return json.loads((self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).read_text(encoding="utf-8"))

    def test_sukces_zapisuje_dziennik_wynik_i_wpis_akcji(self) -> None:
        self.assertEqual(self.wykonaj("bezpieczenstwa", "print('Unpacking libfoo'); import sys; print('ostrzezenie', file=sys.stderr)"), 0)
        dane = self.wynik()
        self.assertEqual((dane["stan"], dane["kod"], dane["przyczyna"], dane["start"]), ("gotowe", 0, None, "2026-10-07T10:00:00Z"))
        self.assertIsNotNone(dane["koniec"])
        dziennik = (self.u.katalog_stanu / aktualizacje.PLIK_DZIENNIKA_ZADANIA).read_text(encoding="utf-8")
        self.assertIn("Unpacking libfoo", dziennik)
        self.assertIn("ostrzezenie", dziennik)
        self.assertTrue(any("zdarzenie=zakonczenie-aktualizacji" in t and "akcja=aktualizuj-bezpieczenstwa" in t and "wynik=ok" in t for _, t in self.wpisy))

    def test_blad_polecenia(self) -> None:
        self.assertEqual(self.wykonaj("wszystkie", "import sys; print('E: cos poszlo nie tak'); sys.exit(100)"), 1)
        dane = self.wynik()
        self.assertEqual((dane["stan"], dane["kod"]), ("blad", 100))
        self.assertEqual(dane["przyczyna"], "Instalacja zakończyła się błędem (kod 100).")

    def test_zajeta_blokada_ma_komunikat_dla_wlasciciela(self) -> None:
        self.wykonaj("sprawdz", "import sys; print('E: Could not get lock /var/lib/dpkg/lock-frontend. It is held by process 123'); sys.exit(100)")
        self.assertEqual(self.wynik()["przyczyna"], "Trwa inna instalacja, spróbuj za kilka minut.")

    def test_odmowa_package_guard_ma_komunikat_z_nazwami(self) -> None:
        odmowa = (
            "\n" + "=" * 78 + "\n DANACO: ODMOWA instalacji nowych pakietów na dysku systemowym:\n   libnowa1 narzedzie \n" + "-" * 78 + "\n"
            "E: Sub-process /usr/local/sbin/danaco-straz-pakietow --apt returned an error code (1)\n"
            "E: Failure running script /usr/local/sbin/danaco-straz-pakietow --apt\n"
        )
        self.wykonaj("wszystkie", f"import sys; sys.stderr.write({odmowa!r}); sys.exit(100)")
        self.assertEqual(
            self.wynik()["przyczyna"],
            "Package-guard serwera nie pozwolił zainstalować nowych pakietów: libnowa1 narzedzie. Nowy pakiet systemowy musi najpierw zatwierdzić właściciel serwera.",
        )

    def test_brak_programu(self) -> None:
        self.zapisz_zadanie(rodzaj="sprawdz")
        self.assertEqual(zadanie_aktualizacji.wykonaj_zadanie(self.u, "sprawdz", ["/nie/ma/takiego/programu"]), 1)
        dane = self.wynik()
        self.assertEqual((dane["stan"], dane["kod"]), ("blad", 127))
        self.assertIn("Nie udało się uruchomić polecenia", dane["przyczyna"])

    def test_srodowisko_zadania_jest_nieinteraktywne_i_nie_restartuje_uslug(self) -> None:
        self.wykonaj("wszystkie", "import os; print(os.environ['DEBIAN_FRONTEND'], os.environ['NEEDRESTART_MODE'], os.environ['LC_ALL'])")
        self.assertIn("noninteractive l C", (self.u.katalog_stanu / aktualizacje.PLIK_DZIENNIKA_ZADANIA).read_text(encoding="utf-8"))

    def test_polecenia_instalacji(self) -> None:
        wszystkie = zadanie_aktualizacji.POLECENIA_ZADAN["wszystkie"]
        self.assertEqual(wszystkie[:2], ["apt-get", "-y"])
        self.assertEqual(wszystkie[-1], "upgrade")
        self.assertIn("--with-new-pkgs", wszystkie)
        self.assertIn("Dpkg::Options::=--force-confold", wszystkie)
        self.assertFalse({"dist-upgrade", "full-upgrade", "autoremove"} & set(wszystkie))
        self.assertEqual(zadanie_aktualizacji.POLECENIA_ZADAN["sprawdz"][-1], "update")
        self.assertEqual(zadanie_aktualizacji.POLECENIA_ZADAN["bezpieczenstwa"][0], "unattended-upgrade")


class TestSekcjiStanu(PodstawaZadania):
    def poczekaj_na_pomiar(self, k, **argumenty) -> dict[str, Any]:
        wynik = aktualizacje.zbierz(k)
        for _ in range(100):
            if wynik.get("zmierzono"):
                return wynik
            time.sleep(0.02)
            wynik = aktualizacje.zbierz(k)
        self.fail("pomiar aktualizacji nie skończył się")

    def test_sekcja_laczy_pomiar_restart_blokade_i_zadanie(self) -> None:
        (self.katalog / "var" / "run").mkdir(parents=True)
        (self.katalog / aktualizacje.SCIEZKA_RESTARTU).write_text("", encoding="utf-8")
        proc = FalszywyProc(self.katalog)
        proc.zapisz("locks", "")
        k = self.kontekst(proc=proc, korzen=self.katalog, wykonawca=wykonawca_symulacji)
        wynik = self.poczekaj_na_pomiar(k)
        self.assertEqual(wynik["liczby"], {"wszystkie": 4, "bezpieczenstwa": 3, "wstrzymane": 4})
        self.assertTrue(wynik["restart"]["potrzebny"])
        self.assertEqual(wynik["apt"], {"zajety": False, "proces": None})
        self.assertEqual(wynik["zadanie"]["stan"], "brak")
        self.assertIsNotNone(wynik["pierwsza_poprawka_od"])
        self.assertTrue((self.u.profil.parent / aktualizacje.PLIK_WIDZIANYCH).is_file())

    def test_blad_symulacji_daje_niedostepna_sekcje_z_reszta_odczytow(self) -> None:
        proc = FalszywyProc(self.katalog)
        proc.zapisz("locks", "")
        k = self.kontekst(proc=proc, korzen=self.katalog, wykonawca=lambda argv, czas_s: (100, "E: Broken packages\n"))
        wynik = self.poczekaj_na_pomiar(k)
        self.assertIs(wynik["dostepne"], False)
        self.assertIn("Broken packages", wynik["powod"])
        self.assertIn("restart", wynik)

    def test_ponowny_pomiar_dopiero_po_zmianie_bazy_dpkg(self) -> None:
        wywolania: list[list[str]] = []

        def zliczajacy(argv: list[str], czas_s: float) -> tuple[int, str]:
            wywolania.append(argv)
            return wykonawca_symulacji(argv, czas_s)

        (self.katalog / "var" / "lib" / "dpkg").mkdir(parents=True)
        baza = self.katalog / aktualizacje.SCIEZKA_BAZY_DPKG
        baza.write_text("", encoding="utf-8")
        proc = FalszywyProc(self.katalog)
        proc.zapisz("locks", "")
        poprzednia: dict[str, Any] = {}
        self.poczekaj_na_pomiar(self.kontekst(proc=proc, korzen=self.katalog, wykonawca=zliczajacy, poprzednia=poprzednia))
        self.assertEqual(len(wywolania), 3)
        aktualizacje.zbierz(self.kontekst(proc=proc, korzen=self.katalog, wykonawca=zliczajacy, poprzednia=poprzednia))
        self.assertEqual(len(wywolania), 3)
        os.utime(baza, (1_800_000_000, 1_800_000_000))
        k = self.kontekst(proc=proc, korzen=self.katalog, wykonawca=zliczajacy, poprzednia=poprzednia)
        aktualizacje.zbierz(k)
        for _ in range(100):
            if len(wywolania) == 6:
                break
            time.sleep(0.02)
        self.assertEqual(len(wywolania), 6)


class TestAlarmowAktualizacji(PrzypadekZKatalogiem):
    def alarmy_aktualizacji(self, bezpieczenstwa: int = 0, od: timedelta | None = None, restart_od: timedelta | None = None) -> list[dict[str, Any]]:
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        stan = stan_zdrowy()
        stan["aktualizacje"] = {
            "dostepne": True, "liczby": {"wszystkie": bezpieczenstwa, "bezpieczenstwa": bezpieczenstwa, "wstrzymane": 0},
            "pierwsza_poprawka_od": iso(k.teraz_unix() - od.total_seconds()) if od is not None else None,
            "restart": {"potrzebny": restart_od is not None, "od": iso(k.teraz_unix() - restart_od.total_seconds()) if restart_od is not None else None, "pakiety": []},
        }
        return [a for a in alarmy.zbierz(k, stan) if a["obszar"] == "aktualizacje"]

    def test_poprawki_do_trzech_dni_nie_daja_alarmu(self) -> None:
        self.assertEqual(self.alarmy_aktualizacji(3, timedelta(days=2, hours=23)), [])

    def test_poprawki_dluzej_niz_trzy_dni_to_ostrzezenie_nie_krytyczny(self) -> None:
        wynik = self.alarmy_aktualizacji(3, timedelta(days=3, hours=1))
        self.assertEqual(len(wynik), 1)
        self.assertEqual((wynik[0]["poziom"], wynik[0]["id"]), ("ostrzezenie", "aktualizacje:bezpieczenstwa:ostrzezenie"))
        self.assertIn("3 poprawki bezpieczeństwa", wynik[0]["tekst"])
        self.assertIn("3 dni 1 godz.", wynik[0]["tekst"])
        self.assertIn("Zainstaluj poprawki bezpieczeństwa", wynik[0]["rada"])

    def test_brak_poprawek_nie_daje_alarmu_mimo_starej_daty(self) -> None:
        self.assertEqual(self.alarmy_aktualizacji(0, timedelta(days=30)), [])

    def test_restart_do_siedmiu_dni_bez_alarmu_potem_ostrzezenie(self) -> None:
        self.assertEqual(self.alarmy_aktualizacji(restart_od=timedelta(days=6, hours=23)), [])
        wynik = self.alarmy_aktualizacji(restart_od=timedelta(days=7, hours=2))
        self.assertEqual([(a["poziom"], a["id"]) for a in wynik], [("ostrzezenie", "aktualizacje:restart:ostrzezenie")])
        self.assertIn("7 dni 2 godz.", wynik[0]["tekst"])

    def test_niedostepna_albo_brakujaca_sekcja_nie_daje_alarmu(self) -> None:
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        stan = stan_zdrowy()
        self.assertEqual([a for a in alarmy.zbierz(k, stan) if a["obszar"] == "aktualizacje"], [])
        stan["aktualizacje"] = {"dostepne": False, "powod": "apt-get nie odpowiada"}
        self.assertEqual([a for a in alarmy.zbierz(k, stan) if a["obszar"] == "aktualizacje"], [])


class PodstawaAkcjiAktualizacji(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.apt_odpowiedz = (0, None)
        self.u.katalog_stanu.mkdir(parents=True, exist_ok=True)
        for modul in ("danaco_diagnostic.aktualizacje.dziennik", "danaco_diagnostic.domeny.aktualizacje.zadanie.dziennik"):
            zalozenie = mock.patch(modul, self.dziennik)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.jednostka_aktywna = False
        self.kod_systemd_run = 0

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[0] == "systemd-run" and self.kod_systemd_run:
            self.polecenia.append(argv)
            return self.kod_systemd_run, "Failed to start transient service unit.\n"
        if "apt-get" in argv and "-s" in argv:
            self.polecenia.append(argv)
            if self.apt_odpowiedz[0] != 0 or self.apt_odpowiedz[1] is not None:
                return self.apt_odpowiedz[0], self.apt_odpowiedz[1] or ""
            return 0, SYMULACJA_ZE_WSTRZYMANYMI if "APT::Get::Always-Include-Phased-Updates=true" in argv else SYMULACJA_DOMYSLNA
        if argv[:2] == ["systemctl", "show"] and "danaco-diagnostic-aktualizacja.service" in argv:
            self.polecenia.append(argv)
            return 0, "active\n" if self.jednostka_aktywna else "inactive\n"
        return super().wykonawca(argv, czas_s)

    def zlecenie(self, slowo: str = "aktualizuj") -> list[str] | None:
        """Polecenie systemd-run z danym słowem (domyślnie zadanie aktualizacji); symulacje apt też idą przez systemd-run."""
        return next((p for p in self.polecenia if p[0] == "systemd-run" and slowo in p), None)

    def zajmij_apt(self) -> Any:
        (self.korzen / "var" / "lib" / "dpkg").mkdir(parents=True, exist_ok=True)
        plik = self.korzen / aktualizacje.SCIEZKI_BLOKAD_APT[0]
        plik.write_text("", encoding="utf-8")
        otwarty = plik.open("w", encoding="utf-8")
        self.addCleanup(otwarty.close)
        fcntl.lockf(otwarty, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return otwarty

    def zapisz_trwajace_zadanie(self) -> None:
        (self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).write_text(json.dumps({"rodzaj": "wszystkie", "stan": "trwa", "start": "2026-10-07T10:00:00Z"}), encoding="utf-8")
        self.jednostka_aktywna = True


class TestAkcjiAktualizacji(PodstawaAkcjiAktualizacji):
    def test_przygotowanie_poprawek_bezpieczenstwa(self) -> None:
        wynik = self.przygotuj("aktualizuj-bezpieczenstwa")
        self.assertEqual((wynik["ryzyko"], wynik["odwracalne"]), ("niskie", "nie"))
        self.assertIn("Zainstalować poprawki bezpieczeństwa na serwerze danaco-nexus?", wynik["opis"])
        szczegoly = {s["etykieta"]: s["wartosc"] for s in wynik["szczegoly"]}
        self.assertEqual(szczegoly["Do zainstalowania"], "3 z 4 aktualizacji")
        self.assertEqual(szczegoly["Wstrzymane przez Ubuntu"], "4")
        self.assertIn("librsvg2-2", szczegoly["Pakiety"])
        self.assertNotIn("alsa-ucm-conf", szczegoly["Pakiety"])
        self.assertNotIn("potwierdzenie_dodatkowe", wynik)
        self.assertTrue(any("Ta strona nie restartuje usług" in o for o in wynik["ostrzezenia"]))

    def test_przygotowanie_wszystkich_ma_wyzsze_ryzyko(self) -> None:
        wynik = self.przygotuj("aktualizuj-wszystkie")
        self.assertEqual(wynik["ryzyko"], "srednie")
        self.assertEqual({s["etykieta"]: s["wartosc"] for s in wynik["szczegoly"]}["Do zainstalowania"], "4")

    def test_przygotowanie_sprawdzenia_nie_liczy_pakietow(self) -> None:
        wynik = self.przygotuj("sprawdz-aktualizacje")
        self.assertEqual(wynik["ryzyko"], "niskie")
        self.assertEqual(wynik["odwracalne"], "tak")
        self.assertFalse(any("apt-get" in p and "-s" in p for p in self.polecenia))

    def test_nic_do_zainstalowania_to_odmowa(self) -> None:
        self.apt_odpowiedz = (0, "Reading package lists...\n0 upgraded, 0 newly installed.\n")
        for akcja in ("aktualizuj-bezpieczenstwa", "aktualizuj-wszystkie"):
            self.assertEqual(self.kod_bledu(self.przygotuj, akcja), "cel-niedozwolony")

    def test_blad_apt_przy_przygotowaniu(self) -> None:
        self.apt_odpowiedz = (100, "E: Broken packages\n")
        self.assertEqual(self.kod_bledu(self.przygotuj, "aktualizuj-wszystkie"), "blad-wykonania")

    def test_wykonanie_zleca_jednostke_i_nie_czeka_na_instalacje(self) -> None:
        token = self.przygotuj("aktualizuj-wszystkie")["token"]
        wynik = self.wykonaj(token)
        self.assertIn("Instalacja ruszyła w tle", wynik["komunikat"])
        polecenie = self.zlecenie()
        self.assertEqual(polecenie[-3:], ["/usr/local/sbin/danaco-diagnostic", "aktualizuj", "wszystkie"])
        self.assertIn("--unit=danaco-diagnostic-aktualizacja", polecenie)
        dane = json.loads((self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).read_text(encoding="utf-8"))
        self.assertEqual((dane["stan"], dane["rodzaj"]), ("trwa", "wszystkie"))
        self.assertTrue(any('"akcja":"aktualizuj-wszystkie"' in linia and '"zdarzenie":"wykonanie"' in linia
                            for linia in (self.katalog / "logi").glob("akcje-*.jsonl").__next__().read_text(encoding="utf-8").splitlines()))

    def test_wykonanie_sprawdzenia_i_poprawek_zlecaja_wlasciwy_rodzaj(self) -> None:
        for akcja, rodzaj in (("sprawdz-aktualizacje", "sprawdz"), ("aktualizuj-bezpieczenstwa", "bezpieczenstwa")):
            self.polecenia.clear()
            (self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).unlink(missing_ok=True)
            self.wykonaj(self.przygotuj(akcja)["token"])
            self.assertEqual(self.zlecenie()[-1], rodzaj)

    def test_odmowa_w_trakcie_instalacji_przy_przygotowaniu_i_wykonaniu(self) -> None:
        token = self.przygotuj("aktualizuj-bezpieczenstwa")["token"]
        self.zapisz_trwajace_zadanie()
        for akcja in ("aktualizuj-bezpieczenstwa", "aktualizuj-wszystkie", "sprawdz-aktualizacje"):
            with self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj(akcja)
            self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
            self.assertIn("Trwa już instalacja aktualizacji", kontekst.exception.komunikat)
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertIsNone(self.zlecenie())

    def test_zajety_apt_daje_komunikat_dla_wlasciciela(self) -> None:
        self.zajmij_apt()
        for akcja in ("aktualizuj-bezpieczenstwa", "aktualizuj-wszystkie", "sprawdz-aktualizacje"):
            with self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj(akcja)
            self.assertEqual(kontekst.exception.komunikat, "Trwa inna instalacja, spróbuj za kilka minut.")

    def test_apt_zajety_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        token = self.przygotuj("aktualizuj-wszystkie")["token"]
        self.zajmij_apt()
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertIsNone(self.zlecenie())

    def test_nieudane_zlecenie_jednostki_to_blad_wykonania(self) -> None:
        token = self.przygotuj("sprawdz-aktualizacje")["token"]
        self.kod_systemd_run = 1
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_akcje_aktualizacji_przyjmuja_tylko_pusty_cel(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "aktualizuj-wszystkie", {"pakiet": "libc6"}), "zle-zadanie")

    def test_akcja_na_drugim_serwerze_idzie_przez_polecenie_podpisane(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": True, "opis": "Zainstalować?", "skutek": "", "ostrzezenia": [], "ryzyko": "niskie", "ryzyko_opis": "x", "odwracalne": "nie",
                                         "cofniecie": "x", "szczegoly": []})
        self.przygotuj("aktualizuj-bezpieczenstwa", serwer="danaco-server")
        serwer, tresc, _ = self.sasiedzi.wyslane[0]
        self.assertEqual((serwer, tresc["akcja"], tresc["tryb"]), ("danaco-server", "aktualizuj-bezpieczenstwa", "przygotuj"))


class TestRestartuPoAktualizacji(PodstawaAkcjiAktualizacji):
    def setUp(self) -> None:
        super().setUp()
        for cel, wartosc in (
            ("danaco_diagnostic.akcje.kontenery.zbierz", {"dostepne": True, "lista": []}),
            ("danaco_diagnostic.akcje.maszyny.zbierz", {"dostepne": True, "strefy": []}),
        ):
            zalozenie = mock.patch(cel, return_value=wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def test_restart_odmawia_w_trakcie_instalacji(self) -> None:
        token = self.przygotuj("restart-serwera")["token"]
        self.zapisz_trwajace_zadanie()
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("restart-serwera")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("Trwa instalacja aktualizacji", kontekst.exception.komunikat)
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertIsNone(self.zlecenie("reboot"))

    def test_restart_odmawia_gdy_apt_zajety_przez_inny_program(self) -> None:
        self.zajmij_apt()
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("restart-serwera")
        self.assertIn("Trwa inna instalacja, spróbuj za kilka minut.", kontekst.exception.komunikat)

    def test_restart_po_zakonczonej_instalacji_przechodzi_bez_wpisywania_nazwy(self) -> None:
        (self.u.katalog_stanu / aktualizacje.PLIK_ZADANIA).write_text(json.dumps({"rodzaj": "wszystkie", "stan": "gotowe", "start": "x", "koniec": "y", "kod": 0}), encoding="utf-8")
        (self.korzen / "var" / "run").mkdir(parents=True)
        (self.korzen / aktualizacje.SCIEZKA_RESTARTU).write_text("", encoding="utf-8")
        przygotowanie = self.przygotuj("restart-serwera")
        self.assertNotIn("potwierdzenie_dodatkowe", przygotowanie)
        szczegoly = {s["etykieta"]: s["wartosc"] for s in przygotowanie["szczegoly"]}
        self.assertTrue(szczegoly["Restart po aktualizacji"].startswith("czeka od "))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("uruchomi się ponownie za 15 sekund", wynik["komunikat"])
        polecenie = self.zlecenie("reboot")
        self.assertIn("--on-active=15", polecenie)

    def test_restart_bez_oczekujacego_restartu_mowi_ze_nie_jest_potrzebny(self) -> None:
        szczegoly = {s["etykieta"]: s["wartosc"] for s in self.przygotuj("restart-serwera")["szczegoly"]}
        self.assertEqual(szczegoly["Restart po aktualizacji"], "nie jest potrzebny")


class TestPolecenieAktualizuj(unittest.TestCase):
    def test_parser_przyjmuje_tylko_znane_rodzaje(self) -> None:
        parser = zbuduj_parser()
        self.assertEqual(parser.parse_args(["aktualizuj", "wszystkie"]).rodzaj, "wszystkie")
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            parser.parse_args(["aktualizuj", "dist-upgrade"])
