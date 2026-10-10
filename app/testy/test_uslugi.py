import json
import unittest

from danaco_diagnostic import uslugi
from danaco_diagnostic.kontekst import BladPolecenia

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne


def jednostka(id_: str, aktywny: str, pod: str, **pola: str) -> dict[str, str]:
    wartosci = {
        "Id": id_, "Description": f"Opis {id_}", "LoadState": "loaded", "ActiveState": aktywny, "SubState": pod,
        "ActiveEnterTimestamp": "", "InactiveEnterTimestamp": "", "MainPID": "0", "NRestarts": "0", "Type": "simple",
        "UnitFileState": "enabled", "Result": "success", "TriggeredBy": "", "ConditionResult": "yes",
    }
    wartosci.update(pola)
    return wartosci


JEDNOSTKI = [
    jednostka("danaco-api.service", "active", "running", MainPID="100", NRestarts="2", ActiveEnterTimestamp="@1790000000", Type="notify"),
    jednostka("danaco-job.service", "failed", "failed", Result="exit-code", Type="oneshot", TriggeredBy="danaco-job.timer", InactiveEnterTimestamp="@1790001000", UnitFileState="static"),
    jednostka("danaco-stoi.service", "inactive", "dead", InactiveEnterTimestamp="@1790002000"),
    jednostka("danaco-z-timera.service", "inactive", "dead", TriggeredBy="x.timer"),
    jednostka("danaco-jednorazowa.service", "active", "exited", Type="oneshot"),
    jednostka("danaco-petla.service", "activating", "auto-restart", InactiveEnterTimestamp="@1790003000"),
    jednostka("apparmor.service", "active", "exited", Type="oneshot"),
    jednostka("ssh.service", "active", "running", UnitFileState="disabled", MainPID="7"),
    jednostka("obca.service", "inactive", "dead"),
    jednostka("danaco-warunek.service", "inactive", "dead", ConditionResult="no"),
    jednostka("brak.service", "inactive", "dead", LoadState="not-found"),
    jednostka("run-p999-i999.service", "failed", "failed", Result="exit-code", UnitFileState="transient", InactiveEnterTimestamp="@1790004000"),
    jednostka("systemd-pcrphase.service", "inactive", "dead", UnitFileState="static"),
    jednostka("danaco-zadanie.service", "inactive", "dead", UnitFileState="static", TriggeredBy="danaco-zadanie.timer"),
    jednostka("zablokowana.service", "inactive", "dead", LoadState="masked", UnitFileState="masked"),
    jednostka("wylaczona.service", "inactive", "dead", UnitFileState="disabled"),
]


def blok(w: dict[str, str]) -> str:
    return "\n".join(f"{k}={v}" for k, v in w.items()) + "\n"


