"""Układ danaco-services w instalatorze (tryb próbny `--korzen`): domyślne wyjście, dziennik akcji w katalogu dzienników,
przeniesienie działającej instalacji z danymi (ponawialne, bez nadpisywania, odwracalne tą samą opcją `--wyjscie`), jedna nazwa
pliku ustawień z programem (`sciezka_ustawien`, obie nazwy czytane). Układ serwera (katalog główny z `danaco-services`, katalog
sekretów) test zakłada pod katalogiem próbnym, więc nie zależy od maszyny, na której działa; instalator kopiuje program `rsync`."""

import json
import os
import re
import shutil
import stat
import subprocess
import unittest
from pathlib import Path

from danaco_diagnostic.ustawienia import sciezka_ustawien

from .podstawa import PrzypadekZKatalogiem

APLIKACJA = Path(__file__).resolve().parents[1]
KATALOG_KONFIGURACJI = APLIKACJA.parent / "diagnostic-config"
NAZWA_SERWERA = os.uname().nodename.split(".")[0]
BRAK_RSYNC = "Brak programu rsync (instalator kopiuje nim program)."


def szkielet_serwera(korzen: Path) -> None:
    """Układ serwera Danaco pod katalogiem próbnym: katalog główny serwera z katalogiem usług i katalog sekretów `/etc/danaco/secrets`."""
    (korzen / NAZWA_SERWERA / "danaco-services").mkdir(parents=True, exist_ok=True)
    (korzen / "etc" / "danaco" / "secrets").mkdir(parents=True, exist_ok=True)


