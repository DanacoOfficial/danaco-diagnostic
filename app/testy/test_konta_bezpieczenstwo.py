"""Bezpieczeństwo kont serwera: usunięcie konta z katalogiem domowym w koszu, ustawienie hasła bez śladu w odpowiedzi, dzienniku i poleceniu oraz hasło na innym serwerze Danaco."""

import json
import os
import stat
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import eksplorator
from danaco_diagnostic import konta_bezpieczenstwo as kb
from danaco_diagnostic import konta_serwera as ks
from danaco_diagnostic.akcje import Akcje
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from danaco_diagnostic.uwierzytelnianie import Uwierzytelnianie

from .podstawa import ustawienia_probne
from .pomoce.atrapy import PodstawaKont, zapisz

HASLO = "Nowe-Haslo-Testowe-77"
PASSWD_DODATKOWE = "danaco-agent:x:1002:1002::/home/danaco-agent:/bin/bash\ndanaco-diagnostic:x:1050:1050::/home/danaco-diagnostic:/bin/bash\ndanaco-nexus-agent:x:1060:1060::/nonexistent:/usr/sbin/nologin\n"


class PodstawaUsuwania(PodstawaKont):
    def setUp(self) -> None:
        super().setUp()
        zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8") + PASSWD_DODATKOWE)
        self.kosz = self.katalog / "kosz-probny"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-probny"
        nakladka.write_text("#!/bin/sh\n", encoding="utf-8")
        nakladka.chmod(0o755)
        self.nakladka = nakladka
        self.przeniesione: list[str] = []
        self.haslo_z_pliku: list[str] = []
        self.pliki_hasla: list[Path] = []
        for zalozenie in (
            mock.patch.object(kb, "zasady_kosza", side_effect=lambda _: eksplorator.ZasadyKosza(self.nakladka)),
            mock.patch.object(kb, "_wlasciciel", side_effect=lambda _rodzic, nazwa: 1005 if nazwa == "jan" else 1006),
            mock.patch.object(ks, "konto_uslugi", return_value="uslugowe"),
            mock.patch.object(eksplorator, "usun_wpis", side_effect=self.usun_do_kosza),
        ):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def usun_do_kosza(self, katalog: eksplorator.Katalog, nazwa: str, kosz: Any, trwale: bool = False) -> dict[str, Any]:
        self.przeniesione.append("/" + os.path.relpath(katalog.opis(nazwa), self.korzen))
        os.rename(katalog.dostep(nazwa), self.kosz / nazwa)
        return {}

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] == "userdel":
            if self.kod_polecenia:
                return self.kod_polecenia, "userdel: konto jest używane\n"
            if self.zmienia_stan:
                for plik in ("etc/passwd", "etc/shadow", "etc/group"):
                    wiersze = (self.korzen / plik).read_text(encoding="utf-8").splitlines()
                    zapisz(self.korzen, plik, "\n".join(w for w in wiersze if w.split(":")[0] != argv[1]) + "\n")
            return 0, ""
        if argv[:3] == ["sh", "-c", 'exec chpasswd < "$1"']:
            if self.kod_polecenia:
                return self.kod_polecenia, f"chpasswd: odrzucono hasło {Path(argv[4]).read_text(encoding='utf-8').split(':', 1)[1].strip()}\n"
            sciezka = Path(argv[4])
            self.pliki_hasla.append(sciezka)
            tresc = sciezka.read_text(encoding="utf-8")
            self.haslo_z_pliku.append(tresc)
            self.prawa_pliku = stat.S_IMODE(sciezka.stat().st_mode)
            nazwa, _, haslo = tresc.strip().partition(":")
            wiersze = [w.split(":") for w in (self.korzen / "etc/shadow").read_text(encoding="utf-8").splitlines()]
            for w in wiersze:
                if w[0] == nazwa and self.zmienia_stan:
                    w[1] = "$6$sol$" + str(abs(hash(haslo)))
            zapisz(self.korzen, "etc/shadow", "\n".join(":".join(w) for w in wiersze) + "\n")
            return 0, ""
        return super().symuluj(argv)

    def konta(self) -> list[str]:
        return [w.split(":")[0] for w in (self.korzen / "etc/passwd").read_text(encoding="utf-8").splitlines()]


