# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_preparers as rp
from danaco_diagnostic import repair_queue as rq
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.repair_queue import Decyzja, Propozycja
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne

T0 = 1_790_000_000.0
POLECENIA_ODCZYTU = (("journalctl",), ("systemctl", "show"), ("ss",), ("pkcheck",))


def usluga(nazwa: str = "danaco-x.service", **pola: Any) -> dict[str, Any]:
    return {
        "jednostka": nazwa, "stan": "awaria", "wynik": "start-limit-hit", "restart_dozwolony": True, "akcje": ["uruchom-usluge", "wylacz-usluge-przy-starcie"], "krytyczna": False,
        "dodatkowa": False, "typ": "simple", "wyzwalacze": [], "autostart": True, "restarty": 5, **pola,
    }


def zadanie(timer: str = "danaco-x.timer", **pola: Any) -> dict[str, Any]:
    return {
        "zadanie": timer, "usluga": timer.replace(".timer", ".service"), "wlaczone": True, "timer_awaria": False, "wynik": "blad", "wynik_systemd": "timeout", "kod_wyjscia": None,
        "sygnal": None, "komunikat": "zadanie nie skończyło się w limicie czasu", "uruchom_mozliwe": True, "dziala_teraz": False, "uruchomienie_grozne": False, "kopia": False,
        "zmiana_mozliwa": True, "przejsciowe": False, **pola,
    }


def kontener(nazwa: str = "app-1", **pola: Any) -> dict[str, Any]:
    return {"nazwa": nazwa, "stan": "zatrzymany", "zdrowie": None, "kod_wyjscia": 1, "oom": False, **pola}


def alarm(identyfikator: str, obszar: str, poziom: str, cel: Any = None, **pola: Any) -> dict[str, Any]:
    return {"id": identyfikator, "obszar": obszar, "poziom": poziom, "cel": cel, "tekst": f"Alarm {identyfikator}", **pola}


class PodstawaPrzygotowawcow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": True})
        self.polecenia: list[list[str]] = []
        self.odpowiedzi: dict[tuple[str, ...], tuple[int, str]] = {}

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if not any(tuple(argv[: len(w)]) == w for w in POLECENIA_ODCZYTU):
            raise AssertionError(f"przygotowawca wywołał polecenie spoza odczytu: {argv}")
        for prefiks, wynik in self.odpowiedzi.items():
            if tuple(argv[: len(prefiks)]) == prefiks:
                return wynik
        return 0, ""

    def kontekst(self, teraz: float = T0, **pola: Any) -> Kontekst:
        return Kontekst(self.u, {}, teraz=datetime.fromtimestamp(teraz, timezone.utc), wykonawca=self.wykonawca, proc=self.katalog / "proc", **pola)

    def przygotuj(self, identyfikator: str, stan: dict[str, Any], opcje: dict[str, Any] | None = None, teraz: float = T0) -> list[Propozycja]:
        return rp.PRZYGOTOWAWCY[identyfikator](self.kontekst(teraz), stan, opcje or {})

    def jedna(self, identyfikator: str, stan: dict[str, Any], opcje: dict[str, Any] | None = None) -> Propozycja:
        (propozycja,) = self.przygotuj(identyfikator, stan, opcje)
        return propozycja


ETAP_1 = {
    "service_start", "service_crashloop_stop", "task_retry", "ekancelaria_component_restart", "site_backend_restart", "tunnel_restart", "container_start", "container_unhealthy_restart",
    "container_loop_stop", "orphans_end", "security_updates_install", "reboot_after_update", "machine_stop", "timer_enable",
}
ETAP_2 = {
    "backup_job_start", "veeam_agent_restart", "disk_cleanup", "cache_cleanup", "zombie_reap", "io_throttle", "memory_consumer_action", "config_deploy", "caddy_reload", "process_end",
    "access_restore",
}
# Domyślnie wyłączone (audyt 7.2): obciążają dyski albo zmieniają pliki systemowe, więc właściciel włącza je świadomie.
WYLACZONE_DOMYSLNIE = {"backup_job_start", "config_deploy"}


class TestRejestruPrzygotowawcow(PodstawaPrzygotowawcow):
    def test_etap_1_ma_czternastu_przygotowawcow_znanych_ustawieniom(self) -> None:
        from danaco_diagnostic.settings import PRZYGOTOWAWCY_KOLEJKI

        self.assertEqual(set(rp.PRZYGOTOWAWCY), ETAP_1 | ETAP_2)
        self.assertTrue(set(rp.PRZYGOTOWAWCY) <= set(PRZYGOTOWAWCY_KOLEJKI))
        self.assertEqual({i for i in rp.PRZYGOTOWAWCY if not PRZYGOTOWAWCY_KOLEJKI[i]}, WYLACZONE_DOMYSLNIE)
        # Jedyny znany ustawieniom przygotowawca bez kodu to złożenie konfiguracji Code CLI (wiersz 21 audytu, poza zakresem).
        self.assertEqual(set(PRZYGOTOWAWCY_KOLEJKI) - set(rp.PRZYGOTOWAWCY), {"config_render"})

    def test_przygotowawcy_wolani_przez_kolejke_to_ci_z_rejestru(self) -> None:
        self.assertIs(rq.PrzygotowanieNapraw().przygotowawcy(), rp.PRZYGOTOWAWCY)