@unittest.skipUnless(shutil.which("rsync"), BRAK_RSYNC)
class TestUkladuDanacoServices(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = self.katalog / "korzen"
        szkielet_serwera(self.korzen)
        self.sekrety = self.korzen / "etc" / "danaco" / "secrets" / "danaco-diagnostic"
        self.stare = self.korzen / "stare" / "danaco-diagnostic"
        self.nowe = self.korzen / "nowe" / "danaco-services" / "danaco-diagnostic"
        self.logi_nowe = self.korzen / "nowe" / "danaco-services" / "logs" / "danaco-diagnostic" / "production"

    def instalator(self, *dodatkowe: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-zainstaluj"), "--korzen", str(self.korzen), "--serwer", "nowy-serwer", "--wersja", "probna", *dodatkowe],
            capture_output=True, text=True, timeout=180, check=False,
        )

    def zainstaluj(self, wyjscie: Path) -> subprocess.CompletedProcess:
        wynik = self.instalator("--wyjscie", str(wyjscie))
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        return wynik

    def ustawienia(self) -> dict:
        zywe = next(self.korzen.rglob("secrets/danaco-diagnostic/ustawienia.json"))
        return json.loads(zywe.read_text(encoding="utf-8"))

    def zainstaluj_dawny_uklad(self) -> None:
        self.zainstaluj(self.stare)
        (self.stare / "data" / "odwiedziny" / "odwiedziny.sqlite").write_bytes(b"baza")
        (self.stare / "data" / "strony-historia.json").write_text('{"strony": 1}', encoding="utf-8")
        (self.stare / "logs" / "akcje-2026-10.jsonl").write_text('{"akcja": "restart"}\n', encoding="utf-8")

    def test_wyjscie_w_katalogu_uslug_ma_dziennik_akcji_w_katalogu_dziennikow(self) -> None:
        self.zainstaluj(self.nowe)
        self.assertTrue((self.nowe / "app" / "danaco_diagnostic").is_dir())
        self.assertTrue((self.nowe / "data" / "odwiedziny").is_dir())
        self.assertFalse((self.nowe / "logs").exists())
        self.assertTrue((self.logi_nowe / "README.md").is_file())
        self.assertIn("danaco-diagnostic", (self.logi_nowe.parent / "README.md").read_text(encoding="utf-8"))
        ustawienia = self.ustawienia()
        self.assertEqual((ustawienia["wyjscie"], ustawienia["katalog_logow"]), (str(self.nowe), str(self.logi_nowe)))

    def test_instalator_zaklada_jednostke_i_czasomierz_agregacji_kosztow(self) -> None:
        wynik = self.zainstaluj(self.nowe)
        systemd = self.korzen / "etc" / "systemd" / "system"
        usluga = (systemd / "danaco-diagnostic-costs.service").read_text(encoding="utf-8")
        czasomierz = (systemd / "danaco-diagnostic-costs.timer").read_text(encoding="utf-8")
        self.assertIn("ExecStart=/usr/local/sbin/danaco-diagnostic koszty", usluga)
        self.assertIn(f"Documentation=file:{self.nowe}/README.md", usluga)  # @WYJSCIE@ podstawione
        self.assertNotIn("@WYJSCIE@", usluga)
        self.assertIn("OnUnitActiveSec=5min", czasomierz)
        self.assertIn("danaco-diagnostic-costs.timer", wynik.stdout)
        self.assertEqual(oct((systemd / "danaco-diagnostic-costs.timer").stat().st_mode & 0o777), "0o644")

    def test_inne_wyjscie_trzyma_dziennik_obok_programu_bez_pola_w_ustawieniach(self) -> None:
        self.zainstaluj(self.stare)
        self.assertTrue((self.stare / "logs" / "README.md").is_file())
        self.assertNotIn("katalog_logow", self.ustawienia())

    def test_przeniesienie_dawnego_ukladu_zachowuje_dane_i_dziennik_akcji(self) -> None:
        self.zainstaluj_dawny_uklad()
        wynik = self.zainstaluj(self.nowe)
        self.assertIn("Katalog wyjścia przeniesiony", wynik.stdout)
        self.assertIn("Dziennik akcji przeniesiony", wynik.stdout)
        self.assertFalse(self.stare.exists())
        self.assertEqual((self.nowe / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.nowe / "data" / "strony-historia.json").read_text(encoding="utf-8"), '{"strony": 1}')
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertFalse((self.nowe / "logs").exists())
        self.assertEqual(self.ustawienia()["katalog_logow"], str(self.logi_nowe))

    def test_ponowne_uruchomienie_niczego_nie_przenosi_ani_nie_zmienia(self) -> None:
        self.zainstaluj_dawny_uklad()
        self.zainstaluj(self.nowe)
        wynik = self.zainstaluj(self.nowe)
        self.assertNotIn("przeniesion", wynik.stdout)
        self.assertEqual((self.nowe / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')

    def test_ta_sama_opcja_wyjscie_z_dawnym_katalogiem_cofa_przeniesienie(self) -> None:
        self.zainstaluj_dawny_uklad()
        self.zainstaluj(self.nowe)
        (self.logi_nowe / "akcje-2026-11.jsonl").write_text('{"akcja": "nowy"}\n', encoding="utf-8")
        self.zainstaluj(self.stare)
        self.assertFalse(self.nowe.exists())
        self.assertFalse(self.logi_nowe.parent.exists())
        self.assertEqual((self.stare / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.stare / "logs" / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertEqual((self.stare / "logs" / "akcje-2026-11.jsonl").read_text(encoding="utf-8"), '{"akcja": "nowy"}\n')
        ustawienia = self.ustawienia()
        self.assertEqual(ustawienia["wyjscie"], str(self.stare))
        self.assertNotIn("katalog_logow", ustawienia)

    def test_istniejacy_szkielet_nowego_katalogu_nie_blokuje_przeniesienia(self) -> None:
        """Opis wdrożony z konfiguracji przed instalacją (`README.md`, `index.html`) nie może zostawić danych w dawnym katalogu."""
        self.zainstaluj_dawny_uklad()
        self.nowe.mkdir(parents=True)
        (self.nowe / "README.md").write_text("opis z konfiguracji", encoding="utf-8")
        self.zainstaluj(self.nowe)
        self.assertFalse(self.stare.exists())
        self.assertEqual((self.nowe / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertNotEqual((self.nowe / "README.md").read_text(encoding="utf-8"), "opis z konfiguracji")

    def test_dokumentacja_tematyczna_trafia_do_katalogu_wyjscia_bez_materialow_historycznych(self) -> None:
        """README na serwerze odsyła do dokumentów tematycznych, więc instalator kopiuje `dokumentacja/*.md` (nie podkatalogi) i usuwa dokumenty, których już nie ma."""
        zrodlo = APLIKACJA.parent / "dokumentacja"
        self.nowe.mkdir(parents=True)
        (self.nowe / "dokumentacja").mkdir()
        (self.nowe / "dokumentacja" / "usuniety-dokument.md").write_text("stary", encoding="utf-8")
        self.zainstaluj(self.nowe)
        docelowa = self.nowe / "dokumentacja"
        oczekiwane = {p.name for p in zrodlo.glob("*.md")}
        self.assertGreater(len(oczekiwane), 10)
        self.assertEqual({p.name for p in docelowa.iterdir()}, oczekiwane)
        self.assertFalse((docelowa / "danaco-code-cli-config").exists())
        self.assertEqual((docelowa / "kontrakt-api.md").read_bytes(), (zrodlo / "kontrakt-api.md").read_bytes())
        self.assertEqual(stat.S_IMODE((docelowa / "kontrakt-api.md").stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(docelowa.stat().st_mode), 0o755)
        # Każdy odsyłacz do dokumentu w README.md na serwerze prowadzi do pliku (poza materiałem historycznym, którego instalator nie kopiuje).
        readme = (self.nowe / "README.md").read_text(encoding="utf-8")
        odsylacze = re.findall(r"\]\((dokumentacja/[^)#]+\.md)\)", readme)
        self.assertGreater(len(odsylacze), 10)
        brakujace = [o for o in odsylacze if not o.startswith("dokumentacja/danaco-code-cli-config/") and not (self.nowe / o).is_file()]
        self.assertEqual(brakujace, [])

    def test_dokumentacja_w_nowym_i_dawnym_wyjsciu_nie_blokuje_przeniesienia(self) -> None:
        """Instalator odtwarza `dokumentacja/` sam, więc ten sam dokument po obu stronach nie jest konfliktem, a dawny katalog znika."""
        self.zainstaluj_dawny_uklad()
        self.assertTrue((self.stare / "dokumentacja" / "akcje.md").is_file())
        (self.nowe / "dokumentacja").mkdir(parents=True)
        (self.nowe / "dokumentacja" / "akcje.md").write_text("wdrożone wcześniej z konfiguracji", encoding="utf-8")
        self.zainstaluj(self.nowe)
        self.assertFalse(self.stare.exists())
        self.assertEqual((self.nowe / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"baza")
        self.assertNotEqual((self.nowe / "dokumentacja" / "akcje.md").read_text(encoding="utf-8"), "wdrożone wcześniej z konfiguracji")

    def test_przeniesienie_przerwane_po_przeniesieniu_katalogu_konczy_sie_przy_nastepnym_uruchomieniu(self) -> None:
        self.zainstaluj_dawny_uklad()
        self.nowe.parent.mkdir(parents=True)
        os.rename(self.stare, self.nowe)
        self.zainstaluj(self.nowe)
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertFalse((self.nowe / "logs").exists())
        self.assertEqual(self.ustawienia()["katalog_logow"], str(self.logi_nowe))

    def test_konflikt_nazw_przerywa_przeniesienie_bez_nadpisania(self) -> None:
        self.zainstaluj_dawny_uklad()
        (self.nowe / "data" / "odwiedziny").mkdir(parents=True)
        (self.nowe / "data" / "odwiedziny" / "odwiedziny.sqlite").write_bytes(b"inna")
        wynik = self.instalator("--wyjscie", str(self.nowe))
        self.assertNotEqual(wynik.returncode, 0)
        self.assertIn("odwiedziny.sqlite", wynik.stderr)
        self.assertEqual((self.nowe / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"inna")
        self.assertEqual((self.stare / "data" / "odwiedziny" / "odwiedziny.sqlite").read_bytes(), b"baza")

    def zdalne_wyjscie(self, korzen: Path) -> str:
        """Wynik polecenia ustalającego katalog wyjścia na innym serwerze, wykonanego tu z układem serwera spod `korzen`."""
        tekst = (APLIKACJA / "danaco-diagnostic-zainstaluj").read_text(encoding="utf-8")
        blok = re.search(r"^ZDALNE_WYJSCIE=.*?fi'$", tekst, re.S | re.M)
        self.assertIsNotNone(blok)
        wynik = subprocess.run(["bash", "-c", blok.group(0) + '\nbash -c "$ZDALNE_WYJSCIE"'], capture_output=True, text=True, timeout=30, check=False,
                               env={**os.environ, "DANACO_DIAGNOSTIC_KORZEN": str(korzen)})
        self.assertEqual(wynik.returncode, 0, wynik.stderr)
        return wynik.stdout.strip()

    def test_wdrozenie_zdalne_ustala_katalog_wyjscia_w_katalogu_uslug_innego_serwera(self) -> None:
        """Polecenie wykonywane na innym serwerze (tu: na tym, z układem pod katalogiem próbnym) wybiera katalog usług, a nie dawny katalog główny."""
        self.assertEqual(self.zdalne_wyjscie(self.korzen), f"{self.korzen}/{NAZWA_SERWERA}/danaco-services/danaco-diagnostic")

    def test_wdrozenie_zdalne_na_serwerze_bez_katalogu_uslug_i_bez_ustawien_daje_wyjscie_domyslne(self) -> None:
        self.assertEqual(self.zdalne_wyjscie(self.katalog / "pusty"), "/danaco-services/danaco-diagnostic")

    def test_instalacja_probna_tworzy_ustawienia_pod_sciezka_ustawien_programu(self) -> None:
        """Instalator i program mają jedną regułę nazwy pliku ustawień (A10-01): świeża instalacja zapisuje plik, który usługa przeczyta."""
        self.zainstaluj(self.nowe)
        plik = sciezka_ustawien(self.sekrety)
        self.assertEqual(plik, self.sekrety / "ustawienia.json")
        self.assertTrue(plik.is_file())
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        self.assertEqual(json.loads(plik.read_text(encoding="utf-8"))["wyjscie"], str(self.nowe))

    def test_istniejacy_plik_settings_json_jest_uzupelniany_w_miejscu_zamiast_tworzenia_drugiego(self) -> None:
        """Dawna nazwa pliku (`settings.json`) nadal działa: instalator czyta ją i uzupełnia, a program wybiera ten sam plik (D-11)."""
        self.sekrety.mkdir(parents=True)
        startowe = json.loads((KATALOG_KONFIGURACJI / "ustawienia-nowy-serwer.json").read_text(encoding="utf-8"))
        startowe["serwer_akcji"] = "danaco-lex"
        (self.sekrety / "settings.json").write_text(json.dumps(startowe), encoding="utf-8")
        self.zainstaluj(self.nowe)
        self.assertFalse((self.sekrety / "ustawienia.json").exists())
        dane = json.loads((self.sekrety / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual((dane["wyjscie"], dane["serwer_akcji"]), (str(self.nowe), "danaco-lex"))
        self.assertEqual(sciezka_ustawien(self.sekrety), self.sekrety / "settings.json")

    def test_dziennik_akcji_nie_dostaje_praw_0644_od_instalatora(self) -> None:
        """Instalator nie rozszerza praw plików dziennika akcji; dawne 0644 zwęża do 0640 (A02-10, D-19)."""
        self.zainstaluj(self.nowe)
        plik = self.logi_nowe / "akcje-2026-10.jsonl"
        plik.write_text('{"akcja": "x"}\n', encoding="utf-8")
        plik.chmod(0o644)
        self.zainstaluj(self.nowe)
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE((self.logi_nowe / "README.md").stat().st_mode), 0o644)

    def test_instalator_zainstalowanej_kopii_odtwarza_katalog_dziennika_akcji(self) -> None:
        """Uruchomienie z `<wyjscie>/app` (źródło równe wyjściu) nie kopiuje programu, ale dziennik akcji musi istnieć."""
        self.zainstaluj(self.nowe)
        for plik in self.logi_nowe.iterdir():
            plik.unlink()
        self.logi_nowe.rmdir()
        wynik = subprocess.run([str(self.nowe / "app" / "danaco-diagnostic-zainstaluj"), "--korzen", str(self.korzen), "--serwer", "nowy-serwer", "--wyjscie", str(self.nowe)],
                               capture_output=True, text=True, timeout=180, check=False)
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        self.assertTrue(self.logi_nowe.is_dir())

    def test_odinstalowanie_z_katalogiem_usuwa_tez_dziennik_akcji_poza_programem(self) -> None:
        self.zainstaluj(self.nowe)
        wynik = self.instalator("--odinstaluj", "--z-katalogiem", "--wyjscie", str(self.nowe))
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        self.assertFalse(self.nowe.exists())
        self.assertFalse(self.logi_nowe.parent.exists())

    def katalog_roboczy_asystenta(self, sciezka: str) -> Path:
        """Katalog roboczy asystenta pod katalogiem próbnym (instalator w trybie próbnym szuka wszystkich ścieżek systemu pod `--korzen`) z dawną
        kopią ustawień miejsca Code CLI i plikiem obok, którego instalator ruszać nie może."""
        katalog = self.korzen / sciezka.lstrip("/")
        katalog.mkdir(parents=True, exist_ok=True)
        (katalog / "ustawienia-cli.json").write_text("{}", encoding="utf-8")
        (katalog / "instrukcja.txt").write_text("zostaje", encoding="utf-8")
        return katalog

    def test_instalator_usuwa_jednorazowo_dawna_kopie_ustawien_miejsca_z_domyslnego_katalogu_roboczego_asystenta(self) -> None:
        """Kopię składały wcześniejsze wydania; usługa nie sprząta jej już przy każdym pytaniu, tylko instalator raz (A06-08)."""
        katalog = self.katalog_roboczy_asystenta("/run/danaco-diagnostic/asystent")
        pierwsza = self.zainstaluj(self.nowe)
        self.assertFalse((katalog / "ustawienia-cli.json").exists())
        self.assertEqual((katalog / "instrukcja.txt").read_text(encoding="utf-8"), "zostaje")
        self.assertIn("Usunięto dawną kopię ustawień miejsca Code CLI", pierwsza.stdout)
        druga = self.zainstaluj(self.nowe)
        self.assertNotIn("dawną kopię ustawień miejsca Code CLI", druga.stdout)
        self.assertEqual((katalog / "instrukcja.txt").read_text(encoding="utf-8"), "zostaje")

    def test_dawna_kopia_ustawien_miejsca_jest_szukana_w_katalogu_roboczym_z_ustawien_serwera(self) -> None:
        """Katalog roboczy asystenta zmieniony w ustawieniach (`asystent.katalog_roboczy`) wskazuje, gdzie instalator szuka dawnej kopii."""
        self.zainstaluj(self.nowe)
        plik_ustawien = next(self.korzen.rglob("secrets/danaco-diagnostic/ustawienia.json"))
        dane = json.loads(plik_ustawien.read_text(encoding="utf-8"))
        dane["asystent"] = {**dane.get("asystent", {}), "katalog_roboczy": "/srv/asystent-wlasny"}
        plik_ustawien.write_text(json.dumps(dane), encoding="utf-8")
        wlasny = self.katalog_roboczy_asystenta("/srv/asystent-wlasny")
        domyslny = self.katalog_roboczy_asystenta("/run/danaco-diagnostic/asystent")
        wynik = self.zainstaluj(self.nowe)
        self.assertFalse((wlasny / "ustawienia-cli.json").exists())
        self.assertTrue((domyslny / "ustawienia-cli.json").exists(), "instalator nie ma ruszać katalogu, którego ustawienia nie wskazują")
        self.assertEqual((wlasny / "instrukcja.txt").read_text(encoding="utf-8"), "zostaje")
        self.assertIn("Usunięto dawną kopię ustawień miejsca Code CLI", wynik.stdout)

    def test_instalacja_bez_dawnej_kopii_ustawien_miejsca_nic_o_niej_nie_wypisuje(self) -> None:
        wynik = self.zainstaluj(self.nowe)
        self.assertNotIn("dawną kopię ustawień miejsca Code CLI", wynik.stdout + wynik.stderr)


class TestTrybuProbnego(PrzypadekZKatalogiem):
    def test_tryb_probny_pod_sudo_jest_odrzucany(self) -> None:
        """Tryb próbny pod sudo zostawiałby pliki roota w katalogu próbnym i mógłby sięgnąć po prawdziwe sekrety serwera (A10-23)."""
        wynik = subprocess.run([str(APLIKACJA / "danaco-diagnostic-zainstaluj"), "--korzen", str(self.katalog / "korzen"), "--serwer", "nowy-serwer"],
                               capture_output=True, text=True, timeout=60, check=False, env={**os.environ, "SUDO_USER": "ktos"})
        self.assertNotEqual(wynik.returncode, 0)
        self.assertIn("pod sudo", wynik.stderr)
        self.assertFalse((self.katalog / "korzen").exists())


class TestRegulyPlikuUstawien(PrzypadekZKatalogiem):
    """Funkcja powłoki `plik_ustawien` instalatora i `ustawienia.sciezka_ustawien()` to jedna reguła wyboru pliku ustawień (A10-21, D-11)."""

    def plik_ustawien_powloki(self, katalog: Path) -> str:
        tekst = (APLIKACJA / "danaco-diagnostic-zainstaluj").read_text(encoding="utf-8")
        funkcja = re.search(r"^plik_ustawien\(\) \{.*?^\}$", tekst, re.S | re.M)
        self.assertIsNotNone(funkcja)
        wynik = subprocess.run(["bash", "-c", funkcja.group(0) + '\nplik_ustawien "$1"', "bash", str(katalog)], capture_output=True, text=True, timeout=30, check=True)
        return wynik.stdout.strip()

    def test_powloka_i_program_wybieraja_ten_sam_plik(self) -> None:
        for istniejace, oczekiwany in (((), "ustawienia.json"), (("settings.json",), "settings.json"), (("ustawienia.json",), "ustawienia.json"),
                                        (("settings.json", "ustawienia.json"), "ustawienia.json")):
            with self.subTest(istniejace=istniejace):
                katalog = self.katalog / "-".join(istniejace or ("brak",))
                katalog.mkdir()
                for nazwa in istniejace:
                    (katalog / nazwa).write_text("{}", encoding="utf-8")
                self.assertEqual(sciezka_ustawien(katalog), katalog / oczekiwany)
                self.assertEqual(self.plik_ustawien_powloki(katalog), str(katalog / oczekiwany))


class TestPlikowStartowychUkladu(unittest.TestCase):
    def pliki(self) -> dict[str, dict]:
        katalog = APLIKACJA.parent / "diagnostic-config"
        return {p.stem.removeprefix("ustawienia-"): json.loads(p.read_text(encoding="utf-8")) for p in katalog.glob("ustawienia-*.json")}

    def test_serwery_danaco_maja_program_w_katalogu_uslug_a_dziennik_akcji_w_katalogu_dziennikow(self) -> None:
        for serwer in ("danaco-nexus", "danaco-server"):
            with self.subTest(serwer=serwer):
                dane = self.pliki()[serwer]
                self.assertEqual(dane["wyjscie"], f"/{serwer}/danaco-services/danaco-diagnostic")
                self.assertEqual(dane["katalog_logow"], f"/{serwer}/danaco-services/logs/danaco-diagnostic/production")

    def test_zaden_plik_startowy_nie_wskazuje_dawnego_katalogu_glownego_serwera(self) -> None:
        for serwer, dane in self.pliki().items():
            with self.subTest(serwer=serwer):
                self.assertNotRegex(dane["wyjscie"], r"^/danaco-(nexus|server|system|web|data)/danaco-diagnostic$")
                self.assertTrue(dane["wyjscie"].endswith("/danaco-services/danaco-diagnostic"), dane["wyjscie"])


if __name__ == "__main__":
    unittest.main()