class TestUsunieciaKonta(PodstawaUsuwania):
    def test_opis_ze_skutkami_bez_pola_do_wpisania(self) -> None:
        opis = self.przygotuj(kb.USUN, {"konto": "jan"})
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("wysokie", "czesciowo"))
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertEqual(opis["opis"], "Usunąć konto jan z serwera danaco-nexus?")
        szczegoly = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((szczegoly["Konto"], szczegoly["Katalog domowy"]), ("jan", "/home/jan"))
        self.assertIn("do kosza", " ".join(opis["ostrzezenia"]))

    def test_przygotowanie_niczego_nie_zmienia_i_obcy_token_nie_usuwa(self) -> None:
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token + "x"), "token-niewazny")
        self.assertIn("jan", self.konta())
        self.assertEqual(self.przeniesione, [])

    def test_konto_znika_a_katalog_domowy_trafia_do_kosza_bez_kasowania(self) -> None:
        wynik = self.wykonaj(self.przygotuj(kb.USUN, {"konto": "jan"})["token"])
        self.assertIn("trafił do kosza", wynik["komunikat"])
        self.assertNotIn("jan", self.konta())
        self.assertEqual(self.przeniesione, ["/home/jan"])
        self.assertTrue((self.kosz / "jan" / ".ssh/authorized_keys").is_file())
        polecenie = next(a for a in self.wewnetrzne() if a[0] == "userdel")
        self.assertEqual(polecenie, ["userdel", "jan"])
        self.assertNotIn("-r", polecenie)
        self.assertNotIn("--remove", polecenie)

    def test_konto_bez_katalogu_domowego(self) -> None:
        opis = self.przygotuj(kb.USUN, {"konto": "ola"})
        self.assertIn("nie ma katalogu domowego", " ".join(opis["ostrzezenia"]))
        wynik = self.wykonaj(opis["token"])
        self.assertIn("Nie miało katalogu domowego", wynik["komunikat"])
        self.assertEqual(self.przeniesione, [])

    def test_konta_krytyczne_maja_okno_z_opisem_skutku_zamiast_odmowy(self) -> None:
        oczekiwane = {
            "root": "właściciela albo usługi Danaco", "danaco-official": "właściciela albo usługi Danaco", "danaco-agent": "właściciela albo usługi Danaco",
            "danaco-nexus-agent": "właściciela albo usługi Danaco", "danaco-diagnostic": "właściciela albo usługi Danaco", "danaco-usluga": "konto usługi Danaco",
            "lacznik": "serwery łączą się", "daemon": "poniżej 1000",
        }
        for konto, fragment in oczekiwane.items():
            with self.subTest(konto=konto), mock.patch.object(kb, "_procesy_konta", return_value=0):
                opis = self.przygotuj(kb.USUN, {"konto": konto})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn(fragment, opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
        self.assertEqual(self.przeniesione, [])
        self.assertNotIn("userdel", [a[0] for a in self.wewnetrzne()])

    def test_zwykle_konto_nie_ma_pola_krytycznego_przy_usuwaniu(self) -> None:
        self.assertIsNone(self.przygotuj(kb.USUN, {"konto": "jan"})["krytyczne"])

    def test_konto_krytyczne_da_sie_usunac_gdy_nie_ma_procesow(self) -> None:
        # Liczba procesów konta podstawiona: uid z pliku próbnego odpowiada prawdziwemu kontu serwera, które może mieć uruchomione procesy.
        with mock.patch.object(kb, "_procesy_konta", return_value=0):
            wynik = self.wykonaj(self.przygotuj(kb.USUN, {"konto": "danaco-agent"})["token"])
        self.assertIn("zostało usunięte", wynik["komunikat"])
        self.assertIn(["userdel", "danaco-agent"], self.wewnetrzne())

    def test_konto_na_ktorym_dziala_usluga_ma_okno_z_opisem_skutku(self) -> None:
        with mock.patch.object(ks, "konto_uslugi", return_value="jan"):
            opis = self.przygotuj(kb.USUN, {"konto": "jan"})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("działa usługa diagnostyki", opis["krytyczne"])

    def test_usuniecie_konta_uslugi_diagnostyki_wykonuje_sie(self) -> None:
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        with mock.patch.object(ks, "konto_uslugi", return_value="jan"):
            wynik = self.wykonaj(token)
        self.assertIn("zostało usunięte", wynik["komunikat"])
        self.assertNotIn("jan", self.konta())

    def test_nieistniejace_konto(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, kb.USUN, {"konto": "nie_ma"}), "cel-zmienil-sie")

    def test_zle_cele(self) -> None:
        for cel in ({"konto": "jan;id"}, {"konto": "jan", "x": 1}, {}, None, {"konto": 5}, {"konto": "../root"}):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(self.przygotuj, kb.USUN, cel), "zle-zadanie")

    def test_konto_z_uruchomionymi_procesami(self) -> None:
        proc = self.katalog / "proc-probny"
        zapisz(proc, "321/status", "Name:\tbash\nUid:\t1005\t1005\t1005\t1005\n")
        zapisz(proc, "322/status", "Name:\tinny\nUid:\t1999\t1999\t1999\t1999\n")
        k = Kontekst(self.u, korzen=self.korzen, proc=proc, wykonawca=self.wykonawca)
        with self.assertRaises(Exception) as kontekst:
            kb.przygotuj(k, self.u, kb.USUN, {"konto": "jan"})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("uruchomione procesy (1)", kontekst.exception.komunikat)
        self.assertEqual(kb.przygotuj(k, self.u, kb.USUN, {"konto": "ola"}).opis, "Usunąć konto ola z serwera danaco-nexus?")

    def test_bez_kosza_konto_nie_jest_usuwane(self) -> None:
        with mock.patch.object(kb, "zasady_kosza", return_value=eksplorator.ZasadyKosza(None)):
            self.assertEqual(self.kod_bledu(self.przygotuj, kb.USUN, {"konto": "jan"}), "cel-niedozwolony")
        self.assertIn("jan", self.konta())

    def test_katalog_domowy_innego_wlasciciela_albo_dowiazanie(self) -> None:
        with mock.patch.object(kb, "_wlasciciel", return_value=4321):
            self.assertEqual(self.kod_bledu(self.przygotuj, kb.USUN, {"konto": "jan"}), "cel-niedozwolony")
        zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8") + "dowiazane:x:1300:1300::/home/dowiazane:/bin/bash\n")
        (self.korzen / "home/dowiazane").symlink_to(self.korzen / "home/jan")
        self.assertEqual(self.kod_bledu(self.przygotuj, kb.USUN, {"konto": "dowiazane"}), "cel-niedozwolony")

    def test_katalogi_systemowe_nie_sa_przenoszone(self) -> None:
        zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8") + "dziwne:x:1301:1301::/:/bin/bash\nwspolne:x:1302:1302::/home:/bin/bash\n")
        for konto in ("dziwne", "wspolne"):
            with self.subTest(konto=konto):
                self.assertIn("nie ma katalogu domowego", " ".join(self.przygotuj(kb.USUN, {"konto": konto})["ostrzezenia"]))

    def test_nobody_i_konta_powyzej_zakresu_uzytkownikow_maja_okno_z_opisem_skutku(self) -> None:
        zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8") + "nobody:x:65534:65534::/nonexistent:/usr/sbin/nologin\nwysokie:x:65600:65600::/home/wysokie:/bin/bash\n")
        for konto in ("nobody", "wysokie"):
            # Liczba procesów konta podstawiona: na prawdziwym serwerze `nobody` ma uruchomione procesy i bez tego usunięcie byłoby odrzucone.
            with self.subTest(konto=konto), mock.patch.object(kb, "_procesy_konta", return_value=0):
                opis = self.przygotuj(kb.USUN, {"konto": konto})
                self.assertIn("konto systemowe", opis["krytyczne"])
                haslo = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": kb.USTAW_HASLO, "cel": {"konto": konto}, "sekret": HASLO}, "10.0.0.1")
                self.assertEqual(haslo["ryzyko"], "wysokie")
                self.assertIn("konto systemowe", haslo["krytyczne"])
        self.assertNotIn("userdel", [a[0] for a in self.wewnetrzne()])

    def test_katalog_domowy_wspolny_z_innym_kontem_nie_trafia_do_kosza(self) -> None:
        zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8")
               + "wspolny:x:1310:1310::/home/jan/:/bin/bash\npodrzedny:x:1311:1311::/home/jan/projekt:/bin/bash\n")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(kb.USUN, {"konto": "jan"})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("wspolny", kontekst.exception.komunikat)
        self.assertEqual(self.przeniesione, [])
        self.assertIn("jan", self.konta())

    def test_blad_polecenia_nie_rusza_katalogu(self) -> None:
        self.kod_polecenia = 8
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")
        self.assertEqual(self.przeniesione, [])
        self.assertIn("jan", self.konta())

    def test_polecenie_bez_skutku_jest_bledem(self) -> None:
        self.zmienia_stan = False
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")
        self.assertEqual(self.przeniesione, [])

    def test_blad_przeniesienia_do_kosza_opisuje_stan_po_usunieciu_konta(self) -> None:
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        with mock.patch.object(eksplorator, "usun_wpis", side_effect=eksplorator.BladPliku("usuwanie-nieudane", "brak miejsca")):
            with self.assertRaises(Exception) as kontekst:
                self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("zostało usunięte", kontekst.exception.komunikat)
        self.assertIn("/home/jan", kontekst.exception.komunikat)

    def test_dziennik_ma_wpis_o_usunieciu(self) -> None:
        self.wykonaj(self.przygotuj(kb.USUN, {"konto": "jan"})["token"])
        wpis = next(w for w in self.dziennik.ostatnie_akcje(10) if w["akcja"] == kb.USUN and w["zdarzenie"] == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["cel"]), ("ok", {"konto": "jan"}))


