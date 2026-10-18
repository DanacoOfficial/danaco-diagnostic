import os
from unittest import mock

from danaco_diagnostic import eksplorator, git_repozytorium, repozytorium_konfiguracji, wdrozenie_konfiguracji
from danaco_diagnostic.eksplorator import BladPliku

from .pomoce.repozytorium_probne import KATALOG, KONTO_WLASCICIELA, PLIK_SUDOERS, SUDOERS_TRESC, SUDOERS_ZMIENIONY, PrzypadekZRepozytorium

ZYWY = f"{KATALOG}/rules/zywy.conf"
ZWYKLY = f"{KATALOG}/rules/zwykly.conf"


class PodstawaKonfiguracji(PrzypadekZRepozytorium):
    def kod(self, operacja: str, parametry: dict | None = None, tresc: str = "") -> str:
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj(operacja, parametry, tresc)
        return kontekst.exception.kod

    def zapisz_pomyslnie(self, sciezka: str, tresc: str, **dodatkowe) -> dict:
        wersja = self.wykonaj("plik", {"sciezka": sciezka})["zmieniono_ns"]
        return self.wykonaj("zapisz", {"sciezka": sciezka, "komunikat": "Zmiana pliku", "zmieniono_ns": wersja, **dodatkowe}, tresc)


class TestOdczytow(PodstawaKonfiguracji):
    def test_stan_pokazuje_galaz_autora_i_katalogi_z_narzedziami(self) -> None:
        stan = self.wykonaj("stan")
        self.assertEqual((stan["galaz"], stan["czysto"], stan["autor"]["nazwa"]), ("main", True, "Danaco Admin"))
        self.assertEqual([k["nazwa"] for k in stan["katalogi"]], [KATALOG])
        self.assertEqual(stan["katalogi"][0]["wdrozenie"], True)
        self.assertIn("sekrety", stan["katalogi"][0]["testy"])

    def test_pliki_robocze_i_z_rewizji_bez_secrets(self) -> None:
        self.assertNotIn("secrets/token", self.wykonaj("pliki")["pliki"])
        stara = self.git("rev-parse", "HEAD~1")
        wynik = self.wykonaj("pliki", {"rewizja": stara, "prefiks": f"{KATALOG}/rules"})
        self.assertEqual((wynik["rewizja"], len(wynik["pliki"])), (stara, 3))
        self.assertEqual(self.kod("pliki", {"prefiks": "secrets"}), "sciezka-chroniona")

    def test_plik_z_wersja_miejscami_wdrozenia_i_ryzykiem(self) -> None:
        wynik = self.wykonaj("plik", {"sciezka": ZYWY})
        self.assertEqual((wynik["tresc"], wynik["rewizja"], wynik["niezatwierdzony"], wynik["katalog"]), ("a=1\n", "robocza", False, KATALOG))
        self.assertEqual(wynik["miejsca"], [{"plik_na_serwerze": f"{self.zywe}/zywy.conf", "tryb": "dowiazanie"}])
        self.assertEqual([r["rodzaj"] for r in wynik["ryzyka"]], ["na-zywo"])
        self.assertRegex(wynik["zmieniono_ns"], r"^\d+-\d+-\d+-\d+$")

    def test_manifest_uwzglednia_serwer_gwiazdke_i_katalogi(self) -> None:
        self.zapisz_plik(f"{KATALOG}/rules/tylko-server.conf", "s=1\n")
        self.assertEqual(self.wykonaj("plik", {"sciezka": f"{KATALOG}/rules/tylko-server.conf"})["miejsca"], [])
        miejsca = self.wykonaj("plik", {"sciezka": f"{KATALOG}/skrypty/uruchom.sh"})["miejsca"]
        self.assertEqual(miejsca, [{"plik_na_serwerze": f"{self.zywe}/skrypty/uruchom.sh", "tryb": "dowiazanie"}])
        sudoers = self.wykonaj("plik", {"sciezka": PLIK_SUDOERS})
        self.assertEqual([r["rodzaj"] for r in sudoers["ryzyka"]], ["krytyczny"])
        self.assertEqual(self.wykonaj("plik", {"sciezka": f"{KATALOG}/rules/dane.json"})["miejsca"], [])
        self.assertEqual(self.wykonaj("plik", {"sciezka": "README.md"})["katalog"], None)

    def test_plik_w_rewizji_i_odmowy(self) -> None:
        stara = self.git("rev-parse", "HEAD~1")
        self.assertEqual(self.wykonaj("plik", {"sciezka": ZWYKLY, "rewizja": stara})["tresc"], "x=1\ny=2\nz=3\n")
        self.assertNotIn("zmieniono_ns", self.wykonaj("plik", {"sciezka": ZWYKLY, "rewizja": stara}))
        self.assertEqual(self.kod("plik", {"sciezka": "nie/ma.txt"}), "nie-ma")
        self.assertEqual(self.kod("plik", {"sciezka": "secrets/token"}), "sciezka-chroniona")
        self.assertEqual(self.kod("plik", {"sciezka": ".git/config"}), "sciezka-chroniona")
        self.assertEqual(self.kod("plik", {"sciezka": "../poza"}), "sciezka-niepoprawna")
        self.assertEqual(self.kod("plik", {"sciezka": "README.md", "rewizja": "--help"}), "rewizja-niepoprawna")

    def test_plik_ignorowany_i_binarny_sa_niedostepne(self) -> None:
        self.zapisz_plik("secrets-kopia/x", "x\n")
        self.zapisz_plik(".gitignore", "/secrets/\n/ukryty.txt\n")
        self.zapisz_plik("ukryty.txt", "u\n")
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("plik", {"sciezka": "ukryty.txt"})
        self.assertEqual(kontekst.exception.kod, "sciezka-chroniona")
        self.assertIn("wykluczony z repozytorium (wpis w .gitignore)", kontekst.exception.komunikat)
        (self.korzen / "obraz.bin").write_bytes(b"\x89PNG\x00\x01")
        self.assertEqual(self.kod("plik", {"sciezka": "obraz.bin"}), "plik-binarny")
        self.assertEqual(self.wykonaj("plik", {"sciezka": "README.md", "rewizja": self.git("rev-parse", "HEAD~1")})["tresc"], "opis\n")
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("plik", {"sciezka": f"{KATALOG}/rules/nie-ma.conf", "rewizja": self.git("rev-parse", "HEAD")})
        self.assertEqual(kontekst.exception.kod, "nie-ma")
        self.assertIn("w wersji ", kontekst.exception.komunikat)
        self.assertNotIn("rewizji", kontekst.exception.komunikat)

    def test_historia_zmiana_i_roznica(self) -> None:
        historia = self.wykonaj("historia", {"sciezka": ZWYKLY})
        self.assertEqual([w["temat"] for w in historia["wpisy"]], ["Zmiana y", "Pierwsza rewizja"])
        self.assertEqual(self.wykonaj("historia", {"limit": 1})["wiecej"], True)
        self.assertEqual(self.kod("historia", {"limit": "5"}), "dane-niepoprawne")
        self.assertEqual(self.kod("historia", {"limit": True}), "dane-niepoprawne")
        zmiana = self.wykonaj("zmiana", {"rewizja": historia["wpisy"][0]["rewizja"]})
        self.assertEqual(zmiana["pliki"][0]["sciezka"], ZWYKLY)
        roznica = self.wykonaj("roznica", {"sciezka": ZWYKLY, "od": historia["wpisy"][1]["rewizja"], "do": historia["wpisy"][0]["rewizja"]})
        self.assertEqual((roznica["dodane"], roznica["usuniete"], roznica["rodzaj"]), (1, 1, "zmieniony"))
        self.assertEqual([w["x"] for w in roznica["wiersze"] if w["t"] in "+-"], ["y=2", "y=22"])

    def test_roznica_z_drzewem_roboczym_i_podgladem_calego_pliku(self) -> None:
        bez_zmian = self.wykonaj("roznica", {"sciezka": ZWYKLY})
        self.assertEqual((bez_zmian["rodzaj"], len(bez_zmian["wiersze"]), bez_zmian["do"]["rewizja"]), ("bez-zmian", 3, "robocza"))
        self.zapisz_plik(ZWYKLY, "x=1\ny=22\nz=3\nnowy=4\n")
        wynik = self.wykonaj("roznica", {"sciezka": ZWYKLY})
        self.assertEqual((wynik["rodzaj"], wynik["dodane"], wynik["od"]["rewizja"]), ("zmieniony", 1, self.git("rev-parse", "HEAD")))
        self.assertIn("zmieniono_ns", wynik["do"])
        self.assertEqual(len(self.wykonaj("roznica", {"sciezka": ZWYKLY, "kontekst": 0})["wiersze"]), 2)
        self.assertEqual(self.kod("roznica", {"sciezka": ZWYKLY, "kontekst": -1}), "dane-niepoprawne")

    def test_roznica_plikow_dodanych_usunietych_i_przeniesionych(self) -> None:
        self.zapisz_plik("nowy.txt", "n\n")
        self.assertEqual(self.wykonaj("roznica", {"sciezka": "nowy.txt"})["rodzaj"], "dodany")
        os.remove(self.korzen / ZYWY)
        usuniety = self.wykonaj("roznica", {"sciezka": ZYWY})
        self.assertEqual((usuniety["rodzaj"], usuniety["do"]["istnieje"]), ("usuniety", False))
        self.assertEqual(self.kod("roznica", {"sciezka": "nie/ma.txt"}), "nie-ma")
        self.git("mv", ZWYKLY, f"{KATALOG}/rules/inna.conf")
        self.git("commit", "-q", "-m", "Przeniesienie")
        przeniesiony = self.wykonaj("roznica", {"sciezka": f"{KATALOG}/rules/inna.conf", "od": "HEAD~1", "do": "HEAD", "od_sciezka": ZWYKLY})
        self.assertEqual((przeniesiony["rodzaj"], przeniesiony["dodane"]), ("bez-zmian", 0))

    def test_nieznana_operacja_i_zle_parametry(self) -> None:
        self.assertEqual(self.kod("zniszcz"), "operacja-nieznana")
        wykonawca = repozytorium_konfiguracji.wykonawca(lambda *a: None, self.konfiguracja)
        with self.assertRaises(BladPliku):
            wykonawca("konfig-stan", ["nie", "slownik"], None, None, None)
        self.assertIsNone(wykonawca("pobierz", {}, None, None, None))


