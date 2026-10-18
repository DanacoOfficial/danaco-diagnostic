"""Centrum zleceń: odczyt na atrapie katalogów stanu agentów (moduł zleceń), nadzór, akcje i ich rejestracja w programie."""

import json
import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import akcje, akcje_zarzadzania, kontrole_zewnetrzne, orders, orders_actions, orders_supervision, skladanie_interfejsu
from danaco_diagnostic.uwierzytelnianie import BladAkcji

SESJA = "09ee9d16-b1e7-4c53-afa5-b5f003445d4c"
TERAZ = time.time()


def _zapisz(sciezka: Path, dane) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(dane) if not isinstance(dane, str) else dane, encoding="utf-8")


def _agent(cache: Path, nr: int, konto: str = "danaco-official", sesja: str = SESJA, **pola) -> Path:
    katalog = cache / "accounts" / konto / "agenci-w-tle" / sesja / f"{nr:03d}"
    dane = {"nr": nr, "typ": "wykonawca", "model": "claude-sonnet-5-5", "opis": f"zadanie {nr}", "zadanie": "Pełne zadanie", "stan": "pracuje", "start": orders.teraz_iso(TERAZ - 600), "koniec": None,
            "tur": 4, "koszt_usd": 2.5, "pid_runnera": os.getpid(), "konto_modelu": "konto-3", "ostatni_krok": "pisze: gotowe", "blad": ""}
    dane.update(pola)
    _zapisz(katalog / "agent.json", dane)
    return katalog


