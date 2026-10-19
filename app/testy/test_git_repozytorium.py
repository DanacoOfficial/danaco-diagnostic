import contextlib
import os
from unittest import mock

from danaco_diagnostic import eksplorator
from danaco_diagnostic import git_repozytorium as g
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza

from .repozytorium_probne import AUTOR, KATALOG, PrzypadekZRepozytorium


class PodstawaGit(PrzypadekZRepozytorium):
    def setUp(self) -> None:
        super().setUp()
        self.stos = contextlib.ExitStack()
        self.addCleanup(self.stos.close)
        self.repo = g.otworz_repozytorium(self.stos, str(self.korzen), AUTOR)

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod


class TestSciezekIKomunikatow(PrzypadekZRepozytorium):
    def test_sciezka_musi_byc_wzgledna_i_kanoniczna(self) -> None:
        self.assertEqual(g.sciezka_repozytorium("a/b.txt"), "a/b.txt")
        for zla in ("", "/etc/passwd", "a//b", "a/./b", "a/../b", "../a", "a/", ".", "a\nb", "a\x00b", 5, None, "a" * 2000):
            with self.subTest(zla=zla):
                with self.assertRaises(BladPliku) as k:
                    g.sciezka_repozytorium(zla)
                self.assertEqual(k.exception.kod, "sciezka-niepoprawna")

    def test_git_i_zakazane_katalogi_sa_niedostepne(self) -> None:
        for zla in (".git/config", "a/.git/hooks/x", "a/.GIT/x"):
            with self.subTest(zla=zla):
                with self.assertRaises(BladPliku) as k:
                    g.sciezka_repozytorium(zla)
                self.assertEqual(k.exception.kod, "sciezka-chroniona")
        with self.assertRaises(BladPliku) as k:
            g.sciezka_repozytorium("secrets/token", frozenset({"secrets"}))
        self.assertEqual(k.exception.kod, "sciezka-chroniona")

    def test_komunikat_zatwierdzenia(self) -> None:
        self.assertEqual(g.komunikat_zatwierdzenia("  Zmiana\r\nopis  "), "Zmiana\nopis\n")
        for zly in ("", "   ", None, 4, "a\x00b", "x" * (g.MAKS_DLUGOSC_KOMUNIKATU + 1)):
            with self.subTest(zly=zly):
                with self.assertRaises(BladPliku) as k:
                    g.komunikat_zatwierdzenia(zly)
                self.assertEqual(k.exception.kod, "dane-niepoprawne")


class TestOtwieraniaRepozytorium(PodstawaGit):
    def test_brak_katalogu_i_katalog_bez_git_to_konfiguracja_niedostepna(self) -> None:
        with contextlib.ExitStack() as stos:
            self.assertEqual(self.kod(g.otworz_repozytorium, stos, str(self.katalog / "brak"), AUTOR), "konfiguracja-niedostepna")
            self.assertEqual(self.kod(g.otworz_repozytorium, stos, str(self.zywe), AUTOR), "konfiguracja-niedostepna")

    def test_git_jako_dowiazanie_nie_jest_repozytorium(self) -> None:
        obce = self.katalog / "obce"
        obce.mkdir()
        (obce / ".git").symlink_to(self.korzen / ".git")
        with contextlib.ExitStack() as stos:
            self.assertEqual(self.kod(g.otworz_repozytorium, stos, str(obce), AUTOR), "konfiguracja-niedostepna")

    def test_katalog_z_nazwami_zmienianymi_przez_obce_konta_jest_odrzucany(self) -> None:
        with contextlib.ExitStack() as stos, mock.patch.object(eksplorator, "nazwy_zmienia_tylko_zaufany", return_value=False):
            self.assertEqual(self.kod(g.otworz_repozytorium, stos, str(self.korzen), AUTOR), "katalog-niebezpieczny")