class TestSprawdzaniaZapisu(PodstawaKonfiguracji):
    def test_podglad_zmiany_kontrola_i_ryzyka_bez_zmiany_pliku(self) -> None:
        wynik = self.wykonaj("sprawdz", {"sciezka": ZYWY}, "a=2\n")
        self.assertEqual((wynik["kontrola"]["ok"], wynik["wymaga_potwierdzenia"], wynik["roznica"]["dodane"]), (True, True, 1))
        self.assertEqual(self.odczytaj(ZYWY), "a=1\n")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_blad_skladni_jest_widoczny_w_ocenie(self) -> None:
        wynik = self.wykonaj("sprawdz", {"sciezka": f"{KATALOG}/rules/dane.json"}, '{"a": ')
        self.assertFalse(wynik["kontrola"]["ok"])
        self.assertEqual(wynik["kontrola"]["rodzaj"], "json")

    def test_sekret_w_nowej_tresci_wymaga_potwierdzenia_ale_stary_nie(self) -> None:
        klucz = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2"
        wynik = self.wykonaj("sprawdz", {"sciezka": ZWYKLY}, f"token={klucz}\n")
        self.assertEqual([r["rodzaj"] for r in wynik["ryzyka"] if r["wymaga_potwierdzenia"]], ["sekret"])
        self.zapisz_plik(ZWYKLY, f"token={klucz}\n")
        self.git("commit", "-q", "-am", "Wzorzec w pliku")
        ponownie = self.wykonaj("sprawdz", {"sciezka": ZWYKLY}, f"token={klucz}\nx=1\n")
        self.assertFalse(ponownie["wymaga_potwierdzenia"])

    def test_za_duza_tresc_i_binarna_tresc(self) -> None:
        with mock.patch.object(eksplorator, "MAKS_TEKST_B", 10):
            self.assertEqual(self.kod("sprawdz", {"sciezka": ZWYKLY}, "x" * 20), "za-duzy")
        wynik = self.wykonaj("sprawdz", {"sciezka": ZWYKLY}, b"\x00\x01")
        self.assertFalse(wynik["kontrola"]["ok"])
        self.assertIsNone(wynik["roznica"])


