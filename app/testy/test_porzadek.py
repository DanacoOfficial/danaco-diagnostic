import json
import os
import threading
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import porzadek, procesy, sesje
from danaco_diagnostic.kontekst import unix_z_iso

from .podstawa import FalszywyProc, FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne

UUID_A = "6d66cf5f-fcac-4c65-9af2-1215149d8b26"
UUID_B = "aaaaaaaa-1111-4222-8333-444444444444"
UUID_C = "cccccccc-1111-4222-8333-555555555555"
CLAUDE = ["/home/danaco-agent/.claude/remote/ccd-cli/2.1.286", "--output-format", "stream-json"]
PLAYWRIGHT = ["node", "/opt/node/bin/playwright", "mcp", "--headless", "--isolated"]
CHROME = ["/opt/pw/chromium-1243/chrome-linux64/chrome", "--headless", "--user-data-dir=/tmp/profil"]
GODZINA = 3600
MARTWY_WLASCICIEL = {"CLAUDE_PID": "4000000"}


def napis_czasu(sekundy_temu: float) -> str:
    return datetime.fromtimestamp(time.time() - sekundy_temu, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class PodstawaPorzadku(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.sesje = self.katalog / "sesje"

    def start_dla_wieku(self, wiek_s: float) -> int:
        return int((time.time() - wiek_s - self.proc.czas_rozruchu) * procesy.CLK_TCK)

    def dodaj(self, pid: int, comm: str, argv: list[str], ppid: int = 1, wiek_s: float = 10 * GODZINA, **pola) -> None:
        self.proc.dodaj(pid, comm, ppid=ppid, argv=argv, uid=pola.pop("uid", 0), start=self.start_dla_wieku(wiek_s), **pola)

    def sesja(self, katalog: str, uuid: str, nazwa: str, stan: str = "aktywna", ostatni_slad_s: float = 60, konto: str = "danaco-agent", readme: str | None = None) -> None:
        sciezka = self.sesje / konto / katalog
        sciezka.mkdir(parents=True)
        (sciezka / "sesja.json").write_text(json.dumps({
            "session_id": uuid, "nazwa": nazwa, "stan": stan, "cwd": "/p", "utworzono": napis_czasu(99999), "ostatnia_aktywnosc": napis_czasu(ostatni_slad_s),
        }), encoding="utf-8")
        if readme is not None:
            (sciezka / "README.md").write_text(readme, encoding="utf-8")

    def policz(self, uslugi=None, kontenery=None):
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k, z_pamiecia=True)
        k.tabela_procesow = tabela
        sesje.podlacz(k)
        procesy.klasyfikuj_podstawowo(k, tabela, {p.pid: p for p in tabela})
        return k, porzadek.oblicz(k, tabela, uslugi=uslugi, kontenery=kontenery)

    @staticmethod
    def grupa(wynik, identyfikator_zawiera: str):
        znalezione = [g for g in wynik["grupy"] if identyfikator_zawiera in g["id"]]
        assert len(znalezione) == 1, [g["id"] for g in wynik["grupy"]]
        return znalezione[0]

    def przegladarka(self, pid_pomocnika: int, ppid: int, wiek_s: float, srodowisko: dict[str, str] | None = None, pid_uchwytu: int = 500, ticki: int = 0) -> None:
        """Pomocnik `playwright mcp`, główny proces Chrome, jego renderer i uchwyt zgłaszania awarii (rodzicem uchwytu jest init)."""
        self.dodaj(pid_pomocnika, "node", PLAYWRIGHT, ppid=ppid, wiek_s=wiek_s, pss_kb=1000, srodowisko=srodowisko, ticki=ticki)
        self.dodaj(pid_pomocnika + 1, "chrome", CHROME, ppid=pid_pomocnika, wiek_s=wiek_s, pss_kb=2000, ticki=ticki)
        self.dodaj(pid_pomocnika + 2, "chrome", [CHROME[0], "--type=renderer", f"--crashpad-handler-pid={pid_uchwytu}"], ppid=pid_pomocnika + 1, wiek_s=wiek_s, pss_kb=3000, ticki=ticki)
        self.dodaj(pid_uchwytu, "chrome_crashpad", ["/opt/pw/chrome_crashpad_handler", "--database=/db"], ppid=1, wiek_s=wiek_s, pss_kb=100, ticki=ticki)


class TestPowiazaniaZSesja(PodstawaPorzadku):
    def test_przegladarka_zywej_sesji_ma_sesje_i_nie_jest_pozostaloscia(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Diagnostyka", readme="# Sesja\n\n## Cel\nPrzegląd stanu projektu.\n")
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=2 * GODZINA, pss_kb=5000)
        self.przegladarka(11, ppid=10, wiek_s=2 * GODZINA)
        _, wynik = self.policz()
        przegladarka = self.grupa(wynik, "przegladarka:11")
        self.assertEqual(przegladarka["nazwa"], "Przeglądarka sesji Claude")
        self.assertEqual(sorted(c["pid"] for c in przegladarka["czlonkowie"]), [11, 12, 13, 500])
        self.assertEqual((przegladarka["procesy"], przegladarka["pamiec_b"]), (4, 6100 * 1024))
        self.assertFalse(przegladarka["pozostalosc"])
        self.assertEqual(przegladarka["sesja"]["id"], UUID_A)
        self.assertEqual(przegladarka["sesja"]["nazwa"], "Diagnostyka")
        self.assertEqual(przegladarka["sesja"]["cel"], "Przegląd stanu projektu.")
        self.assertEqual(przegladarka["stan_sesji"], "aktywna")
        sesja = self.grupa(wynik, "sesja:10")
        self.assertEqual([c["pid"] for c in sesja["czlonkowie"]], [10])
        self.assertEqual((sesja["stan"], sesja["waznosc"], sesja["projekt"]), ("pracuje", "narzedzie", "claude"))

    def test_sesja_bezczynna_od_ostatniego_sladu(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Stara", ostatni_slad_s=5 * GODZINA)
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=8 * GODZINA)
        self.dodaj(20, "2.1.286", CLAUDE, wiek_s=100)
        _, wynik = self.policz()
        stara = wynik["sesje"][0] if wynik["sesje"][0]["pid"] == 10 else wynik["sesje"][1]
        self.assertEqual(stara["stan"], "bezczynna")
        self.assertAlmostEqual(stara["bezczynna_od_s"], 5 * GODZINA, delta=5)
        nowa = next(s for s in wynik["sesje"] if s["pid"] == 20)
        self.assertEqual(nowa["stan"], "aktywna")

    def test_procesor_sesji_oznacza_ja_jako_aktywna_mimo_starego_sladu(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Pracuje", ostatni_slad_s=5 * GODZINA)
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=8 * GODZINA)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        proces = tabela[[p.pid for p in tabela].index(10)]
        proces.cpu_10min = 12.0
        self.assertEqual(porzadek.stan_zywej_sesji(k, proces, sesje.rekordy(k)[0]), "aktywna")
        proces.cpu_10min = 0.1
        self.assertEqual(porzadek.stan_zywej_sesji(k, proces, sesje.rekordy(k)[0]), "bezczynna")

    def stany_sesji_bez_procesora(self, wiek_sladu_s: float) -> tuple[str, bool]:
        """Stan sesji w porządku procesów i ochrona procesu przed zakończeniem dla sesji bez pracy procesora i z zapisem sprzed `wiek_sladu_s`."""
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Praca", ostatni_slad_s=wiek_sladu_s)
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=8 * GODZINA)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        proces = tabela[[p.pid for p in tabela].index(10)]
        proces.cpu_10min = 0.1
        return porzadek.stan_zywej_sesji(k, proces, sesje.rekordy(k)[0]), sesje.czy_aktywna(k, proces)

    def test_sesja_z_zapisem_sprzed_kwadransa_jest_aktywna_w_porzadku_i_chroniona(self) -> None:
        self.assertEqual(self.stany_sesji_bez_procesora(15 * 60), ("aktywna", True))

    def test_sesja_z_zapisem_sprzed_godziny_jest_bezczynna_w_porzadku_i_niechroniona(self) -> None:
        self.assertFalse(hasattr(porzadek, "SESJA_AKTYWNA_DO_S"))
        self.assertEqual(self.stany_sesji_bez_procesora(GODZINA), ("bezczynna", False))

    def test_identyfikator_z_otwartego_katalogu_zadan_i_z_zmiennych(self) -> None:
        self.sesja("2026-10-07-aaaaaaaa", UUID_B, "Z uchwytu")
        self.sesja("2026-10-07-cccccccc", UUID_C, "Ze zmiennej")
        katalog = self.proc.dodaj(10, "2.1.286", ppid=1, argv=CLAUDE, uid=0, start=self.start_dla_wieku(GODZINA))
        (katalog / "fd").mkdir()
        os.symlink(f"/home/danaco-agent/.claude/sesje/claude-1002/-projekt/{UUID_B}/tasks", katalog / "fd" / "3")
        os.symlink("/dev/null", katalog / "fd" / "4")
        self.dodaj(20, "2.1.286", CLAUDE, wiek_s=GODZINA, srodowisko={"DANACO_SESSION": "/danaco-nexus/danaco-users/sessions/danaco-agent/2026-10-07-cccccccc"})
        self.dodaj(30, "2.1.286", CLAUDE, wiek_s=GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_A})
        _, wynik = self.policz()
        po_pid = {s["pid"]: s for s in wynik["sesje"]}
        self.assertEqual((po_pid[10]["id"], po_pid[10]["nazwa"]), (UUID_B, "Z uchwytu"))
        self.assertEqual((po_pid[20]["id"], po_pid[20]["nazwa"]), (UUID_C, "Ze zmiennej"))
        self.assertEqual(po_pid[30]["id"], UUID_A)

    def test_srodowisko_procesu_czyta_tylko_nazwane_zmienne(self) -> None:
        self.dodaj(10, "2.1.286", CLAUDE, wiek_s=GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_A, "DANACO_SESSION": "/s/x", "TAJNY_TOKEN": "tajne", "PATH": "/bin"})
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        proces = next(p for p in procesy.odczytaj_tabele(k) if p.pid == 10)
        self.assertEqual(procesy.zmienne_procesu(k, proces), {"CLAUDE_CODE_SESSION_ID": UUID_A, "DANACO_SESSION": "/s/x"})

    def test_cel_sesji_z_readme_jest_maskowany_i_pomija_naglowek(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "S", readme="# Sesja X\n\n## Cel\n\nNaprawa logowania, token=abcdef1234567890abcdef1234567890ab.\n\n## Stan\nx\n")
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        cel = porzadek._cel_sesji(k, str(self.sesje / "danaco-agent" / "2026-10-07-6d66cf5f"))
        self.assertIn("Naprawa logowania", cel)
        self.assertNotIn("abcdef1234567890", cel)
        self.assertIsNone(porzadek._cel_sesji(k, str(self.sesje / "danaco-agent" / "brak")))