class TestStanuIRewizji(PodstawaGit):
    def test_stan_czystego_repozytorium(self) -> None:
        wynik = g.stan(self.repo)
        self.assertEqual((wynik["galaz"], wynik["czysto"], wynik["zmiany"], wynik["operacja_w_toku"]), ("main", True, [], None))
        self.assertEqual(wynik["glowa"]["temat"], "Zmiana y")
        self.assertIsNone(wynik["przed_origin"])

    def test_stan_pokazuje_rodzaje_zmian(self) -> None:
        self.zapisz_plik("nowy.txt", "n\n")
        self.zapisz_plik("README.md", "zmiana\n")
        os.remove(self.korzen / KATALOG / "rules" / "dane.json")
        zmiany = {z["sciezka"]: z["rodzaj"] for z in g.stan(self.repo)["zmiany"]}
        self.assertEqual(zmiany, {"nowy.txt": "nieskladowany", "README.md": "zmieniony", f"{KATALOG}/rules/dane.json": "usuniety"})

    def test_stan_obcina_liste_zmian_ale_podaje_ich_liczbe(self) -> None:
        for i in range(5):
            self.zapisz_plik(f"nowe/p{i}.txt", "x\n")
        with mock.patch.object(g, "MAKS_ZMIAN_STANU", 3):
            wynik = g.stan(self.repo)
        self.assertEqual((len(wynik["zmiany"]), wynik["liczba_zmian"], wynik["zmiany_obcieto"], wynik["czysto"]), (3, 5, True, False))

    def test_rewizja_rozwiazywana_do_pelnego_skrotu_i_odrzucane_opcje(self) -> None:
        pelny = self.git("rev-parse", "HEAD")
        self.assertEqual(g.rozwiaz_rewizje(self.repo, "HEAD"), pelny)
        self.assertEqual(g.rozwiaz_rewizje(self.repo, pelny[:10]), pelny)
        self.assertEqual(g.rozwiaz_rewizje(self.repo, "HEAD~1"), self.git("rev-parse", "HEAD~1"))
        self.assertEqual(g.rozwiaz_rewizje(self.repo, "main"), pelny)
        for niepoprawna in ("--output=/tmp/x", "-1", "HEAD..main", "HEAD@{1}", "", None, 5, "a b", "HEAD:README.md", "x" * 200, "HEAD\n", "main\n"):
            with self.subTest(rewizja=niepoprawna):
                self.assertEqual(self.kod(g.rozwiaz_rewizje, self.repo, niepoprawna), "rewizja-niepoprawna")
        self.assertEqual(self.kod(g.rozwiaz_rewizje, self.repo, "nie-ma-takiej"), "rewizja-nieznana")
        drzewo = self.git("rev-parse", "HEAD^{tree}")
        self.assertEqual(self.kod(g.rozwiaz_rewizje, self.repo, drzewo), "rewizja-nieznana")

    def test_operacja_w_toku_i_odlaczona_glowa_blokuja_zapis(self) -> None:
        self.assertEqual(g.wymagaj_gotowosci_do_zapisu(self.repo), "main")
        (self.korzen / ".git" / "MERGE_HEAD").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.assertEqual(self.kod(g.wymagaj_gotowosci_do_zapisu, self.repo), "operacja-git-w-toku")
        os.remove(self.korzen / ".git" / "MERGE_HEAD")
        self.git("checkout", "-q", "--detach")
        self.assertEqual(self.kod(g.wymagaj_gotowosci_do_zapisu, self.repo), "galaz-odlaczona")

    def test_lista_plikow_roboczych_i_z_rewizji_bez_ignorowanych(self) -> None:
        self.zapisz_plik("nowy.txt", "n\n")
        robocze = g.lista_plikow(self.repo, None)["pliki"]
        self.assertIn("nowy.txt", robocze)
        self.assertIn(f"{KATALOG}/rules/dane.json", robocze)
        self.assertNotIn("secrets/token", robocze)
        z_rewizji = g.lista_plikow(self.repo, g.rozwiaz_rewizje(self.repo, "HEAD~1"), f"{KATALOG}/rules")["pliki"]
        self.assertEqual(z_rewizji, [f"{KATALOG}/rules/dane.json", f"{KATALOG}/rules/zwykly.conf", f"{KATALOG}/rules/zywy.conf"])

    def test_ignorowany_plik_jest_rozpoznawany(self) -> None:
        self.assertTrue(g.czy_ignorowany(self.repo, "secrets/token"))
        self.assertFalse(g.czy_ignorowany(self.repo, "README.md"))


