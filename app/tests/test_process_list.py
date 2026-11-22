# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import signal
import subprocess
import sys
from typing import Any
from unittest import mock

from danaco_diagnostic import management_reads, processes, process_list
from danaco_diagnostic.cleanup import oczysc_polecenie
from danaco_diagnostic.authentication import BladAkcji

from .base import LIMIT_AWARYJNY_S, FalszywyProc, PrzypadekZKatalogiem
from .test_actions import OBCY_PID, PodstawaAkcji, start_procesu

PF_KTHREAD = 0x00200000
SEKRETY = ("abcd1234secret", "tajnehaslo", "haslo123", "AbC123xyz456AbC123xyz456AbC1", "0123456789abcdef0123456789abcdef0123")


class PodstawaListy(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.proc.dodaj(100, "nginx", uid=0, argv=["/usr/sbin/nginx", "-g", "daemon off;"], cgroup="/system.slice/nginx.service", pss_kb=4000, cwd="/etc/nginx")
        self.proc.dodaj(200, "python3", uid=61234, argv=["/usr/bin/python3", "-m", "http.server", "8080"], pss_kb=9000, cwd="/home/x/strona")
        self.proc.dodaj(300, "node", uid=61234, argv=["/usr/bin/node", "serwer.js"], pss_kb=20000, cwd="/home/x/aplikacja")
        self.proc.dodaj(2, "kthreadd", ppid=0, argv=[], flagi=PF_KTHREAD, cwd="/")
        zbierz = mock.patch("danaco_diagnostic.process_list.kontenery.zbierz", return_value={"dostepne": False, "powod": "próbny", "lista": []})
        zbierz.start()
        self.addCleanup(zbierz.stop)

    def odczyt(self, **parametry: Any) -> dict[str, Any]:
        return process_list.odczytaj(self.kontekst(proc=self.proc), parametry)

    def pidy(self, **parametry: Any) -> list[int]:
        return [p["pid"] for p in self.odczyt(**parametry)["procesy"]]


class TestWyboruProcesow(PodstawaListy):
    def test_domyslnie_programy_od_najwiekszej_pamieci_bez_watkow_jadra(self) -> None:
        wynik = self.odczyt()
        self.assertEqual([p["pid"] for p in wynik["procesy"]], [300, 200, 100, 1])
        self.assertEqual((wynik["razem"], wynik["pasuje"], wynik["pokazano"], wynik["ucieto"], wynik["jadro"]), (4, 4, 4, False, False))

    def test_watki_jadra_na_zadanie_bez_mozliwosci_zakonczenia(self) -> None:
        wynik = self.odczyt(jadro=True)
        watek = next(p for p in wynik["procesy"] if p["pid"] == 2)
        self.assertEqual((wynik["razem"], watek["jadro"], watek["akcje"], watek["niemozliwe_rodzaj"]), (5, True, [], "watek-jadra"))

    def test_szukanie_po_nazwie_koncie_poleceniu_i_numerze(self) -> None:
        przypadki = [
            ({"szukaj": "NGINX"}, [100]),
            ({"szukaj": "root"}, [100]),
            ({"szukaj": "61234"}, [300, 200]),
            ({"szukaj": "http.server"}, [200]),
            ({"szukaj": "200"}, [200]),
            ({"szukaj": "python 8080"}, [200]),
            ({"szukaj": "python nginx"}, []),
            ({"szukaj": "  "}, [300, 200, 100, 1]),
            ({"szukaj": "kthreadd"}, []),
            ({"szukaj": "kthreadd", "jadro": True}, [2]),
        ]
        for parametry, oczekiwane in przypadki:
            with self.subTest(parametry=parametry):
                self.assertEqual(self.pidy(**parametry), oczekiwane)

    def test_limit_ucina_liste_i_podaje_liczbe_pasujacych(self) -> None:
        wynik = self.odczyt(limit=2)
        self.assertEqual(([p["pid"] for p in wynik["procesy"]], wynik["pasuje"], wynik["pokazano"], wynik["ucieto"]), ([300, 200], 4, 2, True))

    def test_wiersz_ma_ocene_zakonczenia_jak_proces_w_stanie(self) -> None:
        wiersze = {p["pid"]: p for p in self.odczyt()["procesy"]}
        self.assertEqual((wiersze[300]["akcje"], wiersze[300]["niemozliwe"], wiersze[300]["katalog_roboczy"]), (["zakoncz-proces"], None, "/home/x/aplikacja"))
        self.assertEqual((wiersze[1]["akcje"], wiersze[1]["krytyczny_rodzaj"], wiersze[1]["krytyczny"]), (["zakoncz-proces"], "pierwszy-proces", True))
        self.assertEqual((wiersze[100]["grupa"], wiersze[100]["uzytkownik"]), ("nginx.service", "root"))
        self.assertEqual(wiersze[300]["pamiec_b"], 20000 * 1024)

    def test_proces_ktory_zniknal_w_trakcie_odczytu_jest_pomijany(self) -> None:
        (self.proc.korzen / "300" / "stat").unlink()
        self.assertEqual(self.pidy(), [200, 100, 1])


class TestMaskowaniaPolecen(PodstawaListy):
    def setUp(self) -> None:
        super().setUp()
        self.proc.dodaj(
            400, "narzedzie", uid=0, pss_kb=30000,
            argv=["/opt/narzedzie", "--token=abcd1234secret", "--password", "tajnehaslo", "https://uzytkownik:haslo123@host.example/api",
                  "AbC123xyz456AbC123xyz456AbC1", "0123456789abcdef0123456789abcdef0123", "--tryb=szybki"],
        )

    def wiersz(self) -> dict[str, Any]:
        return next(p for p in self.odczyt()["procesy"] if p["pid"] == 400)

    def test_wartosci_wygladajace_na_tokeny_i_hasla_sa_zasloniete_w_obu_wersjach_polecenia(self) -> None:
        wiersz = self.wiersz()
        for pole in ("polecenie", "polecenie_pelne"):
            with self.subTest(pole=pole):
                tekst = wiersz.get(pole, wiersz["polecenie"])
                for sekret in SEKRETY:
                    self.assertNotIn(sekret, tekst)
                self.assertIn("--tryb=szybki", tekst)
                self.assertIn("•••", tekst)

    def test_sekretu_nie_da_sie_odkryc_szukaniem(self) -> None:
        for sekret in SEKRETY:
            with self.subTest(sekret=sekret):
                self.assertEqual(self.pidy(szukaj=sekret), [])
        self.assertEqual(self.pidy(szukaj="--tryb=szybki"), [400])

    def test_cala_odpowiedz_nie_zawiera_sekretow(self) -> None:
        tekst = json.dumps(self.odczyt(limit=500), ensure_ascii=False)
        for sekret in SEKRETY:
            self.assertNotIn(sekret, tekst)

    def test_zwykle_polecenia_zostaja_bez_zmian(self) -> None:
        for tekst in ("/usr/bin/python3 -m http.server 8080 /danaco-nexus/danaco-projects/danaco-diagnostic", "danaco-diagnostic-du-0123456789ab.service",
                      "start --sesja 2026-10-10-0e4d633b", "claude --resume=6d66cf5f-fcac-4c65-9af2-1215149d8b26",
                      "chrome --disallow-v8-feature-flag-overrides --shared-files=v8_context_snapshot_data:100"):
            with self.subTest(tekst=tekst):
                self.assertEqual(oczysc_polecenie(tekst.split(" "), 1000), tekst)

    def test_polecenie_w_stanie_jest_zasloniete_tak_samo_jak_na_liscie(self) -> None:
        argv = ["sh", "-c", "curl -H 'Authorization: Basic dXNlcjpzZWtyZXQ=' https://x.example && openssl rsa -passin pass:tajneOpenssl"]
        self.proc.dodaj(500, "sh", uid=61234, argv=argv, pss_kb=60000)
        z_listy = next(p for p in self.odczyt()["procesy"] if p["pid"] == 500)
        k = self.kontekst(proc=self.proc)
        tabela = processes.odczytaj_tabele(k)
        po_pid = {x.pid: x for x in tabela}
        w_stanie = processes.do_slownika(k, po_pid[500], po_pid)
        for pole in ("polecenie", "polecenie_pelne"):
            with self.subTest(pole=pole):
                self.assertEqual(w_stanie[pole], z_listy.get(pole, z_listy["polecenie"]))
                self.assertNotIn("dXNlcjpzZWtyZXQ", w_stanie[pole])
                self.assertNotIn("tajneOpenssl", w_stanie[pole])
        self.assertEqual(po_pid[500].polecenie, w_stanie["polecenie"])


SEKRETY_KROTKIE = [
    (["pracownik", "--password=abc123x"], ["abc123x"]),
    (["mysql", "-u", "root", "-p", "zXq9Wk8e", "-e", "select 1"], ["zXq9Wk8e"]),
    (["mariadb", "-p", "qW3Rt7Yz", "baza"], ["qW3Rt7Yz"]),
    (["env", "PGPASSWORD=x9sekret", "psql", "-h", "db"], ["x9sekret"]),
    (["sh", "-c", "PGPASSWORD=y8sekret psql -h db -U jan"], ["y8sekret"]),
    (["claude", "--token", "sk-ant-api03-AAAA1111BBBB2222"], ["sk-ant-api03-AAAA1111BBBB2222", "AAAA1111BBBB2222"]),
    (["curl", "-H", "Authorization: Bearer abc.def.ghi9", "https://api.example/x"], ["abc.def.ghi9"]),
    (["sh", "-c", "curl -s -H 'Authorization: Bearer tajnyBearer7' https://api.example/x"], ["tajnyBearer7"]),
    (["wget", "https://jan:hasloWAdresie@host.example/x"], ["hasloWAdresie"]),
    (["pracownik", "--api-key=KLUCZ123x"], ["KLUCZ123x"]),
    (["curl", "-u", "jan:tajneCurl", "https://x.example"], ["tajneCurl"]),
    (["sshpass", "-p", "hasloSsh1", "ssh", "host"], ["hasloSsh1"]),
    (["pracownik", "--secret", "krotkiSekret"], ["krotkiSekret"]),
    (["pracownik", "--db-password", "dbSekret1", "--tryb", "szybki"], ["dbSekret1"]),
    (["redis-cli", "-u", "redis://:hasloDoBazy7@127.0.0.1:6379"], ["hasloDoBazy7"]),
    (["curl", "--user=jan:tajneCurl2", "https://x.example"], ["tajneCurl2"]),
    (["pracownik", "-H", "Private-Token: tokenGitlab1"], ["tokenGitlab1"]),
    (["env", "HASLO=polskieHaslo1", "pracownik"], ["polskieHaslo1"]),
]


class TestMaskowaniaKrotkichSekretow(PodstawaListy):
    def test_sekrety_krotsze_niz_dlugi_token_sa_zasloniete_w_odpowiedzi(self) -> None:
        for numer, (argv, _) in enumerate(SEKRETY_KROTKIE):
            self.proc.dodaj(600 + numer, argv[0], uid=61234, argv=argv, pss_kb=50_000 + numer)
        wynik = self.odczyt(limit=500)
        wiersze = {p["pid"]: p for p in wynik["procesy"]}
        for numer, (argv, sekrety) in enumerate(SEKRETY_KROTKIE):
            wiersz = wiersze[600 + numer]
            with self.subTest(polecenie=argv):
                for pole in ("polecenie", "polecenie_pelne"):
                    tekst = wiersz.get(pole, wiersz["polecenie"])
                    for sekret in sekrety:
                        self.assertNotIn(sekret, tekst)
                    self.assertIn("•••", tekst)
        tekst = json.dumps(wynik, ensure_ascii=False)
        for _, sekrety in SEKRETY_KROTKIE:
            for sekret in sekrety:
                self.assertNotIn(sekret, tekst)

    def test_szukanie_fragmentu_sekretu_nic_nie_zwraca_a_zwykle_slowa_polecenia_tak(self) -> None:
        for numer, (argv, _) in enumerate(SEKRETY_KROTKIE):
            self.proc.dodaj(600 + numer, argv[0], uid=61234, argv=argv, pss_kb=50_000 + numer)
        for numer, (argv, sekrety) in enumerate(SEKRETY_KROTKIE):
            for sekret in sekrety:
                for fragment in (sekret, sekret[:6], sekret[-5:], sekret.lower()):
                    with self.subTest(polecenie=argv, fragment=fragment):
                        self.assertNotIn(600 + numer, self.pidy(szukaj=fragment, limit=500))
        self.assertIn(600 + 1, self.pidy(szukaj="select 1", limit=500))
        self.assertIn(600 + 3, self.pidy(szukaj="psql", limit=500))
        self.assertIn(600 + 13, self.pidy(szukaj="szybki", limit=500))

    def test_opcje_po_samym_p_w_klientach_mysql_zostaja(self) -> None:
        from danaco_diagnostic.cleanup import oczysc_polecenie

        self.assertEqual(oczysc_polecenie(["mysql", "-u", "root", "-p", "-e", "select 1"]), "mysql -u root -p -e select 1")
        self.assertEqual(oczysc_polecenie(["mysql", "-p"]), "mysql -p")
        self.assertEqual(oczysc_polecenie(["ssh", "-p", "2222", "host"]), "ssh -p 2222 host")


class TestParametrowOdczytu(PodstawaListy):
    def test_niepoprawne_parametry_sa_odrzucane(self) -> None:
        przypadki = [{"szukaj": 5}, {"szukaj": "x" * 101}, {"szukaj": "a\nb"}, {"jadro": "tak"}, {"limit": 0}, {"limit": 501}, {"limit": True}, {"limit": "10"}]
        for parametry in przypadki:
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji) as kontekst:
                self.odczyt(**parametry)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_odczyt_jest_zarejestrowany_wsrod_odczytow_zarzadzania(self) -> None:
        wynik = management_reads.odczytaj(self.kontekst(proc=self.proc), "procesy-lista", {"szukaj": "nginx"})
        self.assertEqual([p["pid"] for p in wynik["procesy"]], [100])

    def test_brak_parametrow_daje_pelna_liste(self) -> None:
        self.assertEqual(len(process_list.odczytaj(self.kontekst(proc=self.proc), None)["procesy"]), 4)