class Podstawa(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "danaco-cache"
        (self.cache / "accounts").mkdir(parents=True)
        self.dane = Path(tmp.name) / "data"
        orders._pamiec_agentow.clear()


class OdczytAgentow(Podstawa):
    def test_agent_ma_stan_koszt_tury_i_konto_modelu(self) -> None:
        _agent(self.cache, 1, budget_usd=10, max_turns=50)
        a = orders.agenci(self.cache)[0]
        self.assertEqual((a["id"], a["stan"], a["tur"], a["koszt_usd"], a["budzet_usd"], a["max_tur"], a["konto_modelu"]), (f"danaco-official:{SESJA}:1", "pracuje", 4, 2.5, 10, 50, "konto-3"))
        self.assertEqual(a["stan_nazwa"], "Pracuje")
        self.assertGreaterEqual(a["czas_s"], 599)

    def test_pracuje_bez_zywego_procesu_to_blad_jak_w_programie_zespolu(self) -> None:
        _agent(self.cache, 1, pid_runnera=2 ** 22 + 7)
        a = orders.agenci(self.cache)[0]
        self.assertEqual(a["stan"], "blad")
        self.assertIn("bez zapisu stanu", a["blad"])

    def test_zakonczony_agent_ma_czas_do_konca(self) -> None:
        _agent(self.cache, 1, stan="gotowy", start=orders.teraz_iso(TERAZ - 300), koniec=orders.teraz_iso(TERAZ - 100), pid_runnera=None)
        self.assertEqual(orders.agenci(self.cache)[0]["czas_s"], 200)

    def test_trzy_konta_najnowsi_pierwsi_i_pomijanie_profilu(self) -> None:
        _agent(self.cache, 1, start="2026-10-14T01:00:00Z")
        _agent(self.cache, 1, konto="danaco-agent", start="2026-10-14T05:00:00Z")
        _agent(self.cache, 1, konto="danaco-diagnostic-agent", start="2026-10-14T03:00:00Z")
        (self.cache / "accounts" / "danaco-official" / "agenci-w-tle" / "profil-cli").mkdir()
        self.assertEqual([a["konto"] for a in orders.agenci(self.cache)], ["danaco-agent", "danaco-diagnostic-agent", "danaco-official"])

    def test_dawna_nazwa_konta_asystenta_jest_tlumaczona_w_identyfikatorze_agenta(self) -> None:
        self.assertEqual(orders.rozbierz_id_agenta(f"danaco-diagnostic:{SESJA}:2"), ("danaco-diagnostic-agent", SESJA, 2))
        self.assertEqual(orders.rozbierz_id_agenta(f"danaco-diagnostic-agent:{SESJA}:2"), ("danaco-diagnostic-agent", SESJA, 2))
        for zly in ("danaco-diagnostic-service:%s:2" % SESJA, "admin:%s:2" % SESJA):
            with self.subTest(identyfikator=zly), self.assertRaises(orders.BladZlecen):
                orders.rozbierz_id_agenta(zly)
        # Agenci katalogu pod dawną nazwą nie są listowani: konta czyta się wyłącznie pod nowymi nazwami.
        _agent(self.cache, 1, konto="danaco-diagnostic")
        self.assertEqual(orders.agenci(self.cache), [])

    def test_sekrety_i_podpis_nadzorcy_sa_redagowane(self) -> None:
        _agent(self.cache, 1, zadanie="Użyj token=abcdef123456789 i sk-ant-abcdefghijklmnop123 oraz [Danaco Official Agent — w imieniu Danaco Official]", ostatni_krok="password: tajne12345")
        a = orders.agenci(self.cache)[0]
        for tekst in (a["zadanie"], a["ostatni_krok"]):
            self.assertNotIn("abcdef123456789", tekst)
            self.assertNotIn("sk-ant", tekst)
            self.assertNotIn("tajne12345", tekst)
        self.assertIn("[podpis usunięty]", a["zadanie"])

    def test_zwykla_sciezka_nie_jest_redagowana_jako_sekret(self) -> None:
        self.assertEqual(orders.czysc("/danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic/app/x.py", 200),
                         "/danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic/app/x.py")

    def test_uszkodzony_agent_json_jest_pomijany(self) -> None:
        _agent(self.cache, 1)
        _zapisz(self.cache / "accounts" / "danaco-official" / "agenci-w-tle" / SESJA / "002" / "agent.json", "{nie json")
        self.assertEqual(len(orders.agenci(self.cache)), 1)

    def test_odczyt_jest_pamietany_do_zmiany_pliku(self) -> None:
        katalog = _agent(self.cache, 1)
        with mock.patch.object(orders, "czytaj_json", wraps=orders.czytaj_json) as czytaj:
            orders.agenci(self.cache)
            orders.agenci(self.cache)
            self.assertEqual(czytaj.call_count, 1)
            _zapisz(katalog / "agent.json", {"nr": 1, "typ": "ogolny", "stan": "gotowy", "start": orders.teraz_iso(TERAZ)})
            self.assertEqual(orders.agenci(self.cache)[0]["typ"], "ogolny")

    def test_brak_katalogu_agentow_to_pusta_lista(self) -> None:
        self.assertEqual(orders.agenci(self.cache), [])


class Zlecenia(Podstawa):
    def test_bez_eksportu_zespol_to_agenci_sesji(self) -> None:
        _agent(self.cache, 1, koszt_usd=1.5)
        _agent(self.cache, 2, koszt_usd=2.0, stan="gotowy", pid_runnera=None)
        z = orders.zlecenia(self.cache, orders.agenci(self.cache))
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]["zrodlo"], z[0]["stan"], z[0]["koszt_usd"], z[0]["pracujacych"]), ("agenci", "pracuje", 3.5, 1))

    def test_stan_zespolu_z_agentow(self) -> None:
        _agent(self.cache, 1, stan="gotowy", pid_runnera=None)
        self.assertEqual(orders.zlecenia(self.cache, orders.agenci(self.cache))[0]["stan"], "czeka")
        _agent(self.cache, 1, stan="zatrzymany", pid_runnera=None)
        orders._pamiec_agentow.clear()
        self.assertEqual(orders.zlecenia(self.cache, orders.agenci(self.cache))[0]["stan"], "zatrzymane")
        _agent(self.cache, 1, stan="wstrzymany", pid_runnera=None)
        orders._pamiec_agentow.clear()
        self.assertEqual(orders.zlecenia(self.cache, orders.agenci(self.cache))[0]["stan"], "wstrzymane")

    def test_eksport_work_orders_v1_laczy_agentow_po_nazwie_pliku(self) -> None:
        _agent(self.cache, 1, koszt_usd=1.0)
        _zapisz(self.cache / "system" / "work-orders" / "danaco-official-09ee9d16.json", {
            "version": 1, "order_id": "z-0142", "title": "Przegląd edytora hooków", "state": "running", "budget_usd": 15, "spent_usd": 6.2, "max_minutes": 120, "requested_by": "Danaco Official",
            "roles": [{"role": "Wykonawca", "agent_type": "wykonawca", "agent_nr": 1, "write_scope": "/x/y", "state": "running"}], "no_progress_turns": 5})
        z = orders.zlecenia(self.cache, orders.agenci(self.cache))
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]["zrodlo"], z[0]["tytul"], z[0]["stan"], z[0]["koszt_usd"], z[0]["budzet_usd"], z[0]["limit_minut"], z[0]["zlecajacy"]),
                         ("work-orders", "Przegląd edytora hooków", "pracuje", 6.2, 15, 120, "Danaco Official"))
        self.assertEqual(z[0]["role"][0]["agent"], f"danaco-official:{SESJA}:1")
        self.assertEqual(z[0]["warunki"]["brak_postepu_tur"], 5)
        self.assertEqual(z[0]["agenci"], [f"danaco-official:{SESJA}:1"])

    def test_eksport_pod_dawna_nazwa_konta_asystenta_laczy_sie_z_agentami_nowego_konta(self) -> None:
        _agent(self.cache, 1, konto="danaco-diagnostic-agent")
        _zapisz(self.cache / "system" / "work-orders" / "danaco-diagnostic-09ee9d16.json", {"version": 1, "order_id": "z-0200", "title": "Zlecenie asystenta", "state": "running"})
        z = orders.zlecenia(self.cache, orders.agenci(self.cache))
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]["konto"], z[0]["zrodlo"], z[0]["agenci"]), ("danaco-diagnostic-agent", "work-orders", [f"danaco-diagnostic-agent:{SESJA}:1"]))

    def test_eksport_jako_lista_zlecen(self) -> None:
        _zapisz(self.cache / "system" / "work-orders" / "danaco-agent-aaaaaaaa.json", {"orders": [{"id": "a", "title": "A", "status": "paused"}, {"id": "b", "title": "B", "status": "done"}]})
        z = orders.zlecenia(self.cache, [])
        self.assertEqual(sorted((x["tytul"], x["stan"]) for x in z), [("A", "wstrzymane"), ("B", "zakonczone")])

    def test_uszkodzony_eksport_nie_psuje_widoku(self) -> None:
        _zapisz(self.cache / "system" / "work-orders" / "danaco-official-09ee9d16.json", "{zepsute")
        _agent(self.cache, 1)
        self.assertEqual(len(orders.zlecenia(self.cache, orders.agenci(self.cache))), 1)

    def test_szczegoly_nieznanego_i_zlego_identyfikatora(self) -> None:
        with self.assertRaises(orders.BladZlecen) as c:
            orders.szczegoly(self.cache, "nie ma")
        self.assertEqual(c.exception.kod, "zle-zadanie")
        with self.assertRaises(orders.BladZlecen) as c:
            orders.szczegoly(self.cache, "danaco-official:brak")
        self.assertEqual(c.exception.kod, "nie-znaleziono")

    def test_szczegoly_zawieraja_agentow_zespolu(self) -> None:
        _agent(self.cache, 1)
        wynik = orders.szczegoly(self.cache, f"danaco-official:{SESJA}")
        self.assertEqual([a["nr"] for a in wynik["agenci"]], [1])