class TestUruchomieniaUslugi(PodstawaPrzygotowawcow):
    def stan(self, **pola: Any) -> dict[str, Any]:
        return {"uslugi": [usluga(**pola)], "alarmy": [], "zadania": {"dostepne": True, "lista": []}}

    def test_usluga_po_limicie_startow_dostaje_reset_failed_i_start_z_planem(self) -> None:
        p = self.jedna("service_start", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id, p.kind, p.name), ("uruchom-usluge", {"jednostka": "danaco-x.service"}, "usluga:danaco-x.service:ostrzezenie", "usluga", "Uruchom usługę"))
        self.assertEqual(p.plan["command"], "systemctl reset-failed danaco-x.service && systemctl start danaco-x.service")
        self.assertEqual((p.plan["risk"], p.plan["undo"]["action"], p.plan["undo"]["target"]), ("niskie", "zatrzymaj-usluge", {"jednostka": "danaco-x.service"}))
        self.assertEqual([k["name"] for k in p.plan["verify"]], ["ActiveState", "NRestarts", "Alarm usługi"])
        self.assertEqual({(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]}, {(60, 180)})
        self.assertIn("start-limit-hit", p.problem)

    def test_zatrzymana_usluga_wlaczona_przy_starcie_dostaje_sam_start(self) -> None:
        p = self.jedna("service_start", self.stan(stan="zatrzymana", wynik=None))
        self.assertEqual(p.plan["command"], "systemctl start danaco-x.service")
        self.assertIn("uruchamia się razem z serwerem", p.problem)

    def test_pomija_uslugi_ktorych_nie_wolno_albo_nie_ma_sensu_uruchamiac(self) -> None:
        for pola in (
            {"stan": "dziala"}, {"stan": "zatrzymana", "autostart": False}, {"typ": "oneshot"}, {"wyzwalacze": ["x.timer"]}, {"dodatkowa": True}, {"akcje": ["wylacz-usluge-przy-starcie"]},
            {"jednostka": "ssh.service", "akcje": ["uruchom-usluge"]}, {"jednostka": "docker.service"}, {"jednostka": "danaco-diagnostic.service"}, {"jednostka": "inna.service"},
            {"jednostka": "debug-shell.service"},
        ):
            with self.subTest(pola=pola):
                self.assertEqual(self.przygotuj("service_start", self.stan(**pola)), [])

    def test_usluga_uruchamiana_przez_timer_i_w_petli_restartow_nie_trafia_do_service_start(self) -> None:
        stan = self.stan()
        stan["zadania"] = {"dostepne": True, "lista": [zadanie()]}
        self.assertEqual(self.przygotuj("service_start", stan), [])
        stan = self.stan()
        stan["alarmy"] = [alarm("usluga:danaco-x.service:restarty:krytyczny", "usluga", "krytyczny", "danaco-x.service")]
        self.assertEqual(self.przygotuj("service_start", stan), [])

    def test_usluga_krytyczna_ma_wysokie_ryzyko(self) -> None:
        p = self.jedna("service_start", self.stan(jednostka="danaco-caddy.service", krytyczna=True), {"exclude_units": []})
        self.assertEqual(p.plan["risk"], "wysokie")

    def test_opcje_include_i_exclude_z_ustawien(self) -> None:
        self.assertEqual(self.przygotuj("service_start", self.stan(jednostka="moja.service"), {"include_units": ["danaco-*.service"]}), [])
        self.assertEqual(len(self.przygotuj("service_start", self.stan(jednostka="moja.service"), {"include_units": ["moja.service"]})), 1)
        self.assertEqual(self.przygotuj("service_start", self.stan(), {"exclude_units": ["danaco-x*"]}), [])


class TestPetliRestartow(PodstawaPrzygotowawcow):
    DZIENNIK = "2026-10-21T10:00:00+0000 host x[1]: Traceback: brak pliku\n2026-10-21T10:00:01+0000 host systemd[1]: x.service: Failed with result 'exit-code'.\n"

    def stan(self, **pola: Any) -> dict[str, Any]:
        return {"uslugi": [usluga(**{"stan": "uruchamia", "akcje": ["zatrzymaj-usluge", "restart-uslugi"], **pola})],
                "alarmy": [alarm("usluga:danaco-x.service:restarty:krytyczny", "usluga", "krytyczny", "danaco-x.service")]}

    def test_zatrzymanie_uslugi_w_petli_z_dziennikiem_w_planie(self) -> None:
        self.odpowiedzi[("journalctl",)] = (0, self.DZIENNIK)
        p = self.jedna("service_crashloop_stop", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id, p.cause), ("zatrzymaj-usluge", {"jednostka": "danaco-x.service"}, "usluga:danaco-x.service:restarty:krytyczny", "crashloop"))
        self.assertEqual(p.plan["command"], "systemctl stop danaco-x.service")
        self.assertEqual(p.plan["undo"]["action"], "uruchom-usluge")
        self.assertEqual(len(p.plan["log"]), 2)
        self.assertIn("brak pliku", p.plan["log"][0])
        self.assertEqual(p.plan["risk"], "srednie")

    def test_ten_sam_wynik_dla_alarmu_nie_moze_uruchomic_zadnego_polecenia_zapisu(self) -> None:
        self.jedna("service_crashloop_stop", self.stan())
        self.assertTrue(all(c[0] == "journalctl" for c in self.polecenia))

    def test_pomija_krytyczne_bez_alarmu_i_bez_akcji_zatrzymania(self) -> None:
        self.assertEqual(self.przygotuj("service_crashloop_stop", self.stan(krytyczna=True)), [])
        self.assertEqual(self.przygotuj("service_crashloop_stop", self.stan(akcje=[])), [])
        self.assertEqual(self.przygotuj("service_crashloop_stop", {**self.stan(), "alarmy": []}), [])
        stan = self.stan()
        stan["alarmy"][0]["poziom"] = "ostrzezenie"
        self.assertEqual(self.przygotuj("service_crashloop_stop", stan), [])