class TestUslug(PrzypadekZKatalogiem):
    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[:3] == ["systemctl", "list-units", "--type=service"]:
            return 0, json.dumps([{"unit": j["Id"], "load": j["LoadState"], "active": j["ActiveState"], "sub": j["SubState"], "description": ""} for j in JEDNOSTKI])
        if argv[:2] == ["systemctl", "show"]:
            nazwy = argv[argv.index("-p") + 2:]
            return 0, "\n".join(blok(j) for j in JEDNOSTKI if j["Id"] in nazwy)
        raise AssertionError(argv)

    def test_wybor_i_stany(self) -> None:
        k = self.kontekst(wykonawca=self.wykonawca)
        k.pamiec_grup[("usluga", "danaco-api.service")] = {"pamiec_b": 1234, "swap_b": 0, "procesy": 1}
        wynik = uslugi.zbierz(k)
        nazwy = [u["jednostka"] for u in wynik]
        glowne = [u["jednostka"] for u in wynik if not u["dodatkowa"]]
        self.assertEqual(glowne, [
            "danaco-job.service", "danaco-petla.service", "danaco-stoi.service", "danaco-api.service",
            "danaco-jednorazowa.service", "ssh.service",
        ])
        self.assertEqual(nazwy[:len(glowne)], glowne)
        self.assertNotIn("run-p999-i999.service", nazwy)
        self.assertNotIn("systemd-pcrphase.service", nazwy)
        po_nazwie = {u["jednostka"]: u for u in wynik}
        api = po_nazwie["danaco-api.service"]
        self.assertEqual((api["stan"], api["pod_stan"], api["pid"], api["restarty"], api["pamiec_b"]), ("dziala", "running", 100, 2, 1234))
        self.assertEqual(api["od"], "2026-09-21T14:13:20Z")
        self.assertTrue(api["restart_dozwolony"])
        self.assertTrue(api["autostart"])
        self.assertEqual(po_nazwie["danaco-job.service"]["stan"], "awaria")
        self.assertEqual(
            po_nazwie["danaco-job.service"]["uwaga"],
            "Przyczyna przy ostatnim uruchomieniu: program usługi zakończył pracę z błędem. Usługa nie musi "
            "działać stale — uruchamia ją harmonogram danaco-job.timer. Sprawdź jej dziennik, żeby błąd nie powtórzył się przy "
            "następnym uruchomieniu.",
        )
        self.assertFalse(po_nazwie["danaco-job.service"]["autostart"])
        self.assertEqual(po_nazwie["danaco-petla.service"]["stan"], "uruchamia")
        self.assertIn("nie może się uruchomić", po_nazwie["danaco-petla.service"]["uwaga"])
        self.assertEqual(po_nazwie["danaco-stoi.service"]["stan"], "zatrzymana")
        self.assertIn("uruchamia się razem z serwerem", po_nazwie["danaco-stoi.service"]["uwaga"])
        self.assertFalse(po_nazwie["ssh.service"]["restart_dozwolony"])
        self.assertIsNone(po_nazwie["ssh.service"]["pamiec_b"])

    def test_uslugi_dodatkowe_do_zarzadzania(self) -> None:
        po_nazwie = {u["jednostka"]: u for u in uslugi.zbierz(self.kontekst(wykonawca=self.wykonawca))}
        dodatkowe = sorted(n for n, u in po_nazwie.items() if u["dodatkowa"])
        self.assertEqual(dodatkowe, [
            "apparmor.service", "danaco-warunek.service", "danaco-z-timera.service", "danaco-zadanie.service", "obca.service",
            "wylaczona.service", "zablokowana.service",
        ])
        self.assertTrue(po_nazwie["danaco-zadanie.service"]["wlasna"])
        self.assertFalse(po_nazwie["obca.service"]["wlasna"])
        self.assertEqual(po_nazwie["wylaczona.service"]["akcje"], ["uruchom-usluge", "wlacz-usluge-przy-starcie"])
        zablokowana = po_nazwie["zablokowana.service"]
        self.assertTrue(zablokowana["zamaskowana"])
        self.assertEqual(zablokowana["akcje"], [])
        self.assertIn("zamaskowana", zablokowana["blokady"]["uruchom-usluge"])
        statyczna = po_nazwie["danaco-zadanie.service"]
        self.assertEqual(statyczna["akcje"], ["uruchom-usluge"])
        self.assertIn("wbudowana", statyczna["blokady"]["wlacz-usluge-przy-starcie"])
        self.assertEqual(statyczna["plik_jednostki"], "static")

    def test_usluga_dodatkowa_wlaczona_i_zatrzymana_nie_ma_uwagi_ze_powinna_dzialac(self) -> None:
        po_nazwie = {u["jednostka"]: u for u in uslugi.zbierz(self.kontekst(wykonawca=self.wykonawca))}
        dodatkowe = [u for u in po_nazwie.values() if u["dodatkowa"]]
        self.assertTrue(any(u["autostart"] and u["stan"] == "zatrzymana" for u in dodatkowe))
        self.assertEqual([u["jednostka"] for u in dodatkowe if u["uwaga"]], [])
        self.assertIn("uruchamia się razem z serwerem", po_nazwie["danaco-stoi.service"]["uwaga"])

    def test_ssh_na_liscie_ma_blokady_zatrzymania_i_wylaczenia(self) -> None:
        ssh = {u["jednostka"]: u for u in uslugi.zbierz(self.kontekst(wykonawca=self.wykonawca))}["ssh.service"]
        self.assertEqual(ssh["akcje"], ["wlacz-usluge-przy-starcie"])
        self.assertEqual(set(ssh["blokady"]), {"zatrzymaj-usluge", "restart-uslugi"})
        self.assertFalse(ssh["dodatkowa"])

    def test_uwaga_awarii_wedlug_rodzaju_uslugi(self) -> None:
        stala = jednostka("danaco-api.service", "failed", "failed", Result="signal")
        self.assertEqual(
            uslugi._uwaga("awaria", stala, True),
            "Przyczyna: program usługi został nagle przerwany przez system albo inny program (sygnał). Od tego czasu usługa nie działa "
            "— sprawdź jej dziennik albo uruchom ją ponownie.",
        )
        jednorazowa = jednostka("danaco-migracja.service", "failed", "failed", Type="oneshot", Result="exit-code")
        self.assertIn("To usługa jednorazowa", uslugi._uwaga("awaria", jednorazowa, False))
        z_gniazda = jednostka("danaco-gniazdo.service", "failed", "failed", TriggeredBy="danaco-gniazdo.socket", Result="timeout")
        self.assertEqual(
            uslugi._uwaga("awaria", z_gniazda, False),
            "Przyczyna przy ostatnim uruchomieniu: uruchomienie albo zatrzymanie trwało dłużej, niż pozwala limit czasu. Usługa nie "
            "musi działać stale — uruchamia ją na żądanie danaco-gniazdo.socket. Sprawdź jej dziennik, żeby błąd nie powtórzył się "
            "przy następnym uruchomieniu.",
        )

    def test_restart_dozwolony_wedlug_ustawien(self) -> None:
        u = ustawienia_probne(self.katalog, uslugi_restart=["danaco-*.service", "ekancelaria-*.service"], uslugi_chronione=["danaco-srodowiska.service"])
        self.assertTrue(uslugi.restart_dozwolony(u, "ekancelaria-api.service"))
        self.assertFalse(uslugi.restart_dozwolony(u, "danaco-srodowiska.service"))
        self.assertFalse(uslugi.restart_dozwolony(u, "ssh.service"))
        self.assertFalse(uslugi.restart_dozwolony(u, "danaco-x.timer"))
        self.assertFalse(uslugi.restart_dozwolony(u, "danaco-x.service; rm -rf /"))

    def test_blad_polecenia_daje_sekcje_niedostepna(self) -> None:
        def zepsuty(argv: list[str], czas_s: float) -> tuple[int, str]:
            raise BladPolecenia("Polecenie systemctl nie odpowiedziało w ciągu 15 s.")
        wynik = uslugi.zbierz(self.kontekst(wykonawca=zepsuty))
        self.assertEqual(wynik, {"dostepne": False, "powod": "Polecenie systemctl nie odpowiedziało w ciągu 15 s.", "lista": []})

    def test_sciezka_pliku_jednostki_i_katalog_roboczy(self) -> None:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[:3] == ["systemctl", "list-units", "--type=service"]:
                return 0, json.dumps([{"unit": n, "active": "active"} for n in ("danaco-api.service", "danaco-dom.service", "danaco-bez.service")])
            self.assertTrue(any("FragmentPath" in a for a in argv), argv)
            return 0, "\n".join(blok(j) for j in (
                jednostka("danaco-api.service", "active", "running", FragmentPath="/etc/systemd/system/danaco-api.service", WorkingDirectory="-/srv/api"),
                jednostka("danaco-dom.service", "active", "running", FragmentPath="/etc/systemd/system/danaco-dom.service", WorkingDirectory="~"),
                jednostka("danaco-bez.service", "active", "running"),
            ))
        po_nazwie = {u["jednostka"]: u for u in uslugi.zbierz(self.kontekst(wykonawca=wykonawca))}
        self.assertEqual((po_nazwie["danaco-api.service"]["sciezka_jednostki"], po_nazwie["danaco-api.service"]["katalog_roboczy"]),
                         ("/etc/systemd/system/danaco-api.service", "/srv/api"))
        self.assertEqual(po_nazwie["danaco-dom.service"]["katalog_roboczy"], None)
        self.assertEqual((po_nazwie["danaco-bez.service"]["sciezka_jednostki"], po_nazwie["danaco-bez.service"]["katalog_roboczy"]), (None, None))
        self.assertEqual(po_nazwie["danaco-api.service"]["plik_jednostki"], "enabled")

    def test_kod_bledu_polecenia(self) -> None:
        wynik = uslugi.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (1, "")))
        self.assertIs(wynik["dostepne"], False)


    def test_ostatnie_zakonczenie_i_wyzwalacze(self) -> None:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[:3] == ["systemctl", "list-units", "--type=service"]:
                return 0, json.dumps([{"unit": "danaco-job.service", "active": "failed"}, {"unit": "danaco-api.service", "active": "active"}])
            return 0, blok(jednostka(
                "danaco-job.service", "failed", "failed", Result="exit-code", Type="oneshot", TriggeredBy="danaco-job.timer",
                ExecMainCode="1", ExecMainStatus="3", ExecMainStartTimestamp="@1790000000", ExecMainExitTimestamp="@1790000060", Restart="no",
            )) + "\n" + blok(jednostka(
                "danaco-api.service", "active", "running", ExecMainCode="0", ExecMainStatus="0", ExecMainStartTimestamp="@1790000000",
                ExecMainExitTimestamp="", Restart="on-failure",
            ))
        po_nazwie = {u["jednostka"]: u for u in uslugi.zbierz(self.kontekst(wykonawca=wykonawca))}
        job = po_nazwie["danaco-job.service"]
        self.assertEqual(
            (job["wynik"], job["kod_wyjscia"], job["sygnal"], job["wyzwalacze"], job["typ"], job["restart_polityka"]),
            ("exit-code", 3, None, ["danaco-job.timer"], "oneshot", "no"),
        )
        self.assertEqual((job["uruchomiono"], job["zakonczono"]), ("2026-09-21T14:13:20Z", "2026-09-21T14:14:20Z"))
        api = po_nazwie["danaco-api.service"]
        self.assertEqual((api["kod_wyjscia"], api["zakonczono"], api["wyzwalacze"], api["restart_polityka"]), (None, None, [], "on-failure"))


if __name__ == "__main__":
    unittest.main()