class Sprawy(Podstawa):
    def test_sprawy_v1_tolerancyjnie_otwarte_pierwsze(self) -> None:
        _zapisz(self.cache / "system" / "work-decisions" / "danaco-official-09ee9d16.json", {"decisions": [
            {"id": "d2", "title": "Zamknięta", "status": "resolved", "created_at": "2026-10-14T01:00:00Z"},
            {"id": "d1", "title": "Czy zakres obejmuje nexus?", "body": "Pytanie kontrolera", "status": "open", "created_at": "2026-10-14T03:00:00Z", "agent": "Kontroler"}]})
        s = orders.sprawy(self.cache)
        self.assertEqual([x["id"] for x in s], ["d1", "d2"])
        self.assertTrue(s[0]["otwarta"])
        self.assertFalse(s[1]["otwarta"])
        self.assertEqual((s[0]["sesja"], s[0]["konto"], s[0]["agent"]), ("09ee9d16", "danaco-official", "Kontroler"))

    def test_sprawa_z_pliku_pod_dawna_nazwa_konta_asystenta_ma_nowa_nazwe(self) -> None:
        _zapisz(self.cache / "system" / "work-decisions" / "danaco-diagnostic-09ee9d16.json", {"decisions": [{"id": "d9", "title": "Sprawa asystenta"}]})
        _zapisz(self.cache / "system" / "work-decisions" / "danaco-diagnostic-agent-0a1b2c3d.json", {"decisions": [{"id": "d8", "title": "Nowsza sprawa"}]})
        self.assertEqual(sorted((s["id"], s["konto"], s["sesja"]) for s in orders.sprawy(self.cache)),
                         [("d8", "danaco-diagnostic-agent", "0a1b2c3d"), ("d9", "danaco-diagnostic-agent", "09ee9d16")])

    def test_sprawy_jako_lista_na_gorze_pliku_i_brak_katalogu(self) -> None:
        self.assertEqual(orders.sprawy(self.cache), [])
        _zapisz(self.cache / "system" / "work-decisions" / "x.json", [{"id": "q", "summary": "Coś"}])
        self.assertEqual(orders.sprawy(self.cache)[0]["tytul"], "Coś")


