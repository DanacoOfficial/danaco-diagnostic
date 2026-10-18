import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import procesy
from danaco_diagnostic.procesy import czy_claude, nazwa_procesu

from .podstawa import (
    FalszywyProc,
    FalszywyZegar,
    PrzypadekZKatalogiem,
    ustawienia_probne,
)

SESJA = "/user.slice/user-1000.slice/session-7.scope"
USLUGA = "/system.slice/danaco-x.service"
ID_KONTENERA = "a" * 64
KONTENER = f"/system.slice/docker-{ID_KONTENERA}.scope"


class TestNazw(unittest.TestCase):
    def test_nazwy(self) -> None:
        przypadki = [
            ("node", ["node", "server.js", "--port", "3000"], "node server.js"),
            ("python3", ["/usr/bin/python3", "-m", "http.server", "8000"], "python3 -m http.server"),
            ("python3", ["python3", "-c", "print(1)"], "python3"),
            ("2.1.286", ["/home/danaco-agent/.claude/remote/ccd-cli/2.1.286", "--verbose"], "ccd-cli/2.1.286"),
            ("python3", ["/usr/bin/python3", "/home/danaco-agent/.claude/remote/ccd-cli/2.1.295-8b2928c330c4", "--verbose"], "ccd-cli/2.1.295-8b2928c330c4"),
            ("sshd-session", ["sshd-session: danaco-official [priv]"], "sshd-session"),
            ("nginx", ["nginx: worker process"], "nginx"),
            ("MainThread", ["/usr/bin/node", "--version"], "node"),
            ("kworker/R-ext4", [], "kworker/R-ext4"),
            ("bash", ["/bin/bash", "-c", "echo"], "bash"),
            ("bash", ["bash", "/tmp/skrypt.sh"], "bash skrypt.sh"),
        ]
        for comm, argv, oczekiwana in przypadki:
            with self.subTest(comm=comm, argv=argv):
                self.assertEqual(nazwa_procesu(comm, argv), oczekiwana)

    def test_grupy_cgroup(self) -> None:
        nazwy = {ID_KONTENERA: "nexus-minio-1", "b" * 64: "srodowisko-linux-1"}
        przypadki = [
            (SESJA, "uzytkownik1", ("sesja", "session-7.scope", "session-7.scope (uzytkownik1)")),
            ("/system.slice/ssh.service", "root", ("usluga", "ssh.service", "ssh.service")),
            (KONTENER, "root", ("kontener", ID_KONTENERA, "kontener nexus-minio-1")),
            (f"/danaco-srodowiska.slice/docker-{'b' * 64}.scope", "root", ("maszyna", "b" * 64, "maszyna srodowisko-linux-1")),
            (f"/system.slice/docker-{'c' * 64}.scope", "root", ("kontener", "c" * 64, f"kontener {'c' * 12}")),
            ("/user.slice/user-1000.slice/user@1000.service/app.slice/app-x.scope", "danaco-official", ("uzytkownik", "app-x.scope", "app-x.scope (danaco-official)")),
            ("/user.slice/user-1000.slice/user@1000.service/init.scope", "danaco-official", ("uzytkownik", "user@1000.service", "user@1000.service (danaco-official)")),
            ("/init.scope", "root", ("inne", "init.scope", "init.scope")),
            ("/", "root", ("inne", "/", "korzeń cgroup")),
            ("/system.slice/system-getty.slice/getty@tty1.service", "root", ("usluga", "getty@tty1.service", "getty@tty1.service")),
        ]
        for sciezka, uzytkownik, oczekiwana in przypadki:
            with self.subTest(sciezka=sciezka):
                self.assertEqual(procesy._grupa(sciezka, False, uzytkownik, nazwy), oczekiwana)
        self.assertEqual(procesy._grupa("/", True, "root", {}), ("jadro", "jadro", "wątki jądra"))

    def test_jednostka_cgroup(self) -> None:
        uzytkownika = "/user.slice/user-1000.slice/user@1000.service"
        przypadki = [
            ("/system.slice/ssh.service", "ssh.service"),
            ("/system.slice/system-getty.slice/getty@tty1.service", "getty@tty1.service"),
            (f"{uzytkownika}/init.scope", "user@1000.service"),
            (f"{uzytkownika}/app.slice/app-org.chromium.Chromium-4101805.scope", None),
            (f"{uzytkownika}/app.slice/run-u5.service", "run-u5.service"),
            (SESJA, None),
            (KONTENER, None),
            ("/init.scope", None),
        ]
        for sciezka, oczekiwana in przypadki:
            with self.subTest(sciezka=sciezka):
                self.assertEqual(procesy.jednostka_cgroup(sciezka), oczekiwana)