class TestBezpieczenstwaUruchamianiaGit(PodstawaGit):
    def test_hak_i_monitor_z_konfiguracji_repozytorium_nie_sa_uruchamiane(self) -> None:
        znacznik = self.katalog / "znacznik"
        hak = self.korzen / ".git" / "hooks" / "pre-commit"
        hak.write_text(f"#!/bin/sh\ntouch {znacznik}\nexit 1\n")
        os.chmod(hak, 0o755)
        monitor = self.katalog / "monitor.sh"
        monitor.write_text(f"#!/bin/sh\ntouch {znacznik}\n")
        os.chmod(monitor, 0o755)
        self.git("config", "core.fsmonitor", str(monitor))
        self.git("config", "diff.external", str(monitor))
        self.zapisz_plik("README.md", "nowy opis\n")
        g.stan(self.repo)
        g.zatwierdz_plik(self.repo, "README.md", "Zmiana opisu\n")
        self.assertFalse(znacznik.exists())
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Zmiana opisu")

    def test_filtr_sterownik_scalania_i_program_roznic_z_konfiguracji_odrzucaja_repozytorium(self) -> None:
        znacznik = self.katalog / "znacznik-filtra"
        for ustawienie in ("filter.x.clean", "filter.x.smudge", "filter.x.process", "merge.x.driver", "diff.x.textconv", "diff.x.command"):
            with self.subTest(ustawienie=ustawienie):
                self.git("config", ustawienie, f"touch {znacznik}")
                with contextlib.ExitStack() as stos, self.assertRaises(BladPliku) as kontekst:
                    g.otworz_repozytorium(stos, str(self.korzen), AUTOR)
                self.assertEqual(kontekst.exception.kod, "katalog-niebezpieczny")
                self.git("config", "--unset", ustawienie)
        self.git("config", "filter.x.required", "true")
        with contextlib.ExitStack() as stos:
            g.otworz_repozytorium(stos, str(self.korzen), AUTOR)
        self.assertFalse(znacznik.exists())

    def test_programy_zdalnego_transportu_z_konfiguracji_odrzucaja_repozytorium(self) -> None:
        for ustawienie in ("remote.origin.receivepack", "remote.origin.uploadpack", "remote.origin.vcs"):
            with self.subTest(ustawienie=ustawienie):
                self.git("config", ustawienie, "touch /nie-powinno-byc")
                with contextlib.ExitStack() as stos, self.assertRaises(BladPliku) as kontekst:
                    g.otworz_repozytorium(stos, str(self.korzen), AUTOR)
                self.assertEqual(kontekst.exception.kod, "katalog-niebezpieczny")
                self.git("config", "--unset", ustawienie)

    def test_autor_zatwierdzenia_to_wlasciciel_a_nie_konto_systemu(self) -> None:
        self.zapisz_plik("README.md", "nowy opis\n")
        g.zatwierdz_plik(self.repo, "README.md", "Zmiana opisu\n")
        self.assertEqual(self.git("log", "-1", "--format=%an <%ae>|%cn <%ce>"), "Danaco Admin <wlasciciel@example.pl>|Danaco Admin <wlasciciel@example.pl>")

    def test_wzorce_w_sciezkach_sa_dosowne(self) -> None:
        self.assertEqual(g.historia(self.repo, f"{KATALOG}/rules/*")["wpisy"], [])
        self.assertEqual(g.lista_plikow(self.repo, None, "*.md")["pliki"], [])
        self.assertIsNone(g.tresc_w_rewizji(self.repo, g.rozwiaz_rewizje(self.repo, "HEAD"), ":(top)README.md"))