class Widok(Podstawa):
    def test_lista_zbiera_statystyki(self) -> None:
        _agent(self.cache, 1, koszt_usd=3.0, start=orders.teraz_iso(TERAZ))
        _agent(self.cache, 2, koszt_usd=1.0, stan="gotowy", pid_runnera=None, start="2020-01-01T00:00:00Z")
        _zapisz(self.cache / "system" / "work-decisions" / "danaco-official-09ee9d16.json", [{"id": "d", "title": "T"}])
        d = orders.lista(self.cache, self.dane, TERAZ)
        self.assertTrue(d["dostepne"])
        self.assertEqual(d["statystyki"], {"aktywne": 1, "wstrzymane": 0, "czeka_na_decyzje": 1, "agenci_pracujacy": 1, "koszt_dzis_usd": 3.0, "koszt_aktywnych_usd": 3.0})

    def test_serwer_bez_katalogu_stanu(self) -> None:
        self.assertFalse(orders.lista(self.cache / "brak")["dostepne"])

    def test_kolejka_panelu_w_widoku(self) -> None:
        orders.zapisz_w_kolejce(self.dane, {"goal": "Zrób X", "roles": ["wykonawca"], "budget_usd": 5})
        k = orders.lista(self.cache, self.dane)["kolejka"]
        self.assertEqual((k[0]["cel"], k[0]["stan"]), ("Zrób X", "w-kolejce"))

    def test_koszt_na_zywo_rosnie_miedzy_odczytami(self) -> None:
        katalog = _agent(self.cache, 1, koszt_usd=1.0)
        pierwszy = orders.lista(self.cache)["zlecenia"][0]["koszt_usd"]
        _zapisz(katalog / "agent.json", json.loads((katalog / "agent.json").read_text()) | {"koszt_usd": 1.75})
        self.assertGreater(orders.lista(self.cache)["zlecenia"][0]["koszt_usd"], pierwszy)


class Slad(Podstawa):
    def _przebieg(self, katalog: Path, wiersze: list) -> None:
        (katalog / "przebieg.jsonl").write_text("".join(json.dumps(w) + "\n" for w in wiersze), encoding="utf-8")

    def test_zdarzenia_modelu_narzedzi_i_wyniku(self) -> None:
        katalog = _agent(self.cache, 1)
        self._przebieg(katalog, [
            {"type": "user", "zrodlo": "skrzynka", "message": {"role": "user", "content": [{"type": "text", "text": "Zadanie"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Czytam plik"}, {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/a.py"}}]}},
            {"type": "result", "result": "Gotowe, token=abcdef1234567"}])
        wynik = orders.slad(self.cache, f"danaco-official:{SESJA}", 1)
        self.assertEqual([z["rodzaj"] for z in wynik["zdarzenia"]], ["Wiadomość", "Model", "Read", "Wynik"])
        self.assertNotIn("abcdef1234567", json.dumps(wynik))
        self.assertGreater(wynik["przesuniecie"], 0)

    def test_odczyt_przyrostowy_po_przesunieciu(self) -> None:
        katalog = _agent(self.cache, 1)
        self._przebieg(katalog, [{"type": "result", "result": "pierwszy"}])
        p = orders.slad(self.cache, f"danaco-official:{SESJA}", 1)
        with (katalog / "przebieg.jsonl").open("a", encoding="utf-8") as plik:
            plik.write(json.dumps({"type": "result", "result": "drugi"}) + "\n")
        nowe = orders.slad(self.cache, f"danaco-official:{SESJA}", 1, p["przesuniecie"])
        self.assertEqual([z["tekst"] for z in nowe["zdarzenia"]], ["drugi"])

    def test_ogon_ma_najwyzej_200_zdarzen(self) -> None:
        katalog = _agent(self.cache, 1)
        self._przebieg(katalog, [{"type": "result", "result": f"w{i}"} for i in range(500)])
        wynik = orders.slad(self.cache, f"danaco-official:{SESJA}", 1)
        self.assertEqual(len(wynik["zdarzenia"]), 200)
        self.assertEqual(wynik["zdarzenia"][-1]["tekst"], "w499")

    def test_zly_identyfikator_i_brak_przebiegu(self) -> None:
        for sesja, nr in (("root:x", 1), (f"danaco-official:{SESJA}", "a"), ("danaco-official:../etc", 1)):
            with self.assertRaises(orders.BladZlecen) as c:
                orders.slad(self.cache, sesja, nr)
            self.assertEqual(c.exception.kod, "zle-zadanie")
        _agent(self.cache, 1)
        with self.assertRaises(orders.BladZlecen) as c:
            orders.slad(self.cache, f"danaco-official:{SESJA}", 1)
        self.assertEqual(c.exception.kod, "nie-znaleziono")