class TestRozpoznaniaClaude(unittest.TestCase):
    def test_program_sesji_claude(self) -> None:
        prawdziwe = [
            ["/home/danaco-agent/.claude/remote/ccd-cli/2.1.286", "--verbose"],
            ["/usr/bin/python3", "/home/danaco-agent/.claude/remote/ccd-cli/2.1.295-8b2928c330c4", "--verbose"],
            ["node", "/opt/claude-code/cli.js", "--resume", "abc"],
            ["node", "--max-old-space-size=4096", "/opt/claude-code/cli.js"],
            ["claude", "--resume"],
            ["/usr/local/bin/claude"],
            ["/srv/code-cli/bin/claude-produkcja", "-p"],
            ["/srv/code-cli/wersje/2.1.0/claude", "--output-format", "stream-json"],
            ["/usr/bin/bwrap", "--dev-bind", "/", "/", "--", "/srv/code-cli/wersje/2.1.0/claude", "--strict-mcp-config"],
        ]
        for argv in prawdziwe:
            with self.subTest(argv=argv):
                self.assertTrue(czy_claude(argv))

    def test_sciezka_claude_w_argumencie_innego_programu_nie_jest_sesja(self) -> None:
        falszywe = [
            ["tail", "-f", "/var/log/claude"],
            ["cat", "/home/x/claude"],
            ["grep", "-r", "x", "/opt/claude-code/README"],
            ["less", "/home/danaco-agent/.claude/remote/ccd-cli/2.1.286"],
            ["bash", "-c", "claude --help"],
            ["python3", "-m", "http.server", "/opt/claude-code/"],
            ["claude-mcp-server", "--port", "1"],
            ["/usr/bin/bwrap", "--dev-bind", "/", "/", "--", "/usr/bin/tail", "-f", "/var/log/claude"],
            ["/usr/bin/bwrap", "--dev-bind", "/", "/"],
            ["/usr/bin/claudette"],
            [],
            [""],
        ]
        for argv in falszywe:
            with self.subTest(argv=argv):
                self.assertFalse(czy_claude(argv))

    def test_tabela_oznacza_sesje_tylko_po_programie(self) -> None:
        self.assertTrue(czy_claude(["/home/a/.claude/remote/ccd-cli/2.1.286"]))
        self.assertFalse(czy_claude(["/usr/bin/tail", "-f", "/home/a/.claude/remote/ccd-cli/2.1.286.log"]))


class TestMigawekProcesora(PrzypadekZKatalogiem):
    def test_migawki_sa_krotka_o_stalej_dlugosci(self) -> None:
        proc = FalszywyProc(self.katalog)
        proc.dodaj(100, "x", argv=["x"], ticki=10)
        k = self.kontekst(proc=proc)
        tabela = procesy.odczytaj_tabele(k)
        stan = procesy.StanProcesow()
        zegar = FalszywyZegar(1000.0)
        with mock.patch.object(procesy, "time", SimpleNamespace(monotonic=zegar)):
            for _ in range(procesy.LICZBA_MIGAWEK + 5):
                zegar.przesun(procesy.PRZERWA_MIGAWEK_S + 1)
                procesy._migawka_procesora(tabela, stan)
        self.assertIsInstance(stan.migawki, tuple)
        self.assertEqual(len(stan.migawki), procesy.LICZBA_MIGAWEK)
        self.assertEqual([m[0] for m in stan.migawki], sorted(m[0] for m in stan.migawki))

    def test_odczyt_migawek_z_drugiego_watku_w_trakcie_zapisu(self) -> None:
        """Wątek akcji czyta migawki, gdy próbka je dopisuje (A03-06): iteracja nigdy nie trafia na kolekcję w trakcie zmiany."""
        proc = FalszywyProc(self.katalog)
        for pid in range(100, 110):
            proc.dodaj(pid, "x", argv=["x"], ticki=pid)
        k = self.kontekst(proc=proc)
        tabela = procesy.odczytaj_tabele(k)
        stan = procesy.StanProcesow()
        zegar = FalszywyZegar(1000.0)
        bledy: list[BaseException] = []

        def pisarz() -> None:
            try:
                with mock.patch.object(procesy, "time", SimpleNamespace(monotonic=zegar)):
                    for _ in range(10_000):
                        zegar.przesun(procesy.PRZERWA_MIGAWEK_S + 1)
                        procesy._migawka_procesora(tabela, stan)
            except BaseException as blad:  # noqa: BLE001 — każdy wyjątek wątku ma zawalić test
                bledy.append(blad)

        watek = threading.Thread(target=pisarz)
        watek.start()
        try:
            for _ in range(10_000):
                migawki = list(stan.migawki)
                for czas, ticki in migawki:
                    self.assertIsInstance(ticki, dict)
                    self.assertGreater(czas, 0)
        finally:
            watek.join(60)
        self.assertEqual(bledy, [])
        self.assertFalse(watek.is_alive())
        self.assertEqual(len(stan.migawki), procesy.LICZBA_MIGAWEK)