class TestUstawieniaHasla(PodstawaUsuwania):
    def przygotuj_haslo(self, konto: str = "jan", haslo: Any = HASLO, serwer: str = "danaco-nexus") -> dict[str, Any]:
        return self.akcje.przygotuj({"serwer": serwer, "akcja": kb.USTAW_HASLO, "cel": {"konto": konto}, "sekret": haslo}, "10.0.0.1")

    def hash_hasla(self, konto: str = "jan") -> str:
        return next(w.split(":")[1] for w in (self.korzen / "etc/shadow").read_text(encoding="utf-8").splitlines() if w.split(":")[0] == konto)

    def test_hasla_nie_ma_w_odpowiedzi_ani_w_dzienniku_ani_w_adresie_polecenia(self) -> None:
        przed = self.hash_hasla()
        opis = self.przygotuj_haslo()
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        wynik = self.wykonaj(opis["token"])
        self.assertNotEqual(self.hash_hasla(), przed)
        self.assertIn("Hasło konta jan zostało ustawione", wynik["komunikat"])
        self.assertNotIn(HASLO, json.dumps([opis, wynik], ensure_ascii=False))
        self.assertNotIn(HASLO, json.dumps(self.polecenia, ensure_ascii=False))
        self.assertNotIn(HASLO, json.dumps(self.dziennik.ostatnie_akcje(50), ensure_ascii=False))
        self.assertNotIn(HASLO, " ".join(t for _, t in self.wpisy))
        for plik in (self.katalog / "logi").glob("*"):
            self.assertNotIn(HASLO, plik.read_text(encoding="utf-8", errors="replace"))

    def test_haslo_idzie_plikiem_0600_ktory_znika(self) -> None:
        self.wykonaj(self.przygotuj_haslo()["token"])
        self.assertEqual(self.haslo_z_pliku, [f"jan:{HASLO}\n"])
        self.assertEqual(self.prawa_pliku, 0o600)
        self.assertTrue(all(not p.exists() for p in self.pliki_hasla))
        self.assertEqual(list((self.katalog / "stan").glob(".haslo-*")), [])

    def test_blad_polecenia_nie_powtarza_hasla(self) -> None:
        self.kod_polecenia = 1
        with self.assertRaises(Exception) as kontekst:
            self.wykonaj(self.przygotuj_haslo()["token"])
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertNotIn(HASLO, kontekst.exception.komunikat)
        self.assertEqual(list((self.katalog / "stan").glob(".haslo-*")), [])
        self.assertNotIn(HASLO, json.dumps(self.dziennik.ostatnie_akcje(50), ensure_ascii=False))

    def test_obcy_token_nie_ustawia_hasla(self) -> None:
        przed = self.hash_hasla()
        token = self.przygotuj_haslo()["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token + "x"), "token-niewazny")
        self.assertEqual((self.hash_hasla(), self.haslo_z_pliku), (przed, []))

    def test_haslo_przechodzi_tylko_przez_token_tej_akcji(self) -> None:
        opis = self.przygotuj_haslo()
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"] + "x"), "token-niewazny")
        self.assertEqual(self.haslo_z_pliku, [])

    def test_walidacja_hasla(self) -> None:
        for haslo in (None, 12345678901234, "krotkie", "x" * 129, "dobre-haslo-\nnowa linia", " spacja-na-poczatku-1", "Zawiera-jan-w-hasle-1"):
            with self.subTest(haslo=str(haslo)[:20]):
                with self.assertRaises(Exception) as kontekst:
                    self.przygotuj_haslo(haslo=haslo)
                self.assertEqual(kontekst.exception.kod, "zle-zadanie")
                if isinstance(haslo, str):
                    self.assertNotIn(haslo, kontekst.exception.komunikat)

    def test_sekret_tylko_dla_akcji_ktora_go_wymaga(self) -> None:
        with self.assertRaises(Exception) as kontekst:
            self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "zablokuj-konto", "cel": {"konto": "jan"}, "sekret": HASLO}, "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        self.assertNotIn(HASLO, json.dumps(self.dziennik.ostatnie_akcje(50), ensure_ascii=False))

    def test_konta_krytyczne_dostaja_haslo_po_oknie_z_opisem_skutku(self) -> None:
        for konto in ("root", "danaco-official", "danaco-usluga", "lacznik", "daemon"):
            with self.subTest(konto=konto):
                opis = self.przygotuj_haslo(konto=konto)
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertTrue(opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
        self.assertEqual(self.haslo_z_pliku, [])

    def test_haslo_konta_krytycznego_ustawia_sie(self) -> None:
        wynik = self.wykonaj(self.przygotuj_haslo(konto="danaco-official")["token"])
        self.assertEqual(wynik["komunikat"], "Hasło konta danaco-official zostało ustawione.")
        self.assertEqual(self.haslo_z_pliku, [f"danaco-official:{HASLO}\n"])

    def test_hasla_nie_ma_w_repr_tokenu_i_kontekstu(self) -> None:
        opis = self.przygotuj_haslo()
        self.assertNotIn(HASLO, repr(self.uw._tokeny[opis["token"]]))
        self.assertEqual(self.uw._tokeny[opis["token"]].sekret, HASLO)
        k = Kontekst(self.u, sekret_zadania=HASLO, zrodlo_zadania="10.0.0.1")
        self.assertNotIn(HASLO, repr(k))
        self.assertNotIn(HASLO, str(k))

    def test_haslo_nie_trafia_do_odpowiedzi_ani_dziennika_takze_przy_odmowie(self) -> None:
        odpowiedzi = []
        for konto in ("jan", "root"):
            try:
                odpowiedzi.append(self.przygotuj_haslo(konto=konto))
            except BladAkcji as blad:
                odpowiedzi.append(blad.komunikat)
        opis = self.przygotuj_haslo()
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(opis["token"] + "x")
        odpowiedzi.append(kontekst.exception.komunikat)
        odpowiedzi.append(self.wykonaj(self.przygotuj_haslo()["token"]))
        self.assertNotIn(HASLO, json.dumps(odpowiedzi, ensure_ascii=False, default=str))
        self.assertNotIn(HASLO, json.dumps(self.dziennik.ostatnie_akcje(100), ensure_ascii=False))

    def test_system_nie_zmienil_hasla(self) -> None:
        self.zmienia_stan = False
        with self.assertRaises(Exception) as kontekst:
            self.wykonaj(self.przygotuj_haslo()["token"])
        self.assertIn("się nie zmieniło", kontekst.exception.komunikat)


class TestHaslaNaDrugimSerwerze(PodstawaUsuwania):
    OPIS = {
        "ok": True, "opis": "Ustawić nowe hasło konta jan na serwerze danaco-server?", "skutek": "", "ostrzezenia": ["x"], "ryzyko": "wysokie", "ryzyko_opis": "Wysokie ryzyko — x",
        "odwracalne": "nie", "cofniecie": "Nie.", "szczegoly": [],
    }

    def test_haslo_wychodzi_do_drugiego_serwera_dopiero_przy_wykonaniu(self) -> None:
        self.sasiedzi.odpowiedzi = [self.OPIS, {"ok": True, "komunikat": "Hasło konta jan zostało ustawione.", "szczegoly": {"konto": "jan"}}]
        zadanie = {"serwer": "danaco-server", "akcja": kb.USTAW_HASLO, "cel": {"konto": "jan"}, "sekret": HASLO}
        token = self.akcje.przygotuj(zadanie, "10.0.0.1")["token"]
        self.assertNotIn("sekret", self.sasiedzi.wyslane[0][1])
        self.wykonaj(token)
        self.assertEqual(self.sasiedzi.wyslane[1][1]["sekret"], HASLO)
        self.assertNotIn(HASLO, json.dumps(self.dziennik.ostatnie_akcje(50), ensure_ascii=False))

    def test_odbiorca_podpisanego_polecenia_ustawia_haslo_i_nie_loguje_go(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        odbiorca = Akcje(ustawienia, Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix), self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        przed = self.shadow_jana()
        tresc, podpis = self.uw.podpisz({"akcja": kb.USTAW_HASLO, "cel": {"konto": "jan"}, "tryb": "wykonaj", "sekret": HASLO, "zrodlo_wlasciciela": "10.0.0.1"})
        self.assertEqual(odbiorca.wykonaj_podpisane(tresc, podpis, "10.77.0.2")["komunikat"], "Hasło konta jan zostało ustawione.")
        self.assertNotEqual(self.shadow_jana(), przed)
        self.assertNotIn(HASLO, json.dumps(self.dziennik.ostatnie_akcje(50), ensure_ascii=False))

    def test_odbiorca_odrzuca_zle_haslo_bez_powtarzania_go(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        odbiorca = Akcje(ustawienia, Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix), self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        tresc, podpis = self.uw.podpisz({"akcja": kb.USTAW_HASLO, "cel": {"konto": "jan"}, "tryb": "wykonaj", "sekret": "za-krotkie", "zrodlo_wlasciciela": "10.0.0.1"})
        with self.assertRaises(Exception) as kontekst:
            odbiorca.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        self.assertNotIn("za-krotkie", json.dumps(self.dziennik.ostatnie_akcje(50), ensure_ascii=False))

    def shadow_jana(self) -> str:
        return next(w for w in (self.korzen / "etc/shadow").read_text(encoding="utf-8").splitlines() if w.startswith("jan:"))


if __name__ == "__main__":
    unittest.main()