class TestPonowieniaZadania(PodstawaPrzygotowawcow):
    def stan(self, **pola: Any) -> dict[str, Any]:
        return {"zadania": {"dostepne": True, "lista": [zadanie(**pola)]}, "alarmy": []}

    def test_przejsciowy_blad_zadania_daje_ponowne_uruchomienie_bez_cofniecia(self) -> None:
        p = self.jedna("task_retry", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id, p.name), ("uruchom-zadanie-teraz", {"jednostka": "danaco-x.timer"}, "zadanie:danaco-x.timer:blad:ostrzezenie", "Uruchom zadanie ponownie"))
        self.assertEqual(p.plan["command"], "systemctl start danaco-x.service")
        self.assertIsNone(p.plan["undo"])
        self.assertIn("nie da się zatrzymać", p.plan["undo_reason"])
        self.assertEqual((p.plan["risk"], [(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]]), ("niskie", [(0, 900), (0, 900)]))

    def test_kopia_i_kosz_maja_srednie_ryzyko_a_alarm_kopii_jest_krytyczny(self) -> None:
        p = self.jedna("task_retry", self.stan(zadanie="danaco-aio-kopia.timer", usluga="danaco-aio-kopia.service", kopia=True))
        self.assertEqual((p.plan["risk"], p.alarm_id), ("srednie", "zadanie:danaco-aio-kopia.timer:blad:krytyczny"))
        self.assertEqual(self.jedna("task_retry", self.stan(zadanie="danaco-kosz-czysc.timer", usluga="danaco-kosz-czysc.service")).plan["risk"], "srednie")

    def test_blad_deterministyczny_nie_jest_ponawiany_ale_z_wylaczonym_transient_only_tak(self) -> None:
        stan = self.stan(wynik_systemd="exit-code", kod_wyjscia=1, komunikat="program zakończył pracę z błędem (kod wyjścia 1)")
        self.assertEqual(self.przygotuj("task_retry", stan), [])
        p = self.jedna("task_retry", stan, {"transient_only": False})
        self.assertIn("nie wygląda na przejściowy", " ".join(p.plan["preconditions"]))

    def test_rozpoznanie_bledow_przejsciowych(self) -> None:
        for pola in ({"wynik_systemd": "signal"}, {"wynik_systemd": "resources"}, {"wynik_systemd": "exit-code", "kod_wyjscia": 75}, {"wynik_systemd": "exit-code", "kod_wyjscia": 124},
                     {"wynik_systemd": "exit-code", "kod_wyjscia": 1, "komunikat": "Connection refused: brak sieci"}, {"wynik_systemd": "exit-code", "kod_wyjscia": 1, "komunikat": "plik zajęty przez inny proces"}):
            with self.subTest(pola=pola):
                self.assertTrue(rp.blad_zadania_przejsciowy(zadanie(**pola)))
        self.assertFalse(rp.blad_zadania_przejsciowy(zadanie(wynik_systemd="exit-code", kod_wyjscia=1, komunikat="błąd w skrypcie")))

    def test_ten_sam_blad_po_nieudanej_probie_to_eskalacja_a_inny_blad_nie(self) -> None:
        cel = {"jednostka": "danaco-x.timer"}
        przyczyna = "timeout:None:None"
        nowa = rq.uzgodnij(self.u, [Propozycja(preparer="task_retry", server="danaco-nexus", action="uruchom-zadanie-teraz", target=cel, name="x", problem="x", kind="zadanie", plan={"verify": []}, cause=przyczyna)],
                           {"task_retry"}, T0).nowe[0]
        rq.zatwierdz(self.u, nowa["id"], "danaco-nexus", "uruchom-zadanie-teraz", cel, "t", "single", T0 + 1, "z")
        rq.niepowodzenie(self.u, nowa["id"], "blad-wykonania", "nie udało się", T0 + 2)
        self.assertEqual(self.przygotuj("task_retry", self.stan(), teraz=T0 + 10), [])
        self.assertEqual(self.przygotuj("task_retry", self.stan(), teraz=T0 + 6 * 86400), [])
        self.assertEqual(len(self.przygotuj("task_retry", self.stan(wynik_systemd="signal", sygnal=9), teraz=T0 + 10)), 1)
        self.assertEqual(len(self.przygotuj("task_retry", self.stan(), teraz=T0 + 8 * 86400)), 1)

    def test_pomija_zadania_ktore_nie_moga_byc_ponowione(self) -> None:
        for pola in ({"wynik": "sukces"}, {"wlaczone": False}, {"timer_awaria": True}, {"uruchom_mozliwe": False}, {"dziala_teraz": True}, {"uruchomienie_grozne": True}):
            with self.subTest(pola=pola):
                self.assertEqual(self.przygotuj("task_retry", self.stan(**pola)), [])


class TestKomponentowEkancelarii(PodstawaPrzygotowawcow):
    def stan(self, klucz: str = "proxy", stan_kontroli: str = "blad", **pola: Any) -> dict[str, Any]:
        jednostka = rp.DOMYSLNA_MAPA_KONTROLI_EKANCELARII.get(klucz, "danaco-e-kancelaria-inna.service")
        return {
            "uslugi": [usluga(jednostka, **{"stan": "dziala", "akcje": ["zatrzymaj-usluge", "restart-uslugi"], **pola})], "alarmy": [],
            "kontrole": {"dostepne": True, "zrodla": [{"zrodlo": "e-kancelaria", "nazwa": "e-kancelaria.app", "blad": None, "nieswieze": False,
                                                       "kontrole": [{"klucz": klucz, "nazwa": klucz, "stan": stan_kontroli, "tekst": "Proxy analiz nie odpowiada."}]}]},
        }

    def test_restart_dzialajacego_komponentu_ze_zepsuta_kontrola(self) -> None:
        p = self.jedna("ekancelaria_component_restart", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id), ("restart-uslugi", {"jednostka": "danaco-e-kancelaria-analysis-proxy.service"}, "kontrola:e-kancelaria:proxy:krytyczny"))
        self.assertEqual(p.plan["command"], "systemctl restart danaco-e-kancelaria-analysis-proxy.service")
        self.assertIsNone(p.plan["undo"])
        self.assertEqual(p.plan["risk"], "srednie")
        self.assertIn("Proxy analiz nie odpowiada", p.problem)

    def test_niedzialajacy_komponent_jest_uruchamiany_zamiast_restartowany(self) -> None:
        p = self.jedna("ekancelaria_component_restart", self.stan(stan="awaria", akcje=["uruchom-usluge", "restart-uslugi"]))
        self.assertEqual(p.action, "uruchom-usluge")
        self.assertIn("reset-failed", p.plan["command"])

    def test_usluga_analiz_ma_ostrzezenie_o_trwajacych_analizach(self) -> None:
        p = self.jedna("ekancelaria_component_restart", self.stan("engine"))
        self.assertIn("analizy", " ".join(p.plan["preconditions"]))
        self.assertIn("przerwać trwające analizy", p.plan["risk_reason"])

    def test_kontrole_biznesowe_ok_nieznane_i_nieswieze_nie_maja_naprawy(self) -> None:
        for klucz in ("kolejka", "sprawy", "konta", "bieg", "nieznana-kontrola"):
            with self.subTest(klucz=klucz):
                self.assertEqual(self.przygotuj("ekancelaria_component_restart", self.stan(klucz)), [])
        self.assertEqual(self.przygotuj("ekancelaria_component_restart", self.stan(stan_kontroli="ok")), [])
        stan = self.stan()
        stan["kontrole"]["zrodla"][0]["nieswieze"] = True
        self.assertEqual(self.przygotuj("ekancelaria_component_restart", stan), [])

    def test_opcja_check_to_unit_dodaje_komponent(self) -> None:
        stan = self.stan("pdf-nowy")
        self.assertEqual(self.przygotuj("ekancelaria_component_restart", stan), [])
        p = self.jedna("ekancelaria_component_restart", stan, {"check_to_unit": {"pdf-nowy": "danaco-e-kancelaria-inna.service"}})
        self.assertEqual(p.target, {"jednostka": "danaco-e-kancelaria-inna.service"})