class TestHistoriiPliku(PodstawaGit):
    def test_historia_pliku_od_najnowszej_ze_sciezka_w_rewizji(self) -> None:
        wynik = g.historia(self.repo, f"{KATALOG}/rules/zwykly.conf")
        self.assertEqual([w["temat"] for w in wynik["wpisy"]], ["Zmiana y", "Pierwsza rewizja"])
        self.assertEqual([w["zmiana"] for w in wynik["wpisy"]], ["zmieniony", "dodany"])
        self.assertFalse(wynik["wiecej"])
        self.assertEqual(wynik["wpisy"][0]["autor"], "Test")

    def test_historia_sledzi_zmiane_nazwy(self) -> None:
        self.git("mv", f"{KATALOG}/rules/zwykly.conf", f"{KATALOG}/rules/nowa-nazwa.conf")
        self.git("commit", "-q", "-m", "Zmiana nazwy")
        wpisy = g.historia(self.repo, f"{KATALOG}/rules/nowa-nazwa.conf")["wpisy"]
        self.assertEqual([w["temat"] for w in wpisy], ["Zmiana nazwy", "Zmiana y", "Pierwsza rewizja"])
        self.assertEqual(wpisy[0]["poprzednia_sciezka"], f"{KATALOG}/rules/zwykly.conf")
        self.assertEqual(wpisy[1]["sciezka"], f"{KATALOG}/rules/zwykly.conf")

    def test_stronicowanie_i_cala_historia_repozytorium(self) -> None:
        pierwsza = g.historia(self.repo, None, limit=1)
        self.assertEqual(([w["temat"] for w in pierwsza["wpisy"]], pierwsza["wiecej"]), (["Zmiana y"], True))
        druga = g.historia(self.repo, None, limit=1, pomin=1)
        self.assertEqual(([w["temat"] for w in druga["wpisy"]], druga["wiecej"]), (["Pierwsza rewizja"], False))
        for zly in ({"limit": 0}, {"limit": g.MAKS_LIMIT_HISTORII + 1}, {"pomin": -1}):
            with self.subTest(zly=zly):
                self.assertEqual(self.kod(lambda z=zly: g.historia(self.repo, None, **z)), "dane-niepoprawne")

    def test_historia_przed_scaleniem_poddrzewa_jest_doklejana(self) -> None:
        """Katalog dołączony `git subtree add` ma starszą historię pod ścieżką bez przedrostka katalogu."""
        self.git("checkout", "-q", "--orphan", "stara")
        self.git("rm", "-rfq", ".")
        self.zapisz_plik("deploy/stary.sh", "echo 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Stara pierwsza")
        self.zapisz_plik("deploy/stary.sh", "echo 2\n")
        self.git("commit", "-q", "-am", "Stara druga")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "-s", "ours", "--no-commit", "--allow-unrelated-histories", "stara")
        self.git("read-tree", "--prefix=dolaczony/", "-u", "stara")
        self.git("commit", "-q", "-m", "Add 'dolaczony/' from commit")
        self.zapisz_plik("dolaczony/deploy/stary.sh", "echo 3\n")
        self.git("commit", "-q", "-am", "Nowa zmiana w dolaczonym")
        wpisy = g.historia(self.repo, "dolaczony/deploy/stary.sh")["wpisy"]
        self.assertEqual([w["temat"] for w in wpisy], ["Nowa zmiana w dolaczonym", "Add 'dolaczony/' from commit", "Stara druga", "Stara pierwsza"])
        self.assertEqual([w.get("przed_polaczeniem", False) for w in wpisy], [False, False, True, True])
        self.assertEqual(wpisy[2]["sciezka"], "deploy/stary.sh")
        stary = wpisy[3]["rewizja"]
        self.assertEqual(g.tresc_w_rewizji(self.repo, stary, "deploy/stary.sh"), b"echo 1\n")

    def test_szczegoly_rewizji_z_plikami_i_liczbami_wierszy(self) -> None:
        szczegoly = g.szczegoly_rewizji(self.repo, g.rozwiaz_rewizje(self.repo, "HEAD"))
        self.assertEqual(szczegoly["komunikat"], "Zmiana y")
        self.assertEqual(szczegoly["pliki"], [{"sciezka": f"{KATALOG}/rules/zwykly.conf", "zmiana": "zmieniony", "dodane": 1, "usuniete": 1}])
        pierwsza = g.szczegoly_rewizji(self.repo, g.rozwiaz_rewizje(self.repo, "HEAD~1"))
        self.assertGreater(len(pierwsza["pliki"]), 5)
        self.assertTrue(all(p["zmiana"] == "dodany" for p in pierwsza["pliki"]))

    def test_przeniesienie_pliku_w_szczegolach_rewizji(self) -> None:
        self.git("mv", f"{KATALOG}/rules/dane.json", f"{KATALOG}/rules/inne.json")
        self.git("commit", "-q", "-m", "Przeniesienie")
        plik = g.szczegoly_rewizji(self.repo, g.rozwiaz_rewizje(self.repo, "HEAD"))["pliki"][0]
        self.assertEqual((plik["zmiana"], plik["poprzednia_sciezka"], plik["sciezka"]), ("przeniesiony", f"{KATALOG}/rules/dane.json", f"{KATALOG}/rules/inne.json"))