class TestPozostalosci(PodstawaPorzadku):
    def test_przegladarka_po_zakonczonej_sesji_to_pozostalosc_z_nazwa_sesji_ze_zmiennej(self) -> None:
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_B})
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "przegladarka:40")
        self.assertTrue(grupa["pozostalosc"])
        self.assertEqual((grupa["stan"], grupa["waznosc"], grupa["stan_sesji"]), ("pozostalosc", "pozostalosc", "zakonczona"))
        self.assertEqual(grupa["sesja"]["nazwa"], "Zamknięta")
        self.assertEqual(grupa["sesja"]["stan"], "zakonczona")
        self.assertIn("Zamknięta", grupa["powod"])
        self.assertTrue(grupa["mozna_zakonczyc"])
        self.assertEqual(sorted(p.pid for p in grupa["_do_zakonczenia"]), [40, 41, 42, 500])

    def test_swiezo_osierocona_grupa_jeszcze_nie_jest_pozostaloscia(self) -> None:
        self.przegladarka(40, ppid=1, wiek_s=300, srodowisko=MARTWY_WLASCICIEL)
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "przegladarka:40")
        self.assertEqual(grupa["stan_sesji"], "zakonczona")
        self.assertFalse(grupa["pozostalosc"])
        self.assertEqual(grupa["stan"], "obserwowana")
        self.assertFalse(grupa["mozna_zakonczyc"])

    def test_pomocnik_pod_zywym_ssh_to_pomocnik_sesji_z_serwera_i_nigdy_pozostalosc(self) -> None:
        self.dodaj(30, "sshd-session", ["sshd-session: danaco-official@notty"], ppid=1, wiek_s=20 * GODZINA)
        self.przegladarka(31, ppid=30, wiek_s=16 * GODZINA, srodowisko={"SSH_CONNECTION": "10.77.0.1 51234 10.77.0.2 22"})
        self.dodaj(50, "sshd-session", ["sshd-session: danaco-official@notty"], ppid=1, wiek_s=3 * GODZINA)
        self.przegladarka(51, ppid=50, wiek_s=2 * GODZINA, pid_uchwytu=501, srodowisko={"SSH_CONNECTION": "203.0.113.9 4000 10.77.0.2 22"})
        k = self.kontekst(ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}]), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        k.tabela_procesow = tabela
        sesje.podlacz(k)
        wynik = porzadek.oblicz(k, tabela)
        dawna = self.grupa(wynik, "przegladarka:31")
        self.assertEqual((dawna["stan_sesji"], dawna["pozostalosc"], dawna["serwer_sesji"]), ("ssh", False, "danaco-server"))
        self.assertEqual(dawna["nazwa"], "Pomocnik sesji z serwera danaco-server")
        self.assertIn("żywe połączenie SSH", dawna["powod"])
        self.assertFalse(dawna["mozna_zakonczyc"])
        obcy = self.grupa(wynik, "przegladarka:51")
        self.assertEqual((obcy["stan_sesji"], obcy["pozostalosc"], obcy["serwer_sesji"]), ("ssh", False, "203.0.113.9"))

    def test_pomocnik_pod_ssh_z_terminalem_to_uruchomienie_reczne(self) -> None:
        self.dodaj(30, "sshd-session", ["sshd-session: danaco-official@pts/3"], ppid=1, wiek_s=20 * GODZINA)
        self.przegladarka(31, ppid=30, wiek_s=16 * GODZINA)
        _, wynik = self.policz()
        reczna = self.grupa(wynik, "przegladarka:31")
        self.assertEqual((reczna["stan_sesji"], reczna["pozostalosc"], reczna["nazwa"]), ("reczna", False, "Przeglądarka uruchomiona ręcznie"))

    def test_przegladarka_uruchomiona_z_powloki_nie_jest_pozostaloscia(self) -> None:
        self.dodaj(30, "bash", ["bash"], ppid=1, wiek_s=20 * GODZINA)
        self.przegladarka(31, ppid=30, wiek_s=16 * GODZINA)
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "przegladarka:31")
        self.assertEqual((grupa["stan_sesji"], grupa["pozostalosc"]), ("reczna", False))

    def test_osierocony_proces_bez_zmiennych_sesji_ma_stan_nieznana_i_nie_da_sie_go_zakonczyc(self) -> None:
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA)
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "przegladarka:40")
        self.assertEqual((grupa["stan_sesji"], grupa["pozostalosc"], grupa["mozna_zakonczyc"]), ("nieznana", False, False))
        self.assertEqual(grupa["nazwa"], "Przeglądarka bez ustalonej sesji")
        self.assertIn("Nie ma dowodu", grupa["powod"])
        self.assertNotIn("_do_zakonczenia", grupa)

    def test_dowod_konca_to_martwy_lub_przejety_numer_wlasciciela_albo_zakonczona_sesja(self) -> None:
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko=MARTWY_WLASCICIEL)
        self.dodaj(60, "bash", ["bash"], ppid=1, wiek_s=5 * GODZINA)  # numer 60 żyje, ale to nie Claude
        self.przegladarka(70, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_PID": "60"}, pid_uchwytu=502)
        _, wynik = self.policz()
        martwy = self.grupa(wynik, "przegladarka:40")
        self.assertTrue(martwy["pozostalosc"])
        self.assertIn("już nie działa", martwy["powod"])
        przejety = self.grupa(wynik, "przegladarka:70")
        self.assertTrue(przejety["pozostalosc"])

    def test_claude_w_jednostce_systemd_chroni_przegladarke_w_osobnym_zakresie(self) -> None:
        self.dodaj(10, "2.1.286", CLAUDE, wiek_s=20 * GODZINA, cgroup="/system.slice/danaco-nexus-worker.service")
        self.przegladarka(11, ppid=10, wiek_s=16 * GODZINA)
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "przegladarka:11")
        self.assertIn(grupa["stan_sesji"], ("aktywna", "bezczynna"))
        self.assertFalse(grupa["pozostalosc"])
        self.assertEqual([g["id"] for g in wynik["grupy"] if g["rodzaj"] == "sesja"], [])

    def test_zmienne_sesji_czytane_takze_u_przodkow(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Żywa")
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=20 * GODZINA)
        # powłoka narzędzia Claude osierocona w drzewie, ale ze zmienną żywego właściciela; przeglądarka jest jej dzieckiem
        self.dodaj(20, "bash", ["bash"], ppid=1, wiek_s=10 * GODZINA, srodowisko={"CLAUDE_PID": "10"})
        self.przegladarka(21, ppid=20, wiek_s=10 * GODZINA)
        self.dodaj(30, "bash", ["bash"], ppid=1, wiek_s=10 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_A})
        self.przegladarka(31, ppid=30, wiek_s=10 * GODZINA, pid_uchwytu=501)
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.dodaj(40, "sh", ["sh"], ppid=1, wiek_s=10 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_B})
        self.przegladarka(41, ppid=40, wiek_s=10 * GODZINA, pid_uchwytu=502)
        _, wynik = self.policz()
        for pomocnik in ("przegladarka:21", "przegladarka:31"):
            grupa = self.grupa(wynik, pomocnik)
            self.assertEqual((grupa["stan_sesji"], grupa["pozostalosc"]), ("aktywna", False), pomocnik)
            self.assertEqual(grupa["sesja"]["id"], UUID_A)
        # przodek (powłoka) niesie zmienną zakończonej sesji: dowód końca przechodzi na dziecko
        grupa_martwa = self.grupa(wynik, "przegladarka:41")
        self.assertEqual((grupa_martwa["stan_sesji"], grupa_martwa["pozostalosc"]), ("zakonczona", True))

    def test_danaco_zostaw_chroni_cala_grupe_i_pojedyncze_procesy(self) -> None:
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko={**MARTWY_WLASCICIEL, "DANACO_KEEP": "1"})
        self.przegladarka(70, ppid=1, wiek_s=16 * GODZINA, srodowisko=MARTWY_WLASCICIEL, pid_uchwytu=502)
        zostawiony = self.proc.korzen / "72" / "environ"
        zostawiony.write_bytes(b"DANACO_KEEP=1\0")
        _, wynik = self.policz()
        chroniona = self.grupa(wynik, "przegladarka:40")
        self.assertEqual((chroniona["stan_sesji"], chroniona["pozostalosc"]), ("reczna", False))
        czesciowa = self.grupa(wynik, "przegladarka:70")
        self.assertTrue(czesciowa["pozostalosc"])
        self.assertEqual(sorted(p.pid for p in czesciowa["_do_zakonczenia"]), [70, 71, 502])
        self.assertEqual(czesciowa["pominiete"], 1)

    def test_przegladarka_w_usludze_albo_kontenerze_nie_tworzy_grupy_sesji(self) -> None:
        self.dodaj(60, "node", PLAYWRIGHT, ppid=1, wiek_s=16 * GODZINA, cgroup="/system.slice/danaco-nexus-worker.service")
        self.dodaj(61, "chrome", CHROME, ppid=60, wiek_s=16 * GODZINA, cgroup="/system.slice/danaco-nexus-worker.service")
        _, wynik = self.policz()
        self.assertEqual([g["id"] for g in wynik["grupy"] if g["rodzaj"] == "przegladarka"], [])

    def test_zywa_sesja_nigdy_nie_oddaje_procesow_do_zakonczenia(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Żywa")
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=20 * GODZINA)
        self.przegladarka(11, ppid=10, wiek_s=20 * GODZINA)
        # proces odłączony od drzewa, ale ze zmienną tej samej żywej sesji
        self.przegladarka(70, ppid=1, wiek_s=20 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_A}, pid_uchwytu=502)
        _, wynik = self.policz()
        self.assertEqual([g["id"] for g in wynik["grupy"] if g["pozostalosc"]], [])
        odlaczona = self.grupa(wynik, "przegladarka:70")
        self.assertEqual(odlaczona["sesja"]["id"], UUID_A)

    def test_pozostalosci_procesow_bez_przegladarki_tworza_grupe_po_wlascicielu(self) -> None:
        srodowisko = {"CLAUDE_PID": "9999", "CLAUDECODE": "1"}
        self.dodaj(80, "node", ["node", "serwer-prob.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko=srodowisko)
        self.dodaj(81, "sleep", ["sleep", "999"], ppid=80, wiek_s=5 * GODZINA, srodowisko=srodowisko)
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "sieroty:9999")
        self.assertTrue(grupa["pozostalosc"])
        self.assertEqual(grupa["procesy"], 2)
        self.assertEqual(grupa["rodzaj"], "procesy-sesji")

    def test_sieroty_o_wspolnym_kluczu_sa_oceniane_osobno_i_plan_obejmuje_tylko_dowod_konca(self) -> None:
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Żywa")
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=20 * GODZINA)
        wspolne = {"CLAUDECODE": "1"}
        self.dodaj(80, "node", ["node", "a.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko={**wspolne, "CLAUDE_CODE_SESSION_ID": UUID_B})
        self.dodaj(81, "node", ["node", "b.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko={**wspolne, "CLAUDE_CODE_SESSION_ID": UUID_A})
        self.dodaj(82, "node", ["node", "c.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko=wspolne)
        k, wynik = self.policz()
        pozostalosci = [g for g in wynik["grupy"] if g["pozostalosc"]]
        self.assertEqual([[p.pid for p in g["_do_zakonczenia"]] for g in pozostalosci], [[80]])
        wszystkie_sieroty = {p: g for g in wynik["grupy"] if g["id"].startswith("sieroty") for p in [x["pid"] for x in g["czlonkowie"]]}
        self.assertNotIn(81, wszystkie_sieroty)  # żywa sesja: poza grupami sierot
        self.assertFalse(wszystkie_sieroty[82]["pozostalosc"])
        self.assertEqual(wszystkie_sieroty[82]["stan_sesji"], "nieznana")
        self.assertNotEqual(wszystkie_sieroty[82]["id"], wszystkie_sieroty[80]["id"])

    def test_procesy_menedzera_kontenerow_i_uslugi_konta_nigdy_nie_sa_pozostaloscia(self) -> None:
        srodowisko = {**MARTWY_WLASCICIEL, "CLAUDECODE": "1"}
        self.dodaj(90, "catatonit", ["catatonit", "-P"], ppid=1, wiek_s=5 * GODZINA, srodowisko=srodowisko)
        self.dodaj(91, "conmon", ["/usr/bin/conmon", "--api-version"], ppid=1, wiek_s=5 * GODZINA, srodowisko=srodowisko)
        self.dodaj(92, "podman", ["podman", "run"], ppid=1, wiek_s=5 * GODZINA, srodowisko=srodowisko)
        self.dodaj(93, "node", ["node", "x.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko=srodowisko, cgroup="/user.slice/user-1001.slice/user@1001.service/app.slice/x.scope")
        self.dodaj(94, "node", ["node", "y.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko=srodowisko)
        _, wynik = self.policz()
        objete = {x["pid"] for g in wynik["grupy"] if g["pozostalosc"] for x in g["czlonkowie"]}
        self.assertEqual(objete, {94})
        self.dodaj(95, "node", ["node", "z.js"], ppid=1, wiek_s=5 * GODZINA, srodowisko=MARTWY_WLASCICIEL)
        self.przegladarka(100, ppid=1, wiek_s=5 * GODZINA, srodowisko=MARTWY_WLASCICIEL)
        self.dodaj(104, "conmon", ["conmon"], ppid=101, wiek_s=5 * GODZINA)
        _, wynik = self.policz()
        przegladarka = self.grupa(wynik, "przegladarka:100")
        self.assertNotIn(104, [p.pid for p in przegladarka["_do_zakonczenia"]])

    def test_numer_wlasciciela_przejety_przez_inny_program_ma_osobny_komunikat(self) -> None:
        self.dodaj(60, "bash", ["bash"], ppid=1, wiek_s=5 * GODZINA)
        self.przegladarka(70, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_PID": "60"})
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko=MARTWY_WLASCICIEL, pid_uchwytu=502)
        _, wynik = self.policz()
        self.assertIn("należy już do innego programu", self.grupa(wynik, "przegladarka:70")["powod"])
        self.assertIn("już nie działa", self.grupa(wynik, "przegladarka:40")["powod"])

    def test_nazwa_serwera_ssh_z_rozwiazanego_aliasu(self) -> None:
        def wykonawca(argv, czas_s):
            return (0, "user danaco-official\nhostname 193.70.46.37\nport 22\n") if "-G" in argv else (1, "")
        k = self.kontekst(ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "danaco-official"}]), self.proc, wykonawca=wykonawca)
        self.assertEqual(porzadek._nazwa_hosta(k, "193.70.46.37"), "danaco-server")
        self.assertEqual(porzadek._nazwa_hosta(k, "10.77.0.1"), "danaco-server")
        self.assertEqual(porzadek._nazwa_hosta(k, "203.0.113.5"), "203.0.113.5")

    def test_nazwa_serwera_z_adresow_interfejsow_sasiada(self) -> None:
        """Połączenie SSH sąsiada przychodzi z adresu sieci vRack (10.10.0.1), którego nie ma w ustawieniach, a który jest w jego stanie."""
        k = self.kontekst(ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "danaco-official"}]), self.proc,
                          wykonawca=lambda argv, czas_s: (1, ""))
        k.sasiedzi = {"danaco-server": {"adresy": ["193.70.46.37", "10.10.0.1", "10.77.0.1"]}}
        self.assertEqual(porzadek._nazwa_hosta(k, "10.10.0.1"), "danaco-server")

    @staticmethod
    def krytyczny(pid: int):
        """`ocen_zakonczenie` uznające proces o danym PID za krytyczny dla serwera (reszta oceniana jak zwykle)."""
        oryginal = procesy.ocen_zakonczenie

        def ocena(k, p, po_pid):
            if p.pid == pid:
                return procesy.Ocena(None, "Zakończenie przerwie połączenia SSH.", "wysokie", krytycznosc="ssh")
            return oryginal(k, p, po_pid)

        return mock.patch.object(procesy, "ocen_zakonczenie", ocena)

    def test_proces_krytyczny_jest_pomijany_w_zbiorczym_zakonczeniu(self) -> None:
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_B})
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        k.tabela_procesow = tabela
        sesje.podlacz(k)
        with self.krytyczny(42):
            grupa = next(g for g in porzadek.oblicz(k, tabela)["grupy"] if g["id"].startswith("przegladarka:40"))
        self.assertEqual(sorted(p.pid for p in grupa["_do_zakonczenia"]), [40, 41, 500])
        self.assertEqual(grupa["pominiete"], 1)
        self.assertTrue(grupa["mozna_zakonczyc"])

    def test_proces_czekajacy_na_dysk_wchodzi_do_planu(self) -> None:
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_B})
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        k.tabela_procesow = tabela
        sesje.podlacz(k)
        next(p for p in tabela if p.pid == 42).powody["wiszacy"] = "czeka na dysk"
        grupa = next(g for g in porzadek.oblicz(k, tabela)["grupy"] if g["id"].startswith("przegladarka:40"))
        self.assertEqual(sorted(p.pid for p in grupa["_do_zakonczenia"]), [40, 41, 42, 500])
        self.assertEqual(grupa["pominiete"], 0)

    def test_grupa_z_samych_procesow_krytycznych_nie_ma_zbiorczego_zakonczenia_ale_ma_powod(self) -> None:
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.dodaj(40, "node", PLAYWRIGHT, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_B})
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        k.tabela_procesow = tabela
        sesje.podlacz(k)
        with self.krytyczny(40):
            grupa = next(g for g in porzadek.oblicz(k, tabela)["grupy"] if g["id"].startswith("przegladarka:40"))
        self.assertTrue(grupa["pozostalosc"])
        self.assertFalse(grupa["mozna_zakonczyc"])
        self.assertIn("Zakończ ten proces osobno", grupa["powod_pominiecia"])
        self.assertNotIn("blokada", grupa)