class TestBackenduStrony(PodstawaPrzygotowawcow):
    def stan(self, uslugi: list[dict[str, Any]], poziom: str = "krytyczny", serwer: str = "danaco-nexus") -> dict[str, Any]:
        return {
            "uslugi": uslugi, "alarmy": [],
            "strony": {"dostepne": True, "cele": [{"id": "https:panel.example.pl", "nazwa": "panel.example.pl", "serwer": serwer}],
                       "alarmy": [{"poziom": poziom, "klucz": "https:panel.example.pl", "cel": "https:panel.example.pl", "tekst": "Strona nie działa.", "serwer": serwer}]},
        }

    def test_dzialajacy_backend_na_porcie_dostaje_restart(self) -> None:
        (self.katalog / "proc" / "501").mkdir(parents=True)
        (self.katalog / "proc" / "501" / "cgroup").write_text("0::/system.slice/danaco-panel.service\n", encoding="ascii")
        self.odpowiedzi[("ss",)] = (0, 'LISTEN 0 4096 127.0.0.1:9300 0.0.0.0:* users:(("api",pid=501,fd=4))\n')
        with mock.patch.object(rp, "porty_witryny", return_value={9300}):
            p = self.jedna("site_backend_restart", self.stan([usluga("danaco-panel.service", stan="dziala", akcje=["zatrzymaj-usluge", "restart-uslugi"])]))
        self.assertEqual((p.action, p.target, p.alarm_id, p.name), ("restart-uslugi", {"jednostka": "danaco-panel.service"}, "strony:https:panel.example.pl:krytyczny", "Restart usługi strony"))
        self.assertEqual((p.plan["command"], p.plan["risk"]), ("systemctl restart danaco-panel.service", "srednie"))
        self.assertIsNone(p.plan["undo"])
        self.assertIn("9300", " ".join(p.plan["preconditions"]))

    def test_niedzialajacy_backend_ustalony_po_porcie_w_poleceniu_jest_uruchamiany(self) -> None:
        self.odpowiedzi[("systemctl", "show")] = (0, "ExecStart={ path=/usr/bin/api ; argv[]=/usr/bin/api --port 9300 ; }\nEnvironment=\n")
        with mock.patch.object(rp, "porty_witryny", return_value={9300}):
            p = self.jedna("site_backend_restart", self.stan([usluga("danaco-panel.service")]))
        self.assertEqual((p.action, p.name, p.plan["risk"]), ("uruchom-usluge", "Uruchom usługę strony", "niskie"))
        self.assertEqual(p.plan["undo"]["action"], "zatrzymaj-usluge")
        self.assertIn("reset-failed", p.plan["command"])

    def test_nic_gdy_port_nie_pasuje_strona_innego_serwera_albo_usluga_krytyczna(self) -> None:
        self.odpowiedzi[("systemctl", "show")] = (0, "ExecStart={ argv[]=/usr/bin/api --port 9999 ; }\nEnvironment=\n")
        with mock.patch.object(rp, "porty_witryny", return_value={9300}):
            self.assertEqual(self.przygotuj("site_backend_restart", self.stan([usluga("danaco-panel.service")])), [])
            self.assertEqual(self.przygotuj("site_backend_restart", self.stan([usluga("danaco-panel.service")], serwer="danaco-server")), [])
        with mock.patch.object(rp, "porty_witryny", return_value=set()):
            self.assertEqual(self.przygotuj("site_backend_restart", self.stan([usluga("danaco-panel.service")])), [])
        self.odpowiedzi[("systemctl", "show")] = (0, "ExecStart={ argv[]=/usr/bin/api --port 9300 ; }\nEnvironment=\n")
        with mock.patch.object(rp, "porty_witryny", return_value={9300}):
            self.assertEqual(self.przygotuj("site_backend_restart", self.stan([usluga("danaco-panel.service", krytyczna=True)])), [])
            self.assertEqual(self.przygotuj("site_backend_restart", self.stan([usluga("danaco-panel.service")], poziom="informacja")), [])

    def test_porty_witryny_z_konfiguracji_caddy(self) -> None:
        plik = self.katalog / "strony.caddy"
        plik.write_text("panel.example.pl {\n\treverse_proxy 127.0.0.1:9300\n}\ninna.example.pl {\n\treverse_proxy localhost:9400\n}\n", encoding="utf-8")
        self.assertEqual(rp.porty_witryny("panel.example.pl", (str(plik),)), {9300})
        self.assertEqual(rp.porty_witryny("PANEL.example.pl", (str(plik),)), {9300})
        self.assertEqual(rp.porty_witryny("brak.example.pl", (str(plik),)), set())