class TestTresciPlikow(PodstawaGit):
    def test_tresc_w_rewizji_i_brak_pliku(self) -> None:
        stara = g.rozwiaz_rewizje(self.repo, "HEAD~1")
        self.assertEqual(g.tresc_w_rewizji(self.repo, stara, f"{KATALOG}/rules/zwykly.conf"), b"x=1\ny=2\nz=3\n")
        self.assertIsNone(g.tresc_w_rewizji(self.repo, stara, "nie/ma.txt"))
        self.assertEqual(self.kod(g.tresc_w_rewizji, self.repo, stara, f"{KATALOG}/rules"), "nie-plik")

    def test_dowiazanie_w_rewizji_i_za_duzy_plik(self) -> None:
        os.symlink("README.md", self.korzen / "link")
        self.zapisz_plik("duzy.txt", "x" * 100)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Dowiazanie")
        glowa = g.rozwiaz_rewizje(self.repo, "HEAD")
        self.assertEqual(self.kod(g.tresc_w_rewizji, self.repo, glowa, "link"), "dowiazanie")
        self.assertEqual(self.kod(g.tresc_w_rewizji, self.repo, glowa, "duzy.txt", 50), "za-duzy")

    def test_odczyt_pliku_roboczego_z_wersja(self) -> None:
        odczyt = g.odczytaj_roboczy(self.repo, "README.md")
        assert odczyt is not None
        self.assertEqual(odczyt.tresc, b"opis\n")
        self.assertRegex(odczyt.wersja, r"^\d+-\d+-\d+-\d+$")
        self.assertIsNone(g.odczytaj_roboczy(self.repo, "nie/ma.txt"))
        self.assertIsNone(g.odczytaj_roboczy(self.repo, "README.md/glebiej"))

    def test_odczyt_odmawia_dowiazan_katalogow_plikow_i_duzych_plikow(self) -> None:
        obce = self.katalog / "obce"
        obce.mkdir()
        (obce / "tajne.txt").write_text("poza repozytorium\n")
        os.symlink(obce, self.korzen / "wyjscie")
        os.symlink(obce / "tajne.txt", self.korzen / "plik-link")
        os.mkfifo(self.korzen / "kolejka")
        self.assertEqual(self.kod(g.odczytaj_roboczy, self.repo, "wyjscie/tajne.txt"), "dowiazanie")
        self.assertEqual(self.kod(g.odczytaj_roboczy, self.repo, "plik-link"), "dowiazanie")
        self.assertEqual(self.kod(g.odczytaj_roboczy, self.repo, KATALOG), "nie-plik")
        self.assertEqual(self.kod(g.odczytaj_roboczy, self.repo, "kolejka"), "nie-plik")
        self.zapisz_plik("duzy.txt", "x" * 100)
        self.assertEqual(self.kod(g.odczytaj_roboczy, self.repo, "duzy.txt", 50), "za-duzy")

    def test_zapis_roboczy_atomowy_z_kontrola_wersji_i_prawami(self) -> None:
        sciezka = f"{KATALOG}/skrypty/uruchom.sh"
        wersja = g.odczytaj_roboczy(self.repo, sciezka).wersja
        nowa = g.zapisz_roboczy(self.repo, sciezka, b"#!/bin/bash\necho nowy\n", wersja, ZasadyKosza(None))
        self.assertEqual(self.odczytaj(sciezka), "#!/bin/bash\necho nowy\n")
        self.assertEqual(os.stat(self.korzen / sciezka).st_mode & 0o777, 0o755)
        self.assertEqual(self.kod(g.zapisz_roboczy, self.repo, sciezka, b"x", wersja, ZasadyKosza(None)), "plik-zmieniony")
        self.assertEqual(self.kod(g.zapisz_roboczy, self.repo, sciezka, b"x", None, ZasadyKosza(None)), "istnieje")
        g.zapisz_roboczy(self.repo, sciezka, b"trzeci\n", nowa, ZasadyKosza(None))
        self.assertEqual([p.name for p in (self.korzen / KATALOG / "skrypty").iterdir()], ["uruchom.sh"])

    def test_zapis_nowego_pliku_wymaga_istniejacego_katalogu(self) -> None:
        g.zapisz_roboczy(self.repo, f"{KATALOG}/rules/nowy.conf", b"n\n", None, ZasadyKosza(None))
        self.assertEqual(self.odczytaj(f"{KATALOG}/rules/nowy.conf"), "n\n")
        self.assertEqual(self.kod(g.zapisz_roboczy, self.repo, f"{KATALOG}/brak-katalogu/nowy.conf", b"n\n", None, ZasadyKosza(None)), "nie-ma")

    def test_zapis_nie_wychodzi_poza_repozytorium_przez_dowiazanie(self) -> None:
        obce = self.katalog / "obce"
        obce.mkdir()
        os.symlink(obce, self.korzen / "wyjscie")
        self.assertEqual(self.kod(g.zapisz_roboczy, self.repo, "wyjscie/x.txt", b"x\n", None, ZasadyKosza(None)), "dowiazanie")
        os.symlink(self.katalog / "obce" / "cel.txt", self.korzen / "link.txt")
        self.assertEqual(self.kod(g.zapisz_roboczy, self.repo, "link.txt", b"x\n", None, ZasadyKosza(None)), "plik-zmieniony")
        self.assertEqual(list(obce.iterdir()), [])