class ProgramZespolu(Podstawa):
    def setUp(self) -> None:
        super().setUp()
        self.plik = Path(self.cache).parent / "background_agents.py"
        self.plik.write_text("# atrapa\n", encoding="utf-8")
        mock.patch.dict(os.environ, {orders.ZMIENNA_PROGRAMU_ZESPOLU: str(self.plik)}).start()
        self.addCleanup(mock.patch.stopall)

    def test_zatrzymanie_przez_systemd_run_na_koncie_agenta(self) -> None:
        with mock.patch.object(orders, "uruchom", return_value=(0, "ok\n", "")) as u:
            orders.zatrzymaj_agenta(f"danaco-agent:{SESJA}:3")
        argv = u.call_args.args[0]
        self.assertEqual(argv[0], "systemd-run")
        self.assertIn("--uid=danaco-agent", argv)
        self.assertEqual(argv[argv.index("-I") + 2:], ["zatrzymaj", SESJA, "3"])

    def test_wiadomosc_przekazuje_tresc_jako_jeden_argument(self) -> None:
        with mock.patch.object(orders, "uruchom", return_value=(0, "", "")) as u:
            orders.wyslij_wiadomosc(f"danaco-official:{SESJA}:2", "do not touch; rm -rf x")
        self.assertEqual(u.call_args.args[0][-1], "do not touch; rm -rf x")

    def test_brak_wstrzymania_w_programie_zespolu_to_czytelny_blad(self) -> None:
        with mock.patch.object(orders, "uruchom", return_value=(2, "", "Użycie: ...")):
            with self.assertRaises(orders.BladZlecen) as c:
                orders.wstrzymaj_agenta(f"danaco-official:{SESJA}:1")
        self.assertEqual(c.exception.kod, "niedostepne")
        self.assertIn("wstrzymywania", c.exception.komunikat)

    def test_dawna_zmienna_srodowiska_jest_czytana_zapasowo(self) -> None:
        with mock.patch.dict(os.environ, {orders.ZMIENNA_PROGRAMU_ZESPOLU_DAWNA: str(self.plik)}):
            os.environ.pop(orders.ZMIENNA_PROGRAMU_ZESPOLU, None)
            self.assertEqual(orders.program_zespolu(), self.plik)
            os.environ[orders.ZMIENNA_PROGRAMU_ZESPOLU] = str(self.plik.parent / "nie-ma-takiego.py")
            self.assertIsNone(orders.program_zespolu(), "nowa zmienna ma pierwszeństwo przed dawną")

    def test_blad_programu_zespolu_i_jego_brak(self) -> None:
        with mock.patch.object(orders, "uruchom", return_value=(1, "", "Podagent #9 nie istnieje")):
            with self.assertRaises(orders.BladZlecen) as c:
                orders.zatrzymaj_agenta(f"danaco-official:{SESJA}:9")
        self.assertEqual(c.exception.kod, "blad-wykonania")
        self.plik.unlink()
        with self.assertRaises(orders.BladZlecen) as c:
            orders.zatrzymaj_agenta(f"danaco-official:{SESJA}:9")
        self.assertEqual(c.exception.kod, "cel-niedozwolony")

    def test_zly_identyfikator_agenta(self) -> None:
        for zly in ("danaco-official:x", "root:a:1", "danaco-official:../a:1", 5, None):
            with self.assertRaises(orders.BladZlecen):
                orders.rozbierz_id_agenta(zly)


class Nadzor(Podstawa):
    def test_alarm_budzetu_od_80_procent_i_100(self) -> None:
        _agent(self.cache, 1, koszt_usd=8.5, budget_usd=10)
        _agent(self.cache, 2, koszt_usd=10.2, budget_usd=10)
        _agent(self.cache, 3, koszt_usd=2.0, budget_usd=10)
        k = orders_supervision.kontrole(orders.lista(self.cache, None, TERAZ), TERAZ)
        stany = {x["klucz"].rsplit("-", 1)[-1]: x["stan"] for x in k if "budget" in x["klucz"]}
        self.assertEqual(stany, {"1": "uwaga", "2": "blad"})
        self.assertIn("85 %", next(x["tekst"] for x in k if x["klucz"].endswith("-1")))

    def test_brak_postepu_pracujacego_agenta(self) -> None:
        katalog = _agent(self.cache, 1)
        (katalog / "przebieg.jsonl").write_text("{}\n")
        os.utime(katalog / "przebieg.jsonl", (TERAZ - 1200, TERAZ - 1200))
        k = orders_supervision.kontrole(orders.lista(self.cache, None, TERAZ), TERAZ)
        self.assertEqual([x["stan"] for x in k if "stall" in x["klucz"]], ["uwaga"])

    def test_sprawa_czekajaca_na_danaco_official_to_alarm(self) -> None:
        _zapisz(self.cache / "system" / "work-decisions" / "danaco-official-09ee9d16.json", {"decisions": [{"id": "d1", "title": "Zakres?"}]})
        k = orders_supervision.kontrole(orders.lista(self.cache, None, TERAZ), TERAZ)
        self.assertEqual((k[0]["nazwa"], k[0]["stan"]), ("Sprawa czeka na Danaco Official", "uwaga"))

    def test_bez_problemow_jedna_kontrola_ok(self) -> None:
        _agent(self.cache, 1, stan="gotowy", pid_runnera=None, koszt_usd=9, budget_usd=10)
        k = orders_supervision.kontrole(orders.lista(self.cache, None, TERAZ), TERAZ)
        self.assertEqual([(x["klucz"], x["stan"]) for x in k], [("orders", "ok")])

    def test_plik_kontroli_przechodzi_odczyt_monitora_aplikacji(self) -> None:
        _agent(self.cache, 1, koszt_usd=9, budget_usd=10)
        nadzor = orders_supervision.Nadzor(self.cache, self.dane)
        self.assertTrue(nadzor.krok(TERAZ))
        wynik = kontrole_zewnetrzne.wczytaj(self.dane / "kontrole" / "zlecenia.json", TERAZ)
        self.assertIsNone(wynik["blad"])
        self.assertEqual([k["stan"] for k in wynik["kontrole"]], ["uwaga"])

    def test_plik_stanu_ok_jest_czytelny_i_nie_daje_alarmu(self) -> None:
        """U-B1: stan „ok” bez rady nie może dawać alarmu krytycznego „wynik kontroli nieczytelny”."""
        _agent(self.cache, 1, stan="gotowy", pid_runnera=None, koszt_usd=1, budget_usd=10)
        nadzor = orders_supervision.Nadzor(self.cache, self.dane)
        self.assertTrue(nadzor.krok(TERAZ))
        zapis = json.loads((self.dane / "kontrole" / "zlecenia.json").read_text())
        self.assertNotEqual(zapis["kontrole"][0].get("rada"), "")
        wynik = kontrole_zewnetrzne.wczytaj(self.dane / "kontrole" / "zlecenia.json", TERAZ)
        self.assertIsNone(wynik["blad"])
        self.assertEqual([(k["stan"], k["rada"]) for k in wynik["kontrole"]], [("ok", None)])

    def test_krok_zapisuje_tylko_przy_zmianie_i_odswieza_co_30_s(self) -> None:
        katalog = _agent(self.cache, 1)
        nadzor = orders_supervision.Nadzor(self.cache, self.dane)
        self.assertTrue(nadzor.krok(TERAZ))
        self.assertFalse(nadzor.krok(TERAZ + 5))
        self.assertTrue(nadzor.krok(TERAZ + 31))
        _zapisz(katalog / "agent.json", json.loads((katalog / "agent.json").read_text()) | {"koszt_usd": 99, "budget_usd": 100})
        self.assertTrue(nadzor.krok(TERAZ + 36))

    def test_serwer_bez_katalogu_stanu_nic_nie_zapisuje(self) -> None:
        nadzor = orders_supervision.Nadzor(self.cache / "brak", self.dane)
        self.assertFalse(nadzor.krok(TERAZ))
        self.assertFalse((self.dane / "kontrole").exists())