class TestTunelu(PodstawaPrzygotowawcow):
    def stan(self, **pola: Any) -> dict[str, Any]:
        return {"alarmy": [alarm("siec:danaco-vrack:ostrzezenie", "siec", "ostrzezenie", "danaco-vrack", tekst="Połączenie sieciowe danaco-vrack jest wyłączone.")],
                "siec": {"sasiedzi": [{"serwer": "danaco-server", "osiagalny": True}]}, **pola}

    def test_alarm_tunelu_przy_dostepnym_drugim_serwerze_daje_naprawe_polaczenia(self) -> None:
        p = self.jedna("tunnel_restart", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id, p.name), ("napraw-polaczenia", {"polaczenie": "tunel"}, "siec:danaco-vrack:ostrzezenie", "Napraw tunel"))
        self.assertEqual(p.plan["risk"], "srednie")
        self.assertIsNone(p.plan["undo"])
        self.assertIn("danaco-vrack", p.plan["command"])
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(6, 60), (6, 60)])

    def test_preflight_sprawdza_uprawnienie_polkit_przez_pkcheck_bez_zmian_w_systemie(self) -> None:
        with mock.patch("danaco_diagnostic.repair_preflight.os.geteuid", return_value=1000):
            self.jedna("tunnel_restart", self.stan())
        (polecenie,) = [p for p in self.polecenia if p[0] == "pkcheck"]
        self.assertEqual(polecenie[:3], ["pkcheck", "--action-id", "org.freedesktop.network1.reload"])
        self.assertEqual(polecenie[3], "--process")
        self.assertTrue(all(p[0] == "pkcheck" for p in self.polecenia))

    def test_brak_uprawnienia_do_przeladowania_sieci_daje_wymaga_decyzji_zamiast_naprawy(self) -> None:
        self.odpowiedzi[("pkcheck",)] = (2, "")
        with mock.patch("danaco_diagnostic.repair_preflight.os.geteuid", return_value=1000):
            (d,) = self.przygotuj("tunnel_restart", self.stan())
        self.assertIsInstance(d, Decyzja)
        self.assertEqual((d.preparer, d.server, d.alarm_id, d.area, d.name), ("tunnel_restart", self.u.serwer, "siec:danaco-vrack:ostrzezenie", "polaczenia", "Napraw tunel"))
        self.assertIn("org.freedesktop.network1.reload", d.reason)
        self.assertIn("administrator serwera", d.reason)
        self.assertEqual(d.problem, "Połączenie sieciowe danaco-vrack jest wyłączone.")

    def test_root_i_nierozstrzygajaca_kontrola_nie_blokuja_naprawy(self) -> None:
        with mock.patch("danaco_diagnostic.repair_preflight.os.geteuid", return_value=0):
            self.assertIsInstance(self.jedna("tunnel_restart", self.stan()), Propozycja)
        self.assertFalse([p for p in self.polecenia if p[0] == "pkcheck"])
        self.odpowiedzi[("pkcheck",)] = (127, "pkcheck: command error")
        with mock.patch("danaco_diagnostic.repair_preflight.os.geteuid", return_value=1000):
            self.assertIsInstance(self.jedna("tunnel_restart", self.stan()), Propozycja)

    def test_alarm_o_peerze_serwera_tez_dotyczy_tunelu(self) -> None:
        stan = self.stan()
        stan["alarmy"] = [alarm("siec:danaco-vrack-danaco-server:krytyczny", "siec", "krytyczny", "danaco-server")]
        self.assertEqual(self.jedna("tunnel_restart", stan).alarm_id, "siec:danaco-vrack-danaco-server:krytyczny")

    def test_nic_bez_alarmu_tunelu_z_alarmem_informacyjnym_albo_bez_osiagalnego_sasiada(self) -> None:
        self.assertEqual(self.przygotuj("tunnel_restart", {"alarmy": [], "siec": {"sasiedzi": [{"osiagalny": True}]}}), [])
        informacja = self.stan()
        informacja["alarmy"][0]["poziom"] = "informacja"
        self.assertEqual(self.przygotuj("tunnel_restart", informacja), [])
        self.assertEqual(self.przygotuj("tunnel_restart", self.stan(siec={"sasiedzi": [{"serwer": "danaco-server", "osiagalny": False}]})), [])
        inny = self.stan()
        inny["alarmy"] = [alarm("siec:enp6s0:krytyczny", "siec", "krytyczny", "enp6s0")]
        self.assertEqual(self.przygotuj("tunnel_restart", inny), [])