class TestTabeli(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.zegar = FalszywyZegar(1000.0)
        self.poprzednia: dict = {}

    def zbierz(self, **pola):
        k = self.kontekst(proc=self.proc, poprzednia=self.poprzednia, **pola)
        with mock.patch("danaco_diagnostic.procesy.time.monotonic", self.zegar):
            wynik = procesy.zbierz(k)
        return k, wynik

    def test_odczyt_procesu_i_pamieci(self) -> None:
        self.proc.dodaj(100, "node", argv=["node", "app.js", "--token", "sekret"], uid=0, pss_kb=2048, swap_kb=512, watki=4, ticki=50)
        k, wynik = self.zbierz()
        p = next(x for x in k.tabela_procesow if x.pid == 100)
        self.assertEqual((p.pss_b, p.swap_b, p.watki, p.uzytkownik), (2048 * 1024, 512 * 1024, 4, "root"))
        self.assertEqual(p.polecenie, "node app.js --token •••")
        self.assertEqual(p.nazwa, "node app.js")
        najwiekszy = wynik["najwieksze"][0]
        self.assertEqual((najwiekszy["pid"], najwiekszy["pamiec_b"], najwiekszy["swap_b"]), (100, 2048 * 1024, 512 * 1024))
        self.assertEqual(wynik["procesy"]["liczba"], 2)
        grupa = next(g for g in wynik["grupy"] if g["rodzaj"] == "sesja")
        self.assertEqual(grupa["pamiec_b"], 2048 * 1024)

    def test_procesor_z_roznicy_tikow(self) -> None:
        self.proc.dodaj(100, "node", argv=["node"], ticki=0)
        _, pierwszy = self.zbierz()
        self.assertEqual(pierwszy["najwiecej_cpu"], [])
        self.zegar.przesun(10)
        self.proc.dodaj(100, "node", argv=["node"], ticki=500)
        _, drugi = self.zbierz()
        self.assertEqual(drugi["najwiecej_cpu"][0]["cpu_proc"], 50.0)

    def test_zombie_z_rodzicem_i_skutkiem(self) -> None:
        self.proc.dodaj(200, "minio", argv=["/opt/minio", "server"], cgroup=KONTENER, ns_pid=1, ppid=1)
        self.proc.dodaj(201, "setup.sh", stan="Z", ppid=200, cgroup=KONTENER, cwd=None, start=2000)
        k = self.kontekst(proc=self.proc, poprzednia=self.poprzednia)
        k.nazwy_kontenerow = {ID_KONTENERA: "nexus-minio-1"}
        with mock.patch("danaco_diagnostic.procesy.time.monotonic", self.zegar):
            wynik = procesy.zbierz(k)
        zombie = wynik["procesy"]["zombie"]
        self.assertEqual(len(zombie), 1)
        self.assertEqual(zombie[0]["pid"], 201)
        rodzic = zombie[0]["rodzic"]
        self.assertEqual(rodzic["pid"], 200)
        self.assertEqual(rodzic["akcje"], ["zakoncz-proces"])
        self.assertEqual(rodzic["ryzyko"], "wysokie")
        self.assertIn("Zatrzyma", rodzic["skutek"].replace("zakończenie zatrzyma", "Zatrzyma"))
        self.assertIn("nexus-minio-1", rodzic["skutek"])
        z_listy = next(p for p in k.tabela_procesow if p.pid == 201)
        self.assertEqual(procesy.do_slownika(k, z_listy, {p.pid: p for p in k.tabela_procesow})["akcje"], [])

    def test_sierota_po_usunietym_katalogu_i_w_koszu(self) -> None:
        self.proc.dodaj(300, "sleep", argv=["sleep", "100"], cwd="/tmp/x (deleted)")
        self.proc.dodaj(301, "sleep", argv=["sleep", "100"], cwd=f"{self.katalog}/kosz/etc/x")
        self.proc.dodaj(302, "sleep", argv=["sleep", "100"], cwd="/tmp/zywy")
        _, wynik = self.zbierz()
        pidy = {p["pid"] for p in wynik["procesy"]["sieroty"]}
        self.assertEqual(pidy, {300, 301})
        self.assertIn("Katalog roboczy", wynik["procesy"]["sieroty"][0]["powod"])

    def test_sierota_po_zakonczonej_sesji_claude(self) -> None:
        sesja_claude = ["/home/danaco-agent/.claude/remote/ccd-cli/2.1.286", "--verbose"]
        self.proc.dodaj(400, "2.1.286", argv=sesja_claude, start=1000)
        self.proc.dodaj(401, "sleep", argv=["sleep", "9"], start=2000, srodowisko={"CLAUDE_PID": "400", "CLAUDECODE": "1"})
        self.proc.dodaj(402, "sleep", argv=["sleep", "9"], start=2000, srodowisko={"CLAUDE_PID": "999", "CLAUDECODE": "1"})
        self.proc.dodaj(403, "sleep", argv=["sleep", "9"], start=2000, srodowisko={"CLAUDE_PID": "999", "DANACO_KEEP": "1"})
        self.proc.dodaj(404, "sleep", argv=["sleep", "9"], start=500, srodowisko={"CLAUDE_PID": "400"})
        _, wynik = self.zbierz()
        sieroty = {p["pid"]: p["powod"] for p in wynik["procesy"]["sieroty"]}
        self.assertEqual(set(sieroty), {402, 404})
        self.assertIn("PID 999", sieroty[402])

    def test_sierota_claude_bez_pid_i_bez_przodka(self) -> None:
        sesja_claude = ["/home/danaco-agent/.claude/remote/ccd-cli/2.1.286"]
        self.proc.dodaj(500, "2.1.286", argv=sesja_claude, srodowisko={"CLAUDECODE": "1"})
        self.proc.dodaj(501, "bash", ppid=500, argv=["bash"], srodowisko={"CLAUDECODE": "1"})
        self.proc.dodaj(502, "sleep", ppid=501, argv=["sleep", "9"], srodowisko={"CLAUDECODE": "1"})
        self.proc.dodaj(503, "sleep", ppid=1, argv=["sleep", "9"], srodowisko={"CLAUDECODE": "1"})
        self.proc.dodaj(504, "sleep", ppid=1, argv=["sleep", "9"], srodowisko={})
        _, wynik = self.zbierz()
        self.assertEqual({p["pid"] for p in wynik["procesy"]["sieroty"]}, {503})

    def test_sieroty_pomijaja_uslugi_inne_przestrzenie_i_zombie(self) -> None:
        self.proc.dodaj(600, "sleep", argv=["sleep"], cgroup=USLUGA, cwd="/x (deleted)")
        self.proc.dodaj(601, "sleep", argv=["sleep"], cwd="/x", przestrzen="pid:[4026539999]", srodowisko={"CLAUDECODE": "1"})
        self.proc.dodaj(602, "sleep", argv=["sleep"], stan="Z", cwd=None)
        _, wynik = self.zbierz()
        self.assertEqual(wynik["procesy"]["sieroty"], [])

    def test_zatrzymane(self) -> None:
        self.proc.dodaj(700, "vim", stan="T", argv=["vim"])
        _, wynik = self.zbierz()
        self.assertEqual([p["pid"] for p in wynik["procesy"]["zatrzymane"]], [700])

    def zapisz_io(self, pid: int, rchar: int) -> None:
        (self.proc.korzen / str(pid) / "io").write_text(f"rchar: {rchar}\nwchar: 0\nsyscr: 1\nread_bytes: 0\n", encoding="utf-8")

    def test_wiszace_wymagaja_minuty_bez_postepu(self) -> None:
        self.proc.dodaj(800, "rsync", stan="D", argv=["rsync"])
        _, pierwsza = self.zbierz()
        self.assertEqual(pierwsza["procesy"]["wiszace"], [])
        self.zegar.przesun(10)
        _, druga = self.zbierz()
        self.assertEqual(druga["procesy"]["wiszace"], [], "kilka kolejnych próbek w stanie D to jeszcze nie zawieszenie")
        self.zegar.przesun(55)
        _, druga = self.zbierz()
        self.assertEqual([p["pid"] for p in druga["procesy"]["wiszace"]], [800])
        wiszacy = druga["procesy"]["wiszace"][0]
        self.assertEqual(wiszacy["akcje"], ["zakoncz-proces"])
        self.assertIsNone(wiszacy["niemozliwe"])
        self.assertIn("stan D", wiszacy["skutek"])
        self.proc.dodaj(800, "rsync", stan="S", argv=["rsync"])
        self.zegar.przesun(10)
        _, trzecia = self.zbierz()
        self.assertEqual(trzecia["procesy"]["wiszace"], [])

    def test_proces_czytajacy_dysk_z_postepem_nie_jest_wiszacy(self) -> None:
        """`grep` po dużym katalogu stoi w stanie D przez większość czasu, ale jego liczniki odczytu rosną: to praca, nie zawieszenie."""
        for numer in range(12):
            self.proc.dodaj(810, "grep", stan="D", argv=["grep", "-r", "x", "/duzy"])
            self.zapisz_io(810, 1_000_000 * (numer + 1))
            _, wynik = self.zbierz()
            self.assertEqual(wynik["procesy"]["wiszace"], [], f"próbka {numer}")
            self.zegar.przesun(10)
        # Postęp ustał: po minucie bez zmian licznika proces jest uznany za wiszący.
        for _ in range(8):
            _, wynik = self.zbierz()
            self.zegar.przesun(10)
        self.assertEqual([p["pid"] for p in wynik["procesy"]["wiszace"]], [810])

    def test_watek_jadra_w_stanie_d_nie_jest_wiszacy(self) -> None:
        self.proc.dodaj(2, "jbd2/dm-2-8", stan="D", ppid=0, flagi=procesy.PF_KTHREAD, cwd="/")
        for _ in range(10):
            _, wynik = self.zbierz()
            self.zegar.przesun(10)
        self.assertEqual(wynik["procesy"]["wiszace"], [])

    def stary_start(self, wiek_s: int) -> int:
        return int((1_000_000 - wiek_s) * 100)

    def test_zapomniane_po_dziesieciu_minutach_bezczynnosci(self) -> None:
        stary = self.stary_start(10 * 3600)
        self.proc.dodaj(900, "node", argv=["node", "vite.js"], start=stary, ticki=100)
        self.proc.dodaj(901, "node", argv=["node", "vite.js"], start=stary, ticki=100)
        self.proc.dodaj(902, "bash", argv=["bash"], start=stary, ticki=100)
        self.proc.dodaj(903, "node", argv=["node", "x-mcp-server.js"], start=stary, ticki=100)
        self.proc.dodaj(904, "node", argv=["node", "vite.js"], start=self.stary_start(3600), ticki=100)
        self.proc.dodaj(905, "node", argv=["node", "vite.js"], start=stary, ticki=100, cgroup=USLUGA)
        self.proc.dodaj(906, "2.1.286", argv=["/home/a/.claude/remote/ccd-cli/2.1.286"], start=stary, ticki=100)
        self.proc.dodaj(907, "node", argv=["node", "serwer-mcp.js"], ppid=906, start=stary, ticki=100)
        self.proc.dodaj(908, "node", argv=["node", "server.js"], ppid=906, start=stary, ticki=100)
        self.proc.dodaj(909, "node", argv=["node", "main.js"], start=stary, ticki=100, cgroup=KONTENER, ns_pid=1)
        _, pierwsza = self.zbierz()
        self.assertEqual(pierwsza["procesy"]["zapomniane"], [])
        self.zegar.przesun(600)
        self.proc.dodaj(901, "node", argv=["node", "vite.js"], start=stary, ticki=100 + 60 * 100)
        _, druga = self.zbierz()
        pidy = {p["pid"] for p in druga["procesy"]["zapomniane"]}
        self.assertEqual(pidy, {900})
        self.assertIn("pozostałość po próbach", druga["procesy"]["zapomniane"][0]["powod"])

    def test_klasyfikacja_z_ostatniej_probki_dla_akcji(self) -> None:
        stary = self.stary_start(10 * 3600)
        self.proc.dodaj(950, "node", argv=["node", "vite.js"], start=stary)
        self.zbierz()
        self.zegar.przesun(600)
        self.zbierz()
        tabela = procesy.odczytaj_tabele(self.kontekst(proc=self.proc, poprzednia=self.poprzednia), z_pamiecia=False)
        proces = next(p for p in tabela if p.pid == 950)
        self.assertEqual(proces.powody, {})
        self.assertIsNone(proces.cpu_10min)
        procesy.zastosuj_ostatnie_powody(self.kontekst(proc=self.proc, poprzednia=self.poprzednia), tabela)
        self.assertIn("zapomniany", proces.powody)
        self.assertEqual(proces.cpu_10min, 0.0)


class TestOcenyZakonczenia(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)

    def ocen(self, pid: int, aktywna: bool = False, **ustawienia):
        k = self.kontekst(ustawienia_probne(self.katalog, **ustawienia), self.proc)
        k.czy_sesja_aktywna = lambda p: aktywna
        tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
        po_pid = {p.pid: p for p in tabela}
        return procesy.ocen_zakonczenie(k, po_pid[pid], po_pid)

    def test_watki_jadra_nie_dosiegnie_zaden_sygnal(self) -> None:
        self.proc.dodaj(2, "kthreadd", ppid=0, flagi=0x00200000, argv=[], cgroup="/", cwd=None)
        self.proc.dodaj(77, "kworker", ppid=2, flagi=0x00200000, argv=[], cgroup="/", cwd=None)
        self.assertIn("jądra", self.ocen(77).niemozliwe)
        self.assertIn("jądra", self.ocen(2).niemozliwe)
        self.assertEqual(self.ocen(77).rodzaj_niemozliwosci, "watek-jadra")
        self.assertFalse(self.ocen(77).dozwolone)

    def test_pierwszy_proces_mozna_zakonczyc_ale_ma_opis_skutku(self) -> None:
        ocena = self.ocen(1)
        self.assertTrue(ocena.dozwolone)
        self.assertIsNone(ocena.niemozliwe)
        self.assertEqual((ocena.krytycznosc, ocena.ryzyko), ("pierwszy-proces", "wysokie"))
        self.assertIn("systemd (PID 1)", ocena.skutek)
        self.assertIn("ponowne uruchomienie serwera", ocena.skutek)

    def test_wlasna_usluga_krytyczna_a_jej_potomkowie_zwykli(self) -> None:
        self.proc.dodaj(500, "python3", ppid=1, argv=["python3", "-m", "danaco_diagnostic"], cgroup="/system.slice/danaco-diagnostic.service")
        self.proc.dodaj(501, "ssh", ppid=500, argv=["ssh", "host"], cgroup="/system.slice/danaco-diagnostic.service")
        self.proc.dodaj(502, "inny", ppid=1, argv=["inny"])
        with mock.patch("danaco_diagnostic.procesy.os.getpid", return_value=500):
            wlasna = self.ocen(500)
            self.assertTrue(wlasna.dozwolone)
            self.assertEqual((wlasna.krytycznosc, wlasna.ryzyko), ("diagnostyka", "wysokie"))
            self.assertIn("strona diagnostyki", wlasna.skutek.lower())
            for pid in (501, 502):
                ocena = self.ocen(pid)
                self.assertTrue(ocena.dozwolone)
                self.assertIsNone(ocena.krytycznosc)

    def test_usluga_diagnostyki_krytyczna_takze_poza_jej_procesem(self) -> None:
        self.proc.dodaj(600, "python3", ppid=1, argv=["python3", "-m", "danaco_diagnostic", "usluga"], cgroup="/system.slice/danaco-diagnostic.service")
        self.proc.dodaj(601, "python3", ppid=1, argv=["python3", "-m", "danaco_diagnostic", "usluga"], cgroup="/system.slice/danaco-diagnostic-proba.service")
        with mock.patch("danaco_diagnostic.procesy.os.getpid", return_value=99999):
            self.assertEqual(self.ocen(600).krytycznosc, "diagnostyka")
            self.assertIsNone(self.ocen(601).krytycznosc)
            self.assertTrue(self.ocen(601).dozwolone)

    def test_procesy_uslugi_danaco_srodowiska_da_sie_zakonczyc(self) -> None:
        """Zrzut właściciela: przy procesach danaco-srodowiska (blender, sd-cpp, lektor) był napis „Usługa chroniona” zamiast przycisku."""
        grupa = "/system.slice/danaco-srodowiska.service"
        self.proc.dodaj(700, "srodowiska", ppid=1, argv=["srodowiska"], cgroup=grupa)
        self.proc.dodaj(701, "blender", ppid=700, argv=["blender", "-b"], cgroup=grupa)
        self.proc.dodaj(702, "sd-cpp", ppid=700, argv=["sd-cpp"], cgroup=grupa)
        self.proc.dodaj(703, "python3", ppid=700, argv=["python3", "lektor_voxcpm.py"], cgroup=grupa)
        for pid in (700, 701, 702, 703):
            ocena = self.ocen(pid)
            self.assertTrue(ocena.dozwolone, pid)
            self.assertIsNone(ocena.niemozliwe, pid)
        for pid in (701, 702, 703):
            self.assertIsNone(self.ocen(pid).krytycznosc, pid)

    def test_aplikacje_menedzera_uzytkownika_sa_zwykle(self) -> None:
        uzytkownika = "/user.slice/user-1000.slice/user@1000.service"
        self.proc.dodaj(610, "systemd", ppid=1, argv=["/usr/lib/systemd/systemd", "--user"], cgroup=f"{uzytkownika}/init.scope")
        self.proc.dodaj(611, "chrome", ppid=610, argv=["/opt/chrome/chrome", "--headless"], cgroup=f"{uzytkownika}/app.slice/app-chrome-1.scope")
        self.assertTrue(self.ocen(610).dozwolone)
        aplikacja = self.ocen(611)
        self.assertTrue(aplikacja.dozwolone)
        self.assertIsNone(aplikacja.krytycznosc)
        self.assertIsNone(aplikacja.skutek)

    def test_glowne_procesy_krytycznych_uslug_maja_opis_skutku_i_da_sie_je_zakonczyc(self) -> None:
        self.proc.dodaj(510, "sshd", ppid=1, argv=["sshd"], cgroup="/system.slice/ssh.service")
        self.proc.dodaj(511, "dockerd", ppid=1, argv=["dockerd"], cgroup="/system.slice/docker.service")
        self.proc.dodaj(512, "shim", ppid=1, argv=["shim"], cgroup="/system.slice/containerd.service")
        self.proc.dodaj(513, "journald", ppid=1, argv=["journald"], cgroup="/system.slice/systemd-journald.service")
        self.proc.dodaj(514, "caddy", ppid=1, argv=["caddy", "run"], cgroup="/system.slice/caddy.service")
        self.proc.dodaj(515, "postgres", ppid=1, argv=["postgres"], cgroup="/system.slice/postgresql.service")
        oczekiwane = {510: "połączenia SSH", 511: "kontenery", 512: "kontenery", 513: "dzienników systemowych", 514: "wszystkie strony", 515: "bazę danych"}
        for pid, fragment in oczekiwane.items():
            with self.subTest(pid=pid):
                ocena = self.ocen(pid)
                self.assertTrue(ocena.dozwolone)
                self.assertIsNone(ocena.niemozliwe)
                self.assertEqual((ocena.krytycznosc, ocena.ryzyko), ("ssh" if pid == 510 else "usluga-krytyczna", "wysokie"))
                self.assertIn(fragment, ocena.skutek)

    def test_procesy_usluki_srodowisk_nie_sa_zablokowane(self) -> None:
        """Procesy blendera, sd-cpp i lektora z usługi danaco-srodowiska.service (zrzut właściciela z 11.10.2026) kończą się zwykłym przyciskiem."""
        srodowiska = "/system.slice/danaco-srodowiska.service"
        self.proc.dodaj(516, "danaco-vm-broker", ppid=1, argv=["/usr/bin/python3", "srodowiska.py"], cgroup=srodowiska)
        self.proc.dodaj(517, "blender", ppid=516, argv=["blender", "-b"], cgroup=srodowiska)
        self.proc.dodaj(518, "lektor_voxcpm.py", ppid=516, argv=["python3", "lektor_voxcpm.py"], cgroup=srodowiska)
        for pid in (517, 518):
            with self.subTest(pid=pid):
                ocena = self.ocen(pid)
                self.assertTrue(ocena.dozwolone)
                self.assertIsNone(ocena.krytycznosc)
                self.assertEqual(ocena.ryzyko, "srednie")
        glowny = self.ocen(516)
        self.assertEqual(glowny.krytycznosc, "usluga-krytyczna")
        self.assertIn("maszyn wirtualnych", glowny.skutek)

    def test_polaczenie_ssh_i_nasluch_sshd_maja_rozne_skutki(self) -> None:
        self.proc.dodaj(520, "sshd", ppid=1, argv=["sshd: /usr/sbin/sshd -D [listener]"], cgroup="/system.slice/ssh.service")
        self.proc.dodaj(521, "sshd", ppid=520, argv=["sshd: danaco-official@pts/0"], cgroup="/user.slice/user-1000.slice/session-5.scope")
        nasluch, polaczenie = self.ocen(520), self.ocen(521)
        self.assertIn("nowe połączenia", nasluch.skutek)
        self.assertIn("połączenie SSH, które on obsługuje", polaczenie.skutek)
        self.assertTrue(polaczenie.dozwolone)

    def test_glowny_proces_uslugi_i_kontenera(self) -> None:
        self.proc.dodaj(520, "api", ppid=1, argv=["api"], cgroup=USLUGA)
        self.proc.dodaj(521, "worker", ppid=520, argv=["worker"], cgroup=USLUGA)
        self.proc.dodaj(522, "minio", ppid=1, argv=["minio"], cgroup=KONTENER, ns_pid=1)
        self.proc.dodaj(523, "sh", ppid=522, argv=["sh"], cgroup=KONTENER, ns_pid=7)
        glowny = self.ocen(520)
        self.assertIsNone(glowny.niemozliwe)
        self.assertEqual(glowny.ryzyko, "wysokie")
        self.assertIn("główny proces usługi danaco-x.service", glowny.skutek)
        self.assertEqual(self.ocen(521).ryzyko, "srednie")
        self.assertIn("kontenera", self.ocen(522).skutek)
        self.assertEqual(self.ocen(522).ryzyko, "wysokie")
        self.assertEqual(self.ocen(523).ryzyko, "srednie")
        self.assertIn(f"Proces działa w kontenerze {ID_KONTENERA[:12]} —", self.ocen(523).skutek)

    def test_zwykly_proces_sesji(self) -> None:
        self.proc.dodaj(530, "sleep", ppid=1, argv=["sleep", "99"])
        ocena = self.ocen(530)
        self.assertIsNone(ocena.niemozliwe)
        self.assertEqual(ocena.ryzyko, "srednie")
        self.assertTrue(ocena.dozwolone)

    def test_zombie_nie_da_sie_zabic(self) -> None:
        self.proc.dodaj(540, "x", stan="Z", cwd=None)
        ocena = self.ocen(540)
        self.assertIn("zombie", ocena.niemozliwe)
        self.assertEqual(procesy.zakoncz_dozwolone(ocena, procesy.Proces(540, 1, "1", "Z", 0, "r", "x", [], False, "", None, 1, 0, 0.0, None)), [])

    def test_sesja_claude_aktywna_i_nieaktywna(self) -> None:
        self.proc.dodaj(550, "2.1.286", ppid=1, argv=["/home/a/.claude/remote/ccd-cli/2.1.286"])
        aktywna = self.ocen(550, aktywna=True)
        self.assertTrue(aktywna.dozwolone)
        self.assertEqual((aktywna.krytycznosc, aktywna.ryzyko), ("sesja-aktywna", "wysokie"))
        self.assertIn("sesja Claude Code", aktywna.skutek)
        nieaktywna = self.ocen(550, aktywna=False)
        self.assertIsNone(nieaktywna.niemozliwe)
        self.assertEqual(nieaktywna.ryzyko, "srednie")


class TestPolSzczegolowProcesu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.zegar = FalszywyZegar(1000.0)

    def zbierz(self):
        k = self.kontekst(proc=self.proc)
        k.nazwy_kontenerow = {ID_KONTENERA: "nexus-minio-1"}
        with mock.patch("danaco_diagnostic.procesy.time.monotonic", self.zegar):
            wynik = procesy.zbierz(k)
        return k, wynik

    def test_pelne_polecenie_katalog_rodzic_watki_i_potomne(self) -> None:
        dlugie = ["node", "serwer.js"] + [f"--parametr-{i}=wartosc" for i in range(80)] + ["--password=tajne"]
        self.proc.dodaj(700, "node", ppid=1, argv=dlugie, cwd="/danaco-nexus/danaco-projects/projekt", watki=12, pss_kb=4096)
        self.proc.dodaj(701, "esbuild", ppid=700, argv=["esbuild"], pss_kb=10)
        self.proc.dodaj(702, "esbuild", ppid=700, argv=["esbuild"], pss_kb=10)
        _, wynik = self.zbierz()
        p = next(x for x in wynik["najwieksze"] if x["pid"] == 700)
        self.assertLessEqual(len(p["polecenie"]), 200)
        self.assertGreater(len(p["polecenie_pelne"]), 200)
        self.assertLessEqual(len(p["polecenie_pelne"]), 1000)
        self.assertNotIn("tajne", p["polecenie_pelne"])
        self.assertEqual((p["katalog_roboczy"], p["ppid"], p["rodzic_nazwa"], p["watki"], p["potomne"]), ("/danaco-nexus/danaco-projects/projekt", 1, "init", 12, 2))
        self.assertIn("cpu_10min_proc", p)

    def test_dlugi_katalog_roboczy_jest_caly(self) -> None:
        """Katalog roboczy jest ścieżką do otwarcia w eksploratorze, więc nie może być ucięty jak tekst (limit to PATH_MAX)."""
        dlugi = "/danaco-nexus/" + "/".join(f"katalog-{i:03d}" for i in range(60))
        self.proc.dodaj(710, "node", ppid=1, argv=["node"], cwd=dlugi, pss_kb=4096)
        _, wynik = self.zbierz()
        p = next(x for x in wynik["najwieksze"] if x["pid"] == 710)
        self.assertGreater(len(dlugi), 300)
        self.assertEqual(p["katalog_roboczy"], dlugi)

    def test_rola_i_rodzaj_krytycznosci(self) -> None:
        self.proc.dodaj(720, "api", ppid=1, argv=["api"], cgroup=USLUGA, pss_kb=300)
        self.proc.dodaj(721, "worker", ppid=720, argv=["worker"], cgroup=USLUGA, pss_kb=200)
        self.proc.dodaj(722, "minio", ppid=1, argv=["minio"], cgroup=KONTENER, ns_pid=1, pss_kb=100)
        self.proc.dodaj(723, "sh", ppid=722, argv=["sh"], cgroup=KONTENER, ns_pid=7, pss_kb=90)
        self.proc.dodaj(724, "sleep", ppid=1, argv=["sleep", "9"], cwd="/tmp/x (deleted)", pss_kb=80)
        self.proc.dodaj(725, "vim", ppid=1, argv=["vim"], pss_kb=70)
        self.proc.dodaj(726, "sshd", ppid=1, argv=["sshd"], cgroup="/system.slice/ssh.service", pss_kb=60)
        _, wynik = self.zbierz()
        po_pid = {p["pid"]: p for p in wynik["najwieksze"]}
        self.assertEqual(
            {pid: po_pid[pid]["rola"] for pid in (720, 721, 722, 723, 724, 725)},
            {720: "glowny-uslugi", 721: "czesc-uslugi", 722: "glowny-kontenera", 723: "w-kontenerze", 724: "zbedny", 725: "zwykly"},
        )
        self.assertEqual(po_pid[726]["krytyczny_rodzaj"], "ssh")
        self.assertIsNone(po_pid[725]["krytyczny_rodzaj"])
        self.assertEqual(po_pid[1]["krytyczny_rodzaj"], "pierwszy-proces")
        self.assertTrue(po_pid[1]["krytyczny"] and po_pid[1]["akcje"] == ["zakoncz-proces"] and po_pid[1]["niemozliwe"] is None)

    def test_procesy_grupy_do_pieciu_najwiekszych(self) -> None:
        for i in range(7):
            self.proc.dodaj(740 + i, "praca", ppid=1, argv=["praca", str(i)], cgroup=USLUGA, pss_kb=100 * (i + 1))
        _, wynik = self.zbierz()
        grupa = next(g for g in wynik["grupy"] if g["nazwa"] == "danaco-x.service")
        lista = grupa["procesy_lista"]
        self.assertEqual([p["pid"] for p in lista], [746, 745, 744, 743, 742])
        self.assertEqual(set(lista[0]), {"pid", "start", "nazwa", "pamiec_b", "swap_b", "cpu_proc"})


if __name__ == "__main__":
    unittest.main()