class AkcjeZlecen(Podstawa):
    def setUp(self) -> None:
        super().setUp()
        self.plik = Path(self.cache).parent / "background_agents.py"
        self.plik.write_text("# atrapa\n", encoding="utf-8")
        mock.patch.dict(os.environ, {orders.ZMIENNA_PROGRAMU_ZESPOLU: str(self.plik)}).start()
        mock.patch.object(orders, "CACHE", self.cache).start()
        self.addCleanup(mock.patch.stopall)
        self.ustawienia = SimpleNamespace(katalog_danych=self.dane)
        self.wywolania: list[list[str]] = []

        def uruchom(argv, czas_s=30.0):
            self.wywolania.append(argv)
            time.sleep(0.2)
            return 0, "ok", ""

        mock.patch.object(orders, "uruchom", uruchom).start()

    def test_wszystkie_akcje_sa_zarejestrowane_i_unikalne(self) -> None:
        self.assertEqual(len(orders_actions.AKCJE), 7)
        for akcja in orders_actions.AKCJE:
            self.assertIn(akcja, akcje.AKCJE)
            self.assertIn(akcja, akcje_zarzadzania.WALIDATORY)
        self.assertEqual(len(akcje.AKCJE), len(set(akcje.AKCJE)))

    def test_walidacja_celu(self) -> None:
        w = orders_actions.waliduj_cel
        self.assertEqual(w("stop-all-agents", None), {})
        with self.assertRaises(BladAkcji):
            w("stop-all-agents", {"x": 1})
        self.assertEqual(w("stop-order", {"id": f"danaco-official:{SESJA}"}), {"id": f"danaco-official:{SESJA}"})
        self.assertEqual(w("pause-order", {"agent": f"danaco-official:{SESJA}:1"}), {"agent": f"danaco-official:{SESJA}:1"})
        for zly in ({}, {"id": "a b"}, {"agent": "root:a:1"}, {"id": "a", "agent": "b"}, "tekst"):
            with self.assertRaises(BladAkcji, msg=str(zly)):
                w("stop-order", zly)
        self.assertEqual(w("message-agent", {"agent": f"danaco-official:{SESJA}:1", "text": "  cześć  "})["text"], "cześć")
        for zly in ({"agent": f"danaco-official:{SESJA}:1", "text": ""}, {"agent": f"danaco-official:{SESJA}:1", "text": "x" * 4001}, {"agent": f"danaco-official:{SESJA}:1"}):
            with self.assertRaises(BladAkcji):
                w("message-agent", zly)

    def test_walidacja_nowego_zlecenia(self) -> None:
        w = orders_actions.waliduj_cel
        ok = {"goal": "Przejrzyj config_hooks.py", "roles": ["wykonawca", "weryfikator"], "budget_usd": 15, "effort": "high", "max_turns": 80, "max_minutes": 120, "no_progress_turns": 5, "write_scope": ["/a/b"], "worktree": True}
        self.assertEqual(w("run-order", ok), ok | {"budget_usd": 15.0})
        for zmiana in ({"goal": "ab"}, {"roles": []}, {"roles": ["hakerzy"]}, {"roles": ["ogolny"] * 9}, {"budget_usd": 0}, {"budget_usd": 501}, {"budget_usd": True}, {"effort": "ultra"}, {"max_turns": 0}, {"max_turns": 1.5},
                       {"max_minutes": 1}, {"write_scope": ["wzgledna"]}, {"write_scope": ["/a/../b"]}, {"write_scope": "/a"}, {"worktree": "tak"}, {"nieznane": 1}):
            with self.assertRaises(BladAkcji, msg=str(zmiana)):
                w("run-order", ok | zmiana)
        with self.assertRaises(BladAkcji):
            w("run-order", {"goal": "Cel zlecenia", "roles": ["ogolny"]})

    def test_akcja_run_order_zapisuje_pozycje_kolejki_i_nie_uruchamia_agenta(self) -> None:
        cel = orders_actions.waliduj_cel("run-order", {"goal": "Zrób coś", "roles": ["wykonawca"], "budget_usd": 5, "write_scope": ["/a"]})
        opis = orders_actions.przygotuj(None, self.ustawienia, "run-order", cel)
        self.assertEqual(opis.ryzyko, "srednie")
        wynik = orders_actions.wykonaj(None, self.ustawienia, "run-order", cel)
        self.assertTrue(wynik["szczegoly"]["kolejka"])
        wpis = json.loads((self.dane / "orders" / "queue" / f"{wynik['szczegoly']['id']}.json").read_text())
        self.assertEqual((wpis["version"], wpis["requested_by"], wpis["goal"], wpis["write_scope"], wpis["budget_usd"]), (1, "panel", "Zrób coś", ["/a"], 5.0))
        self.assertEqual(self.wywolania, [])

    def test_akcja_stop_order_zatrzymuje_pracujacych_agentow_zespolu(self) -> None:
        _agent(self.cache, 1)
        _agent(self.cache, 2)
        _agent(self.cache, 3, stan="gotowy", pid_runnera=None)
        cel = {"id": f"danaco-official:{SESJA}"}
        opis = orders_actions.przygotuj(None, self.ustawienia, "stop-order", cel)
        self.assertEqual(opis.ryzyko, "srednie")
        self.assertEqual(sorted(dict(opis.szczegoly)["Pracujących agentów"].split(", ")), ["1 wykonawca", "2 wykonawca"])
        wynik = orders_actions.wykonaj(None, self.ustawienia, "stop-order", cel)
        self.assertEqual(len(self.wywolania), 2)
        self.assertTrue(all("zatrzymaj" in w for w in self.wywolania))
        self.assertIn("2 z 2", wynik["komunikat"])

    def test_akcja_stop_order_bez_pracujacych_i_po_zniknieciu_zlecenia(self) -> None:
        _agent(self.cache, 1, stan="gotowy", pid_runnera=None)
        with self.assertRaises(BladAkcji) as c:
            orders_actions.przygotuj(None, self.ustawienia, "stop-order", {"id": f"danaco-official:{SESJA}"})
        self.assertEqual(c.exception.kod, "cel-zmienil-sie")
        with self.assertRaises(BladAkcji) as c:
            orders_actions.przygotuj(None, self.ustawienia, "stop-order", {"id": "danaco-official:nie-ma"})
        self.assertEqual(c.exception.kod, "cel-zmienil-sie")

    def test_stop_wszystkich_jest_rownolegly_i_konczy_sie_w_20_s(self) -> None:
        for nr in range(1, 9):
            _agent(self.cache, nr, konto="danaco-official" if nr % 2 else "danaco-agent")
        opis = orders_actions.przygotuj(None, self.ustawienia, "stop-all-agents", {})
        self.assertEqual(opis.ryzyko, "wysokie")
        start = time.monotonic()
        wynik = orders_actions.wykonaj(None, self.ustawienia, "stop-all-agents", {})
        czas = time.monotonic() - start
        self.assertLess(czas, orders.CZAS_STOP_WSZYSTKICH_S)
        self.assertLess(czas, 1.0, "wywołania mają iść równolegle (8 × 0,2 s)")
        self.assertEqual(len(self.wywolania), 8)
        self.assertIn("8 z 8", wynik["komunikat"])
        self.assertLess(wynik["szczegoly"]["czas_s"], 20)

    def test_stop_wszystkich_bez_pracujacych_to_odmowa(self) -> None:
        with self.assertRaises(BladAkcji):
            orders_actions.przygotuj(None, self.ustawienia, "stop-all-agents", {})

    def test_wiadomosc_do_agenta(self) -> None:
        _agent(self.cache, 1)
        cel = orders_actions.waliduj_cel("message-agent", {"agent": f"danaco-official:{SESJA}:1", "text": "Skup się na testach"})
        self.assertEqual(orders_actions.przygotuj(None, self.ustawienia, "message-agent", cel).ryzyko, "niskie")
        orders_actions.wykonaj(None, self.ustawienia, "message-agent", cel)
        self.assertEqual(self.wywolania[0][-4:], ["napisz", SESJA, "1", "Skup się na testach"])

    def test_wstrzymanie_zglasza_brak_funkcji_programu_zespolu_bez_zmian(self) -> None:
        _agent(self.cache, 1)
        mock.patch.object(orders, "uruchom", return_value=(2, "", "Użycie")).start()
        with self.assertRaises(BladAkcji) as c:
            orders_actions.wykonaj(None, self.ustawienia, "pause-order", {"id": f"danaco-official:{SESJA}"})
        self.assertEqual(c.exception.kod, "niedostepne")

    def test_wznowienie_i_wstrzymanie_wolaja_program_zespolu(self) -> None:
        _agent(self.cache, 1)
        orders_actions.wykonaj(None, self.ustawienia, "pause-order", {"id": f"danaco-official:{SESJA}"})
        _agent(self.cache, 2, stan="wstrzymany", pid_runnera=None)
        orders_actions.wykonaj(None, self.ustawienia, "resume-order", {"id": f"danaco-official:{SESJA}"})
        self.assertEqual([w[-3] for w in self.wywolania], ["wstrzymaj", "wznow", "wznow"])

    def test_przejecie_zatrzymuje_i_zwraca_polecenie_bez_uruchamiania_go(self) -> None:
        _agent(self.cache, 1)
        wynik = orders_actions.wykonaj(None, self.ustawienia, "takeover-order", {"id": f"danaco-official:{SESJA}"})
        self.assertEqual(wynik["szczegoly"]["polecenia"], [f"danaco-session-takeover --info danaco-official:{SESJA}:1"])
        self.assertEqual(len(self.wywolania), 1)
        self.assertIn("zatrzymaj", self.wywolania[0])

    def test_wszystkie_akcje_bez_programu_zespolu_sa_odmowa(self) -> None:
        self.plik.unlink()
        _agent(self.cache, 1)
        for akcja, cel in (("stop-order", {"id": f"danaco-official:{SESJA}"}), ("stop-all-agents", {}), ("message-agent", {"agent": f"danaco-official:{SESJA}:1", "text": "x"})):
            with self.assertRaises(BladAkcji, msg=akcja) as c:
                orders_actions.przygotuj(None, self.ustawienia, akcja, cel)
            self.assertEqual(c.exception.kod, "cel-niedozwolony")

    def test_serwer_bez_stanu_agentow_to_odmowa(self) -> None:
        mock.patch.object(orders, "CACHE", self.cache / "brak").start()
        with self.assertRaises(BladAkcji) as c:
            orders_actions.przygotuj(None, self.ustawienia, "stop-all-agents", {})
        self.assertEqual(c.exception.kod, "cel-niedozwolony")