class TestKontenerow(PodstawaPrzygotowawcow):
    def stan(self, **pola: Any) -> dict[str, Any]:
        return {"kontenery": {"dostepne": True, "lista": [kontener(**pola)]}, "alarmy": []}

    def polityka(self, nazwa: str) -> Any:
        return mock.patch.object(rp.kontenery_akcje, "_inspekcja", return_value={"HostConfig": {"RestartPolicy": {"Name": nazwa}}})

    def test_start_kontenera_zatrzymanego_z_bledem_i_polityka_no(self) -> None:
        with self.polityka("no"):
            p = self.jedna("container_start", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id, p.plan["command"], p.plan["risk"]), ("uruchom-kontener", {"kontener": "app-1"}, "kontener:app-1:ostrzezenie", "docker start app-1", "niskie"))
        self.assertEqual(p.plan["undo"]["action"], "zatrzymaj-kontener")
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(60, 180), (60, 180)])

    def test_kontener_krytyczny_ma_wysokie_ryzyko_a_polityka_always_oznacza_brak_naprawy(self) -> None:
        with self.polityka("on-failure"):
            self.assertEqual(self.jedna("container_start", self.stan(nazwa="postgres-glowny")).plan["risk"], "wysokie")
        for nazwa in ("always", "unless-stopped"):
            with self.subTest(polityka=nazwa), self.polityka(nazwa):
                self.assertEqual(self.przygotuj("container_start", self.stan()), [])

    def test_kontener_zatrzymany_normalnie_albo_przez_oom_i_dzialajacy_nie_maja_startu(self) -> None:
        with self.polityka("no"):
            for pola in ({"kod_wyjscia": 0}, {"kod_wyjscia": 143}, {"kod_wyjscia": 137, "oom": False}, {"stan": "dziala"}, {"stan": "restartuje"}):
                with self.subTest(pola=pola):
                    self.assertEqual(self.przygotuj("container_start", self.stan(**pola)), [])
            self.assertEqual(len(self.przygotuj("container_start", self.stan(kod_wyjscia=137, oom=True))), 1)

    def test_nieudany_odczyt_polityki_nie_psuje_przygotowania(self) -> None:
        with mock.patch.object(rp.kontenery_akcje, "_inspekcja", side_effect=BladAkcji("blad-wykonania", "Docker nie odpowiada")):
            self.assertEqual(self.przygotuj("container_start", self.stan()), [])

    def test_restart_kontenera_chorego(self) -> None:
        p = self.jedna("container_unhealthy_restart", self.stan(stan="dziala", zdrowie="chory"))
        self.assertEqual((p.action, p.alarm_id, p.plan["command"], p.plan["risk"], p.plan["undo"]), ("restartuj-kontener", "kontener:app-1:ostrzezenie", "docker restart app-1", "srednie", None))
        self.assertEqual((p.plan["verify"][0]["name"], p.plan["verify"][0]["deadline_s"]), ("Zdrowie kontenera", 120))
        self.assertEqual(self.przygotuj("container_unhealthy_restart", self.stan(stan="dziala", zdrowie="zdrowy")), [])
        self.assertEqual(self.przygotuj("container_unhealthy_restart", self.stan(stan="zatrzymany", zdrowie="chory")), [])

    def test_zatrzymanie_kontenera_w_petli_z_wierszami_dziennika(self) -> None:
        wiersze = [{"tekst": f"wiersz {i}"} for i in range(25)]
        with mock.patch.object(rp.kontenery_akcje, "odczytaj_dziennik", return_value={"wiersze": wiersze}) as odczyt:
            p = self.jedna("container_loop_stop", self.stan(stan="restartuje"))
        self.assertEqual(odczyt.call_args.args[1], {"kontener": "app-1", "wiersze": 20})
        self.assertEqual((p.action, p.alarm_id, p.plan["command"], p.plan["undo"]["action"]), ("zatrzymaj-kontener", "kontener:app-1:krytyczny", "docker stop app-1", "uruchom-kontener"))
        self.assertEqual((len(p.plan["log"]), p.plan["log"][-1]), (20, "wiersz 24"))
        self.assertEqual(self.przygotuj("container_loop_stop", self.stan(stan="dziala")), [])

    def test_blad_odczytu_dziennika_kontenera_nie_blokuje_planu(self) -> None:
        with mock.patch.object(rp.kontenery_akcje, "odczytaj_dziennik", side_effect=BladAkcji("blad-wykonania", "Docker nie odpowiada")):
            self.assertEqual(self.jedna("container_loop_stop", self.stan(stan="restartuje")).plan["log"], [])


class TestPozostalosci(PodstawaPrzygotowawcow):
    def stan(self, grupy: int = 2) -> dict[str, Any]:
        return {"procesy": {"dostepne": True, "porzadek": {"pozostalosci": {"grupy": grupy, "procesy": 4, "pamiec_b": 1 << 20}}}, "alarmy": []}

    def test_pozostalosci_do_zakonczenia_daja_jedna_pozycje_dla_wszystkich(self) -> None:
        szczegoly = {"grupy": [{"pozostalosc": True, "mozna_zakonczyc": True, "procesy": 3}, {"pozostalosc": True, "mozna_zakonczyc": True, "procesy": 1}, {"pozostalosc": False, "procesy": 9}]}
        with mock.patch.object(rp.porzadek, "szczegoly", return_value=szczegoly):
            p = self.jedna("orphans_end", self.stan())
        self.assertEqual((p.action, p.target, p.plan["risk"], p.plan["undo"], p.name), ("zakoncz-pozostalosci", {"wszystkie": True}, "niskie", None, "Zakończ pozostałości"))
        self.assertIn("4 procesów z 2 grup", p.plan["command"])
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(5, 30), (5, 30)])

    def test_nic_bez_pozostalosci_albo_gdy_zadnej_grupy_nie_da_sie_zakonczyc(self) -> None:
        self.assertEqual(self.przygotuj("orphans_end", self.stan(0)), [])
        with mock.patch.object(rp.porzadek, "szczegoly", return_value={"grupy": [{"pozostalosc": True, "mozna_zakonczyc": False, "procesy": 2}]}):
            self.assertEqual(self.przygotuj("orphans_end", self.stan()), [])
        with mock.patch.object(rp.porzadek, "szczegoly", side_effect=OSError("brak /proc")):
            self.assertEqual(self.przygotuj("orphans_end", self.stan()), [])