class TestZuzyciaProcesora(PodstawaPorzadku):
    def migawka(self, k, sekundy_temu: float, ticki: dict[int, int]) -> None:
        stan = porzadek.stan_porzadku(k)
        tabela = {p.pid: p for p in procesy.odczytaj_tabele(k)}
        stan.migawki = (*stan.migawki, (time.monotonic() - sekundy_temu, {(pid, tabela[pid].start): t for pid, t in ticki.items()}))

    def test_przegladarka_bez_pracy_w_oknie_jest_bezczynna_od_poczatku_obserwacji(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "S")
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=2 * GODZINA)
        self.przegladarka(11, ppid=10, wiek_s=2 * GODZINA, ticki=100)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        for temu in (1800, 1200, 600, 60):
            self.migawka(k, temu, {11: 100, 12: 100, 13: 100, 500: 100})
        tabela = procesy.odczytaj_tabele(k, z_pamiecia=True)
        k.tabela_procesow = tabela
        sesje.podlacz(k)
        grupa = next(g for g in porzadek.oblicz(k, tabela)["grupy"] if g["id"].startswith("przegladarka:11"))
        self.assertGreaterEqual(grupa["okno_s"], 1799)
        self.assertEqual(grupa["cpu_proc"], 0.0)
        self.assertTrue(grupa["bezczynna_co_najmniej"])
        self.assertEqual(grupa["stan"], "bezczynna")

    def test_praca_w_ostatnich_minutach_przesuwa_poczatek_bezczynnosci(self) -> None:
        start = self.start_dla_wieku(3 * GODZINA)
        self.proc.dodaj(100, "chrome", ppid=1, argv=CHROME, uid=0, start=start, ticki=53_000)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        # 30, 25, 20, 15 minut temu: bez zmian; 10 minut temu: skok o 3000 tików (30 s procesora w minutę = 50%), potem cisza
        for temu, ticki in ((1800, 50_000), (1500, 50_000), (1200, 50_000), (900, 50_000), (600, 53_000), (540, 53_000), (60, 53_000)):
            stan = porzadek.stan_porzadku(k)
            stan.migawki = (*stan.migawki, (time.monotonic() - temu, {(100, str(start)): ticki}))
        procesor = porzadek._cpu_okna(k, [next(p for p in procesy.odczytaj_tabele(k) if p.pid == 100)])
        self.assertAlmostEqual(procesor["bezczynna_od_s"], 600, delta=5)
        self.assertFalse(procesor["bezczynna_co_najmniej"])
        self.assertEqual(porzadek._stan_zuzycia(procesor, 3 * GODZINA), "bezczynna")

    def test_za_krotka_obserwacja_nie_wystarcza_do_oceny(self) -> None:
        procesor = {"okno_s": 120, "bezczynna_od_s": 120, "cpu_od_startu_proc": 0.0, "cpu_proc": 0.0}
        self.assertEqual(porzadek._stan_zuzycia(procesor, 600), "obserwowana")
        self.assertEqual(porzadek._stan_zuzycia(procesor, 2 * GODZINA), "bezczynna")
        zajety = {"okno_s": 1800, "bezczynna_od_s": 120, "cpu_od_startu_proc": 5.0, "cpu_proc": 30.0}
        self.assertEqual(porzadek._stan_zuzycia(zajety, 2 * GODZINA), "pracuje")

    def test_migawki_zapisuja_sie_najwyzej_raz_na_minute(self) -> None:
        self.dodaj(10, "x", ["x"], wiek_s=100)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        porzadek.zapisz_migawke(k, tabela)
        porzadek.zapisz_migawke(k, tabela)
        self.assertEqual(len(porzadek.stan_porzadku(k).migawki), 1)

    def test_migawki_maja_stala_dlugosc_i_sa_krotka(self) -> None:
        self.dodaj(10, "x", ["x"], wiek_s=100)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        zegar = FalszywyZegar(1000.0)
        with mock.patch.object(porzadek, "time", SimpleNamespace(monotonic=zegar)):
            for _ in range(porzadek.LICZBA_MIGAWEK + 7):
                zegar.przesun(porzadek.PRZERWA_MIGAWEK_S + 1)
                porzadek.zapisz_migawke(k, tabela)
        migawki = porzadek.stan_porzadku(k).migawki
        self.assertIsInstance(migawki, tuple)
        self.assertEqual(len(migawki), porzadek.LICZBA_MIGAWEK)
        self.assertEqual([m[0] for m in migawki], sorted(m[0] for m in migawki))

    def test_odczyt_migawek_z_watku_akcji_w_trakcie_zapisu_probki(self) -> None:
        """Wątek akcji (`_cpu_okna` przy `zakoncz-pozostalosci`) czyta migawki, gdy próbka je dopisuje: bez `RuntimeError` (A03-06)."""
        for pid in range(10, 20):
            self.dodaj(pid, "x", ["x"], wiek_s=GODZINA, ticki=pid)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        tabela = procesy.odczytaj_tabele(k)
        stan = porzadek.stan_porzadku(k)
        zegar = FalszywyZegar(1000.0)
        bledy: list[BaseException] = []

        def probka() -> None:
            try:
                with mock.patch.object(porzadek, "time", SimpleNamespace(monotonic=zegar)):
                    for _ in range(10_000):
                        zegar.przesun(porzadek.PRZERWA_MIGAWEK_S + 1)
                        porzadek.zapisz_migawke(k, tabela)
            except BaseException as blad:  # noqa: BLE001 — każdy wyjątek wątku ma zawalić test
                bledy.append(blad)

        watek = threading.Thread(target=probka)
        watek.start()
        try:
            for _ in range(10_000):
                for czas, ticki in list(stan.migawki):
                    self.assertGreater(czas, 0)
                    self.assertIsInstance(ticki, dict)
        finally:
            watek.join(60)
        self.assertEqual(bledy, [])
        self.assertFalse(watek.is_alive())
        self.assertEqual(len(stan.migawki), porzadek.LICZBA_MIGAWEK)