class TestZakonczeniaProcesuZListy(PodstawaAkcji):
    """Proces wybrany z pełnej listy (a nie ze stanu serwera) kończy się tą samą akcją i ocenami co dotąd."""

    def setUp(self) -> None:
        super().setUp()
        for zalozenie in (mock.patch("danaco_diagnostic.processes.os.getpid", return_value=OBCY_PID),
                          mock.patch("danaco_diagnostic.process_list.kontenery.zbierz", return_value={"dostepne": False, "powod": "próbny", "lista": []})):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.dziecko = subprocess.Popen([sys.executable, "-c", "import time; print('gotowy', flush=True); time.sleep(300) # lista-probny-proces"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.sprzatnij)
        self.assertEqual(self.dziecko.stdout.readline().strip(), "gotowy")

    def sprzatnij(self) -> None:
        if self.dziecko.poll() is None:
            self.dziecko.kill()
        self.dziecko.wait()
        self.dziecko.stdout.close()

    def test_proces_z_listy_konczy_sie_akcja_zakoncz_proces(self) -> None:
        wynik = process_list.odczytaj(self.kontekst(), {"szukaj": "lista-probny-proces"})
        wiersz = next(p for p in wynik["procesy"] if p["pid"] == self.dziecko.pid)
        self.assertEqual((wiersz["start"], wiersz["akcje"]), (start_procesu(self.dziecko.pid), ["zakoncz-proces"]))
        przygotowanie = self.przygotuj("zakoncz-proces", {"pid": wiersz["pid"], "start": wiersz["start"]})
        self.assertTrue(self.wykonaj(przygotowanie["token"])["ok"])
        self.assertEqual(self.dziecko.wait(LIMIT_AWARYJNY_S), -signal.SIGTERM)
        self.assertEqual(process_list.odczytaj(self.kontekst(), {"szukaj": "lista-probny-proces"})["procesy"], [])