class TestAktualizacji(PodstawaPrzygotowawcow):
    def stan(self, **pola: Any) -> dict[str, Any]:
        sekcja = {
            "dostepne": True, "liczby": {"wszystkie": 3, "bezpieczenstwa": 2, "wstrzymane": 0}, "zadanie": {"stan": "brak"}, "apt": {"zajety": False}, "restart": {"potrzebny": False, "od": None},
            "pakiety": [{"nazwa": "openssl", "nowa": "3.0.2-1", "bezpieczenstwa": True, "wstrzymany": False}, {"nazwa": "libc6", "nowa": "2.39-1", "bezpieczenstwa": True, "wstrzymany": False},
                        {"nazwa": "vim", "nowa": "9.1", "bezpieczenstwa": False, "wstrzymany": False}], **pola,
        }
        return {"aktualizacje": sekcja, "alarmy": [alarm("aktualizacje:bezpieczenstwa:ostrzezenie", "aktualizacje", "ostrzezenie")], "kontenery": {"dostepne": True, "lista": [kontener(stan="dziala")]}}

    def test_poprawki_bezpieczenstwa_z_lista_pakietow_w_planie(self) -> None:
        p = self.jedna("security_updates_install", self.stan())
        self.assertEqual((p.action, p.target, p.alarm_id, p.plan["risk"], p.plan["undo"]), ("aktualizuj-bezpieczenstwa", {}, "aktualizacje:bezpieczenstwa:ostrzezenie", "srednie", None))
        self.assertEqual((p.plan["packages"], p.plan["packages_total"]), (["openssl → 3.0.2-1", "libc6 → 2.39-1"], 2))
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(0, 3600)] * 4)

    def test_nic_bez_alarmu_bez_poprawek_gdy_instalacja_trwa_albo_apt_zajety(self) -> None:
        self.assertEqual(self.przygotuj("security_updates_install", {**self.stan(), "alarmy": []}), [])
        self.assertEqual(self.przygotuj("security_updates_install", self.stan(liczby={"wszystkie": 0, "bezpieczenstwa": 0, "wstrzymane": 0})), [])
        self.assertEqual(self.przygotuj("security_updates_install", self.stan(zadanie={"stan": "trwa"})), [])
        self.assertEqual(self.przygotuj("security_updates_install", self.stan(apt={"zajety": True})), [])
        self.assertEqual(self.przygotuj("security_updates_install", {**self.stan(), "aktualizacje": {"dostepne": False}}), [])

    def stan_restartu(self, **pola: Any) -> dict[str, Any]:
        stan = self.stan(restart={"potrzebny": True, "od": "2026-10-10T10:00:00Z"}, **pola)
        stan["alarmy"] = [alarm("aktualizacje:restart:ostrzezenie", "aktualizacje", "ostrzezenie")]
        stan["maszyny"] = {"dostepne": True, "strefy": [{"strefa": "linux", "maszyny": [{"gniazdo": 1, "sesja": "zadanie-1"}, {"gniazdo": 2, "sesja": None}]}]}
        return stan

    def test_restart_serwera_pokazuje_co_zostanie_przerwane(self) -> None:
        with mock.patch.object(rp.modul_sesji, "liczba_sesji", return_value=3):
            p = self.jedna("reboot_after_update", self.stan_restartu())
        self.assertEqual((p.action, p.target, p.alarm_id, p.plan["risk"], p.plan["undo"], p.kind), ("restart-serwera", {}, "aktualizacje:restart:ostrzezenie", "wysokie", None, "serwer"))
        self.assertEqual(p.plan["interrupted"], {"containers": 1, "machines": 1, "sessions": 3})
        self.assertIn("kontenery (1), maszyny z sesją (1), sesje agentów (3)", " ".join(p.plan["preconditions"]))
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(600, 1800)] * 3)
        self.assertIn("od", p.problem)

    def test_restart_serwera_nic_bez_potrzeby_alarmu_albo_gdy_trwa_instalacja(self) -> None:
        with mock.patch.object(rp.modul_sesji, "liczba_sesji", return_value=0):
            self.assertEqual(self.przygotuj("reboot_after_update", self.stan()), [])
            self.assertEqual(self.przygotuj("reboot_after_update", {**self.stan_restartu(), "alarmy": []}), [])
            self.assertEqual(self.przygotuj("reboot_after_update", self.stan_restartu(zadanie={"stan": "trwa"})), [])
            self.assertEqual(self.przygotuj("reboot_after_update", self.stan_restartu(apt={"zajety": True})), [])