class TestRoznicy(PodstawaGit):
    def test_caly_plik_z_wierszami_dodanymi_i_usunietymi(self) -> None:
        wynik = g.roznica_tresci(b"a\nb\nc\n", b"a\nB\nc\nd\n")
        self.assertEqual(wynik["rodzaj"], "zmieniony")
        self.assertEqual((wynik["dodane"], wynik["usuniete"]), (2, 1))
        self.assertEqual([(w["t"], w["s"], w["n"], w["x"]) for w in wynik["wiersze"]],
                         [("=", 1, 1, "a"), ("-", 2, None, "b"), ("+", None, 2, "B"), ("=", 3, 3, "c"), ("+", None, 4, "d")])
        self.assertEqual(wynik["bloki"], [1, 4])

    def test_kontekst_zwija_dalekie_wiersze(self) -> None:
        stara = "".join(f"w{i}\n" for i in range(1, 21)).encode()
        nowa = stara.replace(b"w10\n", b"inny\n")
        wynik = g.roznica_tresci(stara, nowa, kontekst=2)
        typy = [w["t"] for w in wynik["wiersze"]]
        self.assertEqual(typy, ["~", "=", "=", "-", "+", "=", "=", "~"])
        self.assertEqual((wynik["wiersze"][0]["ukryte"], wynik["wiersze"][-1]["ukryte"]), (7, 8))
        self.assertEqual(wynik["bloki"], [3])
        pelny = g.roznica_tresci(stara, nowa)
        self.assertEqual(len(pelny["wiersze"]), 21)

    def test_plik_dodany_usuniety_bez_zmian_i_brak(self) -> None:
        dodany = g.roznica_tresci(None, b"x\ny\n")
        self.assertEqual((dodany["rodzaj"], dodany["dodane"], dodany["usuniete"]), ("dodany", 2, 0))
        usuniety = g.roznica_tresci(b"x\ny\n", None)
        self.assertEqual((usuniety["rodzaj"], usuniety["usuniete"]), ("usuniety", 2))
        bez = g.roznica_tresci(b"x\ny\n", b"x\ny\n")
        self.assertEqual((bez["rodzaj"], bez["dodane"], len(bez["wiersze"]), bez["bloki"]), ("bez-zmian", 0, 2, []))
        self.assertEqual(g.roznica_tresci(None, None)["rodzaj"], "brak")
        pusty = g.roznica_tresci(b"", b"a\n")
        self.assertEqual((pusty["rodzaj"], pusty["dodane"]), ("zmieniony", 1))

    def test_brak_znaku_nowego_wiersza_na_koncu_jest_oznaczony(self) -> None:
        wynik = g.roznica_tresci(b"a\nb", b"a\nb\n")
        self.assertEqual([(w["t"], w["x"], w.get("bez_konca_wiersza", False)) for w in wynik["wiersze"]], [("=", "a", False), ("-", "b", True), ("+", "b", False)])

    def test_binarne_i_nie_utf8_to_rodzaj_binarny(self) -> None:
        for dane in (b"\x00\x01", b"\xff\xfe\xfd"):
            with self.subTest(dane=dane):
                self.assertEqual(g.roznica_tresci(b"a\n", dane)["rodzaj"], "binarny")

    def test_polskie_znaki_i_cr_zostaja(self) -> None:
        wynik = g.roznica_tresci("zażółć\r\ngęślą\n".encode(), "zażółć\r\njaźń\n".encode())
        self.assertEqual([w["x"] for w in wynik["wiersze"]], ["zażółć\r", "gęślą", "jaźń"])

    def test_za_wiele_wierszy(self) -> None:
        with mock.patch.object(g, "MAKS_WIERSZY_ROZNICY", 3):
            self.assertEqual(self.kod(g.roznica_tresci, b"1\n2\n3\n4\n", b"x\n"), "za-duzy")

    def test_zewnetrzny_program_roznic_i_konwersja_tekstu_nie_sa_uzywane(self) -> None:
        znacznik = self.katalog / "znacznik"
        program = self.katalog / "diff.sh"
        program.write_text(f"#!/bin/sh\ntouch {znacznik}\n")
        os.chmod(program, 0o755)
        env = {**os.environ, "GIT_EXTERNAL_DIFF": str(program)}
        with mock.patch.dict(os.environ, env, clear=True):
            wynik = g.roznica_tresci(b"a\n", b"b\n")
        self.assertEqual(wynik["dodane"], 1)
        self.assertFalse(znacznik.exists())