class TestStanISzczegoly(PodstawaPorzadku):
    def stan_probny(self, k):
        return {
            "serwer": "danaco-nexus", "procesy": {"liczba": 1, "dostepne": True}, "uslugi": [
                {"jednostka": "baza.service", "projekt": "nexus-1.0", "waznosc": "projekt", "opis_prosty": "Baza danych."},
            ],
            "kontenery": {"dostepne": True, "lista": [{"nazwa": "sklep-web-1", "projekt": "sklep", "obraz": "node:24"}]},
            "sesje": {"claude": [{"pid": 10, "start": "x", "nazwa": "Diagnostyka"}, {"pid": 777, "start": "y"}], "katalogi": []},
        }

    def test_dolacz_dopisuje_podsumowanie_stan_sesji_i_zachowuje_male_pole(self) -> None:
        self.sesja("2026-10-07-6d66cf5f", UUID_A, "Diagnostyka", readme="## Cel\nPrzegląd.\n")
        self.dodaj(10, "2.1.286", [*CLAUDE, f"--resume={UUID_A}"], wiek_s=2 * GODZINA)
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko=MARTWY_WLASCICIEL)
        self.dodaj(90, "baza", ["baza"], ppid=1, wiek_s=GODZINA, cgroup="/system.slice/baza.service", pss_kb=4000)
        self.dodaj(91, "baza", ["baza"], ppid=90, wiek_s=GODZINA, cgroup="/system.slice/baza.service", pss_kb=1000)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        k.tabela_procesow = procesy.odczytaj_tabele(k)
        sesje.podlacz(k)
        procesy.klasyfikuj_podstawowo(k, k.tabela_procesow, {p.pid: p for p in k.tabela_procesow})
        stan = self.stan_probny(k)
        porzadek.dolacz(k, stan)
        podsumowanie = stan["procesy"]["porzadek"]
        self.assertEqual(podsumowanie["pozostalosci"], {"grupy": 1, "procesy": 4, "pamiec_b": 6100 * 1024})
        self.assertLess(len(json.dumps(podsumowanie)), 200)
        sesja = stan["sesje"]["claude"][0]
        self.assertEqual((sesja["stan_sesji"], sesja["cel"], sesja["identyfikator"]), ("aktywna", "Przegląd.", UUID_A))
        self.assertNotIn("stan_sesji", stan["sesje"]["claude"][1])
        szczegoly = porzadek.stan_porzadku(k).szczegoly
        usluga = next(g for g in szczegoly["grupy"] if g["id"] == "usluga:baza.service")
        self.assertEqual((usluga["projekt"], usluga["waznosc"], usluga["opis"]), ("nexus-1.0", "projekt", "Baza danych."))
        self.assertEqual(usluga["procesy"], 2)
        json.dumps(szczegoly)
        self.assertTrue(all(not pole.startswith("_") for g in szczegoly["grupy"] for pole in g))

    def test_procesy_z_list_stanu_dostaja_znacznik_grupy(self) -> None:
        self.sesja("2026-10-06-aaaaaaaa", UUID_B, "Zamknięta", stan="zakończona (other)", ostatni_slad_s=20 * GODZINA)
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko={"CLAUDE_CODE_SESSION_ID": UUID_B})
        self.dodaj(90, "baza", ["baza"], ppid=1, wiek_s=GODZINA, cgroup="/system.slice/baza.service")
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        k.tabela_procesow = procesy.odczytaj_tabele(k)
        sesje.podlacz(k)
        po_pid = {p.pid: p for p in k.tabela_procesow}
        procesy.klasyfikuj_podstawowo(k, k.tabela_procesow, po_pid)

        def wpis(pid: int) -> dict[str, object]:
            return {"pid": pid, "start": po_pid[pid].start}

        stan = {
            "uslugi": [], "kontenery": {"lista": []}, "procesy": {"dostepne": True, "sieroty": [wpis(41)], "zombie": [{"rodzic": wpis(42)}, {"rodzic": None}]},
            "pamiec": {"najwieksze": [wpis(41), wpis(90)], "najwieksze_swap": {"dostepne": False}}, "procesor": {"najwiecej": [wpis(500)]},
        }
        porzadek.dolacz(k, stan)
        znacznik = stan["pamiec"]["najwieksze"][0]["porzadek"]
        self.assertEqual((znacznik["nazwa"], znacznik["stan"], znacznik["stan_sesji"], znacznik["sesja"]), ("Przeglądarka zakończonej sesji Claude", "pozostalosc", "zakonczona", "Zamknięta"))
        self.assertNotIn("porzadek", stan["pamiec"]["najwieksze"][1])
        self.assertEqual(stan["procesy"]["sieroty"][0]["porzadek"], znacznik)
        self.assertEqual(stan["procesy"]["zombie"][0]["rodzic"]["porzadek"], znacznik)
        self.assertEqual(stan["procesor"]["najwiecej"][0]["porzadek"], znacznik)
        self.assertLess(len(json.dumps(znacznik)), 200)

    def test_szczegoly_uzywaja_zapamietanego_wyniku_a_bez_niego_licza_od_nowa(self) -> None:
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko=MARTWY_WLASCICIEL)
        k = self.kontekst(ustawienia_probne(self.katalog), self.proc)
        wynik = porzadek.szczegoly(k)
        self.assertEqual(wynik["podsumowanie"]["pozostalosci"]["grupy"], 1)
        self.assertEqual(wynik["serwer"], "danaco-nexus")
        self.assertEqual(wynik["progi"]["min_wiek_pozostalosci_s"], porzadek.MIN_WIEK_POZOSTALOSCI_S)
        porzadek.stan_porzadku(k).szczegoly = {"zapamietane": True}
        porzadek.stan_porzadku(k).czas_szczegolow = time.monotonic()
        self.assertEqual(porzadek.szczegoly(k), {"zapamietane": True})

    def test_wiek_grupy_i_czas_od_uruchomienia(self) -> None:
        self.przegladarka(40, ppid=1, wiek_s=16 * GODZINA, srodowisko=MARTWY_WLASCICIEL)
        _, wynik = self.policz()
        grupa = self.grupa(wynik, "przegladarka:40")
        self.assertAlmostEqual(grupa["wiek_s"], 16 * GODZINA, delta=5)
        self.assertAlmostEqual(unix_z_iso(grupa["od"]), time.time() - 16 * GODZINA, delta=2)


if __name__ == "__main__":
    unittest.main()