class TestMaszynITimerow(PodstawaPrzygotowawcow):
    def stan_maszyny(self, **pola: Any) -> dict[str, Any]:
        maszyna = {"gniazdo": 1, "podejrzenie_zawieszenia": True, "powod_podejrzenia": "bezczynna od 3 godz.", "akcje": ["zatrzymaj-maszyne"], "mozna_pobrac_wyniki": True, **pola}
        return {"maszyny": {"dostepne": True, "strefy": [{"strefa": "linux", "maszyny": [maszyna]}]},
                "alarmy": [alarm("maszyna:linux-1:ostrzezenie", "maszyna", "ostrzezenie", {"strefa": "linux", "gniazdo": 1})]}

    def test_zatrzymanie_podejrzanej_maszyny_z_cofnieciem_i_przypomnieniem_o_wynikach(self) -> None:
        p = self.jedna("machine_stop", self.stan_maszyny())
        self.assertEqual((p.action, p.target, p.alarm_id, p.plan["risk"], p.kind), ("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1}, "maszyna:linux-1:ostrzezenie", "niskie", "maszyna"))
        self.assertEqual((p.plan["undo"]["action"], p.plan["undo"]["target"]), ("uruchom-maszyne", {"strefa": "linux"}))
        self.assertIn("Pobierz wyniki", " ".join(p.plan["preconditions"]))
        self.assertIn("bezczynna od 3 godz.", p.problem)
        self.assertIn("tylko właściciel", " ".join(self.jedna("machine_stop", self.stan_maszyny(mozna_pobrac_wyniki=False)).plan["preconditions"]))

    def test_maszyna_bez_podejrzenia_bez_akcji_albo_bez_alarmu_nie_ma_pozycji(self) -> None:
        self.assertEqual(self.przygotuj("machine_stop", self.stan_maszyny(podejrzenie_zawieszenia=False)), [])
        self.assertEqual(self.przygotuj("machine_stop", self.stan_maszyny(akcje=[])), [])
        self.assertEqual(self.przygotuj("machine_stop", {**self.stan_maszyny(), "alarmy": []}), [])

    def stan_timera(self, **pola: Any) -> dict[str, Any]:
        return {"zadania": {"dostepne": True, "lista": [zadanie(timer_awaria=True, wlaczone=False, wynik="sukces", **pola)]}, "alarmy": []}

    def test_wlaczenie_timera_ktory_przestal_dzialac(self) -> None:
        p = self.jedna("timer_enable", self.stan_timera())
        self.assertEqual((p.action, p.target, p.alarm_id, p.plan["risk"], p.plan["undo"]["action"]), ("wlacz-zadanie", {"jednostka": "danaco-x.timer"}, "zadanie:danaco-x.timer:timer:ostrzezenie", "niskie", "wylacz-zadanie"))
        self.assertEqual(p.plan["command"], "systemctl enable --now danaco-x.timer")

    def test_timer_nieuszkodzony_wbudowany_albo_tymczasowy_nie_ma_pozycji(self) -> None:
        self.assertEqual(self.przygotuj("timer_enable", {"zadania": {"dostepne": True, "lista": [zadanie(timer_awaria=False, wlaczone=False)]}}), [])
        self.assertEqual(self.przygotuj("timer_enable", self.stan_timera(zmiana_mozliwa=False)), [])
        self.assertEqual(self.przygotuj("timer_enable", self.stan_timera(przejsciowe=True)), [])


class TestGwarancjiPrzygotowawcow(PodstawaPrzygotowawcow):
    """Przygotowawcy tylko czytają: wykonawca z testu odrzuca każde polecenie spoza odczytu, a pozycje mają kompletne plany z akcjami z rejestru weryfikatorów."""

    def bogaty_stan(self) -> dict[str, Any]:
        return {
            "uslugi": [usluga(), usluga("danaco-loop.service", stan="uruchamia", akcje=["zatrzymaj-usluge"])],
            "alarmy": [alarm("usluga:danaco-loop.service:restarty:krytyczny", "usluga", "krytyczny", "danaco-loop.service")],
            "zadania": {"dostepne": True, "lista": [zadanie(), zadanie("danaco-y.timer", timer_awaria=True, wlaczone=False, wynik="sukces")]},
            "kontenery": {"dostepne": True, "lista": [kontener("a", stan="dziala", zdrowie="chory"), kontener("b", stan="restartuje")]},
            "procesy": {"dostepne": True, "porzadek": {"pozostalosci": {"grupy": 1, "procesy": 2, "pamiec_b": 1}}},
        }

    def test_wszyscy_przygotowawcy_na_bogatym_stanie_nie_wykonuja_niczego_poza_odczytem(self) -> None:
        propozycje: list[Propozycja] = []
        with mock.patch.object(rp.porzadek, "szczegoly", return_value={"grupy": [{"pozostalosc": True, "mozna_zakonczyc": True, "procesy": 2}]}), \
                mock.patch.object(rp.kontenery_akcje, "odczytaj_dziennik", return_value={"wiersze": []}):
            for identyfikator in rp.PRZYGOTOWAWCY:
                propozycje += self.przygotuj(identyfikator, self.bogaty_stan())
        self.assertGreaterEqual(len(propozycje), 5)
        self.assertTrue(all(c[0] in ("journalctl", "systemctl", "ss") for c in self.polecenia))
        self.assertTrue(all(c[1] == "show" for c in self.polecenia if c[0] == "systemctl"))

    def test_kazda_propozycja_ma_kompletny_plan_a_jej_akcje_maja_weryfikatory(self) -> None:
        from danaco_diagnostic import repair_verification as rv

        propozycje = self.wszystkie_propozycje()
        for p in propozycje:
            with self.subTest(przygotowawca=p.preparer, akcja=p.action):
                plan = p.plan
                self.assertTrue(plan["command"] and plan["verify"] and plan["preconditions"])
                self.assertIn(plan["risk"], rq.RYZYKA)
                self.assertTrue(plan["risk_reason"])
                self.assertTrue(plan["undo"] is not None or plan["undo_reason"])
                for kontrola in plan["verify"]:
                    self.assertEqual(set(kontrola), {"name", "expected", "settle_s", "deadline_s"})
                    self.assertLessEqual(kontrola["settle_s"], kontrola["deadline_s"])
                self.assertIn(p.action, rp.AKCJE_KOLEJKI)
                self.assertIn(p.action, rv.REJESTR_WERYFIKATOROW)
                if plan["undo"]:
                    self.assertIn(plan["undo"]["action"], rv.REJESTR_WERYFIKATOROW)
                    self.assertNotIn(plan["undo"]["action"], rp.PRZYGOTOWAWCY)
                self.assertTrue(len(p.name.split()) <= 3, p.name)

    def wszystkie_propozycje(self) -> list[Propozycja]:
        stan = self.bogaty_stan()
        stan["aktualizacje"] = {"dostepne": True, "liczby": {"bezpieczenstwa": 1}, "zadanie": {"stan": "brak"}, "apt": {"zajety": False}, "restart": {"potrzebny": True, "od": "2026-10-01T00:00:00Z"},
                                "pakiety": [{"nazwa": "x", "nowa": "1", "bezpieczenstwa": True, "wstrzymany": False}]}
        stan["alarmy"] += [alarm("aktualizacje:bezpieczenstwa:ostrzezenie", "aktualizacje", "ostrzezenie"), alarm("aktualizacje:restart:ostrzezenie", "aktualizacje", "ostrzezenie")]
        wynik: list[Propozycja] = []
        with mock.patch.object(rp.porzadek, "szczegoly", return_value={"grupy": [{"pozostalosc": True, "mozna_zakonczyc": True, "procesy": 2}]}), \
                mock.patch.object(rp.kontenery_akcje, "odczytaj_dziennik", return_value={"wiersze": []}), mock.patch.object(rp.modul_sesji, "liczba_sesji", return_value=0), \
                mock.patch.object(rp.kontenery_akcje, "_inspekcja", return_value={"HostConfig": {"RestartPolicy": {"Name": "no"}}}):
            for identyfikator in rp.PRZYGOTOWAWCY:
                wynik += self.przygotuj(identyfikator, stan)
            stan["kontenery"]["lista"].append(kontener("c"))
            wynik += self.przygotuj("container_start", stan)
        return wynik

    def test_modul_przygotowawcow_nie_ma_dostepu_do_wykonania(self) -> None:
        zrodlo = Path(rp.__file__).read_text(encoding="utf-8")
        for zakazane in ("wykonaj_lokalnie", "from .akcje ", "import akcje", "from . import repair_verification", "subprocess"):
            self.assertNotIn(zakazane, zrodlo)


if __name__ == "__main__":
    unittest.main()
