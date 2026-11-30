# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import io
import json
import os
import subprocess
import time
from unittest import mock

from danaco_diagnostic import explorer, backups, backup_points, properties
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.backup_points import BEZCZYNNOSC_S, Miejsca

from .base import ustawienia_probne
from .test_copying import PodstawaKopiowania

ID_PUNKTU = "f90b2d6b-9679-4a79-938e-2e8b3bc149fc"
ID_INNEGO = "a1b2c3d4-9679-4a79-938e-2e8b3bc149fc"
ID_USZKODZONEGO = "dead0000-9679-4a79-938e-2e8b3bc149fc"
KOPIE = """Job name                                                          Backup ID                               Repository                          Created at
vspc-tenant-14d_retention - danaco-nexus  {b4fa9aed-5ae7-4157-963d-43d8603ce3c8}  [VSPC][tenant]repo  2026-10-06 22:00
"""
PUNKTY = f"""Job name                                   OIB ID                                  Type       Created at        Is corrupt  Retention
vspc-tenant-14d_retention - danaco-nexus  {{{ID_PUNKTU}}}  Full       2026-10-08 22:03  false
vspc-tenant-14d_retention - danaco-nexus  {{{ID_INNEGO}}}  Increment  2026-10-09 22:01  false
vspc-tenant-14d_retention - danaco-nexus  {{{ID_USZKODZONEGO}}}  Full       2026-10-07 22:00  true
"""
ID_SESJI = "4d02a7d6-fcde-40d7-b296-1779b95b6417"
ID_SESJI_CUDZEJ = "77777777-fcde-40d7-b296-1779b95b6417"
ID_SESJI_KOPII = "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4"
NAGLOWEK_SESJI = "Job name                                           Type    ID                                      State    Created at        Started at        Finished at       "
NIEZGODNOSC_FUSE = "FUSE version mismatch: got 318, expected 316\nAgent failed to process method {Mount.FuseLoopMount}.\n"


class PodstawaPunktow(PodstawaKopiowania):
    """Punkt kopii na zwykłych katalogach: montowania w systemie udaje lista, a agent Veeam i `umount` są mockami."""

    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, kosz=str(self.kosz))
        self.miejsca = Miejsca.z_ustawien(self.ustawienia)
        self.montowania: list[str] = []
        self.wydzielenia = 0
        self.polecenia_agenta: list[list[str]] = []
        self.odpowiedz_montowania: tuple[int, str] = (0, f"Restore point is mounted.\nSession ID: [{{{ID_SESJI}}}].\n")
        self.sesje: dict[str, tuple[str, str]] = {ID_SESJI_KOPII: ("Backup", "Success")}
        self.umount = mock.Mock(side_effect=self._umount)
        self.tylko_do_odczytu = mock.Mock()
        for zastapienie in (mock.patch.object(backup_points, "_montowania_pod", side_effect=self._montowania_pod),
                       mock.patch.object(backup_points, "_wydziel_katalog_montazu", side_effect=self._wydziel),
                       mock.patch.object(backup_points, "_tylko_do_odczytu", self.tylko_do_odczytu),
                       mock.patch.object(backup_points, "wywolaj_veeamconfig", side_effect=self.agent),
                       mock.patch.object(backup_points, "_umount", self.umount)):
            zastapienie.start()
            self.addCleanup(zastapienie.stop)

    def _montowania_pod(self, katalog: str) -> list[str]:
        return sorted((m for m in self.montowania if backup_points._w_katalogu(m, katalog)), key=len, reverse=True)

    def _wydziel(self, miejsca: Miejsca) -> None:
        self.wydzielenia += 1
        if miejsca.korzen not in self.montowania:
            self.montowania.append(miejsca.korzen)

    def _umount(self, punkt: str, leniwie: bool) -> int:
        """Jak `umount`: zdejmuje najwyższe montowanie w tym miejscu."""
        if punkt in self.montowania:
            del self.montowania[len(self.montowania) - 1 - self.montowania[::-1].index(punkt)]
        return 0

    def zatrzymane_sesje(self) -> list[str]:
        return [p[4] for p in self.polecenia_agenta if p[1:3] == ["session", "stop"]]

    def agent(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia_agenta.append(argv)
        polecenie = tuple(argv[1:3])
        if polecenie == ("backup", "list"):
            return 0, KOPIE
        if polecenie == ("point", "list"):
            return 0, PUNKTY
        if polecenie == ("session", "list"):
            return 0, "\n".join([NAGLOWEK_SESJI, *(f"Mount  {typ}  {{{i}}}  {stan}  2026-10-09 20:26  2026-10-09 20:26" for i, (typ, stan) in self.sesje.items()),
                                  f"Total amount: {len(self.sesje)}"]) + "\n"
        if polecenie == ("session", "stop"):
            self.sesje[argv[4]] = (self.sesje[argv[4]][0], "Success")
            return 0, "Session has stopped.\n"
        if polecenie == ("point", "mount"):
            kod, tekst = self.odpowiedz_montowania
            if kod == 0:
                self.sesje[ID_SESJI] = ("Mount", "Running")
                # Agent montuje całe drzewo kopii wprost na osłonie katalogu montażu; `md5` udaje katalog najwyższego poziomu.
                self.montowania.append(self.miejsca.korzen)
                wolumin = self.miejsca.montaz / "md5"
                (wolumin / "etc").mkdir(parents=True, exist_ok=True)
                (wolumin / "etc" / "konfiguracja.conf").write_text("wersja z kopii\n", encoding="utf-8")
                (wolumin / "etc" / "tylko-w-kopii.txt").write_text("dawny plik\n", encoding="utf-8")
                (wolumin / "dane").mkdir(exist_ok=True)
                (wolumin / "dane" / "a.txt").write_text("a\n", encoding="utf-8")
            return kod, tekst
        raise AssertionError(f"niedozwolone polecenie agenta: {argv}")

    def montuj(self, id_punktu: str = ID_PUNKTU) -> dict:
        return backup_points.montuj(self.miejsca, {"id": id_punktu}, self.agent)

    def wykonawca(self):
        return backup_points.wykonawca(properties.wykonawca(explorer.wykonaj, self.kosz), self.ustawienia)

    def wykonaj(self, operacja: str, parametry: dict, zasady=None):
        return self.wykonawca()(operacja, parametry, zasady or self.z_koszem, io.BytesIO(), io.BytesIO())


class TestPolecenAgenta(PodstawaKopiowania):
    def test_polecenia_zmieniajace_sa_odrzucane_zanim_dojdzie_do_uruchomienia(self) -> None:
        zabronione = (["point", "restore", "--id", ID_PUNKTU], ["backup", "restore", "--id", "x"], ["job", "start", "--name", "x"], ["job", "start", "--activeFull"],
                      ["session", "stop", "--id", "x"], ["backup", "delete", "--id", "x"], ["mode", "reset"], ["point", "export", "--id", "x"],
                      ["backup", "mount", "--id", "x"], ["job", "delete", "--name", "x"], ["repository", "delete"], ["config", "import"])
        with mock.patch.object(backup_points.subprocess, "run") as uruchom, mock.patch.object(backup_points.shutil, "which", return_value="/usr/bin/veeamconfig"):
            for argumenty in zabronione:
                with self.subTest(polecenie=" ".join(argumenty)):
                    self.assertEqual(self.kod(backup_points.wywolaj_veeamconfig, ["veeamconfig", *argumenty], 5.0), "polecenie-zabronione")
            self.assertEqual(self.kod(backup_points.wywolaj_veeamconfig, ["rm", "point", "list"], 5.0), "polecenie-zabronione")
            uruchom.assert_not_called()

    def test_zatrzymanie_dozwolone_tylko_dla_trwajacej_sesji_typu_mount(self) -> None:
        lista = "\n".join([NAGLOWEK_SESJI, f"Mount  Mount  {{{ID_SESJI}}}  Running  2026-10-09 20:26  2026-10-09 20:26",
                           f"x-14d_retention  Backup  {{{ID_SESJI_KOPII}}}  Running  2026-10-09 22:00  2026-10-09 22:00"]) + "\n"
        odpowiedzi = {"list": subprocess.CompletedProcess([], 0, lista.encode(), b""), "stop": subprocess.CompletedProcess([], 0, b"Session has stopped.", b"")}
        with mock.patch.object(backup_points.subprocess, "run", side_effect=lambda argv, **_: odpowiedzi[argv[2]]) as uruchom, \
                mock.patch.object(backup_points.shutil, "which", return_value="/usr/bin/veeamconfig"):
            for argumenty in (["session", "stop", "--id", ID_SESJI_KOPII], ["session", "stop", "--id", ID_SESJI_CUDZEJ], ["session", "stop", "--force", "--id", ID_SESJI],
                              ["session", "stop", "--id", "{" + ID_SESJI + "}"], ["session", "stop"]):
                with self.subTest(polecenie=" ".join(argumenty)):
                    self.assertEqual(self.kod(backup_points.wywolaj_veeamconfig, ["veeamconfig", *argumenty], 5.0), "polecenie-zabronione")
            self.assertFalse(any(w.args[0][2] == "stop" for w in uruchom.call_args_list))
            self.assertEqual(backup_points.wywolaj_veeamconfig(["veeamconfig", "session", "stop", "--id", ID_SESJI], 5.0)[0], 0)
            self.assertEqual(uruchom.call_args.args[0], ["/usr/bin/veeamconfig", "session", "stop", "--id", ID_SESJI])

    def test_dozwolone_sa_tylko_lista_kopii_lista_punktow_i_montowanie(self) -> None:
        self.assertEqual(backup_points.POLECENIA_VEEAMCONFIG, {("backup", "list"), ("point", "list"), ("point", "mount"), ("session", "list"), ("session", "info"), ("session", "stop")})
        with mock.patch.object(backup_points.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"ok", b"")) as uruchom, \
                mock.patch.object(backup_points.shutil, "which", return_value="/usr/bin/veeamconfig"):
            for argumenty in (["backup", "list"], ["point", "list", "--backupId", "x"], ["point", "mount", "--id", "x", "--mountDir", "/tmp/m"]):
                self.assertEqual(backup_points.wywolaj_veeamconfig(["veeamconfig", *argumenty], 5.0), (0, "ok"))
            self.assertEqual(uruchom.call_args.args[0], ["/usr/bin/veeamconfig", "point", "mount", "--id", "x", "--mountDir", "/tmp/m"])

    def test_brak_agenta(self) -> None:
        with mock.patch.object(backup_points.shutil, "which", return_value=None):
            self.assertEqual(self.kod(backup_points.wywolaj_veeamconfig, ["veeamconfig", "backup", "list"], 5.0), "brak-agenta")

    def test_modul_nie_zawiera_zadnego_polecenia_zmieniajacego(self) -> None:
        with open(backup_points.__file__, encoding="utf-8") as plik:
            zrodlo = plik.read()
        for slowo in ('"restore"', '"start"', '"delete"', '"reset"', '"export"', '"activeFull"', '"--force"'):
            self.assertNotIn(slowo, zrodlo)
        # `session stop` tylko na sesji montowania (decyzja właściciela z 09.10): biała lista, warunek typu sesji i jedno wywołanie.
        self.assertEqual(zrodlo.count('"session", "stop"'), 3)