class TestZapisu(PodstawaKonfiguracji):
    def test_zapis_zatwierdza_plik_jako_wlasciciel_i_zwraca_wynik(self) -> None:
        wynik = self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n")
        self.assertEqual((wynik["status"], wynik["zapisano"], wynik["galaz"], wynik["testy"], wynik["wdrozenie"]), ("zapisano", True, "main", None, None))
        self.assertEqual(wynik["sciezka_bezwzgledna"], str(self.korzen / ZWYKLY))
        self.assertEqual(self.git("rev-parse", "HEAD"), wynik["rewizja"])
        self.assertEqual(self.git("log", "-1", "--format=%s|%an|%ae"), "Zmiana pliku|Danaco Admin|wlasciciel@example.pl")
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=2\nz=33\n")
        self.assertEqual(self.git("status", "--porcelain"), "")
        odczyt = self.wykonaj("plik", {"sciezka": ZWYKLY})
        self.assertEqual(odczyt["zmieniono_ns"], wynik["zmieniono_ns"])

    def test_nowy_plik_i_nowy_plik_w_nieistniejacym_katalogu(self) -> None:
        wynik = self.wykonaj("zapisz", {"sciezka": f"{KATALOG}/rules/nowy.conf", "komunikat": "Nowy plik"}, "n=1\n")
        self.assertEqual(wynik["status"], "zapisano")
        self.assertEqual(self.git("show", "--name-status", "--format=", "HEAD"), f"A\t{KATALOG}/rules/nowy.conf")
        self.assertEqual(self.kod("zapisz", {"sciezka": f"{KATALOG}/brak/nowy.conf", "komunikat": "x"}, "n=1\n"), "nie-ma")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_zapis_wymaga_komunikatu_wersji_i_zgodnych_typow(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "zmieniono_ns": wersja}, "x\n"), "dane-niepoprawne")
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "zmieniono_ns": wersja, "komunikat": "  "}, "x\n"), "dane-niepoprawne")
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "zmieniono_ns": "zla", "komunikat": "x"}, "x\n"), "dane-niepoprawne")
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "zmieniono_ns": wersja, "komunikat": "x", "wdroz": "tak"}, "x\n"), "dane-niepoprawne")
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "zmieniono_ns": wersja, "komunikat": "x", "testy": "tak"}, "x\n"), "dane-niepoprawne")
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=22\nz=3\n")

    def test_zmiana_pliku_po_otwarciu_blokuje_zapis_bez_utraty_cudzej_zmiany(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        self.zapisz_plik(ZWYKLY, "x=1\ny=22\nz=3\ninna=osoba\n")
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "zmieniono_ns": wersja, "komunikat": "Moja"}, "moje\n"), "plik-zmieniony")
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=22\nz=3\ninna=osoba\n")
        self.assertEqual(self.rewizje()[0], "Zmiana y")

    def test_istniejacy_plik_bez_wersji_nie_jest_nadpisany(self) -> None:
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "komunikat": "x"}, "x\n"), "istnieje")

    def test_blad_skladni_odrzuca_zapis_przed_zmiana_pliku(self) -> None:
        sciezka = f"{KATALOG}/rules/dane.json"
        wersja = self.wykonaj("plik", {"sciezka": sciezka})["zmieniono_ns"]
        with self.assertRaises(BladPliku) as k:
            self.wykonaj("zapisz", {"sciezka": sciezka, "komunikat": "Zepsute", "zmieniono_ns": wersja}, '{"a": \n')
        self.assertEqual(k.exception.kod, "walidacja-nieudana")
        self.assertIn("wiersz", k.exception.komunikat)
        self.assertEqual(self.odczytaj(sciezka), '{"a": 1}\n')
        self.assertEqual(self.rewizje()[0], "Zmiana y")

    def test_pominiecie_kontroli_wymaga_potwierdzenia_sciezka(self) -> None:
        sciezka = f"{KATALOG}/rules/dane.json"
        wersja = self.wykonaj("plik", {"sciezka": sciezka})["zmieniono_ns"]
        parametry = {"sciezka": sciezka, "komunikat": "Mimo bledu", "zmieniono_ns": wersja, "pomin_kontrole": True}
        wynik = self.wykonaj("zapisz", parametry, '{"a": \n')
        self.assertEqual((wynik["status"], wynik["zapisano"]), ("wymaga-potwierdzenia", False))
        self.assertEqual(self.odczytaj(sciezka), '{"a": 1}\n')
        self.assertEqual(self.wykonaj("zapisz", {**parametry, "potwierdzam": sciezka}, '{"a": \n')["status"], "zapisano")

    def test_plik_dowiazany_na_zywo_wymaga_potwierdzenia_dokladna_sciezka(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZYWY})["zmieniono_ns"]
        parametry = {"sciezka": ZYWY, "komunikat": "Zmiana na zywo", "zmieniono_ns": wersja}
        wynik = self.wykonaj("zapisz", parametry, "a=2\n")
        self.assertEqual((wynik["status"], wynik["zapisano"], wynik["ryzyka"][0]["rodzaj"]), ("wymaga-potwierdzenia", False, "na-zywo"))
        self.assertIn("od razu", wynik["komunikat"])
        self.assertEqual(self.wykonaj("zapisz", {**parametry, "potwierdzam": "inny/plik"}, "a=2\n")["status"], "wymaga-potwierdzenia")
        self.assertEqual(self.odczytaj(ZYWY), "a=1\n")
        self.assertEqual(self.rewizje()[0], "Zmiana y")
        zapisany = self.wykonaj("zapisz", {**parametry, "potwierdzam": ZYWY}, "a=2\n")
        self.assertEqual(zapisany["status"], "zapisano")
        self.assertEqual(self.odczytaj(ZYWY), "a=2\n")

    def test_plik_krytyczny_przechodzi_sprawdzenie_programem_przed_zapisem(self) -> None:
        sciezka = PLIK_SUDOERS
        wersja = self.wykonaj("plik", {"sciezka": sciezka})["zmieniono_ns"]
        parametry = {"sciezka": sciezka, "komunikat": "Sudoers", "zmieniono_ns": wersja}
        self.assertEqual(self.wykonaj("zapisz", parametry, SUDOERS_ZMIENIONY)["status"], "wymaga-potwierdzenia")
        with mock.patch.object(eksplorator, "_sprawdz_krytyczny", side_effect=BladPliku("walidacja-nieudana", "visudo odrzucił zmianę")) as sprawdz:
            with self.assertRaises(BladPliku) as k:
                self.wykonaj("zapisz", {**parametry, "potwierdzam": sciezka}, "zepsute\n")
        self.assertEqual(k.exception.kod, "walidacja-nieudana")
        sprawdz.assert_called_once_with("sudoers", f"/etc/sudoers.d/{KONTO_WLASCICIELA}", b"zepsute\n")
        self.assertEqual(self.odczytaj(sciezka), SUDOERS_TRESC)
        with mock.patch.object(eksplorator, "_sprawdz_krytyczny") as sprawdz:
            wynik = self.wykonaj("zapisz", {**parametry, "potwierdzam": sciezka}, SUDOERS_ZMIENIONY)
        self.assertEqual(wynik["status"], "zapisano")
        sprawdz.assert_called_once()

    def test_sekret_wymaga_potwierdzenia_i_nie_trafia_do_repozytorium_bez_niego(self) -> None:
        klucz = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2"
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        parametry = {"sciezka": ZWYKLY, "komunikat": "Token", "zmieniono_ns": wersja}
        self.assertEqual(self.wykonaj("zapisz", parametry, f"t={klucz}\n")["status"], "wymaga-potwierdzenia")
        self.assertNotIn(klucz, self.git("log", "-p", "--all"))

    def test_secrets_git_ignorowane_i_dowiazania_sa_niedostepne(self) -> None:
        obce = self.katalog / "obce"
        obce.mkdir()
        os.symlink(obce, self.korzen / "wyjscie")
        parametry = {"komunikat": "x"}
        for sciezka, kod in (("secrets/token", "sciezka-chroniona"), (".git/config", "sciezka-chroniona"), ("../poza.txt", "sciezka-niepoprawna"),
                             ("wyjscie/nowy.txt", "dowiazanie")):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.kod("zapisz", {**parametry, "sciezka": sciezka}, "x\n"), kod)
        self.assertEqual(list(obce.iterdir()), [])
        self.assertEqual(self.odczytaj("secrets/token"), "tajne\n")

    def test_wyscig_podmiana_katalogu_na_dowiazanie_miedzy_kontrola_a_zapisem(self) -> None:
        """Katalog podmieniony na dowiązanie po kontroli ścieżki: zapis go nie przekroczy, a obcy katalog zostaje pusty."""
        obce = self.katalog / "obce"
        obce.mkdir()
        przeniesiony = self.katalog / "przeniesiony"
        prawdziwe = repozytorium_konfiguracji.ocen_zapis

        def ocen_i_podmien(*argumenty, **nazwane):
            wynik = prawdziwe(*argumenty, **nazwane)
            os.rename(self.korzen / KATALOG / "rules", przeniesiony)
            os.symlink(obce, self.korzen / KATALOG / "rules")
            return wynik

        with mock.patch.object(repozytorium_konfiguracji, "ocen_zapis", ocen_i_podmien):
            self.assertEqual(self.kod("zapisz", {"sciezka": f"{ZWYKLY}", "komunikat": "Wyscig", "zmieniono_ns": "1-1-1-1"}, "x\n"), "dowiazanie")
        self.assertEqual(list(obce.iterdir()), [])
        self.assertEqual((przeniesiony / "zwykly.conf").read_text(), "x=1\ny=22\nz=3\n")

    def test_operacja_git_w_toku_i_odlaczona_glowa_blokuja_zapis(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        parametry = {"sciezka": ZWYKLY, "komunikat": "x", "zmieniono_ns": wersja}
        (self.korzen / ".git" / "MERGE_HEAD").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.assertEqual(self.kod("zapisz", parametry, "x\n"), "operacja-git-w-toku")
        os.remove(self.korzen / ".git" / "MERGE_HEAD")
        self.git("checkout", "-q", "--detach")
        self.assertEqual(self.kod("zapisz", parametry, "x\n"), "galaz-odlaczona")
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=22\nz=3\n")

    def test_inne_zmiany_w_repozytorium_zostaja_poza_zatwierdzeniem(self) -> None:
        self.zapisz_plik("README.md", "cudza zmiana\n")
        self.zapisz_plik("obok.txt", "obok\n")
        self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD"), ZWYKLY)
        self.assertEqual(sorted(self.git("status", "--porcelain").splitlines()), ["?? obok.txt", "M README.md"])

    def test_plik_z_niezatwierdzonymi_zmianami_zatwierdza_cala_nowa_tresc_z_ostrzezeniem(self) -> None:
        self.zapisz_plik(ZWYKLY, "x=1\ny=22\nz=3\nreczna=zmiana\n")
        wynik = self.wykonaj("sprawdz", {"sciezka": ZWYKLY}, "x=1\ny=22\nz=3\nreczna=zmiana\nwiecej=1\n")
        self.assertEqual([r["rodzaj"] for r in wynik["ryzyka"]], ["niezatwierdzone"])
        self.assertFalse(wynik["wymaga_potwierdzenia"])

    def test_ta_sama_tresc_co_w_ostatniej_rewizji_to_brak_zmian_i_nic_sie_nie_zmienia(self) -> None:
        przed = self.git("rev-parse", "HEAD")
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        self.assertEqual(self.kod("zapisz", {"sciezka": ZWYKLY, "komunikat": "Nic", "zmieniono_ns": wersja}, "x=1\ny=22\nz=3\n"), "brak-zmian")
        self.assertEqual(self.git("rev-parse", "HEAD"), przed)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_plik_poza_katalogami_z_narzedziami_nie_moze_byc_testowany_ani_wdrazany(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": "README.md"})["zmieniono_ns"]
        for opcja in ({"testy": True}, {"wdroz": True}):
            with self.subTest(opcja=opcja):
                self.assertEqual(self.kod("zapisz", {"sciezka": "README.md", "komunikat": "x", "zmieniono_ns": wersja, **opcja}, "nowy\n"), "dane-niepoprawne")
        self.assertEqual(self.odczytaj("README.md"), "opis\n")


class TestUsuwania(PodstawaKonfiguracji):
    def usun(self, sciezka: str, **dodatkowe) -> dict:
        wersja = self.wykonaj("plik", {"sciezka": sciezka})["zmieniono_ns"]
        return self.wykonaj("usun", {"sciezka": sciezka, "komunikat": "Usunięcie pliku", "zmieniono_ns": wersja, **dodatkowe})

    def test_usuniecie_zatwierdza_plik_i_wraca_cofnieciem_zmiany(self) -> None:
        tresc = self.odczytaj(ZWYKLY)
        wynik = self.usun(ZWYKLY)
        # Pod `ZasadyKosza(None)` kosz nie obejmuje pliku, więc trafia on tylko do historii git (jak repozytorium poza zakresem nakładki rm).
        self.assertEqual((wynik["status"], wynik["zapisano"], wynik["galaz"], wynik["w_koszu"]), ("usunieto", True, "main", False))
        self.assertFalse(os.path.exists(self.korzen / ZWYKLY))
        self.assertEqual(self.git("rev-parse", "HEAD"), wynik["rewizja"])
        self.assertEqual(self.git("show", "--name-status", "--format=", "HEAD"), f"D\t{ZWYKLY}")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.wykonaj("cofnij", {"rewizja": wynik["rewizja"]})["status"], "cofnieto")
        self.assertEqual(self.odczytaj(ZWYKLY), tresc)

    def test_plik_dowiazany_na_zywo_wymaga_potwierdzenia_sciezka(self) -> None:
        wynik = self.usun(ZYWY)
        self.assertEqual((wynik["status"], wynik["zapisano"]), ("wymaga-potwierdzenia", False))
        self.assertTrue(os.path.exists(self.korzen / ZYWY))
        self.assertEqual(self.usun(ZYWY, potwierdzam=ZYWY)["status"], "usunieto")
        self.assertFalse(os.path.exists(self.korzen / ZYWY))

    def test_odmowy_dla_zmian_niezatwierdzonych_starej_wersji_i_zlych_danych(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        parametry = {"sciezka": ZWYKLY, "komunikat": "Usunięcie", "zmieniono_ns": wersja}
        self.assertEqual(self.kod("usun", {k: v for k, v in parametry.items() if k != "zmieniono_ns"}), "dane-niepoprawne")
        self.assertEqual(self.kod("usun", {k: v for k, v in parametry.items() if k != "komunikat"}), "dane-niepoprawne")
        self.assertEqual(self.kod("usun", {**parametry, "sciezka": "secrets/token"}), "sciezka-chroniona")
        self.assertEqual(self.kod("usun", {**parametry, "sciezka": "nie/ma.txt"}), "nie-ma")
        self.zapisz_plik(ZWYKLY, "x=1\ny=2\nz=33\n")
        self.assertEqual(self.kod("usun", parametry), "plik-zmieniony")
        nowa = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        self.assertEqual(self.kod("usun", {**parametry, "zmieniono_ns": nowa}), "robocze-zmiany")
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=2\nz=33\n")

    def test_niezatwierdzony_nowy_plik_nie_jest_usuwany(self) -> None:
        sciezka = f"{KATALOG}/rules/nowy-roboczy.conf"
        self.zapisz_plik(sciezka, "n=1\n")
        self.assertEqual(self.kod("usun", {"sciezka": sciezka, "komunikat": "Usunięcie", "zmieniono_ns": self.wykonaj("plik", {"sciezka": sciezka})["zmieniono_ns"]}), "robocze-zmiany")
        self.assertTrue(os.path.exists(self.korzen / sciezka))


class TestTestowaniaIWdrazaniaPrzyZapisie(PodstawaKonfiguracji):
    def test_zaliczone_testy_i_wdrozenie_wracaja_w_odpowiedzi(self) -> None:
        wynik = self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n", testy=True, wdroz=True)
        self.assertEqual(wynik["status"], "zapisano")
        self.assertTrue(wynik["testy"]["ok"])
        self.assertEqual(wynik["testy"]["uruchomienia"][0]["wyjscie"].strip(), "testy")
        wdrozenie = wynik["wdrozenie"][0]
        self.assertEqual((wdrozenie["katalog"], wdrozenie["tryb"], wdrozenie["ok"], wdrozenie["kod"]), (KATALOG, "wdroz", True, 0))
        self.assertEqual(wdrozenie["wyjscie"].strip(), "wdroz --deploy --area rules/zwykly.conf")

    def test_wybrane_testy_przekazywane_jako_argumenty(self) -> None:
        wynik = self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n", testy=["wykaz", "sekrety"])
        self.assertEqual(wynik["testy"]["uruchomienia"][0]["wyjscie"].strip(), "testy wykaz sekrety")

    def test_niezaliczone_testy_przywracaja_plik_i_nie_tworza_rewizji(self) -> None:
        (self.korzen / KATALOG / "tests" / "niech-sie-nie-uda").write_text("")
        przed = self.git("rev-parse", "HEAD")
        wynik = self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n", testy=True)
        self.assertEqual((wynik["status"], wynik["zapisano"], wynik["testy"]["ok"]), ("testy-nieudane", False, False))
        self.assertIn("NIEZALICZONY wykaz", wynik["testy"]["uruchomienia"][0]["wyjscie"])
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=22\nz=3\n")
        self.assertEqual(self.git("rev-parse", "HEAD"), przed)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_niezaliczone_testy_nowego_pliku_usuwaja_go(self) -> None:
        (self.korzen / KATALOG / "tests" / "niech-sie-nie-uda").write_text("")
        wynik = self.wykonaj("zapisz", {"sciezka": f"{KATALOG}/rules/nowy.conf", "komunikat": "Nowy", "testy": True}, "n\n")
        self.assertEqual(wynik["status"], "testy-nieudane")
        self.assertFalse((self.korzen / KATALOG / "rules" / "nowy.conf").exists())

    def test_nieudane_wdrozenie_nie_cofa_zatwierdzenia_i_jest_w_odpowiedzi(self) -> None:
        (self.korzen / KATALOG / "deploy" / "niech-sie-nie-uda").write_text("")
        wynik = self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n", wdroz=True)
        self.assertEqual((wynik["status"], wynik["wdrozenie"][0]["ok"], wynik["wdrozenie"][0]["kod"]), ("zapisano", False, 3))
        self.assertEqual(self.git("rev-parse", "HEAD"), wynik["rewizja"])

    def test_blad_zatwierdzenia_przywraca_poprzednia_tresc(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        with mock.patch.object(repozytorium_konfiguracji.git, "zatwierdz_plik", side_effect=BladPliku("git-blad", "git commit nie powiódł się")):
            with self.assertRaises(BladPliku) as k:
                self.wykonaj("zapisz", {"sciezka": ZWYKLY, "komunikat": "x", "zmieniono_ns": wersja}, "inna\n")
        self.assertEqual(k.exception.kod, "git-blad")
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=22\nz=3\n")

    def test_zajeta_blokada_odrzuca_zapis(self) -> None:
        wersja = self.wykonaj("plik", {"sciezka": ZWYKLY})["zmieniono_ns"]
        with mock.patch.object(repozytorium_konfiguracji.git, "blokada", side_effect=BladPliku("zmiana-w-trakcie", "Inna zmiana")):
            with self.assertRaises(BladPliku) as k:
                self.wykonaj("zapisz", {"sciezka": ZWYKLY, "komunikat": "x", "zmieniono_ns": wersja}, "inna\n")
        self.assertEqual(k.exception.kod, "zmiana-w-trakcie")


class TestCofania(PodstawaKonfiguracji):
    def test_cofniecie_tworzy_commit_odwracajacy_z_odwolaniem_do_rewizji(self) -> None:
        cofana = self.git("rev-parse", "HEAD")
        wynik = self.wykonaj("cofnij", {"rewizja": cofana})
        self.assertEqual((wynik["status"], wynik["zapisano"], wynik["cofnieta"], wynik["pliki"]), ("cofnieto", True, cofana, [ZWYKLY]))
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=2\nz=3\n")
        tresc = self.git("log", "-1", "--format=%B")
        self.assertIn("Cofnięcie rewizji " + cofana[:8] + ": Zmiana y", tresc)
        self.assertIn("Cofnięta rewizja: " + cofana, tresc)
        self.assertEqual(self.git("log", "-1", "--format=%an|%ae"), "Danaco Admin|wlasciciel@example.pl")
        self.assertEqual(self.git("rev-parse", "HEAD~1"), cofana)

    def test_cofniecie_zmiany_juz_cofnietej_recznie_to_brak_zmian_a_nastepny_zapis_dziala(self) -> None:
        # `git revert --no-commit` bez żadnych zmian zostawia `.git/REVERT_HEAD`; każdy następny zapis dostawałby odmowę „trwa operacja git (cofanie)”.
        cofana = self.git("rev-parse", "HEAD")
        self.zapisz_plik(ZWYKLY, "x=1\ny=2\nz=3\n")
        self.git("commit", "-q", "-am", "Ręczne przywrócenie y")
        self.assertEqual(self.kod("cofnij", {"rewizja": cofana}), "brak-zmian")
        self.assertFalse((self.korzen / ".git" / "REVERT_HEAD").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")
        wynik = self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n")
        self.assertEqual(wynik["status"], "zapisano")
        self.assertEqual(self.wykonaj("cofnij", {"rewizja": wynik["rewizja"]})["status"], "cofnieto")

    def test_blad_zdjecia_zmian_z_indeksu_nie_pomija_konca_stanu_cofania(self) -> None:
        # Sprzątanie po nieudanym cofnięciu ma dwa niezależne kroki (`reset --merge` i `revert --quit`): błąd pierwszego nie zostawia `REVERT_HEAD`.
        cofana = self.git("rev-parse", "HEAD")
        self.zapisz_plik(ZWYKLY, "x=1\ny=2\nz=3\n")
        self.git("commit", "-q", "-am", "Ręczne przywrócenie y")
        with mock.patch.object(git_repozytorium, "odrzuc_indeks", side_effect=BladPliku("git-blad", "reset nie powiódł się")) as odrzuc:
            self.assertEqual(self.kod("cofnij", {"rewizja": cofana}), "brak-zmian")
        odrzuc.assert_called_once()
        self.assertFalse((self.korzen / ".git" / "REVERT_HEAD").exists())
        self.assertEqual(self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n")["status"], "zapisano")

    def test_cofniecie_odrzucone_przez_kontrole_skladni_nie_zostawia_stanu_cofania(self) -> None:
        dane = f"{KATALOG}/rules/dane.json"
        self.zapisz_plik(dane, "{zepsute\n")
        self.git("commit", "-q", "-am", "Zepsute")
        self.zapisz_plik(dane, '{"a": 2}\n')
        self.git("commit", "-q", "-am", "Naprawione")
        przed = self.git("rev-parse", "HEAD")
        self.assertEqual(self.kod("cofnij", {"rewizja": przed}), "walidacja-nieudana")
        self.assertFalse((self.korzen / ".git" / "REVERT_HEAD").exists())
        self.assertEqual(self.zapisz_pomyslnie(ZWYKLY, "x=1\ny=2\nz=33\n")["status"], "zapisano")

    def test_wlasny_komunikat_cofniecia_i_ponowne_cofniecie_tej_samej_rewizji(self) -> None:
        cofana = self.git("rev-parse", "HEAD")
        self.wykonaj("cofnij", {"rewizja": cofana, "komunikat": "Cofam zmianę y"})
        self.assertTrue(self.git("log", "-1", "--format=%B").startswith("Cofam zmianę y"))
        przed = self.git("rev-parse", "HEAD")
        self.zapisz_plik(ZWYKLY, "x=1\ny=22\nz=3\n")
        self.git("commit", "-q", "-am", "Powrot")
        przed = self.git("rev-parse", "HEAD")
        wynik = self.wykonaj("cofnij", {"rewizja": cofana})
        self.assertEqual(wynik["status"], "cofnieto")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), przed)

    def test_konflikt_nie_zostawia_sladu(self) -> None:
        cofana = self.git("rev-parse", "HEAD")
        self.zapisz_plik(ZWYKLY, "x=1\ny=333\nz=3\n")
        self.git("commit", "-q", "-am", "Kolejna")
        przed = self.git("rev-parse", "HEAD")
        self.assertEqual(self.kod("cofnij", {"rewizja": cofana}), "konflikt-cofniecia")
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")), (przed, ""))

    def test_cofniecie_odmawia_przy_zmianach_roboczych_w_tych_plikach(self) -> None:
        cofana = self.git("rev-parse", "HEAD")
        self.zapisz_plik(ZWYKLY, "lokalna zmiana\n")
        self.assertEqual(self.kod("cofnij", {"rewizja": cofana}), "robocze-zmiany")
        self.assertEqual(self.odczytaj(ZWYKLY), "lokalna zmiana\n")

    def test_cofniecie_zmiany_pliku_dowiazanego_wymaga_potwierdzenia_skrotem(self) -> None:
        self.zapisz_plik(ZYWY, "a=2\n")
        self.git("commit", "-q", "-am", "Zmiana na zywo")
        cofana = self.git("rev-parse", "HEAD")
        wynik = self.wykonaj("cofnij", {"rewizja": cofana})
        self.assertEqual((wynik["status"], wynik["zapisano"], wynik["rewizja"]), ("wymaga-potwierdzenia", False, cofana))
        self.assertEqual(self.odczytaj(ZYWY), "a=2\n")
        self.assertEqual(self.wykonaj("cofnij", {"rewizja": cofana, "potwierdzam": cofana[:8]})["status"], "wymaga-potwierdzenia")
        self.assertEqual(self.wykonaj("cofnij", {"rewizja": cofana, "potwierdzam": cofana})["status"], "cofnieto")
        self.assertEqual(self.odczytaj(ZYWY), "a=1\n")

    def test_niezaliczone_testy_wycofuja_cofniecie(self) -> None:
        (self.korzen / KATALOG / "tests" / "niech-sie-nie-uda").write_text("")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Znacznik testu")
        cofana = self.git("rev-parse", "HEAD~1")
        przed = self.git("rev-parse", "HEAD")
        wynik = self.wykonaj("cofnij", {"rewizja": cofana, "testy": True})
        self.assertEqual((wynik["status"], wynik["zapisano"]), ("testy-nieudane", False))
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")), (przed, ""))
        self.assertEqual(self.odczytaj(ZWYKLY), "x=1\ny=22\nz=3\n")

    def test_cofniecie_z_wdrozeniem(self) -> None:
        wynik = self.wykonaj("cofnij", {"rewizja": self.git("rev-parse", "HEAD"), "wdroz": True})
        self.assertEqual(wynik["wdrozenie"][0]["wyjscie"].strip(), "wdroz --deploy --area rules/zwykly.conf")

    def test_cofniecie_przywracajace_zepsuta_skladnie_albo_odrzucony_plik_krytyczny_jest_wycofywane(self) -> None:
        dane = f"{KATALOG}/rules/dane.json"
        self.zapisz_plik(dane, "{zepsute\n")
        self.git("commit", "-q", "-am", "Zepsute")
        self.zapisz_plik(dane, '{"a": 2}\n')
        self.git("commit", "-q", "-am", "Naprawione")
        przed = self.git("rev-parse", "HEAD")
        self.assertEqual(self.kod("cofnij", {"rewizja": przed}), "walidacja-nieudana")
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.odczytaj(dane)), (przed, "", '{"a": 2}\n'))
        sudoers = PLIK_SUDOERS
        self.zapisz_plik(sudoers, SUDOERS_ZMIENIONY)
        self.git("commit", "-q", "-am", "Sudoers")
        przed = self.git("rev-parse", "HEAD")
        with mock.patch.object(eksplorator, "_sprawdz_krytyczny", side_effect=BladPliku("walidacja-nieudana", "visudo odrzucił zmianę")) as sprawdz:
            self.assertEqual(self.kod("cofnij", {"rewizja": przed, "potwierdzam": przed}), "walidacja-nieudana")
        sprawdz.assert_called_once_with("sudoers", f"/etc/sudoers.d/{KONTO_WLASCICIELA}", SUDOERS_TRESC.encode("utf-8"))
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.odczytaj(sudoers)), (przed, "", SUDOERS_ZMIENIONY))

    def test_cofniecie_z_wdrozeniem_odmawia_przy_zbyt_wielu_plikach_przed_zmiana(self) -> None:
        for numer in range(wdrozenie_konfiguracji.MAKS_OBSZAROW + 1):
            self.zapisz_plik(f"{KATALOG}/rules/wiele/{numer}.conf", "a\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Wiele plików")
        przed = self.git("rev-parse", "HEAD")
        self.assertEqual(self.kod("cofnij", {"rewizja": przed, "wdroz": True}), "dane-niepoprawne")
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")), (przed, ""))

    def test_niepoprawna_i_nieznana_rewizja(self) -> None:
        self.assertEqual(self.kod("cofnij", {"rewizja": "-x"}), "rewizja-niepoprawna")
        self.assertEqual(self.kod("cofnij", {"rewizja": "nie-ma-takiej"}), "rewizja-nieznana")
        self.assertEqual(self.kod("cofnij", {"rewizja": self.git("rev-parse", "HEAD~1")}), "cofniecie-niemozliwe")