class TestZatwierdzaniaICofania(PodstawaGit):
    def test_zatwierdzenie_jednego_pliku_zostawia_inne_zmiany(self) -> None:
        self.zapisz_plik("README.md", "zmiana w readme\n")
        self.zapisz_plik(f"{KATALOG}/rules/dane.json", '{"a": 2}\n')
        self.git("add", f"{KATALOG}/rules/dane.json")
        self.zapisz_plik("nowy.txt", "nowy\n")
        rewizja = g.zatwierdz_plik(self.repo, "README.md", "Opis zmiany\n\nSzczegóły\n")
        self.assertEqual(self.git("rev-parse", "HEAD"), rewizja)
        self.assertEqual(self.git("show", "--name-only", "--format=%B", "HEAD").split("\n")[0], "Opis zmiany")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD"), "README.md")
        stan = {z["sciezka"]: z["w_indeksie"] for z in g.zmiany_robocze(self.repo)}
        self.assertEqual(stan, {f"{KATALOG}/rules/dane.json": True, "nowy.txt": False})

    def test_zatwierdzenie_nowego_pliku(self) -> None:
        self.zapisz_plik("nowy.txt", "nowy\n")
        g.zatwierdz_plik(self.repo, "nowy.txt", "Nowy plik\n")
        self.assertEqual(self.git("show", "--name-status", "--format=", "HEAD"), "A\tnowy.txt")

    def test_brak_zmian_nie_tworzy_rewizji(self) -> None:
        przed = self.git("rev-parse", "HEAD")
        self.assertEqual(self.kod(g.zatwierdz_plik, self.repo, "README.md", "Nic\n"), "brak-zmian")
        self.assertEqual(self.git("rev-parse", "HEAD"), przed)

    def test_cofniecie_rewizji_commitem_odwracajacym(self) -> None:
        cofana = g.rozwiaz_rewizje(self.repo, "HEAD")
        pliki = g.sprawdz_mozliwosc_cofniecia(self.repo, cofana)
        self.assertEqual([p["sciezka"] for p in pliki], [f"{KATALOG}/rules/zwykly.conf"])
        g.zastosuj_cofniecie(self.repo, cofana)
        self.assertTrue(g.indeks_ma_zmiany(self.repo))
        nowa = g.zatwierdz_indeks(self.repo, "Cofnięcie zmiany y\n")
        self.assertEqual(self.odczytaj(f"{KATALOG}/rules/zwykly.conf"), "x=1\ny=2\nz=3\n")
        self.assertEqual(self.git("rev-parse", "HEAD"), nowa)
        self.assertEqual(self.git("rev-parse", "HEAD~1"), cofana)

    def test_cofniecie_rewizji_juz_odwroconej_nie_zmienia_niczego_i_nie_zostawia_operacji_w_toku(self) -> None:
        """`git revert --no-commit` na rewizji, której skutek już cofnięto, kończy się powodzeniem bez zmian, ale zostawia REVERT_HEAD (A04-02)."""
        cofana = g.rozwiaz_rewizje(self.repo, "HEAD")
        g.zastosuj_cofniecie(self.repo, cofana)
        g.zatwierdz_indeks(self.repo, "Cofnięcie zmiany y\n")
        przed = self.git("rev-parse", "HEAD")
        g.zastosuj_cofniecie(self.repo, cofana)
        self.assertFalse(g.indeks_ma_zmiany(self.repo))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIsNone(g.operacja_w_toku(self.repo))
        self.assertEqual(self.git("rev-parse", "HEAD"), przed)
        self.assertEqual(g.wymagaj_gotowosci_do_zapisu(self.repo), "main")

    def test_porzucenie_cofniecia_zdejmuje_stan_bez_ruszania_zmian(self) -> None:
        (self.korzen / ".git" / "REVERT_HEAD").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.assertEqual(g.operacja_w_toku(self.repo), "cofanie zmiany (revert)")
        self.zapisz_plik("nowy.txt", "nowy\n")
        g.porzuc_cofniecie(self.repo)
        self.assertIsNone(g.operacja_w_toku(self.repo))
        self.assertEqual(self.odczytaj("nowy.txt"), "nowy\n")

    def test_konflikt_cofniecia_przywraca_poprzedni_stan(self) -> None:
        cofana = g.rozwiaz_rewizje(self.repo, "HEAD")
        self.zapisz_plik(f"{KATALOG}/rules/zwykly.conf", "x=1\ny=333\nz=3\n")
        self.git("commit", "-q", "-am", "Kolejna zmiana y")
        przed = self.git("rev-parse", "HEAD")
        self.assertEqual(self.kod(g.zastosuj_cofniecie, self.repo, cofana), "konflikt-cofniecia")
        self.assertEqual(self.git("rev-parse", "HEAD"), przed)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.odczytaj(f"{KATALOG}/rules/zwykly.conf"), "x=1\ny=333\nz=3\n")
        self.assertIsNone(g.operacja_w_toku(self.repo))

    def test_cofniecie_odmawia_dla_scalenia_pierwszej_rewizji_i_zmian_roboczych(self) -> None:
        pierwsza = g.rozwiaz_rewizje(self.repo, "HEAD~1")
        self.assertEqual(self.kod(g.sprawdz_mozliwosc_cofniecia, self.repo, pierwsza), "cofniecie-niemozliwe")
        self.git("checkout", "-q", "-b", "boczna", "HEAD~1")
        self.zapisz_plik("boczny.txt", "b\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Boczna")
        boczna = g.rozwiaz_rewizje(self.repo, "HEAD")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Scalenie", "boczna")
        self.assertEqual(self.kod(g.sprawdz_mozliwosc_cofniecia, self.repo, g.rozwiaz_rewizje(self.repo, "HEAD")), "cofniecie-niemozliwe")
        self.zapisz_plik("boczny.txt", "zmieniony lokalnie\n")
        self.assertEqual(self.kod(g.sprawdz_mozliwosc_cofniecia, self.repo, boczna), "robocze-zmiany")

    def test_cofniecie_rewizji_spoza_galezi_i_przy_indeksie_z_zmianami(self) -> None:
        self.git("checkout", "-q", "-b", "boczna", "HEAD~1")
        self.zapisz_plik("boczny.txt", "b\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Boczna")
        boczna = g.rozwiaz_rewizje(self.repo, "HEAD")
        self.git("checkout", "-q", "main")
        self.assertEqual(self.kod(g.sprawdz_mozliwosc_cofniecia, self.repo, boczna), "cofniecie-niemozliwe")
        self.zapisz_plik("README.md", "w indeksie\n")
        self.git("add", "README.md")
        self.assertEqual(self.kod(g.sprawdz_mozliwosc_cofniecia, self.repo, g.rozwiaz_rewizje(self.repo, "HEAD")), "robocze-zmiany")