class Interfejs(unittest.TestCase):
    def test_pakiet_narzedzi_zawiera_komponent_zlecen(self) -> None:
        self.assertIn("komponenty/config-orders/config-orders.js", skladanie_interfejsu.PAKIETY_NA_ZADANIE["narzedzia"])
        szablon = Path(__file__).resolve().parents[1] / "szablon" / "index.html"
        kod = skladanie_interfejsu.zloz_pakiet(szablon, "narzedzia")
        self.assertIn("function widokZlecen", kod)
        self.assertIn("pobierzZlecenia", kod)

    def test_komponent_nie_ma_important_i_uzywa_zmiennych_motywu(self) -> None:
        katalog = Path(__file__).resolve().parents[1] / "szablon" / "komponenty" / "config-orders"
        css = (katalog / "config-orders.css").read_text(encoding="utf-8")
        self.assertNotIn("!important", css)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,8}\b")
        self.assertIn("var(--linia)", css)
        self.assertTrue((katalog / "README.md").is_file())

    def test_strona_glowna_nie_zawiera_kodu_komponentu(self) -> None:
        szablon = Path(__file__).resolve().parents[1] / "szablon" / "index.html"
        strona = skladanie_interfejsu.zloz_szablon(szablon)
        self.assertNotIn("function widokZlecen", strona)
        self.assertIn("config-orders-statystyki", strona)


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        from danaco_diagnostic import serwer

        domena = importlib.import_module("danaco_diagnostic.domeny.zlecenia")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), serwer.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(serwer.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")


if __name__ == "__main__":
    unittest.main()