class TestWdrozeniaITestowNaZadanie(PodstawaKonfiguracji):
    def test_sprawdzenie_i_wdrozenie_katalogu_z_obszarami(self) -> None:
        wynik = self.wykonaj("wdroz", {"katalog": KATALOG, "tryb": "sprawdz"})
        self.assertEqual((wynik["ok"], wynik["wyjscie"].strip(), wynik["niezatwierdzone"]), (True, "wdroz --check", 0))
        wynik = self.wykonaj("wdroz", {"katalog": KATALOG, "tryb": "wdroz", "obszary": ["rules/a", "systemd"]})
        self.assertEqual(wynik["wyjscie"].strip(), "wdroz --deploy --area rules/a --area systemd")

    def test_zbyt_wiele_obszarow_to_odmowa_a_nie_wdrozenie_calego_katalogu(self) -> None:
        obszary = [f"rules/{numer}" for numer in range(wdrozenie_konfiguracji.MAKS_OBSZAROW + 1)]
        self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "wdroz", "obszary": obszary}), "dane-niepoprawne")
        self.assertTrue(self.wykonaj("wdroz", {"katalog": KATALOG, "tryb": "wdroz", "obszary": obszary[:-1]})["ok"])

    def test_odmowy_dla_nieznanego_katalogu_trybu_i_obszaru(self) -> None:
        self.assertEqual(self.kod("wdroz", {"katalog": "secrets", "tryb": "wdroz"}), "dane-niepoprawne")
        self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "usun"}), "dane-niepoprawne")
        for obszar in ("/etc", "../x", "--inny", ""):
            with self.subTest(obszar=obszar):
                self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "wdroz", "obszary": [obszar]}), "dane-niepoprawne")
        self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "wdroz", "obszary": "rules"}), "dane-niepoprawne")

    def test_nieudane_wdrozenie_ma_kod_i_koniec_wyjscia(self) -> None:
        (self.korzen / KATALOG / "deploy" / "niech-sie-nie-uda").write_text("")
        wynik = self.wykonaj("wdroz", {"katalog": KATALOG, "tryb": "wdroz"})
        self.assertEqual((wynik["ok"], wynik["kod"]), (False, 3))

    def test_katalog_bez_narzedzia_to_narzedzie_niedostepne(self) -> None:
        os.remove(self.korzen / KATALOG / "deploy" / "danaco-config-deploy")
        self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "sprawdz"}), "narzedzie-niedostepne")

    def test_narzedzie_bedace_dowiazaniem_poza_repozytorium_jest_odrzucane(self) -> None:
        obce = self.katalog / "obce.sh"
        obce.write_text("#!/bin/bash\ntouch " + str(self.katalog / "znacznik") + "\n")
        os.chmod(obce, 0o755)
        os.remove(self.korzen / KATALOG / "deploy" / "danaco-config-deploy")
        os.symlink(obce, self.korzen / KATALOG / "deploy" / "danaco-config-deploy")
        self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "wdroz"}), "narzedzie-niedostepne")
        self.assertFalse((self.katalog / "znacznik").exists())

    def test_polecenie_trwajace_za_dlugo_jest_przerywane(self) -> None:
        skrypt = self.korzen / KATALOG / "deploy" / "danaco-config-deploy"
        skrypt.write_text("#!/bin/bash\nsleep 30\n")
        wynik = wdrozenie_konfiguracji.wdroz(str(self.korzen), KATALOG, "wdroz", limit_s=0.5)
        self.assertEqual((wynik["ok"], wynik["przekroczono_czas"], wynik["kod"]), (False, True, None))

    def test_wyjscie_jest_obcinane_do_konca(self) -> None:
        skrypt = self.korzen / KATALOG / "deploy" / "danaco-config-deploy"
        skrypt.write_text("#!/bin/bash\nseq 1 20000\n")
        wynik = wdrozenie_konfiguracji.wdroz(str(self.korzen), KATALOG, "wdroz")
        self.assertTrue(wynik["obcieto"])
        self.assertTrue(wynik["wyjscie"].rstrip().endswith("20000"))

    def test_testy_na_zadanie_z_nazwami_i_odmowa_obcych_nazw(self) -> None:
        wynik = self.wykonaj("testy", {"katalog": KATALOG, "nazwy": ["opisy"]})
        self.assertEqual((wynik["ok"], wynik["uruchomienia"][0]["wyjscie"].strip()), (True, "testy opisy"))
        self.assertEqual(self.wykonaj("testy", {"katalog": KATALOG})["uruchomienia"][0]["wyjscie"].strip(), "testy")
        for nazwy in (["; rm -rf /"], [], "opisy", ["opisy", 5]):
            with self.subTest(nazwy=nazwy):
                self.assertEqual(self.kod("testy", {"katalog": KATALOG, "nazwy": nazwy}), "dane-niepoprawne")

    def test_testy_pozostalych_katalogow_buduja_wlasciwe_polecenia(self) -> None:
        (self.korzen / "danaco-code-cli-config").mkdir(exist_ok=True)
        self.zapisz_plik("danaco-code-cli-config/tests/run-tests.sh", "#!/bin/sh\n")
        self.zapisz_plik("danaco-code-cli-config/tests/test_deploy.py", "")
        wynik_uruchomienia = {"kod": 0, "wyjscie": "", "polecenie": "", "przekroczono_czas": False, "obcieto": False, "czas_s": 0}
        with mock.patch.object(wdrozenie_konfiguracji, "_uruchom", return_value=wynik_uruchomienia) as uruchom:
            wdrozenie_konfiguracji.testy(str(self.korzen), "danaco-code-cli-config", ["tests.test_deploy", "standardy"])
            wdrozenie_konfiguracji.testy(str(self.korzen), KATALOG, ["opisy", "hooki-i-straze"])
            wdrozenie_konfiguracji.testy(str(self.korzen), KATALOG)
        polecenia = [wywolanie.args[0] for wywolanie in uruchom.call_args_list]
        self.assertEqual(polecenia[0], ["/usr/bin/python3", "-m", "unittest", "tests.test_deploy"])
        self.assertEqual(polecenia[1], ["sh", str(self.korzen / "danaco-code-cli-config/tests/run-tests.sh")])
        self.assertEqual(polecenia[2], [str(self.korzen / KATALOG / "tests/danaco-config-tests"), "opisy"])
        self.assertEqual(polecenia[3], ["sh", str(self.korzen / KATALOG / "tests/danaco-hooki-testy")])
        self.assertEqual(polecenia[4], [str(self.korzen / KATALOG / "tests/danaco-config-tests")])
        self.assertEqual(polecenia[5], ["sh", str(self.korzen / KATALOG / "tests/danaco-hooki-testy")])

    def test_dostepne_testy_odpowiadaja_plikom_i_tablicy_skryptu(self) -> None:
        self.zapisz_plik(f"{KATALOG}/tests/danaco-config-tests", "#!/bin/bash\nWSZYSTKIE=(wykaz opisy nowy-test)\n", tryb=0o755)
        self.assertEqual(wdrozenie_konfiguracji.dostepne_testy(str(self.korzen), KATALOG), ["wykaz", "opisy", "hooki-i-straze", "nowy-test"])
        (self.korzen / KATALOG / "tests/danaco-hooki-testy").unlink()
        self.assertEqual(wdrozenie_konfiguracji.dostepne_testy(str(self.korzen), KATALOG), ["wykaz", "opisy", "nowy-test"])
        self.assertEqual(self.wykonaj("stan", {})["katalogi"][0]["testy"], ["wykaz", "opisy", "nowy-test"])

    def test_katalog_bez_testow_w_repozytorium_odmawia_ich_uruchomienia(self) -> None:
        self.assertEqual(wdrozenie_konfiguracji.dostepne_testy(str(self.korzen), "danaco-mcp-config"), [])
        with self.assertRaises(BladPliku) as kontekst:
            wdrozenie_konfiguracji.testy(str(self.korzen), "danaco-mcp-config")
        self.assertEqual(kontekst.exception.kod, "narzedzie-niedostepne")

    def test_skrypt_bash_jest_uruchamiany_bashem_a_pozostale_shem(self) -> None:
        sciezka = self.korzen / KATALOG / "tests/danaco-hooki-testy"
        sciezka.write_text("#!/usr/bin/env bash\n")
        self.assertEqual(wdrozenie_konfiguracji._interpreter_skryptu(str(sciezka)), "bash")
        sciezka.write_text("#!/bin/sh\n")
        self.assertEqual(wdrozenie_konfiguracji._interpreter_skryptu(str(sciezka)), "sh")

    def test_dawny_katalog_claude_code_config_jest_nieznany(self) -> None:
        with self.assertRaises(BladPliku) as kontekst:
            wdrozenie_konfiguracji.testy(str(self.korzen), "danaco-claude-code-config", ["guards"])
        self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")

    def test_zajeta_blokada_wstrzymuje_wdrozenie_ale_nie_sprawdzenie(self) -> None:
        with mock.patch.object(repozytorium_konfiguracji.git, "blokada", side_effect=BladPliku("zmiana-w-trakcie", "Inna zmiana")):
            self.assertEqual(self.kod("wdroz", {"katalog": KATALOG, "tryb": "wdroz"}), "zmiana-w-trakcie")
            self.assertTrue(self.wykonaj("wdroz", {"katalog": KATALOG, "tryb": "sprawdz"})["ok"])