class TestBlokady(PodstawaGit):
    def test_druga_blokada_jest_odrzucana_do_zwolnienia_pierwszej(self) -> None:
        with g.blokada(self.repo):
            with contextlib.ExitStack() as stos:
                drugie = g.otworz_repozytorium(stos, str(self.korzen), AUTOR)
                with self.assertRaises(BladPliku) as k, g.blokada(drugie):
                    pass
                self.assertEqual(k.exception.kod, "zmiana-w-trakcie")
        with g.blokada(self.repo):
            pass

    def test_brak_programu_git_to_narzedzie_niedostepne(self) -> None:
        with mock.patch.object(g.shutil, "which", return_value=None):
            self.assertEqual(self.kod(g._program_git), "narzedzie-niedostepne")

    def test_blad_git_ma_czytelny_kod_a_polecenie_trwajace_za_dlugo_limit_czasu(self) -> None:
        self.assertEqual(self.kod(g.uruchom, self.repo, ["cat-file", "-p", "0000000000000000000000000000000000000000"]), "git-blad")
        with self.assertRaises(BladPliku) as k:
            g.uruchom(self.repo, ["hash-object", "--stdin"], wejscie=b"x" * 10, limit_s=0.0)
        self.assertEqual(k.exception.kod, "limit-czasu")
