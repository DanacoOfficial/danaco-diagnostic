# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import dataclasses
import json
import os
import stat
import time
from pathlib import Path
from unittest import mock

from danaco_diagnostic import permissions as u
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.permissions_previews import WAZNOSC_S, PodgladyUprawnien
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem
from .test_permissions import JA, MOJA_GRUPA, dozwolone_drzewo


class PodstawaDrzewa(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.baza = Path(os.path.realpath(self.katalog))
        self.k = self.baza / "drzewo"
        self.k.mkdir()
        os.chmod(self.k, 0o755)
        self.dziennik = self.baza / "dziennik"
        self.zasady = u.Zasady(dziennik_cofania=str(self.dziennik))
        polityka = dozwolone_drzewo(str(self.baza))
        polityka.start()
        self.addCleanup(polityka.stop)
        for dekorator in (mock.patch.object(u, "konta_dozwolone", lambda: [JA, "root"]), mock.patch.object(u, "grupy_dozwolone", lambda: [MOJA_GRUPA, "root"])):
            dekorator.start()
            self.addCleanup(dekorator.stop)

    def plik(self, nazwa: str, tryb: int = 0o644, tresc: str = "x") -> Path:
        sciezka = self.k / nazwa
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        sciezka.write_text(tresc)
        os.chmod(sciezka, tryb)
        return sciezka

    def tryb(self, sciezka: Path) -> int:
        return os.lstat(sciezka).st_mode & 0o7777

    def ustaw(self, sciezka: Path, **parametry) -> dict:
        st = os.lstat(sciezka)
        return u.ustaw({"sciezka": str(sciezka), "oczekiwany_ino": st.st_ino, "oczekiwany_dev": st.st_dev, **parametry}, self.zasady)

    def podglad(self, sciezka: Path, **parametry) -> dict:
        return u.podglad({"sciezka": str(sciezka), **parametry}, self.zasady)

    def kod(self, funkcja) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja()
        return kontekst.exception.kod


class TestTwardychDowiazan(PodstawaDrzewa):
    def test_cel_z_twardym_dowiazaniem_jest_odrzucony_i_nic_sie_nie_zmienia(self) -> None:
        poza = self.baza / "poza.txt"
        poza.write_text("p")
        os.chmod(poza, 0o644)
        wewnatrz = self.k / "nazwa-w-drzewie"
        os.link(poza, wewnatrz)
        self.assertEqual(self.kod(lambda: self.ustaw(wewnatrz, prawa="777")), "uprawnienia-twarde-dowiazanie")
        self.assertEqual(self.kod(lambda: self.podglad(wewnatrz, prawa="777")), "uprawnienia-twarde-dowiazanie")
        self.assertEqual(self.tryb(poza), 0o644)
        wpis = u.odczyt({"sciezki": [str(wewnatrz)]}, self.zasady)["wpisy"][0]
        self.assertEqual(wpis["odmowa"]["kod"], "uprawnienia-twarde-dowiazanie")
        self.assertIn("twarde dowiązanie", wpis["odmowa"]["komunikat"])

    def test_rekurencja_pomija_pliki_z_wieloma_nazwami(self) -> None:
        poza = self.baza / "wspolny.bin"
        poza.write_text("w")
        os.chmod(poza, 0o644)
        os.link(poza, self.k / "wspolny")
        zwykly = self.plik("zwykly.txt")
        self.plik("a.txt")
        os.link(self.k / "a.txt", self.k / "b.txt")
        parametry = {"rekurencja": True, "zawartosc": {"prawa_plikow": "600"}}
        wynik = self.podglad(self.k, **parametry)
        self.assertEqual(wynik["pominiete"]["twarde_dowiazania"], 3)
        self.assertEqual(wynik["do_zmiany"], {"pliki": 1, "katalogi": 0})
        ustawione = self.ustaw(self.k, podglad_wpisow=2, **parametry)
        self.assertEqual(ustawione["pominiete"]["twarde_dowiazania"], 3)
        self.assertEqual((self.tryb(zwykly), self.tryb(poza), self.tryb(self.k / "a.txt"), self.tryb(self.k / "b.txt")), (0o600, 0o644, 0o644, 0o644))

    def test_plik_zmieniony_w_twarde_dowiazanie_tuz_przed_zmiana_jest_pominiety(self) -> None:
        plik = self.plik("a.txt")
        poza = self.baza / "poza.txt"
        poza.write_text("p")
        os.chmod(poza, 0o644)
        oryginal = os.lstat
        wykonane: list[bool] = []

        def podmiana(sciezka, *argumenty, **nazwane):
            wynik = oryginal(sciezka, *argumenty, **nazwane)
            if sciezka == "a.txt" and nazwane.get("dir_fd") is not None and not wykonane:
                wykonane.append(True)
                os.link(plik, self.baza / "dodatkowa-nazwa")
            return wynik

        with mock.patch.object(os, "lstat", podmiana):
            wynik = self.ustaw(self.k, rekurencja=True, zawartosc={"prawa_plikow": "600"}, podglad_wpisow=2)
        self.assertEqual(wynik["pominiete"]["twarde_dowiazania"], 1)
        self.assertEqual(self.tryb(plik), 0o644)


class TestMontowan(PodstawaDrzewa):
    def test_identyfikator_montowania_prawdziwego_pliku(self) -> None:
        deskryptor = os.open(self.k, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertIsInstance(u.id_montowania(deskryptor), int)
        finally:
            os.close(deskryptor)
        self.assertIsNone(u.id_montowania(10 ** 6))

    def test_katalog_na_innym_montowaniu_tego_samego_dysku_jest_pomijany(self) -> None:
        (self.k / "obcy").mkdir()
        (self.k / "obcy" / "w.txt").write_text("w")
        zwykly = self.plik("zwykly.txt")
        os.chmod(self.k / "obcy" / "w.txt", 0o644)

        def montowanie(deskryptor: int) -> int:
            return 2 if os.readlink(f"/proc/self/fd/{deskryptor}").endswith("/obcy") else 1

        with mock.patch.object(u, "id_montowania", montowanie):
            wynik = self.ustaw(self.k, rekurencja=True, zawartosc={"prawa_plikow": "600", "prawa_katalogow": "700"}, podglad_wpisow=3)
        self.assertEqual(wynik["pominiete"]["inne_systemy"], 1)
        self.assertEqual((self.tryb(zwykly), self.tryb(self.k / "obcy" / "w.txt")), (0o600, 0o644))
        self.assertNotEqual(self.tryb(self.k / "obcy"), 0o700)


class TestBitowSpecjalnych(PodstawaDrzewa):
    def test_zapis_dla_innych_zdejmuje_setuid_i_setgid_z_plikow(self) -> None:
        suid = self.plik("suid", 0o4755)
        sgid = self.plik("sgid", 0o2755)
        spokojny = self.plik("spokojny", 0o4755)
        wynik = self.ustaw(suid, prawa="775")
        self.assertEqual(self.tryb(suid), 0o775)
        self.assertEqual(wynik["uwagi"], [{"kod": "bity-specjalne-zdjete", "liczba": 1, "przyklady": [str(suid)]}])
        self.ustaw(sgid, prawa="757")
        self.assertEqual(self.tryb(sgid), 0o757)
        self.ustaw(spokojny, prawa="750")
        self.assertEqual(self.tryb(spokojny), 0o4750)

    def test_katalog_zachowuje_setgid_przy_zapisie_dla_grupy(self) -> None:
        katalog = self.k / "wspolny"
        katalog.mkdir()
        os.chmod(katalog, 0o2755)
        wynik = self.ustaw(katalog, prawa="775")
        self.assertEqual(self.tryb(katalog), 0o2775)
        self.assertEqual(wynik["uwagi"], [])

    def test_wpis_acl_z_zapisem_zdejmuje_bity_w_podgladzie_i_przy_zmianie(self) -> None:
        plik = self.plik("suid", 0o4750)
        acl = [{"dzialanie": "ustaw", "rodzaj": "grupa", "nazwa": "root", "prawa": 6, "domyslne": False}]
        podglad = self.podglad(plik, acl=acl)
        self.assertEqual([x["kod"] for x in podglad["uwagi"]], ["bity-specjalne-zdjete"])
        self.assertTrue(podglad["bedzie"]["prawa"].startswith("0"))
        try:
            self.ustaw(plik, acl=acl)
        except BladPliku as odmowa:
            if odmowa.kod == "acl-niedostepne":
                self.skipTest("system plików katalogu próbnego nie obsługuje ACL")
            raise
        self.assertEqual(self.tryb(plik) & 0o6000, 0)
        sam_odczyt = [{"dzialanie": "ustaw", "rodzaj": "grupa", "nazwa": "root", "prawa": 4, "domyslne": False}]
        drugi = self.plik("drugi", 0o4750)
        self.ustaw(drugi, acl=sam_odczyt)
        self.assertEqual(self.tryb(drugi) & 0o4000, 0o4000)

    def test_zmiana_wlasciciela_na_roota_ostrzega_przy_wykonywalnym_zapisywalnym(self) -> None:
        plik = self.plik("narzedzie.sh", 0o755)
        zwykly = self.plik("dane.txt", 0o644)
        oryginal = u.wczytaj_stan
        with mock.patch.object(u, "wczytaj_stan", lambda d: dataclasses.replace(oryginal(d), uid=4242)), mock.patch.object(os, "fchown"):
            wynik = self.podglad(plik, wlasciciel="root", prawa="775")
            bez_ostrzezenia = self.podglad(zwykly, wlasciciel="root", prawa="666")
            tylko_wlasciciel = self.podglad(plik, wlasciciel="root")
        self.assertEqual([x["kod"] for x in wynik["uwagi"]], ["root-wykonywalny-zapisywalny"])
        self.assertEqual(bez_ostrzezenia["uwagi"], [])
        self.assertEqual(tylko_wlasciciel["uwagi"], [])


class TestPodgladow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.czas = [1000.0]
        self.podglady = PodgladyUprawnien(lambda: self.czas[0])
        self.parametry = {"sciezka": "/srv/dane", "prawa": "750", "rekurencja": True}
        self.wynik = {"ino": 77, "dev": 5, "wpisy": {"pliki": 3, "katalogi": 1}}

    def odmowa(self, token, serwer="danaco-nexus", parametry=None) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            self.podglady.zuzyj(token, serwer, parametry or self.parametry)
        return kontekst.exception.kod

    def test_token_pasuje_tylko_do_podgladanych_parametrow_i_zuzywa_sie_raz(self) -> None:
        token = self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
        zapis = self.podglady.zuzyj(token, "danaco-nexus", {**self.parametry, "obce": "pole"})
        self.assertEqual((zapis.ino, zapis.urzadzenie, zapis.wpisy), (77, 5, 4))
        self.assertEqual(self.odmowa(token), "podglad-niewazny")

    def test_zmiana_dowolnego_parametru_serwera_albo_sciezki_to_odmowa_i_zuzycie_tokenu(self) -> None:
        for zmiana in ({"prawa": "777"}, {"rekurencja": False}, {"sciezka": "/srv/inne"}, {"wlasciciel": "root"}, {"acl": [{"dzialanie": "usun", "rodzaj": "konto", "nazwa": "x"}]},
                       {"zawartosc": {"prawa_plikow": "600"}}):
            with self.subTest(zmiana=zmiana):
                token = self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
                self.assertEqual(self.odmowa(token, parametry={**self.parametry, **zmiana}), "podglad-niewazny")
                self.assertEqual(self.odmowa(token), "podglad-niewazny")
        token = self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
        self.assertEqual(self.odmowa(token, serwer="danaco-server"), "podglad-niewazny")

    def test_token_wygasa_po_piec_minutach_i_falszywy_nie_dziala(self) -> None:
        token = self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
        self.czas[0] += WAZNOSC_S + 1
        self.assertEqual(self.odmowa(token), "podglad-niewazny")
        token = self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
        identyfikator, podpis = token.split(".")
        for zly in (identyfikator + "." + "0" * 64, "zly", "", None, identyfikator, identyfikator + "." + podpis + "." + podpis):
            with self.subTest(zly=zly):
                self.assertEqual(self.odmowa(zly), "podglad-niewazny")
        self.assertEqual(WAZNOSC_S, 300)

    def test_nowe_wydania_wypieraja_najstarsze_ponad_limit(self) -> None:
        with mock.patch("danaco_diagnostic.permissions_previews.MAKS_TOKENOW", 2):
            pierwszy = self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
            self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
            self.podglady.wydaj("danaco-nexus", self.parametry, self.wynik)
        self.assertEqual(self.odmowa(pierwszy), "podglad-niewazny")


class TestPodgladuWCliencie(PodstawaDrzewa):
    def test_zmiana_bez_podgladu_albo_po_podmianie_wpisu_jest_odrzucona(self) -> None:
        plik = self.plik("a.txt")
        self.assertEqual(self.kod(lambda: u.ustaw({"sciezka": str(plik), "prawa": "600"}, self.zasady)), "brak-podgladu")
        stary = os.lstat(plik)
        os.unlink(plik)
        self.plik("a.txt")
        parametry = {"sciezka": str(plik), "prawa": "600", "oczekiwany_ino": stary.st_ino, "oczekiwany_dev": stary.st_dev}
        if os.lstat(plik).st_ino == stary.st_ino:
            parametry["oczekiwany_ino"] += 1
        self.assertEqual(self.kod(lambda: u.ustaw(parametry, self.zasady)), "zmiana-w-trakcie")
        self.assertEqual(self.tryb(plik), 0o644)

    def test_podglad_zwraca_identyfikatory_i_stan_przed_i_po(self) -> None:
        plik = self.plik("a.txt")
        wynik = self.podglad(plik, prawa="600")
        self.assertEqual((wynik["ino"], wynik["dev"]), (os.lstat(plik).st_ino, os.lstat(plik).st_dev))
        self.assertEqual((wynik["bylo"]["prawa"], wynik["bedzie"]["prawa"]), ("0644", "0600"))
        self.assertEqual(self.tryb(plik), 0o644)


class TestDziennikaCofania(PodstawaDrzewa):
    def linie(self, sciezka: str) -> list[dict]:
        return [json.loads(w) for w in Path(sciezka).read_text(encoding="utf-8").splitlines()]

    def test_dziennik_ma_start_stan_przed_kazdej_zmiany_i_koniec(self) -> None:
        a = self.plik("a.txt")
        self.plik("pod/b.txt", 0o640)
        wynik = self.ustaw(self.k, rekurencja=True, zawartosc={"prawa_plikow": "600", "prawa_katalogow": "700"}, podglad_wpisow=4, id_operacji="abcdef0123456789")
        sciezka = wynik["dziennik_cofania"]
        self.assertTrue(sciezka.endswith("-abcdef0123456789.jsonl"))
        self.assertEqual(stat.S_IMODE(os.stat(sciezka).st_mode), 0o600)
        linie = self.linie(sciezka)
        self.assertEqual([x["zdarzenie"] for x in linie], ["start", "zmiana", "zmiana", "zmiana", "koniec"])
        przed = {x["sciezka"]: x["przed"]["tryb"] for x in linie if x["zdarzenie"] == "zmiana"}
        self.assertEqual(przed[str(a)], "0644")
        self.assertEqual(przed[str(self.k / "pod" / "b.txt")], "0640")
        self.assertEqual(linie[0]["polecenie"]["sciezka"], str(self.k))
        self.assertEqual(linie[-1]["zmieniono"], {"pliki": 2, "katalogi": 1})

    def test_przerwana_praca_zostawia_liste_juz_zmienionych(self) -> None:
        self.plik("a.txt")
        with mock.patch.object(u.Przejscie, "_limity", side_effect=[False, BladPliku("limit-czasu", "Za długo.")]), self.assertRaises(BladPliku):
            self.ustaw(self.k, rekurencja=True, zawartosc={"prawa_plikow": "600"}, prawa="750", podglad_wpisow=2)
        plik = next(self.dziennik.glob("uprawnienia-cofanie-*.jsonl"))
        linie = self.linie(str(plik))
        self.assertEqual([x["zdarzenie"] for x in linie], ["start", "zmiana", "koniec"])
        self.assertEqual(linie[1]["przed"]["tryb"], "0755")
        self.assertIn("Za długo", linie[-1]["przerwane"])

    def test_bez_mozliwosci_zapisu_dziennika_nic_sie_nie_zmienia(self) -> None:
        plik = self.plik("a.txt")
        self.zasady = u.Zasady(dziennik_cofania="/proc/nie-ma/dziennika")
        self.assertEqual(self.kod(lambda: self.ustaw(plik, prawa="600")), "dziennik-cofania")
        self.assertEqual(self.tryb(plik), 0o644)

    def test_stare_pliki_dziennika_sa_rotowane(self) -> None:
        self.dziennik.mkdir()
        stary = self.dziennik / "uprawnienia-cofanie-2020-01-01-aaaaaaaaaaaaaaaa.jsonl"
        stary.write_text("{}\n")
        obcy = self.dziennik / "inny.log"
        obcy.write_text("x")
        dawno = time.time() - 120 * 86400
        os.utime(stary, (dawno, dawno))
        self.ustaw(self.plik("a.txt"), prawa="600")
        self.assertFalse(stary.exists())
        self.assertTrue(obcy.exists())
        with mock.patch.object(u.DziennikCofania, "LICZBA_MAKS", 2):
            for numer in range(3):
                self.ustaw(self.plik(f"n{numer}.txt"), prawa="600")
        self.assertLessEqual(len(list(self.dziennik.glob("uprawnienia-cofanie-*.jsonl"))), 3)

    def test_bledy_pojedynczych_wpisow_maja_sciezke_i_kod(self) -> None:
        self.plik("a.txt")
        self.plik("b.txt")
        with mock.patch.object(os, "fchmod", side_effect=PermissionError(1, "Operacja niedozwolona")):
            wynik = self.ustaw(self.k, rekurencja=True, zawartosc={"prawa_plikow": "600"}, podglad_wpisow=3)
        self.assertEqual(wynik["liczba_bledow"], 2)
        self.assertEqual({(b["sciezka"], b["kod"]) for b in wynik["bledy"]}, {(str(self.k / "a.txt"), "eperm"), (str(self.k / "b.txt"), "eperm")})


class TestWyscigu(PodstawaDrzewa):
    def test_podmiana_katalogu_na_dowiazanie_miedzy_sprawdzeniem_a_otwarciem(self) -> None:
        pod = self.k / "pod"
        pod.mkdir()
        cel = self.baza / "cel"
        cel.mkdir()
        os.chmod(cel, 0o755)
        plik_celu = cel / "ofiara.txt"
        plik_celu.write_text("o")
        os.chmod(plik_celu, 0o644)
        (pod / "w.txt").write_text("w")
        oryginal = os.open
        otwarcia: list[str] = []

        def podmien(nazwa, flagi, *argumenty, **nazwane):
            if nazwa == "pod" and nazwane.get("dir_fd") is not None:
                otwarcia.append(nazwa)
                if len(otwarcia) == 2:
                    os.rename(pod, self.k / "pod-stary")
                    os.symlink(cel, pod)
            return oryginal(nazwa, flagi, *argumenty, **nazwane)

        with mock.patch.object(os, "open", podmien):
            wynik = self.ustaw(self.k, rekurencja=True, zawartosc={"prawa_plikow": "600", "prawa_katalogow": "700"}, podglad_wpisow=3)
        self.assertEqual((self.tryb(cel), self.tryb(plik_celu)), (0o755, 0o644))
        self.assertGreaterEqual(wynik["liczba_bledow"], 1)

    def test_podmiana_skladnika_sciezki_celu_na_dowiazanie(self) -> None:
        pod = self.k / "pod"
        pod.mkdir()
        cel = self.baza / "cel"
        cel.mkdir()
        (cel / "f.txt").write_text("f")
        os.chmod(cel / "f.txt", 0o644)
        (pod / "f.txt").write_text("f")
        oryginal = os.open

        def podmien(nazwa, flagi, *argumenty, **nazwane):
            if nazwa == "pod" and nazwane.get("dir_fd") is not None and not pod.is_symlink():
                os.rename(pod, self.k / "pod-stary")
                os.symlink(cel, pod)
            return oryginal(nazwa, flagi, *argumenty, **nazwane)

        with mock.patch.object(os, "open", podmien), self.assertRaises(BladPliku):
            u.podglad({"sciezka": str(pod / "f.txt"), "prawa": "600"}, self.zasady)
        self.assertEqual(self.tryb(cel / "f.txt"), 0o644)