class TestTylkoDoOdczytu(PodstawaKopiowania):
    def test_kazde_montowanie_punktu_przemontowane_tylko_do_odczytu_bez_oslony(self) -> None:
        miejsca = Miejsca.z_ustawien(ustawienia_probne(self.katalog))
        k = miejsca.korzen
        przed = [(k, "rw,relatime"), (k, "rw,relatime"), (k + "/boot", "rw,relatime"), (k + "/boot/efi", "rw")]
        po = [(k, "rw,relatime"), (k, "ro,relatime"), (k + "/boot", "ro,relatime"), (k + "/boot/efi", "ro")]
        with mock.patch.object(backup_points, "_montowania_z_opcjami", side_effect=[przed, po]), \
                mock.patch.object(backup_points.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as uruchom:
            backup_points._tylko_do_odczytu(miejsca)
        self.assertEqual([w.args[0] for w in uruchom.call_args_list],
                         [["mount", "-o", "remount,bind,ro", "--", p] for p in (k, k + "/boot", k + "/boot/efi")])
        with mock.patch.object(backup_points, "_montowania_z_opcjami", side_effect=[przed, [*po[:2], (k + "/boot", "rw")]]), \
                mock.patch.object(backup_points.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(self.kod(backup_points._tylko_do_odczytu, miejsca), "blad-montowania")


class TestMontowania(PodstawaPunktow):
    def test_montowanie_zapisuje_rejestr_i_zwraca_stan(self) -> None:
        wynik = self.montuj()
        self.assertEqual(wynik["status"], "zamontowano")
        punkt = wynik["zamontowany"]
        self.assertEqual((punkt["id"], punkt["rodzaj"], punkt["katalog"], punkt["woluminy"]), (ID_PUNKTU, "full", str(self.miejsca.montaz), ["md5"]))
        self.assertGreaterEqual(punkt["odmontowanie_za_s"], BEZCZYNNOSC_S - 5)
        self.assertEqual(self.polecenia_agenta[-1], ["veeamconfig", "point", "mount", "--id", ID_PUNKTU, "--mountDir", str(self.miejsca.montaz)])
        self.assertEqual(oct(self.miejsca.montaz.stat().st_mode & 0o777), "0o700")
        self.assertEqual(oct(self.miejsca.baza.stat().st_mode & 0o777), "0o700")
        self.assertEqual(backup_points.stan(self.miejsca)["zamontowany"]["id"], ID_PUNKTU)

    def test_katalog_montazu_jest_prywatnym_montowaniem_przed_montowaniem_punktu(self) -> None:
        self.montuj()
        self.assertEqual(self.wydzielenia, 1)
        self.assertIn(self.miejsca.korzen, self.montowania)
        self.assertEqual(backup_points._montowania_punktu(self.miejsca), [self.miejsca.korzen])
        self.tylko_do_odczytu.assert_called_once_with(self.miejsca)
        backup_points.odmontuj(self.miejsca)
        self.assertEqual(self.montowania, [])

    def test_samo_wydzielenie_katalogu_bez_punktu_nie_jest_zamontowanym_punktem(self) -> None:
        self.miejsca.montaz.mkdir(parents=True)
        self.montowania.append(self.miejsca.korzen)
        self.assertEqual(backup_points._montowania_punktu(self.miejsca), [])
        self.assertIsNone(backup_points.stan(self.miejsca)["zamontowany"])

    def test_nieudane_wydzielenie_katalogu_przerywa_montowanie_bez_wywolania_agenta(self) -> None:
        with mock.patch.object(backup_points, "_wydziel_katalog_montazu", side_effect=BladPliku("blad-montowania", "Nie udało się przygotować katalogu na kopię.")):
            self.assertEqual(self.kod(self.montuj), "blad-montowania")
        self.assertFalse(any(p[2] == "mount" for p in self.polecenia_agenta))
        self.assertFalse(self.miejsca.rejestr.exists())

    def test_ponowne_montowanie_tego_samego_punktu_niczego_nie_montuje_drugi_raz(self) -> None:
        self.montuj()
        wywolania = len(self.polecenia_agenta)
        self.assertEqual(self.montuj()["status"], "zamontowany")
        self.assertEqual(len(self.polecenia_agenta), wywolania)

    def test_limit_jednego_punktu_na_serwer(self) -> None:
        self.montuj()
        self.assertEqual(self.kod(self.montuj, ID_INNEGO), "inny-punkt-zamontowany")
        self.assertEqual(len(backup_points._montowania_punktu(self.miejsca)), 1)
        self.assertEqual(backup_points.stan(self.miejsca)["zamontowany"]["id"], ID_PUNKTU)
        backup_points.odmontuj(self.miejsca)
        self.assertEqual(self.montuj(ID_INNEGO)["zamontowany"]["id"], ID_INNEGO)
        self.assertEqual(self.montowania.count(self.miejsca.korzen), 2)

    def test_odmontowanie_zdejmuje_montowania_rejestr_i_katalog(self) -> None:
        self.montuj()
        self.assertEqual(backup_points._odczytaj_rejestr(self.miejsca)["sesja"], ID_SESJI)
        self.assertEqual(backup_points.odmontuj(self.miejsca)["status"], "odmontowano")
        self.assertEqual(self.montowania, [])
        self.assertEqual(self.zatrzymane_sesje(), [ID_SESJI])
        self.assertEqual(self.sesje[ID_SESJI], ("Mount", "Success"))
        self.assertFalse(self.miejsca.rejestr.exists())
        self.assertIsNone(backup_points.stan(self.miejsca)["zamontowany"])
        self.assertEqual(backup_points.odmontuj(self.miejsca)["status"], "nie-bylo")

    def test_odmontowanie_usuwa_puste_katalogi_po_montowaniu_ale_nie_niepuste(self) -> None:
        self.montuj()
        (self.miejsca.montaz / "md5" / "pusty").mkdir()
        (self.miejsca.montaz / "inny").mkdir()
        (self.miejsca.montaz / "inny" / "ocalaly.txt").write_text("x", encoding="utf-8")
        backup_points.odmontuj(self.miejsca)
        self.assertTrue((self.miejsca.montaz / "inny" / "ocalaly.txt").exists())
        self.assertFalse((self.miejsca.montaz / "md5" / "pusty").exists())

    def test_rejestr_bez_montowania_w_systemie_uchodzi_za_nieaktualny(self) -> None:
        self.montuj()
        self.montowania.clear()
        self.assertIsNone(backup_points.stan(self.miejsca)["zamontowany"])
        self.assertEqual(self.montuj()["status"], "zamontowano")

    def test_niezgodna_biblioteka_fuse_ma_czytelny_komunikat_i_nie_zostawia_sladow(self) -> None:
        self.odpowiedz_montowania = (255, NIEZGODNOSC_FUSE)
        with self.assertRaises(BladPliku) as kontekst:
            self.montuj()
        self.assertEqual(kontekst.exception.kod, "fuse-niezgodny")
        self.assertIn("3.18", kontekst.exception.komunikat)
        self.assertIn("3.16", kontekst.exception.komunikat)
        self.assertNotIn("Mount.FuseLoopMount", kontekst.exception.komunikat)
        self.assertFalse(self.miejsca.rejestr.exists())
        self.assertFalse(self.miejsca.montaz.exists())
        self.assertEqual(self.zatrzymane_sesje(), [])

    def test_nieudane_ustawienie_tylko_do_odczytu_odmontowuje_i_zamyka_sesje(self) -> None:
        self.tylko_do_odczytu.side_effect = BladPliku("blad-montowania", "Nie udało się ustawić kopii tylko do odczytu.")
        self.assertEqual(self.kod(self.montuj), "blad-montowania")
        self.assertEqual((self.montowania, self.zatrzymane_sesje()), ([], [ID_SESJI]))
        self.assertFalse(self.miejsca.rejestr.exists())

    def test_w_trakcie_montowania_punkt_nie_jest_dostepny(self) -> None:
        def montowanie(argv, czas_s):
            wynik = PodstawaPunktow.agent(self, argv, czas_s)
            if argv[1:3] == ["point", "mount"]:
                self.assertEqual(backup_points._odczytaj_rejestr(self.miejsca)["stan"], "montowanie")
                self.assertIsNone(backup_points._zamontowany(self.miejsca))
            return wynik
        self.assertEqual(backup_points.montuj(self.miejsca, {"id": ID_PUNKTU}, montowanie)["status"], "zamontowano")

    def test_przerwane_montowanie_zamyka_tylko_nowa_sesje_montowania(self) -> None:
        self.sesje[ID_SESJI_CUDZEJ] = ("Mount", "Running")
        with mock.patch.object(backup_points, "_tylko_do_odczytu", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.montuj()
        rejestr = backup_points._odczytaj_rejestr(self.miejsca)
        self.assertEqual((rejestr["stan"], rejestr["sesje_przed"]), ("montowanie", [ID_SESJI_CUDZEJ]))
        rejestr["sesja"] = None
        self.miejsca.rejestr.write_text(json.dumps(rejestr), encoding="utf-8")
        self.assertIsNone(backup_points.stan(self.miejsca)["zamontowany"])
        self.assertEqual(self.kod(self.wykonaj, "lista", {"sciezka": str(self.miejsca.montaz / "md5")}), "punkt-niezamontowany")
        self.assertTrue(backup_points.sprzatnij(self.miejsca)["odmontowano"])
        self.assertEqual((self.zatrzymane_sesje(), self.sesje[ID_SESJI_CUDZEJ][1], self.montowania), ([ID_SESJI], "Running", []))

    def test_nieudane_zamkniecie_sesji_zostawia_rejestr_do_ponowienia(self) -> None:
        self.montuj()
        agent = self.agent
        with mock.patch.object(backup_points, "wywolaj_veeamconfig", side_effect=lambda argv, czas_s: (1, "Failed to stop\n") if argv[2] == "stop" else agent(argv, czas_s)):
            self.assertEqual(self.kod(backup_points.odmontuj, self.miejsca), "odmontowanie-nieudane")
        self.assertTrue(self.miejsca.rejestr.exists())
        self.assertEqual(self.montowania, [])
        backup_points.sprzatnij(self.miejsca)
        self.assertEqual((self.zatrzymane_sesje(), self.miejsca.rejestr.exists()), ([ID_SESJI], False))

    def test_inny_blad_montowania_pokazuje_pierwszy_wiersz_komunikatu_agenta(self) -> None:
        self.odpowiedz_montowania = (255, "Failed to connect to repository\nDalsze szczegóły\n")
        with self.assertRaises(BladPliku) as kontekst:
            self.montuj()
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("blad-montowania", "Agent Veeam nie zamontował punktu: Failed to connect to repository"))

    def test_agent_bez_bledu_ale_bez_montowania_to_blad(self) -> None:
        with mock.patch.object(self, "agent", side_effect=lambda argv, czas_s: (0, "") if argv[2] == "mount" else PodstawaPunktow.agent(self, argv, czas_s)):
            self.assertEqual(self.kod(backup_points.montuj, self.miejsca, {"id": ID_PUNKTU}, self.agent), "blad-montowania")

    def test_nieznany_i_uszkodzony_punkt_oraz_zly_identyfikator(self) -> None:
        self.assertEqual(self.kod(self.montuj, "12345678-9679-4a79-938e-2e8b3bc149fc"), "nie-ma-punktu")
        self.assertEqual(self.kod(self.montuj, ID_USZKODZONEGO), "punkt-uszkodzony")
        for zly in ("../../etc", "x; rm -rf /", "", 5):
            with self.subTest(id=zly):
                self.assertEqual(self.kod(backup_points.montuj, self.miejsca, {"id": zly}, self.agent), "dane-niepoprawne")
        self.assertFalse(any(p[2] == "mount" for p in self.polecenia_agenta))

    def test_montowanie_w_trakcie_innej_operacji_jest_odmowa(self) -> None:
        self.montuj()
        with backup_points._zamek(self.miejsca, wylaczny=False):
            self.assertEqual(self.kod(backup_points.odmontuj, self.miejsca), "punkt-zajety")
        self.assertEqual(len(backup_points._montowania_punktu(self.miejsca)), 1)

    def test_osierocone_montowanie_bez_rejestru_jest_zdejmowane_przed_nowym(self) -> None:
        self.miejsca.montaz.mkdir(parents=True)
        self.montowania.append(str(self.miejsca.montaz / "stary"))
        self.montuj()
        self.assertNotIn(str(self.miejsca.montaz / "stary"), self.montowania)


class TestSprzatania(PodstawaPunktow):
    def test_punkt_bez_czynnosci_jest_odmontowywany_po_limicie(self) -> None:
        self.montuj()
        teraz = time.time()
        self.assertFalse(backup_points.sprzatnij(self.miejsca, teraz + BEZCZYNNOSC_S - 60)["odmontowano"])
        self.assertEqual(len(backup_points._montowania_punktu(self.miejsca)), 1)
        wynik = backup_points.sprzatnij(self.miejsca, teraz + BEZCZYNNOSC_S + 60)
        self.assertEqual((wynik["odmontowano"], wynik["punkt"], wynik["powod"]), (True, ID_PUNKTU, "bezczynnosc"))
        self.assertEqual(self.montowania, [])
        self.assertFalse(self.miejsca.rejestr.exists())

    def test_czynnosc_w_punkcie_odsuwa_odmontowanie(self) -> None:
        self.montuj()
        stare = time.time() - BEZCZYNNOSC_S - 100
        os.utime(self.miejsca.aktywnosc, (stare, stare))
        rejestr = backup_points._odczytaj_rejestr(self.miejsca)
        rejestr["zamontowano"] = stare
        self.miejsca.rejestr.write_text(json.dumps(rejestr), encoding="utf-8")
        self.wykonaj("lista", {"sciezka": str(self.miejsca.montaz / "md5")})
        self.assertFalse(backup_points.sprzatnij(self.miejsca)["odmontowano"])
        self.assertEqual(len(backup_points._montowania_punktu(self.miejsca)), 1)

    def test_trwajaca_operacja_wstrzymuje_sprzatanie(self) -> None:
        self.montuj()
        with backup_points._zamek(self.miejsca, wylaczny=False):
            wynik = backup_points.sprzatnij(self.miejsca, time.time() + 10 * BEZCZYNNOSC_S)
        self.assertEqual((wynik["odmontowano"], wynik["zajety"]), (False, True))
        self.assertEqual(len(backup_points._montowania_punktu(self.miejsca)), 1)

    def test_osierocone_montowanie_i_rejestr_bez_montowania_sa_sprzatane(self) -> None:
        self.montuj()
        self.montowania.clear()
        self.assertFalse(backup_points.sprzatnij(self.miejsca)["odmontowano"])
        self.assertFalse(self.miejsca.rejestr.exists())
        self.miejsca.montaz.mkdir(parents=True, exist_ok=True)
        self.montowania.append(str(self.miejsca.montaz / "stary"))
        self.assertTrue(backup_points.sprzatnij(self.miejsca)["odmontowano"])
        self.assertEqual(self.montowania, [])

    def test_sama_oslona_katalogu_bez_rejestru_jest_zdejmowana(self) -> None:
        self.miejsca.montaz.mkdir(parents=True, exist_ok=True)
        self.montowania.append(self.miejsca.korzen)
        self.assertFalse(backup_points.sprzatnij(self.miejsca)["odmontowano"])
        self.assertEqual(self.montowania, [])

    def test_bez_katalogu_danych_nic_do_zrobienia(self) -> None:
        self.assertEqual(backup_points.sprzatnij(self.miejsca), {"odmontowano": False})
        self.assertFalse(backup_points.wymaga_sprzatania(self.ustawienia))
        self.montuj()
        self.assertTrue(backup_points.wymaga_sprzatania(self.ustawienia))


class TestOchronyPunktu(PodstawaPunktow):
    def setUp(self) -> None:
        super().setUp()
        self.montuj()
        self.wolumin = str(self.miejsca.montaz / "md5")

    def test_przegladanie_dziala_i_oznacza_wynik_jako_kopie(self) -> None:
        wynik = self.wykonaj("lista", {"sciezka": self.wolumin + "/etc"})
        self.assertEqual(sorted(w["nazwa"] for w in wynik["wpisy"]), ["konfiguracja.conf", "tylko-w-kopii.txt"])
        self.assertEqual((wynik["kopia"]["id"], wynik["kopia"]["rodzaj"]), (ID_PUNKTU, "full"))
        tresc = self.wykonaj("tekst", {"sciezka": self.wolumin + "/etc/konfiguracja.conf"})
        self.assertEqual((tresc["tresc"], tresc["kopia"]["id"]), ("wersja z kopii\n", ID_PUNKTU))
        opis = self.wykonaj("wlasciwosci-odczyt", {"sciezka": self.wolumin + "/etc/konfiguracja.conf"})
        self.assertEqual(opis["kopia"]["id"], ID_PUNKTU)

    def test_komunikat_odmowy_ma_czytelna_date_kopii(self) -> None:
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("usun", {"sciezka": self.wolumin + "/etc/konfiguracja.conf"})
        self.assertRegex(kontekst.exception.komunikat, r"^To kopia z \d\d\.\d\d\.\d{4} \d\d:\d\d UTC, tylko do odczytu\.")

    def test_zmiany_w_punkcie_sa_odrzucane(self) -> None:
        plik = self.wolumin + "/etc/konfiguracja.conf"
        proby = {
            "zapisz": {"sciezka": plik}, "katalog": {"sciezka": self.wolumin + "/nowy"}, "nazwa": {"sciezka": plik, "nowa": "inna"},
            "usun": {"sciezka": plik}, "wyslij": {"katalog": self.wolumin + "/etc", "nazwa": "x", "rozmiar": 0},
            "przenies": {"sciezka": plik, "katalog": self.k + "/cel"}, "uprawnienia-ustaw": {"sciezka": plik},
            "kosz-przywroc": {"sciezka": plik}, "nieznana": {"sciezka": plik},
        }
        for operacja, parametry in proby.items():
            with self.subTest(operacja=operacja):
                self.assertEqual(self.kod(self.wykonaj, operacja, parametry), "kopia-tylko-odczyt")
        with open(plik, encoding="utf-8") as odczyt:
            self.assertEqual(odczyt.read(), "wersja z kopii\n")
        self.assertEqual(sorted(os.listdir(self.wolumin + "/etc")), ["konfiguracja.conf", "tylko-w-kopii.txt"])

    def test_kopiowanie_do_punktu_jest_odrzucone_a_z_punktu_dziala(self) -> None:
        plik = self.wolumin + "/etc/konfiguracja.conf"
        self.assertEqual(self.kod(self.wykonaj, "kopiuj", {"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.wolumin + "/etc"}), "kopia-tylko-odczyt")
        self.assertEqual(self.kod(self.wykonaj, "spakuj", {"sciezka": plik, "katalog": self.wolumin + "/etc", "nazwa": "x.zip"}), "kopia-tylko-odczyt")
        wynik = self.wykonaj("kopiuj", {"sciezka": plik, "katalog": self.k + "/cel"})
        self.assertEqual(wynik["status"], "skopiowano")
        self.assertEqual((self.cel / "konfiguracja.conf").read_text(encoding="utf-8"), "wersja z kopii\n")

    def test_dowiazanie_prowadzace_poza_punkt_nie_jest_otwierane(self) -> None:
        (self.katalog / "zywy.txt").write_text("żywy plik serwera\n", encoding="utf-8")
        os.symlink(self.k + "/zywy.txt", self.wolumin + "/etc/wyjscie")
        os.symlink(self.k + "/zrodlo", self.wolumin + "/etc/katalog-wyjscia")
        self.assertEqual(self.kod(self.wykonaj, "tekst", {"sciezka": self.wolumin + "/etc/wyjscie"}), "poza-punktem")
        self.assertEqual(self.kod(self.wykonaj, "lista", {"sciezka": self.wolumin + "/etc/katalog-wyjscia"}), "poza-punktem")
        self.assertEqual(self.kod(self.wykonaj, "tekst", {"sciezka": self.wolumin + "/etc/katalog-wyjscia/plik.txt"}), "poza-punktem")
        self.assertEqual(self.wykonaj("wlasciwosci-odczyt", {"sciezka": self.wolumin + "/etc/wyjscie"})["kopia"]["id"], ID_PUNKTU)
        wynik = self.wykonaj("kopiuj", {"sciezka": self.wolumin + "/etc/wyjscie", "katalog": self.k + "/cel"})
        self.assertTrue(os.path.islink(self.cel / "wyjscie"))
        self.assertEqual(wynik["status"], "skopiowano")

    def test_zmiana_przez_dowiazanie_spoza_punktu_jest_odrzucona(self) -> None:
        os.symlink(self.wolumin, self.katalog / "skrot-do-kopii")
        plik = self.k + "/skrot-do-kopii/etc/konfiguracja.conf"
        self.assertEqual(self.kod(self.wykonaj, "usun", {"sciezka": plik}), "kopia-tylko-odczyt")
        self.assertEqual(self.kod(self.wykonaj, "zapisz", {"sciezka": plik}), "kopia-tylko-odczyt")
        self.assertEqual(self.kod(self.wykonaj, "kopiuj", {"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/skrot-do-kopii/etc"}), "kopia-tylko-odczyt")
        self.assertEqual(sorted(os.listdir(self.wolumin + "/etc")), ["konfiguracja.conf", "tylko-w-kopii.txt"])

    def test_po_odmontowaniu_sciezki_w_punkcie_sa_odrzucane(self) -> None:
        backup_points.odmontuj(self.miejsca)
        self.assertEqual(self.kod(self.wykonaj, "lista", {"sciezka": self.wolumin}), "punkt-niezamontowany")

    def test_sciezki_poza_punktem_przechodza_bez_zmian(self) -> None:
        wynik = self.wykonaj("lista", {"sciezka": self.k + "/zrodlo"})
        self.assertNotIn("kopia", wynik)
        self.wykonaj("katalog", {"sciezka": self.k + "/nowy-katalog"})
        self.assertTrue((self.katalog / "nowy-katalog").is_dir())

    def test_czynnosc_w_punkcie_odnawia_czas_bezczynnosci(self) -> None:
        stare = time.time() - 600
        os.utime(self.miejsca.aktywnosc, (stare, stare))
        self.wykonaj("lista", {"sciezka": self.wolumin})
        self.assertGreater(self.miejsca.aktywnosc.stat().st_mtime, stare + 500)

    def test_rodzic_punktu_i_rejestr_nie_sa_dostepne_przez_dowiazanie_w_punkcie(self) -> None:
        os.symlink(str(self.miejsca.baza), self.wolumin + "/baza")
        self.assertEqual(self.kod(self.wykonaj, "lista", {"sciezka": self.wolumin + "/baza"}), "poza-punktem")


class TestPrzywracania(PodstawaPunktow):
    def setUp(self) -> None:
        super().setUp()
        self.montuj()
        self.wolumin = self.miejsca.montaz / "md5"
        self.zrodlo_pliku = str(self.wolumin / "etc" / "konfiguracja.conf")
        self.docelowy = self.katalog / "docelowy"
        self.docelowy.mkdir()

    def przywroc(self, **parametry):
        return self.wykonaj("punkt-przywroc", {"sciezka": self.zrodlo_pliku, "katalog": str(self.docelowy), **parametry})

    def podglad(self, **parametry):
        return self.wykonaj("punkt-przywroc-podglad", {"sciezka": self.zrodlo_pliku, "katalog": str(self.docelowy), **parametry})

    def test_podglad_opisuje_zrodlo_cel_i_los_obecnej_wersji(self) -> None:
        plan = self.podglad()
        self.assertEqual((plan["zrodlo"]["typ"], plan["zrodlo"]["rozmiar"], plan["nazwa"]), ("plik", len("wersja z kopii\n"), "konfiguracja.conf"))
        self.assertEqual(plan["punkt"]["id"], ID_PUNKTU)
        self.assertIsNone(plan["cel"]["typ"])
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        plan = self.podglad()
        self.assertEqual((plan["cel"]["typ"], plan["cel"]["rozmiar"], plan["do_kosza"], plan["wpis_krytyczny"], plan["krytyczny"]), ("plik", 7, True, False, None))

    def test_podglad_bez_kosza_mowi_ze_obecna_wersja_nie_trafi_do_kosza(self) -> None:
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        self.assertFalse(self.wykonaj("punkt-przywroc-podglad", {"sciezka": self.zrodlo_pliku, "katalog": str(self.docelowy)}, self.bez_kosza)["do_kosza"])

    def test_przywrocenie_do_wolnego_miejsca(self) -> None:
        wynik = self.przywroc()
        self.assertEqual((wynik["status"], wynik["cel"], wynik["punkt"]["id"]), ("przywrocono", str(self.docelowy / "konfiguracja.conf"), ID_PUNKTU))
        self.assertEqual((self.docelowy / "konfiguracja.conf").read_text(encoding="utf-8"), "wersja z kopii\n")
        self.assertEqual(self.tymczasowe(), [])

    def test_konflikt_bez_decyzji_pyta_i_niczego_nie_zmienia(self) -> None:
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        wynik = self.przywroc()
        self.assertEqual(wynik["status"], "konflikt")
        self.assertEqual((self.docelowy / "konfiguracja.conf").read_text(encoding="utf-8"), "obecna\n")

    def test_zastapienie_wysyla_obecna_wersje_do_kosza(self) -> None:
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        wynik = self.przywroc(konflikt="zamien")
        self.assertEqual((wynik["status"], wynik["zastapiono"]), ("przywrocono", True))
        self.assertEqual((self.docelowy / "konfiguracja.conf").read_text(encoding="utf-8"), "wersja z kopii\n")
        w_koszu = [p for p in self.kosz.iterdir()]
        self.assertEqual(len(w_koszu), 1)
        self.assertEqual(w_koszu[0].read_text(encoding="utf-8"), "obecna\n")

    def test_zastapienie_bez_kosza_jest_odmowa_i_niczego_nie_zmienia(self) -> None:
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": self.zrodlo_pliku, "katalog": str(self.docelowy), "konflikt": "zamien"}, self.bez_kosza), "bez-kosza")
        self.assertEqual((self.docelowy / "konfiguracja.conf").read_text(encoding="utf-8"), "obecna\n")

    def test_nowa_nazwa_zostawia_obecna_wersje(self) -> None:
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        wynik = self.przywroc(konflikt="nowa-nazwa")
        self.assertRegex(wynik["cel"], r"/docelowy/konfiguracja \(kopia .*\)\.conf$")
        self.assertEqual((self.docelowy / "konfiguracja.conf").read_text(encoding="utf-8"), "obecna\n")
        self.assertEqual(len(list(self.kosz.iterdir())), 0)

    def test_zastapienie_krytycznego_katalogu_nie_jest_odmowa_a_podglad_go_oznacza(self) -> None:
        katalog = self.wolumin / "dane"
        (self.docelowy / "dane").mkdir()
        (self.docelowy / "dane" / "stary.txt").write_text("stary", encoding="utf-8")
        parametry = {"sciezka": str(katalog), "katalog": str(self.docelowy), "konflikt": "zamien"}
        with mock.patch.object(explorer, "sciezka_krytyczna", return_value=True):
            self.assertTrue(self.wykonaj("punkt-przywroc-podglad", parametry)["wpis_krytyczny"])
            wynik = self.wykonaj("punkt-przywroc", parametry)
        self.assertEqual((wynik["status"], wynik["zastapiono"]), ("przywrocono", True))
        self.assertEqual(len(list(self.kosz.iterdir())), 1)

    def test_podglad_oznacza_katalogi_najwyzszego_poziomu_jako_krytyczne(self) -> None:
        plan = self.wykonaj("punkt-przywroc-podglad", {"sciezka": str(self.wolumin / "dane"), "katalog": "/"})
        self.assertEqual(plan["katalog"], "/")
        plan = self.wykonaj("punkt-przywroc-podglad", {"sciezka": str(self.wolumin / "dane"), "katalog": "/usr", "nazwa": "bin"})
        self.assertTrue(plan["wpis_krytyczny"])

    def test_plik_krytyczny_tylko_ostrzega(self) -> None:
        # Podgląd opisuje skutek (`krytyczny`), a przywrócenie rusza po zatwierdzeniu przyciskiem, bez dodatkowego parametru potwierdzenia.
        with mock.patch.object(explorer, "rodzaj_pliku_krytycznego", return_value="fstab"):
            self.assertEqual(self.podglad()["krytyczny"], "fstab")
            self.assertEqual(self.przywroc()["status"], "przywrocono")
            self.assertTrue((self.docelowy / "konfiguracja.conf").exists())

    def test_plik_krytyczny_pod_nowa_nazwa_tez_tylko_ostrzega(self) -> None:
        (self.docelowy / "konfiguracja.conf").write_text("obecna\n", encoding="utf-8")
        with mock.patch.object(explorer, "rodzaj_pliku_krytycznego", return_value="sshd"):
            self.assertEqual(self.przywroc(konflikt="nowa-nazwa")["status"], "przywrocono")
            self.assertEqual(len(os.listdir(self.docelowy)), 2)

    def test_katalog_z_plikiem_krytycznym_tylko_ostrzega(self) -> None:
        for cel, rodzaj in (("/etc/ssh/sshd_config.d", "sshd"), ("/etc/systemd/system", "systemd"), ("/etc", "sudoers"), ("/etc/caddy", "caddy")):
            with self.subTest(cel=cel):
                self.assertEqual(backup_points.rodzaj_krytyczny(cel, katalog=True), rodzaj)
        self.assertIsNone(backup_points.rodzaj_krytyczny("/etc/ssh/sshd_config.d", katalog=False))
        self.assertIsNone(backup_points.rodzaj_krytyczny("/var/www", katalog=True))
        with mock.patch.object(backup_points, "rodzaj_krytyczny", side_effect=lambda cel, katalog: "systemd" if katalog else None):
            parametry = {"sciezka": str(self.wolumin / "etc"), "katalog": str(self.docelowy)}
            self.assertEqual(self.wykonaj("punkt-przywroc-podglad", parametry)["krytyczny"], "systemd")
            self.assertEqual(self.wykonaj("punkt-przywroc", parametry)["status"], "przywrocono")
            self.assertTrue((self.docelowy / "etc").exists())

    def test_katalog_przywracany_w_calosci(self) -> None:
        wynik = self.wykonaj("punkt-przywroc", {"sciezka": str(self.wolumin / "etc"), "katalog": str(self.docelowy)})
        self.assertEqual(wynik["status"], "przywrocono")
        self.assertEqual(sorted(os.listdir(self.docelowy / "etc")), ["konfiguracja.conf", "tylko-w-kopii.txt"])

    def test_bity_suid_nie_sa_przywracane_a_podglad_o_tym_uprzedza(self) -> None:
        plik = self.wolumin / "dane" / "program"
        plik.write_text("#!/bin/sh\n", encoding="utf-8")
        os.chmod(plik, 0o4755)
        plan = self.wykonaj("punkt-przywroc-podglad", {"sciezka": str(plik), "katalog": str(self.docelowy)})
        self.assertIn("Bity SUID i SGID tego pliku nie zostaną przywrócone.", plan["uwagi"])
        self.wykonaj("punkt-przywroc", {"sciezka": str(plik), "katalog": str(self.docelowy)})
        self.assertEqual(oct((self.docelowy / "program").stat().st_mode & 0o7777), "0o755")

    def test_nie_ma_katalogu_docelowego_ani_celu(self) -> None:
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": self.zrodlo_pliku, "katalog": str(self.docelowy / "brak")}), "nie-ma")
        with mock.patch.object(backup_points, "zywa_sciezka", return_value=None):
            self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": self.zrodlo_pliku}), "brak-celu")

    def test_cel_w_punkcie_i_zrodlo_poza_punktem_sa_odrzucane(self) -> None:
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": self.zrodlo_pliku, "katalog": str(self.wolumin / "dane")}), "kopia-tylko-odczyt")
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": self.k + "/zrodlo/plik.txt", "katalog": str(self.docelowy)}), "poza-punktem")
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc-podglad", {"sciezka": "/etc/passwd", "katalog": str(self.docelowy)}), "poza-punktem")

    def test_cel_przez_dowiazanie_do_punktu_jest_odrzucony(self) -> None:
        os.symlink(str(self.wolumin / "dane"), self.katalog / "alias-punktu")
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": self.zrodlo_pliku, "katalog": str(self.katalog / "alias-punktu")}), "kopia-tylko-odczyt")
        self.assertEqual(sorted(os.listdir(self.wolumin / "dane")), ["a.txt"])

    def test_calego_woluminu_i_korzenia_nie_da_sie_przywrocic(self) -> None:
        self.montowania.append(str(self.wolumin / "dane"))
        for sciezka in (str(self.wolumin), str(self.miejsca.montaz), str(self.wolumin / "dane")):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": sciezka, "katalog": str(self.docelowy)}), "caly-wolumin")

    def test_zrodlo_przez_dowiazanie_poza_punkt_jest_odrzucone(self) -> None:
        os.symlink(self.k + "/zrodlo", self.wolumin / "dane" / "wyjscie")
        self.assertEqual(self.kod(self.wykonaj, "punkt-przywroc", {"sciezka": str(self.wolumin / "dane" / "wyjscie" / "plik.txt"), "katalog": str(self.docelowy)}), "poza-punktem")

    def test_nazwa_celu_nie_moze_zawierac_ukosnika(self) -> None:
        self.assertEqual(self.kod(self.przywroc, nazwa="../ucieczka"), "nazwa-niepoprawna")

    def test_po_odmontowaniu_przywracanie_jest_odmowa(self) -> None:
        backup_points.odmontuj(self.miejsca)
        self.assertEqual(self.kod(self.przywroc), "punkt-niezamontowany")

    def test_w_trakcie_przywracania_punkt_nie_da_sie_odmontowac(self) -> None:
        def odmontuj_w_trakcie(*argumenty, **nazwane):
            self.assertEqual(self.kod(backup_points.odmontuj, self.miejsca), "punkt-zajety")
            return {"status": "skopiowano", "sciezka": self.zrodlo_pliku, "cel": str(self.docelowy / "konfiguracja.conf")}
        with mock.patch.object(backup_points.kopiowanie, "kopiuj", side_effect=odmontuj_w_trakcie):
            self.assertEqual(self.przywroc()["status"], "przywrocono")
        self.assertEqual(len(backup_points._montowania_punktu(self.miejsca)), 1)

    def test_zywa_sciezka_to_ta_sama_sciezka_bezwzgledna_z_dluzsza_nazwa_dysku(self) -> None:
        mountinfo = (
            "22 1 9:3 / / rw,relatime shared:2 - ext4 /dev/md3 rw\n"
            "20 22 9:5 / /danaco rw,relatime shared:1 - ext4 /dev/md5 rw\n"
            "21 22 9:5 / /danaco-nexus rw,relatime shared:1 - ext4 /dev/md5 rw\n"
            "23 20 9:5 /danaco-mail/server /danaco/poczta rw,relatime shared:1 - ext4 /dev/md5 rw\n"
            "24 21 7:1 / /danaco-nexus/danaco-vm rw,relatime shared:1 - ext4 /dev/loop1 rw\n"
            "30 1 7:5 / " + self.miejsca.korzen + " ro - ext4 /dev/loop5 rw\n"
            "31 30 7:6 / " + self.miejsca.korzen + "/danaco ro - ext4 /dev/loop6 rw\n"
        )
        k = self.miejsca.korzen
        with mock.patch("builtins.open", mock.mock_open(read_data=mountinfo)):
            for w_kopii, zywa in (("etc/hostname", "/etc/hostname"), ("danaco/danaco-projects/a.txt", "/danaco-nexus/danaco-projects/a.txt"),
                                  ("danaco/poczta/x", "/danaco/poczta/x"), ("danaco/danaco-vm/obraz", "/danaco/danaco-vm/obraz")):
                with self.subTest(w_kopii=w_kopii):
                    self.assertEqual(backup_points.zywa_sciezka(self.miejsca, k + "/" + w_kopii), zywa)
            self.assertIsNone(backup_points.zywa_sciezka(self.miejsca, k))

    def test_domyslny_cel_to_dawne_miejsce_pliku(self) -> None:
        with mock.patch.object(backup_points, "zywa_sciezka", return_value=str(self.docelowy / "konfiguracja.conf")):
            plan = self.wykonaj("punkt-przywroc-podglad", {"sciezka": self.zrodlo_pliku})
            self.assertEqual((plan["proponowany_katalog"], plan["katalog"]), (str(self.docelowy), str(self.docelowy)))
            self.assertEqual(self.wykonaj("punkt-przywroc", {"sciezka": self.zrodlo_pliku})["cel"], str(self.docelowy / "konfiguracja.conf"))


class TestPorownania(PodstawaPunktow):
    def setUp(self) -> None:
        super().setUp()
        self.montuj()
        self.zrodlo_pliku = str(self.miejsca.montaz / "md5" / "etc" / "konfiguracja.conf")
        self.obecny = self.katalog / "obecny.conf"

    def porownaj(self, **parametry):
        return self.wykonaj("punkt-porownaj", {"sciezka": self.zrodlo_pliku, "cel": str(self.obecny), **parametry})

    def test_roznica_pokazuje_zmiany_od_wersji_z_kopii(self) -> None:
        self.obecny.write_text("wersja zmieniona\n", encoding="utf-8")
        wynik = self.porownaj()
        self.assertEqual((wynik["rozni_sie"], wynik["cel_istnieje"], wynik["dodano"], wynik["usunieto"]), (True, True, 1, 1))
        self.assertIn("-wersja z kopii", wynik["roznica"])
        self.assertIn("+wersja zmieniona", wynik["roznica"])
        self.assertIn("kopia z ", wynik["roznica"].splitlines()[0])

    def test_takie_same_wersje(self) -> None:
        self.obecny.write_text("wersja z kopii\n", encoding="utf-8")
        wynik = self.porownaj()
        self.assertEqual((wynik["rozni_sie"], wynik["roznica"], wynik["dodano"]), (False, "", 0))

    def test_obecnego_pliku_nie_ma(self) -> None:
        wynik = self.porownaj()
        self.assertEqual((wynik["cel_istnieje"], wynik["rozni_sie"]), (False, True))

    def test_binarny_i_katalog_oraz_obecna_wersja_w_punkcie(self) -> None:
        (self.miejsca.montaz / "md5" / "dane" / "plik.bin").write_bytes(b"\x00\x01\x02")
        self.assertEqual(self.kod(self.wykonaj, "punkt-porownaj", {"sciezka": str(self.miejsca.montaz / "md5" / "dane" / "plik.bin"), "cel": str(self.obecny)}), "plik-binarny")
        self.assertEqual(self.kod(self.wykonaj, "punkt-porownaj", {"sciezka": str(self.miejsca.montaz / "md5" / "dane"), "cel": str(self.obecny)}), "nie-plik")
        self.assertEqual(self.kod(self.porownaj, cel=str(self.miejsca.montaz / "md5" / "etc" / "tylko-w-kopii.txt")), "poza-punktem")

    def test_dlugie_roznice_sa_obcinane(self) -> None:
        self.obecny.write_text("".join(f"linia {i}\n" for i in range(backup_points.MAKS_LINII_ROZNICY + 50)), encoding="utf-8")
        wynik = self.porownaj()
        self.assertTrue(wynik["obcieto"])
        self.assertEqual(len(wynik["roznica"].splitlines()), backup_points.MAKS_LINII_ROZNICY)


class TestStanuBezMontowania(PodstawaPunktow):
    def test_stan_bez_katalogu_danych_nie_tworzy_niczego(self) -> None:
        self.assertEqual(backup_points.stan(self.miejsca), {"zamontowany": None, "bezczynnosc_s": BEZCZYNNOSC_S, "katalog": str(self.miejsca.montaz)})
        self.assertFalse(self.miejsca.baza.exists())

    def test_operacje_punktu_sa_wyliczone_w_parserze_polecen(self) -> None:
        from danaco_diagnostic.__main__ import zbuduj_parser
        parser = zbuduj_parser()
        for operacja in backup_points.OPERACJE:
            self.assertEqual(parser.parse_args(["pliki", operacja, "-"]).operacja, operacja)

    def test_odczyty_sa_ponawiane_po_zerwanym_polaczeniu_a_zmiany_nie(self) -> None:
        from danaco_diagnostic.server_files import OPERACJE_DO_ODCZYTU, OPERACJE_Z_LIMITEM_JEDNOSTKI
        self.assertTrue({"punkt-stan", "punkt-przywroc-podglad", "punkt-porownaj"} <= OPERACJE_DO_ODCZYTU)
        self.assertFalse({"punkt-montuj", "punkt-odmontuj", "punkt-przywroc", "punkt-sprzatnij"} & OPERACJE_DO_ODCZYTU)
        self.assertTrue({"punkt-montuj", "punkt-przywroc"} <= OPERACJE_Z_LIMITEM_JEDNOSTKI)

    def test_agent_bez_listy_punktow(self) -> None:
        with mock.patch.object(backups, "punkty_przywracania", return_value=None):
            self.assertEqual(self.kod(backup_points.montuj, self.miejsca, {"id": ID_PUNKTU}, self.agent), "agent-niedostepny")


class TestPetliUslugi(PodstawaPunktow):
    def usluga(self):
        from types import SimpleNamespace
        from danaco_diagnostic.service import Usluga
        usluga = SimpleNamespace(ustawienia=self.ustawienia, pliki=mock.Mock())
        usluga._zapisz_odmontowanie = lambda *argumenty: Usluga._zapisz_odmontowanie(usluga, *argumenty)
        return usluga

    def test_bez_sladu_montowania_usluga_nie_uruchamia_niczego(self) -> None:
        from danaco_diagnostic.service import Usluga
        usluga = self.usluga()
        Usluga._sprzatnij_punkty_kopii(usluga)
        usluga.pliki.json.assert_not_called()

    def test_blad_jednego_przebiegu_nie_zatrzymuje_petli(self) -> None:
        from danaco_diagnostic.service import Usluga
        usluga = self.usluga()
        usluga._zatrzymaj = mock.Mock()
        usluga._zatrzymaj.is_set.side_effect = [False, True]
        usluga._sprzatnij_punkty_kopii = mock.Mock(side_effect=OSError("brak dostępu"))
        with mock.patch("danaco_diagnostic.service.dziennik") as dziennik:
            Usluga._petla_punktow_kopii(usluga)
        dziennik.blad_zrodla.assert_called_once()
        usluga._zatrzymaj.wait.assert_called_once_with(60)

    def test_ze_sladem_usluga_zleca_sprzatanie_na_swoim_serwerze_i_zapisuje_odmontowanie(self) -> None:
        from danaco_diagnostic.service import Usluga
        self.montuj()
        usluga = self.usluga()
        usluga.pliki.json.return_value = {"odmontowano": False}
        with mock.patch("danaco_diagnostic.service.dziennik") as dziennik:
            Usluga._sprzatnij_punkty_kopii(usluga)
            usluga.pliki.json.assert_called_once_with("danaco-nexus", "punkt-sprzatnij", {})
            dziennik.akcja.assert_not_called()
            usluga.pliki.json.return_value = {"odmontowano": True, "punkt": ID_PUNKTU, "utworzono": "2026-10-08T22:03:00Z", "powod": "bezczynnosc"}
            Usluga._sprzatnij_punkty_kopii(usluga)
        argumenty = dziennik.akcja.call_args
        self.assertEqual((argumenty.args[0], argumenty.kwargs["akcja"], argumenty.kwargs["zrodlo"], argumenty.kwargs["wynik"]), ("info", "kopie-punkt-odmontuj", "automat", "ok"))
        self.assertEqual(argumenty.kwargs["cel"]["powod"], "bezczynnosc")

    def test_zatrzymanie_uslugi_odmontowuje_punkt(self) -> None:
        from danaco_diagnostic.service import Usluga
        usluga = self.usluga()
        Usluga._odmontuj_punkt_kopii(usluga)
        usluga.pliki.json.assert_not_called()
        self.montuj()
        usluga.pliki.json.return_value = {"status": "odmontowano", "punkt": ID_PUNKTU, "utworzono": "2026-10-08T22:03:00Z"}
        with mock.patch("danaco_diagnostic.service.dziennik") as dziennik:
            Usluga._odmontuj_punkt_kopii(usluga)
        self.assertEqual(usluga.pliki.json.call_args.args, ("danaco-nexus", "punkt-odmontuj", {}))
        self.assertEqual(dziennik.akcja.call_args.kwargs["cel"]["powod"], "zatrzymanie-uslugi")
        usluga.pliki.json.side_effect = OSError("brak systemd")
        with mock.patch("danaco_diagnostic.service.dziennik") as dziennik:
            Usluga._odmontuj_punkt_kopii(usluga)
        dziennik.blad_zrodla.assert_called_once()
