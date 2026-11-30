# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import json
import os
import time
import unittest
from datetime import datetime, timezone

from danaco_diagnostic import processes, session_processes
from danaco_diagnostic.context import iso

from .base import FalszywyProc, PrzypadekZKatalogiem, ustawienia_probne

UUID = "6d66cf5f-fcac-4c65-9af2-1215149d8b26"
CLAUDE = ["/home/admin/.claude/remote/ccd-cli/2.1.286", "--output-format", "stream-json"]


def napis_czasu(sekundy_temu: float) -> str:
    return datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - sekundy_temu, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class TestSesji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.sesje = self.katalog / "sesje"

    def sesja(self, konto: str, katalog: str, **pola) -> None:
        sciezka = self.sesje / konto / "sessions" / "danaco-server" / katalog   # układ w domach kont
        sciezka.mkdir(parents=True)
        (sciezka / "sesja.json").write_text(json.dumps(pola), encoding="utf-8")

    def tabela(self, **ust):
        k = self.kontekst(ustawienia_probne(self.katalog, **ust), self.proc)
        k.tabela_procesow = processes.odczytaj_tabele(k, z_pamiecia=True)
        session_processes.podlacz(k)
        return k

    def test_dopasowanie_po_identyfikatorze_nazwie_i_czasie_startu(self) -> None:
        start_s = 1000
        uruchomiony = self.proc.czas_rozruchu + start_s // 100
        self.sesja("admin", "2026-10-03-6d66cf5f", session_id=UUID, nazwa="Przejmij sesje", cwd="/x", stan="aktywna", utworzono=napis_czasu(0), ostatnia_aktywnosc=napis_czasu(60))
        self.sesja("admin", "2026-10-03-aaaaaaaa", session_id="aaaa", nazwa="Nazwana", cwd="/y", stan="aktywna", utworzono=napis_czasu(99999), ostatnia_aktywnosc=napis_czasu(7200))
        self.sesja("admin", "2026-10-03-bbbbbbbb", session_id="bbbb", nazwa="Stara", cwd="/z", stan="zakończona (other)", utworzono=uruchomiony_czas(uruchomiony + 20), ostatnia_aktywnosc=napis_czasu(99999))
        self.proc.dodaj(10, "2.1.286", argv=[*CLAUDE, f"--resume={UUID}"], uid=0, cwd="/x", start=500)
        self.proc.dodaj(11, "2.1.286", argv=CLAUDE, uid=0, cwd="/y", start=500, srodowisko={"CLAUDE_CODE_SESSION_NAME": "Nazwana"})
        self.proc.dodaj(12, "2.1.286", argv=CLAUDE, uid=0, cwd="/z", start=start_s)
        k = self.tabela()
        # konto procesu to „root”, więc zmieniamy nazwy kont w rekordach tylko dla dopasowania po nazwie i czasie
        for rekord in session_processes._rekordy(k):
            rekord["konto"] = "root" if rekord["identyfikator"] != UUID else "admin"
        po_pid = {p.pid: p for p in k.tabela_procesow}
        self.assertEqual(session_processes._rekord_procesu(k, po_pid[10])["nazwa"], "Przejmij sesje")
        self.assertEqual(session_processes._rekord_procesu(k, po_pid[11])["nazwa"], "Nazwana")
        self.assertEqual(session_processes._rekord_procesu(k, po_pid[12])["nazwa"], "Stara")

    def test_dopasowanie_gdy_zapis_sesji_powstal_w_tej_samej_sekundzie(self) -> None:
        # proces wystartował 1000,5 s po rozruchu, a hook zapisał czas utworzenia obcięty do pełnej sekundy
        uruchomiony = self.proc.czas_rozruchu + 1000
        self.sesja("root", "2026-10-04-cccccccc", session_id="cccc", nazwa="Ta sama sekunda", cwd="/w", stan="aktywna",
                   utworzono=uruchomiony_czas(uruchomiony), ostatnia_aktywnosc=napis_czasu(60))
        self.sesja("root", "2026-10-04-dddddddd", session_id="dddd", nazwa="Za późno", cwd="/w", stan="aktywna",
                   utworzono=uruchomiony_czas(uruchomiony + 190), ostatnia_aktywnosc=napis_czasu(60))
        self.proc.dodaj(20, "2.1.286", argv=CLAUDE, uid=0, cwd="/w", start=100050)
        k = self.tabela()
        proces = next(p for p in k.tabela_procesow if p.pid == 20)
        self.assertEqual(session_processes._rekord_procesu(k, proces)["nazwa"], "Ta sama sekunda")

    def test_aktywnosc_wedlug_rekordu_i_bez_rekordu(self) -> None:
        self.sesja("admin", "2026-10-03-aaaa", session_id=UUID, nazwa="N", stan="aktywna", utworzono=napis_czasu(9999), ostatnia_aktywnosc=napis_czasu(120))
        self.proc.dodaj(10, "2.1.286", argv=[*CLAUDE, f"--resume={UUID}"], uid=0, start=500)
        self.proc.dodaj(11, "2.1.286", argv=CLAUDE, uid=0, start=500)
        k = self.tabela()
        po_pid = {p.pid: p for p in k.tabela_procesow}
        po_pid[10].cpu_10min = 0.0
        self.assertTrue(session_processes.czy_aktywna(k, po_pid[10]))
        self.sesja("admin", "2026-10-03-bbbb", session_id="bbbb", nazwa="N2", stan="aktywna", utworzono=napis_czasu(9999), ostatnia_aktywnosc=napis_czasu(7200))
        k2 = self.tabela()
        k2.poprzednia.clear()
        stan = k2.pamiec("sesje", session_processes.StanSesji)
        stan.rekordy = list(session_processes._rekordy(k2))
        for rekord in stan.rekordy:
            if rekord["identyfikator"] == UUID:
                rekord["ostatnia_aktywnosc"] -= 7200
        po_pid2 = {p.pid: p for p in k2.tabela_procesow}
        self.assertTrue(session_processes.czy_aktywna(k2, po_pid2[10]))
        po_pid2[10].cpu_10min = 0.0
        self.assertFalse(session_processes.czy_aktywna(k2, po_pid2[10]))
        po_pid2[11].cpu_10min = 5.0
        self.assertTrue(session_processes.czy_aktywna(k2, po_pid2[11]))
        po_pid2[11].cpu_10min = 0.0
        self.assertFalse(session_processes.czy_aktywna(k2, po_pid2[11]))

    def test_aktywnosc_wedlug_transkryptu_i_procesora(self) -> None:
        self.sesja("admin", "2026-10-04-eeeeeeee", session_id=UUID, nazwa="Długa praca", stan="aktywna",
                   utworzono=napis_czasu(9999), ostatnia_aktywnosc=napis_czasu(7200))
        self.proc.dodaj(30, "2.1.286", argv=[*CLAUDE, f"--resume={UUID}"], uid=0, start=500)
        k = self.tabela()
        proces = next(p for p in k.tabela_procesow if p.pid == 30)
        self.assertTrue(session_processes.czy_aktywna(k, proces))
        proces.cpu_10min = 0.1
        self.assertFalse(session_processes.czy_aktywna(k, proces))
        proces.cpu_10min = 2.0
        self.assertTrue(session_processes.czy_aktywna(k, proces))
        proces.cpu_10min = 0.1
        transkrypt = self.sesje / "admin" / "sessions" / "danaco-server" / "2026-10-04-eeeeeeee" / "transkrypt.jsonl"
        transkrypt.write_text("{}\n", encoding="utf-8")
        k.poprzednia.clear()
        self.assertTrue(session_processes.czy_aktywna(k, proces))
        wpis = next(s for s in session_processes.zbierz(k)["claude"] if s["pid"] == 30)
        self.assertEqual(wpis["ostatnia_aktywnosc"], iso(transkrypt.stat().st_mtime))
        dawno = time.time() - 7200
        os.utime(transkrypt, (dawno, dawno))
        k.poprzednia.clear()
        self.assertFalse(session_processes.czy_aktywna(k, proces))

    def test_zdarzenie_zakonczonej_sesji_nie_swiadczy_o_pracy(self) -> None:
        self.sesja("admin", "2026-10-04-ffffffff", session_id=UUID, nazwa="Zamknięta", stan="zakończona (other)",
                   utworzono=napis_czasu(9999), ostatnia_aktywnosc=napis_czasu(60))
        self.proc.dodaj(31, "2.1.286", argv=[*CLAUDE, f"--resume={UUID}"], uid=0, start=500)
        k = self.tabela()
        proces = next(p for p in k.tabela_procesow if p.pid == 31)
        proces.cpu_10min = 0.0
        self.assertFalse(session_processes.czy_aktywna(k, proces))

    def test_lista_claude_rodzaje_i_pamiec(self) -> None:
        self.proc.dodaj(10, "2.1.286", argv=CLAUDE, uid=0, start=500, pss_kb=1000, cwd="/p")
        self.proc.dodaj(11, "bash", argv=["bash"], ppid=10, uid=0, pss_kb=200)
        self.proc.dodaj(12, "2.1.286", argv=CLAUDE, ppid=11, uid=0, pss_kb=300)
        self.proc.dodaj(13, "2.1.286", argv=CLAUDE, uid=0, cgroup="/system.slice/danaco-nexus-worker.service", pss_kb=50)
        k = self.tabela()
        lista = session_processes.zbierz(k)["claude"]
        po_pid = {s["pid"]: s for s in lista}
        self.assertEqual(po_pid[10]["rodzaj"], "sesja")
        self.assertEqual(po_pid[12]["rodzaj"], "podagent")
        self.assertEqual(po_pid[13]["rodzaj"], "nexus")
        self.assertEqual(po_pid[10]["pamiec_b"], (1000 + 200 + 300) * 1024)
        self.assertEqual(po_pid[10]["podprocesy"], 2)
        self.assertEqual(po_pid[10]["wersja"], "2.1.286")
        self.assertEqual(po_pid[10]["katalog_roboczy"], "/p")
        self.assertEqual(session_processes.liczba_sesji(k), 1)

    def test_katalogi_sesji(self) -> None:
        self.sesja("admin", "a", stan="aktywna", ostatnia_aktywnosc="2026-10-03 12:00:00 UTC")
        self.sesja("admin", "b", stan="zakończona (other)", ostatnia_aktywnosc="2026-10-03 13:00:00 UTC")
        self.sesja("agent", "c", stan="zakończona (other)")
        wynik = session_processes._katalogi(self.kontekst(ustawienia_probne(self.katalog)))
        self.assertEqual(wynik, [
            {"konto": "admin", "aktywne": 1, "razem": 2, "ostatnia_aktywnosc": "2026-10-03T13:00:00Z"},
            {"konto": "agent", "aktywne": 0, "razem": 1, "ostatnia_aktywnosc": None},
        ])


def uruchomiony_czas(czas_unix: float) -> str:
    return datetime.fromtimestamp(czas_unix, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


if __name__ == "__main__":
    unittest.main()
