"""Koszty i limity: cennik, liczenie z `usage` z deduplikacją po `message.id`, agregacja przyrostowa, konta modelu, limity i alarmy, formularz limitów ze schematu."""

import json
import re
import tracemalloc
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import config_limits, config_zakres, config_zasoby, costs, kontrole_zewnetrzne, skladanie_interfejsu
from danaco_diagnostic.uwierzytelnianie import BladAkcji

KATALOG_PROGRAMU = Path(__file__).resolve().parents[2]
CENNIK = {**costs.CENNIK_WBUDOWANY, "zrodlo": "wbudowany"}
TERAZ = 1_791_972_000.0  # 2026-10-14 08:40 UTC


def odpowiedz(mid: str, out: int, model: str = "claude-sonnet-5-5", i: int = 100, cr: int = 0, cw1h: int = 0, ts: str = "2026-10-14T08:00:00Z", typ: str = "assistant") -> str:
    usage = {"input_tokens": i, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw1h,
             "cache_creation": {"ephemeral_1h_input_tokens": cw1h, "ephemeral_5m_input_tokens": 0}}
    return json.dumps({"type": typ, "timestamp": ts, "uuid": f"u-{mid}-{out}", "message": {"id": mid, "model": model, "usage": usage, "content": [{"type": "text", "text": "x"}]}}) + "\n"


class Cennik(unittest.TestCase):
    def test_koszt_sonnet_i_opus_z_zapisem_cache_godzinnym(self) -> None:
        usage = {"input_tokens": 1000, "output_tokens": 2000, "cache_read_input_tokens": 10000, "cache_creation_input_tokens": 5000, "cache_creation": {"ephemeral_1h_input_tokens": 5000}}
        self.assertAlmostEqual(costs.koszt_odpowiedzi("sonnet-5-5", usage, CENNIK), 0.043, places=6)
        self.assertAlmostEqual(costs.koszt_odpowiedzi("opus-5-5", usage, CENNIK), 0.086, places=6)

    def test_zapis_cache_bez_rozbicia_liczy_sie_jak_piecio_minutowy(self) -> None:
        usage = {"cache_creation_input_tokens": 4000}
        self.assertAlmostEqual(costs.koszt_odpowiedzi("sonnet-5-5", usage, CENNIK), 0.01, places=6)

    def test_zgodnosc_z_cli_do_centa(self) -> None:
        """Przykład z regresji: CLI podaje 1,45 USD (costUSD 1,4535); panel musi dać tę samą kwotę po zaokrągleniu do centa."""
        usage = {"input_tokens": 250_000, "output_tokens": 31_350, "cache_read_input_tokens": 2_000_000, "cache_creation_input_tokens": 110_000, "cache_creation": {"ephemeral_1h_input_tokens": 110_000}}
        kwota = costs.koszt_odpowiedzi("sonnet-5-5", usage, CENNIK)
        self.assertAlmostEqual(kwota, 1.4535, places=6)
        self.assertEqual(round(kwota, 2), 1.45)

    def test_model_spoza_cennika_liczony_stawkami_domyslnymi_i_oznaczony(self) -> None:
        self.assertEqual(costs.etykieta_modelu("claude-weird-9", CENNIK), "inny:weird-9")
        usage = {"input_tokens": 1_000_000}
        self.assertEqual(costs.koszt_odpowiedzi("inny:weird-9", usage, CENNIK), 2.0)

    def test_modele_syntetyczne_pomijane(self) -> None:
        for model in ("<synthetic>", "", None):
            self.assertIsNone(costs.etykieta_modelu(model, CENNIK))

    def test_etykiety_znanych_modeli(self) -> None:
        for model, oczekiwana in (("claude-opus-5-5", "opus-5-5"), ("claude-sonnet-5-5[1m]", "sonnet-5-5"), ("claude-opus-4-8", "opus-4-8"), ("claude-haiku-4-5", "haiku")):
            self.assertEqual(costs.etykieta_modelu(model, CENNIK), oczekiwana)

    def test_kolejnosc_zrodel_cennika_config_kopia_wbudowany(self) -> None:
        with TemporaryDirectory() as t:
            korzen, kopia = Path(t) / "config", Path(t) / "kopia.json"
            plik = korzen / costs.SCIEZKA_CENNIKA
            plik.parent.mkdir(parents=True)
            wlasny = {"default_model": "m", "models": {"m": {"input": 1, "output": 2, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0}}}
            plik.write_text(json.dumps(wlasny), encoding="utf-8")
            kopia.write_text(json.dumps(CENNIK), encoding="utf-8")
            self.assertEqual(costs.wczytaj_cennik(korzen, kopia)["zrodlo"], "danaco-config")
            plik.write_text("{zepsuty", encoding="utf-8")
            self.assertEqual(costs.wczytaj_cennik(korzen, kopia)["zrodlo"], "kopia-robocza")
            kopia.write_text(json.dumps({"models": {}}), encoding="utf-8")
            self.assertEqual(costs.wczytaj_cennik(korzen, kopia)["zrodlo"], "wbudowany")

    def test_cennik_w_kontrakcie_czesci_a_jest_czytany_i_daje_te_same_stawki(self) -> None:
        a = {"version": 1, "unknown_model_rates": "sonnet-5-5", "models": {
            "sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_creation": 4.0, "cache_creation_5m": 2.5},
            "opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_creation": 8.0, "cache_creation_5m": 5.0}}}
        with TemporaryDirectory() as t:
            korzen = Path(t) / "config"
            plik = korzen / costs.SCIEZKA_CENNIKA
            plik.parent.mkdir(parents=True)
            plik.write_text(json.dumps(a), encoding="utf-8")
            cennik = costs.wczytaj_cennik(korzen, Path(t) / "brak.json")
        self.assertEqual((cennik["zrodlo"], cennik["default_model"]), ("danaco-config", "sonnet-5-5"))
        wbudowany = costs.CENNIK_WBUDOWANY["models"]
        for model in ("sonnet-5-5", "opus-5-5"):
            for pole in costs.POLA_STAWKI:
                self.assertEqual(cennik["models"][model][pole], wbudowany[model][pole], f"{model} {pole}")
        usage = {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 10000, "cache_creation": {"ephemeral_1h_input_tokens": 2000}}
        self.assertAlmostEqual(costs.koszt_odpowiedzi("opus-5-5", usage, cennik), costs.koszt_odpowiedzi("opus-5-5", usage, {"default_model": "opus-5-5", "models": wbudowany}), places=9)

    def test_plik_startowy_cennika_zgadza_sie_z_wbudowanym_i_ma_adnotacje(self) -> None:
        kopia = json.loads((KATALOG_PROGRAMU / "diagnostic-config" / "cost-rates.json").read_text(encoding="utf-8"))
        self.assertTrue(costs._cennik_poprawny(kopia))
        self.assertEqual(kopia["models"], costs.CENNIK_WBUDOWANY["models"])
        self.assertIn("KOPIA ROBOCZA", kopia["_adnotacja"])
        self.assertEqual(costs.wczytaj_cennik(None)["zrodlo"], "kopia-robocza")


class LiczenieZTranskryptow(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.katalog = Path(self._tmp.name)
        self.opis = {"konto": "danaco-official", "zrodlo": "sesja", "sesja": "s1", "podagent": False, "projekt": "-p"}

    def przetworz(self, agregator: costs.Agregator, plik: Path, opis: dict | None = None) -> None:
        agregator.przetworz_plik(plik, opis or self.opis)

    def test_bloki_jednej_odpowiedzi_licza_sie_raz_z_najwiekszym_output(self) -> None:
        plik = self.katalog / "s1.jsonl"
        plik.write_text(odpowiedz("m1", 5) + odpowiedz("m1", 30) + odpowiedz("m1", 30) + odpowiedz("m2", 10), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        sesje, _ = a.migawka()
        s = sesje["danaco-official/s1"]
        self.assertEqual((s["tury"], s["tokeny"]["o"], s["tokeny"]["i"]), (2, 40, 200))
        self.assertAlmostEqual(s["usd"], (200 * 2 + 40 * 10) / 1e6, places=9)

    def test_bez_deduplikacji_koszt_bylby_wiekszy(self) -> None:
        """Ten sam wsad policzony naiwnie (każdy wiersz) kosztuje więcej: dowód, po co dedupikacja po message.id."""
        wiersze = [odpowiedz("m1", 5), odpowiedz("m1", 30), odpowiedz("m1", 30)]
        naiwnie = sum(costs.koszt_odpowiedzi("sonnet-5-5", json.loads(w)["message"]["usage"], CENNIK) for w in wiersze)
        plik = self.katalog / "s1.jsonl"
        plik.write_text("".join(wiersze), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        self.assertGreater(naiwnie, a.migawka()[0]["danaco-official/s1"]["usd"] * 2)

    def test_przyrostowo_tyle_samo_co_za_jednym_razem(self) -> None:
        wiersze = [odpowiedz(f"m{n}", 10 + n, cr=500 * n, ts=f"2026-10-1{n % 2 + 3}T08:00:00Z") for n in range(1, 9)]
        calosc = self.katalog / "calosc.jsonl"
        calosc.write_text("".join(wiersze), encoding="utf-8")
        a1 = costs.Agregator(CENNIK)
        self.przetworz(a1, calosc, {**self.opis, "sesja": "x"})
        czesciowo = self.katalog / "x.jsonl"
        a2 = costs.Agregator(CENNIK)
        for kawalek in (wiersze[:3], wiersze[3:5], wiersze[5:]):
            with czesciowo.open("a", encoding="utf-8") as f:
                f.write("".join(kawalek))
            a2 = costs.Agregator(CENNIK, json.loads(json.dumps(a2.stan())))
            self.przetworz(a2, czesciowo, {**self.opis, "sesja": "x"})
        s1, d1 = a1.migawka()
        s2, d2 = a2.migawka()
        self.assertAlmostEqual(s1["danaco-official/x"]["usd"], s2["danaco-official/x"]["usd"], places=9)
        self.assertEqual(s1["danaco-official/x"]["tury"], s2["danaco-official/x"]["tury"])
        self.assertEqual({d: round(v["usd"], 9) for d, v in d1.items()}, {d: round(v["usd"], 9) for d, v in d2.items()})

    def test_niedokonczony_wiersz_czeka_na_nowa_linie(self) -> None:
        plik = self.katalog / "s1.jsonl"
        pelny = odpowiedz("m2", 20)
        plik.write_text(odpowiedz("m1", 10) + pelny[:-1], encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        self.assertEqual(a.migawka()[0]["danaco-official/s1"]["tury"], 1)
        with plik.open("a", encoding="utf-8") as f:
            f.write("\n")
        self.przetworz(a, plik)
        self.assertEqual(a.migawka()[0]["danaco-official/s1"]["tury"], 2)

    def test_ostatnia_odpowiedz_liczy_sie_w_migawce_ale_nie_w_stanie_trwalym(self) -> None:
        plik = self.katalog / "s1.jsonl"
        plik.write_text(odpowiedz("m1", 10) + odpowiedz("m2", 20), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        self.assertEqual(a.migawka()[0]["danaco-official/s1"]["tury"], 2)
        self.assertEqual(a.sesje["danaco-official/s1"]["tury"], 1)
        with plik.open("a", encoding="utf-8") as f:
            f.write(odpowiedz("m3", 5))
        self.przetworz(a, plik)
        self.assertEqual(a.migawka()[0]["danaco-official/s1"]["tury"], 3)

    def test_podagenci_wchodza_do_kosztu_sesji(self) -> None:
        glowny, sub = self.katalog / "s1.jsonl", self.katalog / "agent-a1.jsonl"
        glowny.write_text(odpowiedz("m1", 100), encoding="utf-8")
        sub.write_text(odpowiedz("a1", 50), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, glowny)
        self.przetworz(a, sub, {**self.opis, "podagent": True})
        s = a.migawka()[0]["danaco-official/s1"]
        self.assertEqual(s["tury"], 2)
        self.assertEqual(s["sub_tury"], 1)
        self.assertAlmostEqual(s["sub_usd"], (100 * 2 + 50 * 10) / 1e6, places=9)
        self.assertGreater(s["usd"], s["sub_usd"])

    def test_wpisy_inne_niz_asystent_oraz_kompakcje_nie_kosztuja(self) -> None:
        plik = self.katalog / "s1.jsonl"
        plik.write_text(json.dumps({"type": "user", "isCompactSummary": True, "message": {"content": "podsumowanie"}}) + "\n" + json.dumps({"type": "system", "subtype": "compact_boundary"}) + "\n"
                        + "{nie json \"assistant\"\n" + odpowiedz("m1", 10, model="<synthetic>") + odpowiedz("m2", 10), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        self.assertEqual(a.migawka()[0]["danaco-official/s1"]["tury"], 1)

    def test_model_nieznany_jest_oznaczony_w_sesji(self) -> None:
        plik = self.katalog / "s1.jsonl"
        plik.write_text(odpowiedz("m1", 10, model="claude-weird-9"), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        self.assertEqual(list(a.migawka()[0]["danaco-official/s1"]["modele"]), ["inny:weird-9"])

    def test_doby_wedlug_znacznika_czasu_odpowiedzi(self) -> None:
        plik = self.katalog / "s1.jsonl"
        plik.write_text(odpowiedz("m1", 10, ts="2026-10-13T23:59:59Z") + odpowiedz("m2", 10, ts="2026-10-14T00:00:01Z") + odpowiedz("m3", 10, ts="2026-10-14T05:00:00Z"), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        _, dni = a.migawka()
        self.assertEqual((dni["2026-10-13"]["tury"], dni["2026-10-14"]["tury"]), (1, 2))

    def test_plik_krotszy_niz_przesuniecie_jest_czytany_od_poczatku_i_zglasza_przebudowe(self) -> None:
        plik = self.katalog / "s1.jsonl"
        plik.write_text(odpowiedz("m1", 10) + odpowiedz("m2", 10), encoding="utf-8")
        a = costs.Agregator(CENNIK)
        self.przetworz(a, plik)
        self.assertFalse(a.wymaga_przebudowy)
        plik.write_text(odpowiedz("n1", 1), encoding="utf-8")
        self.przetworz(a, plik)
        self.assertEqual(a.pliki[str(plik)]["offset"], plik.stat().st_size)
        self.assertTrue(a.wymaga_przebudowy)

    def test_skrocony_transkrypt_nie_liczy_sie_podwojnie(self) -> None:
        """Transkrypt zastąpiony krótszym plikiem: po przeliczeniu sesja ma tyle tur i taki koszt, jak nowa treść pliku, a nie suma starej i nowej."""
        korzen, dane = self.katalog / "serwer", self.katalog / "dane"
        projekty = korzen / "danaco-users" / "danaco-official" / ".claude" / "projects" / "-p"
        projekty.mkdir(parents=True)
        plik = projekty / "sid1.jsonl"
        plik.write_text(odpowiedz("m1", 10) + odpowiedz("m2", 20) + odpowiedz("m3", 30), encoding="utf-8")
        sesja = next(s for s in costs.agreguj(dane, CENNIK, korzen, teraz=TERAZ)["sesje"] if s["id"] == "danaco-official/sid1")
        self.assertEqual(sesja["tury"], 3)
        plik.write_text(odpowiedz("m1", 10) + odpowiedz("m2", 20), encoding="utf-8")
        wynik = costs.agreguj(dane, CENNIK, korzen, teraz=TERAZ)
        sesja = next(s for s in wynik["sesje"] if s["id"] == "danaco-official/sid1")
        self.assertEqual(sesja["tury"], 2)
        self.assertAlmostEqual(sesja["usd"], (2 * 100 * 2 + (10 + 20) * 10) / 1e6, places=6)
        self.assertEqual(wynik["dni"]["2026-10-14"]["tury"], 2)
        self.assertEqual(costs.agreguj(dane, CENNIK, korzen, teraz=TERAZ)["razem_usd"], wynik["razem_usd"])

    def test_pamiec_agregacji_ponizej_40_mib(self) -> None:
        """Strumieniowe czytanie: 14 MB transkryptu (20 tys. odpowiedzi i duże wyniki narzędzi) nie zwiększa pamięci procesu ponad 40 MiB."""
        plik = self.katalog / "duzy.jsonl"
        wypelnienie = json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": "x" * 4000}]}}) + "\n"
        with plik.open("w", encoding="utf-8") as f:
            for n in range(20_000):
                f.write(odpowiedz(f"m{n}", 10 + n % 50, cr=n))
                if n % 10 == 0:
                    f.write(wypelnienie)
        self.assertGreater(plik.stat().st_size, 10_000_000)
        a = costs.Agregator(CENNIK)
        tracemalloc.start()
        try:
            self.przetworz(a, plik)
            a.migawka()
            _, szczyt = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(szczyt, 40 * 1024 * 1024)
        self.assertEqual(a.migawka()[0]["danaco-official/s1"]["tury"], 20_000)

    def test_przycinanie_usuwa_stare_sesje_i_nieistniejace_pliki(self) -> None:
        a = costs.Agregator(CENNIK)
        a.sesje = {"danaco-official/stara": {**costs._pusta_sesja("danaco-official", "sesja", "-p"), "ostatni": "2026-01-01T00:00:00Z"}, "danaco-official/nowa": {**costs._pusta_sesja("danaco-official", "sesja", "-p"), "ostatni": "2026-10-13T00:00:00Z"}}
        a.dni = {"2026-01-01": costs._pusty_dzien(), "2026-10-13": costs._pusty_dzien()}
        a.pliki = {str(self.katalog / "brak.jsonl"): {"offset": 5, "otwarta": None}}
        a.przytnij(TERAZ)
        self.assertEqual((list(a.sesje), list(a.dni), a.pliki), (["danaco-official/nowa"], ["2026-10-13"], {}))


class UkladKatalogow(unittest.TestCase):
    def test_wykrywanie_transkryptow_sesji_podagentow_i_profili_agentow(self) -> None:
        with TemporaryDirectory() as t:
            korzen = Path(t)
            projekty = korzen / "danaco-users" / "danaco-official" / ".claude" / "projects" / "-danaco-server"
            (projekty / "sid1" / "subagents").mkdir(parents=True)
            (projekty / "sid1.jsonl").write_text("", encoding="utf-8")
            (projekty / "sid1" / "subagents" / "agent-x.jsonl").write_text("", encoding="utf-8")
            profil = korzen / "danaco-cache" / "accounts" / "danaco-official" / "agenci-w-tle" / "sesja9" / "profil-cli" / "projects" / "-p"
            profil.mkdir(parents=True)
            (profil / "aid.jsonl").write_text("", encoding="utf-8")
            katalogi = costs.katalogi_projektow(korzen)
            self.assertEqual([(k, r) for k, r, _ in katalogi], [("danaco-official", "sesja"), ("danaco-official", "agent")])
            pliki = costs.transkrypty(katalogi[0][2])
            self.assertEqual([(p.name, s, sub) for p, s, sub in pliki], [("sid1.jsonl", "sid1", False), ("agent-x.jsonl", "sid1", True)])


class AgregacjaEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.korzen = Path(self._tmp.name) / "serwer"
        self.dane = Path(self._tmp.name) / "dane"
        projekty = self.korzen / "danaco-users" / "danaco-official" / ".claude" / "projects" / "-danaco-server"
        (projekty / "sid1" / "subagents").mkdir(parents=True)
        (projekty / "sid1.jsonl").write_text(odpowiedz("m1", 1000, i=2000, cr=100_000, cw1h=20_000) + odpowiedz("m1", 2000, i=2000, cr=100_000, cw1h=20_000)
                                             + odpowiedz("m2", 500, model="claude-opus-5-5", ts="2026-10-13T23:00:00Z"), encoding="utf-8")
        (projekty / "sid1" / "subagents" / "agent-1.jsonl").write_text(odpowiedz("a1", 300), encoding="utf-8")
        self.transkrypt = projekty / "sid1.jsonl"

    def agreguj(self, wartosci: dict | None = None) -> dict:
        return costs.agreguj(self.dane, CENNIK, self.korzen, teraz=TERAZ, wartosci_limitow=wartosci)

    def oczekiwany_koszt_sesji(self) -> float:
        glowny = (2000 * 2 + 2000 * 10 + 100_000 * 0.1 + 20_000 * 4) / 1e6
        opus = (100 * 4 + 500 * 20) / 1e6
        sub = (100 * 2 + 300 * 10) / 1e6
        return glowny + opus + sub

    def test_sesja_ma_koszt_z_dedupikacja_i_podagentami(self) -> None:
        wynik = self.agreguj()
        sesja = next(s for s in wynik["sesje"] if s["id"] == "danaco-official/sid1")
        self.assertAlmostEqual(sesja["usd"], self.oczekiwany_koszt_sesji(), places=4)
        self.assertEqual(sesja["tury"], 3)
        self.assertAlmostEqual(wynik["razem_usd"], self.oczekiwany_koszt_sesji(), places=4)

    def test_pliki_wynikowe_i_prawa(self) -> None:
        self.agreguj()
        katalog = self.dane / "costs"
        for nazwa in ("current.json", "stan-agregacji.json", "day-2026-10-13.json"):
            self.assertTrue((katalog / nazwa).is_file(), nazwa)
        self.assertEqual((katalog / "stan-agregacji.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual((katalog / "current.json").stat().st_mode & 0o022, 0)
        dzien = json.loads((katalog / "day-2026-10-13.json").read_text(encoding="utf-8"))
        self.assertEqual(dzien["tury"], 1)

    def test_drugie_przejscie_nie_podwaja_kosztu(self) -> None:
        pierwsze = self.agreguj()["razem_usd"]
        self.assertEqual(self.agreguj()["razem_usd"], pierwsze)
        with self.transkrypt.open("a", encoding="utf-8") as f:
            f.write(odpowiedz("m3", 1000))
        trzecie = self.agreguj()["razem_usd"]
        self.assertAlmostEqual(trzecie - pierwsze, (100 * 2 + 1000 * 10) / 1e6, places=4)

    def test_zmiana_zrodla_cennika_przelicza_od_zera(self) -> None:
        self.agreguj()
        inny = {"default_model": "sonnet-5-5", "zrodlo": "danaco-config", "models": {k: {**v, "input": v["input"] * 2, "output": v["output"] * 2, "cache_read": v["cache_read"] * 2,
                                                                                  "cache_write_5m": v["cache_write_5m"] * 2, "cache_write_1h": v["cache_write_1h"] * 2} for k, v in CENNIK["models"].items()}}
        przeliczony = costs.agreguj(self.dane, inny, self.korzen, teraz=TERAZ)
        self.assertAlmostEqual(przeliczony["razem_usd"], 2 * self.oczekiwany_koszt_sesji(), places=4)

    def test_zuzycie_wedlug_sesji_dnia_modelu_konta_i_projektu(self) -> None:
        self.agreguj()
        with mock.patch.object(costs, "odswiez_w_tle"):
            sesje = costs.zuzycie(self.dane, "session", "2026-10-13", "2026-10-14", TERAZ)
            self.assertEqual(sesje["pozycje"][0]["id"], "danaco-official/sid1")
            self.assertAlmostEqual(sesje["razem_usd"], self.oczekiwany_koszt_sesji(), places=4)
            dni = costs.zuzycie(self.dane, "day", "2026-10-13", "2026-10-14", TERAZ)
            self.assertEqual([p["id"] for p in dni["pozycje"]], ["2026-10-14", "2026-10-13"])
            modele = costs.zuzycie(self.dane, "model", "2026-10-13", "2026-10-14", TERAZ)
            self.assertEqual({p["id"] for p in modele["pozycje"]}, {"sonnet-5-5", "opus-5-5"})
            self.assertEqual(costs.zuzycie(self.dane, "account", "2026-10-13", "2026-10-14", TERAZ)["pozycje"][0]["id"], "danaco-official")
            self.assertEqual(costs.zuzycie(self.dane, "project", "2026-10-13", "2026-10-14", TERAZ)["pozycje"][0]["id"], "-danaco-server")

    def test_zakres_dat_i_grupa_sa_walidowane(self) -> None:
        for argumenty in (("zla", None, None), ("session", "2026-13-01", None), ("session", "wczoraj", None), ("session", "2026-10-14", "2026-10-01")):
            with self.assertRaises(costs.BladKosztow, msg=str(argumenty)):
                costs.zuzycie(self.dane, *argumenty, teraz=TERAZ)

    def test_brak_agregacji_to_puste_dane_i_prosba_o_odswiezenie(self) -> None:
        with mock.patch.object(costs, "odswiez_w_tle") as odswiez:
            wynik = costs.zuzycie(self.dane, "session", None, None, TERAZ)
        self.assertTrue(wynik["brak_danych"])
        odswiez.assert_called_once()

    def test_odczyt_starszy_niz_5_minut_prosi_o_odswiezenie(self) -> None:
        self.agreguj()
        with mock.patch.object(costs, "odswiez_w_tle") as odswiez:
            swieze = costs.zuzycie(self.dane, "day", None, None, TERAZ + 60)
            stare = costs.zuzycie(self.dane, "day", None, None, TERAZ + 301)
        self.assertFalse(swieze["stare"])
        self.assertTrue(stare["stare"])
        odswiez.assert_called_once()

    def test_alarmy_trafiaja_do_pliku_monitora_akceptowanego_przez_program(self) -> None:
        wynik = self.agreguj({"defaults.usd": 0.1, "warn_at": 0.8})
        plik = self.dane / "kontrole" / "koszty.json"
        tresc = kontrole_zewnetrzne._czytaj(plik)
        self.assertEqual(tresc["zrodlo"], "koszty")
        stany = {k["klucz"]: k["stan"] for k in tresc["kontrole"]}
        self.assertEqual(sorted(stany.values()), ["ok"])  # przekroczona wartość domyślna pracy nie jest alarmem (zob. `zuzycie_wobec_limitow`)
        for klucz in stany:
            self.assertRegex(klucz, kontrole_zewnetrzne.KLUCZ)
        self.assertGreater(wynik["razem_usd"], 0.1)


class KontaModelu(unittest.TestCase):
    STAN = {"accounts": {
        "konto-1": {"checked_at": 1791972255, "claim": "seven_day", "http": 429, "reset_5h": 1791990000, "reset_7d": 1792263600, "state": "limited", "util_5h": 0.0, "util_7d": 1.0},
        "konto-2": {"checked_at": 1791972256, "claim": "seven_day", "http": 429, "reset_5h": 1791990000, "reset_7d": 1792342800, "state": "limited", "util_5h": 0.0, "util_7d": 1.0},
        "konto-3": {"checked_at": 1791972257, "claim": "five_hour", "http": 200, "reset_5h": 1791976800, "reset_7d": 1792450800, "state": "ok", "util_5h": 0.07, "util_7d": 0.39},
        "konto-4": {"checked_at": 1791972257, "claim": "seven_day", "http": 429, "reset_5h": 1791990000, "reset_7d": 1792263600, "state": "limited", "util_5h": 0.0, "util_7d": 1.0},
        "konto-5": {"checked_at": 1791972258, "claim": "five_hour", "http": 200, "reset_5h": 1791985800, "reset_7d": 1792573200, "state": "ok", "util_5h": 0.23, "util_7d": 0.98},
    }, "host": "danaco-server", "updated_at": 1791972255, "version": 1}

    def plik(self, stan: dict | None = None) -> Path:
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        sciezka = Path(t.name) / "state.json"
        sciezka.write_text(json.dumps(self.STAN if stan is None else stan), encoding="utf-8")
        return sciezka

    def test_piec_kart_z_tymi_samymi_procentami_co_state_json(self) -> None:
        wynik = costs.konta_modelu(self.plik(), TERAZ)
        self.assertEqual([k["id"] for k in wynik["konta"]], [f"konto-{n}" for n in range(1, 6)])
        k3 = wynik["konta"][2]
        self.assertEqual((k3["util_5h"], k3["util_7d"], k3["stan"], k3["limit"]), (0.07, 0.39, "ok", "five_hour"))
        self.assertEqual(k3["reset_5h"], "2026-10-14T11:20:00Z")

    def test_tylko_jedno_wolne_konto_to_alarm_ostatniego_konta(self) -> None:
        wynik = costs.konta_modelu(self.plik(), TERAZ)
        self.assertEqual([k["id"] for k in wynik["konta"] if k["wolne"]], ["konto-3"])
        self.assertEqual(wynik["alarmy"], [{"id": "costs:last-account", "poziom": "uwaga", "tekst": "Zostało tylko jedno dostępne konto modelu."}])

    def test_zadne_wolne_konto_to_alarm_krytyczny(self) -> None:
        stan = json.loads(json.dumps(self.STAN))
        stan["accounts"]["konto-3"].update({"state": "limited", "util_7d": 1.0})
        self.assertEqual(costs.konta_modelu(self.plik(stan), TERAZ)["alarmy"][0]["poziom"], "krytyczne")

    def test_dwa_wolne_konta_bez_alarmu(self) -> None:
        stan = json.loads(json.dumps(self.STAN))
        stan["accounts"]["konto-5"]["util_7d"] = 0.5
        self.assertEqual(costs.konta_modelu(self.plik(stan), TERAZ)["alarmy"], [])

    def test_brak_pliku_stanu(self) -> None:
        wynik = costs.konta_modelu(Path("/nie/ma/state.json"), TERAZ)
        self.assertFalse(wynik["dostepne"])

    def test_stary_odczyt_jest_oznaczony(self) -> None:
        self.assertTrue(costs.konta_modelu(self.plik(), TERAZ + 3600)["stare"])
        self.assertFalse(costs.konta_modelu(self.plik(), TERAZ)["stare"])


class LimityIAlarmy(unittest.TestCase):
    # Pola kontraktu części A (`limits.json`): koszt jednej pracy, budżet zespołu ról, próg ostrzeżenia.
    WARTOSCI = {"defaults.usd": 100, "team.usd": 30, "warn_at": 0.8}

    def sesje(self, usd: float) -> dict:
        return {"danaco-official/abcdef12-0000": {**costs._pusta_sesja("danaco-official", "sesja", "-p"), "usd": usd, "ostatni": "2026-10-14T08:00:00Z"}}

    def test_progi_80_i_100_procent(self) -> None:
        for usd, poziom in ((49.0, None), (79.9, "ok"), (80.0, "uwaga"), (99.99, "uwaga"), (100.0, "krytyczne"), (140.0, "krytyczne")):
            pozycje = [p for p in costs.zuzycie_wobec_limitow(self.WARTOSCI, self.sesje(usd), [], TERAZ) if p["zakres"] == "session"]
            self.assertEqual(pozycje[0]["poziom"] if pozycje else None, poziom, usd)

    def test_stare_sesje_pomijane_a_bez_limitu_nic_nie_jest_porownywane(self) -> None:
        stara = {"danaco-official/x": {**costs._pusta_sesja("danaco-official", "sesja", "-p"), "usd": 99, "ostatni": "2026-10-10T08:00:00Z"}}
        self.assertEqual(costs.zuzycie_wobec_limitow(self.WARTOSCI, stara, [], TERAZ), [])
        self.assertEqual(costs.zuzycie_wobec_limitow({"warn_at": 0.8}, self.sesje(500.0), [], TERAZ), [])

    def agent(self, nr: int, usd: float, budzet: float | None = None) -> dict:
        return {"id": f"danaco-official/09ee9d16/{nr:03d}", "konto": "danaco-official", "sesja": "2026-10-14-09ee9d16", "nr": nr, "typ": "rozpoznanie", "usd": usd, "budzet_usd": budzet}

    def test_agent_z_wlasnym_budzetem_ma_pierwszenstwo_przed_domyslnym(self) -> None:
        pozycje = costs.zuzycie_wobec_limitow(self.WARTOSCI, {}, [self.agent(3, 8.0, 10.0)], TERAZ)
        p = next(p for p in pozycje if p["zakres"] == "agent")
        self.assertEqual((p["limit_usd"], p["poziom"]), (10.0, "uwaga"))

    def test_zespol_sumuje_agentow_sesji_wobec_budzetu_zespolu(self) -> None:
        agenci = [self.agent(1, 10.0), self.agent(2, 16.0)]
        pozycje = costs.zuzycie_wobec_limitow(self.WARTOSCI, {}, agenci, TERAZ)
        zespol = next(p for p in pozycje if p["zakres"] == "team")
        self.assertEqual((zespol["id"], zespol["zuzycie_usd"], zespol["limit_usd"], zespol["poziom"]), ("team:danaco-official/09ee9d16", 26.0, 30, "uwaga"))
        self.assertEqual([p["zakres"] for p in pozycje if p["zakres"] == "agent"], [])  # 10 i 16 USD z 100 — poniżej połowy limitu pracy

    def test_zmienny_prog_ostrzezenia(self) -> None:
        wartosci = {**self.WARTOSCI, "warn_at": 0.9}
        pozycje = costs.zuzycie_wobec_limitow(wartosci, self.sesje(85.0), [], TERAZ)
        self.assertEqual([p["poziom"] for p in pozycje if p["zakres"] == "session"], ["ok"])

    def test_plik_alarmow_ma_poprawne_klucze_i_stany(self) -> None:
        # Alarm tylko dla agenta z własnym budżetem; sesja i zespół wobec wartości domyślnych są odniesieniem w widoku, bez alarmu.
        pozycje = costs.zuzycie_wobec_limitow(self.WARTOSCI, self.sesje(120.0), [self.agent(1, 25.0, 20.0)], TERAZ)
        plik = costs.kontrole_alarmow(pozycje, {"alarmy": [{"id": "costs:last-account", "poziom": "uwaga", "tekst": "Zostało tylko jedno dostępne konto modelu."}]}, TERAZ)
        stany = {k["klucz"]: k["stan"] for k in plik["kontrole"]}
        self.assertEqual(plik["wersja"], 1)
        self.assertEqual(stany["costs-last-account"], "uwaga")
        self.assertEqual(sorted(stany.values()), ["blad", "uwaga"])
        self.assertEqual(sorted(p["zakres"] for p in pozycje), ["agent", "session", "team"])
        self.assertEqual([p["zakres"] for p in pozycje if p["alarm"]], ["agent"])
        for klucz in stany:
            self.assertRegex(klucz, r"^[a-z0-9][a-z0-9._-]{0,62}$")

    def test_kwoty_ze_stawki_szacunkowej_sa_oznaczone_w_pozycjach_i_alarmach(self) -> None:
        """Modele z `basis: assumption` w cenniku (opus-4-8, haiku) dają pozycje `szacunkowa`, a alarm o limicie dopisuje to w tekście; sonnet (regresja) nie."""
        sesje = {"danaco-official/abcdef12-0000": {**costs._pusta_sesja("danaco-official", "sesja", "-p"), "usd": 90.0, "ostatni": "2026-10-14T08:00:00Z", "modele": {"opus-4-8": 90.0}},
                 "danaco-official/fedcba98-0000": {**costs._pusta_sesja("danaco-official", "sesja", "-p"), "usd": 85.0, "ostatni": "2026-10-14T08:00:00Z", "modele": {"sonnet-5-5": 85.0}}}
        agenci = [{**self.agent(1, 25.0, 20.0), "model": "claude-haiku-4-5"}, {**self.agent(2, 25.0, 20.0), "model": "claude-sonnet-5-5"}]
        pozycje = {p["id"]: p for p in costs.zuzycie_wobec_limitow(self.WARTOSCI, sesje, agenci, TERAZ, CENNIK)}
        self.assertTrue(pozycje["session:danaco-official/abcdef12-0000"]["szacunkowa"])
        self.assertFalse(pozycje["session:danaco-official/fedcba98-0000"]["szacunkowa"])
        self.assertTrue(pozycje["agent:danaco-official/09ee9d16/001"]["szacunkowa"])
        self.assertFalse(pozycje["agent:danaco-official/09ee9d16/002"]["szacunkowa"])
        self.assertTrue(pozycje["team:danaco-official/09ee9d16"]["szacunkowa"])
        teksty = {k["nazwa"]: k["tekst"] for k in costs.kontrole_alarmow(list(pozycje.values()), {"alarmy": []}, TERAZ)["kontrole"]}
        self.assertIn("stawką szacunkową", teksty["Limit kosztu: Agent 1 (rozpoznanie)"])
        self.assertNotIn("szacunkow", teksty["Limit kosztu: Agent 2 (rozpoznanie)"])
        self.assertFalse(any(p["szacunkowa"] for p in costs.zuzycie_wobec_limitow(self.WARTOSCI, sesje, agenci, TERAZ)))  # bez cennika nic nie jest oznaczone

    def test_skrot_sesji_jest_wspolny_dla_sesji_agentow_i_zespolow(self) -> None:
        """Katalog agenta `RRRR-MM-DD-<skrót>` i identyfikator sesji `<uuid>` dają ten sam ośmioznakowy skrót, więc etykiety wskazują tę samą sesję."""
        self.assertEqual(costs.skrot_sesji("2026-10-14-09ee9d16"), "09ee9d16")
        self.assertEqual(costs.skrot_sesji("09ee9d16-b1e7-4c53-afa5-b5f003445d4c"), "09ee9d16")
        self.assertEqual(costs.skrot_sesji(None), "")
        pozycje = costs.zuzycie_wobec_limitow(self.WARTOSCI, self.sesje(80.0), [self.agent(1, 10.0), self.agent(2, 16.0)], TERAZ)
        self.assertEqual({p["id"]: p["etykieta"] for p in pozycje}, {"session:danaco-official/abcdef12-0000": "Sesja abcdef12 (danaco-official)", "team:danaco-official/09ee9d16": "Zespół sesji 09ee9d16 (danaco-official)"})

    def test_bez_przekroczen_plik_ma_jedna_kontrole_ok(self) -> None:
        plik = costs.kontrole_alarmow([], {"alarmy": []}, TERAZ)
        self.assertEqual([k["stan"] for k in plik["kontrole"]], ["ok"])

    def test_limity_api_laczy_pozycje_alarmy_i_sprawy(self) -> None:
        with TemporaryDirectory() as t:
            dane, korzen = Path(t) / "dane", Path(t) / "serwer"
            (korzen / "danaco-cache" / "system" / "model-accounts").mkdir(parents=True)
            (korzen / "danaco-cache" / "system" / "model-accounts" / "state.json").write_text(json.dumps(KontaModelu.STAN), encoding="utf-8")
            decyzje = korzen / "danaco-cache" / "system" / "work-decisions"
            decyzje.mkdir(parents=True)
            (decyzje / "danaco-official-09ee9d16.json").write_text(json.dumps({"version": 1, "decisions": [{"id": "l1", "title": "Limit sesji przekroczony", "status": "open", "created_at": "2026-10-14T08:00:00Z"},
                                                                                              {"id": "x2", "title": "Inna sprawa"}]}), encoding="utf-8")
            (dane / "costs").mkdir(parents=True)
            costs.zapisz_json(dane / "costs" / "current.json", {"wersja": 1, "zaktualizowano": costs.teraz_iso(TERAZ), "cennik": {}, "razem_usd": 90.0, "agenci": [],
                                                              "sesje": [{"id": "danaco-official/abcdef12-0000", "konto": "danaco-official", "usd": 90.0, "ostatni": "2026-10-14T08:00:00Z", "pierwszy": "2026-10-14T01:00:00Z", "projekt": "-p"}],
                                                              "dni": {"2026-10-14": {"usd": 90.0, "tury": 3, "wg_modelu": {}, "wg_konta": {}}}})
            wynik = costs.limity(dane, {"wartosci": self.WARTOSCI}, korzen, TERAZ)
        poziomy = {p["id"]: p["poziom"] for p in wynik["pozycje"]}
        self.assertEqual(poziomy["session:danaco-official/abcdef12-0000"], "uwaga")
        ids = [a["id"] for a in wynik["alarmy"]]
        self.assertIn("costs:last-account", ids)
        self.assertNotIn("costs:limit:session:danaco-official/abcdef12-0000", ids)  # sesja wobec wartości domyślnych: odniesienie w widoku, nie alarm
        self.assertEqual([s["id"] for s in wynik["sprawy"]], ["l1"])

    def test_sprawy_czytane_tolerancyjnie_z_listy_na_gorze_pliku(self) -> None:
        with TemporaryDirectory() as t:
            Path(t, "a.json").write_text(json.dumps([{"type": "limit", "title": "Limit"}, "smieci", 5]), encoding="utf-8")
            Path(t, "b.json").write_text("{zepsuty", encoding="utf-8")
            self.assertEqual([s["tytul"] for s in costs.sprawy_limitow(Path(t))], ["Limit"])
        self.assertEqual(costs.sprawy_limitow(Path("/nie/ma")), [])

    def test_agenci_w_tle_z_agent_json(self) -> None:
        with TemporaryDirectory() as t:
            korzen = Path(t)
            for nr, koszt in (("001", 1.5), ("002", 7.25)):
                katalog = korzen / "danaco-cache" / "accounts" / "danaco-official" / "agenci-w-tle" / "09ee9d16-b1e7" / nr
                katalog.mkdir(parents=True)
                (katalog / "agent.json").write_text(json.dumps({"nr": int(nr), "typ": "rozpoznanie", "opis": "R" + nr, "stan": "zakonczony", "koszt_usd": koszt, "tur": 12, "budget_usd": 20, "konto_modelu": "konto-3"}), encoding="utf-8")
            (korzen / "danaco-cache" / "accounts" / "danaco-official" / "agenci-w-tle" / "09ee9d16-b1e7" / "003").mkdir()
            agenci = costs.agenci_w_tle(korzen, ("danaco-official",), time_teraz())
        self.assertEqual([(a["nr"], a["usd"], a["budzet_usd"], a["konto_modelu"]) for a in agenci], [(2, 7.25, 20.0, "konto-3"), (1, 1.5, 20.0, "konto-3")])


def time_teraz() -> float:
    import time
    return time.time()


class WidokKosztowWPakiecie(unittest.TestCase):
    """Widok Koszty jest w pakiecie na żądanie razem z widokiem Wydania, a nie w stronie głównej (budżet bajtów)."""

    def test_widok_kosztow_w_pakiecie_a_nie_w_stronie(self) -> None:
        index = KATALOG_PROGRAMU / "app" / "szablon" / "index.html"
        pakiet = skladanie_interfejsu.zloz_pakiet(index, "narzedzia")
        strona = skladanie_interfejsu.zloz_szablon(index)
        self.assertIn("function widokKoszty(", pakiet)
        self.assertNotIn("function widokKoszty(", strona)
        self.assertRegex(pakiet, r"\nreturn \{[^}]*\bwidokKoszty\b[^}]*\bpobierzKoszty\b[^}]*\};\n\};\n$|\nreturn \{[^}]*\bpobierzKoszty\b[^}]*\bwidokKoszty\b[^}]*\};\n\};\n$")

    def test_arkusz_widoku_jest_w_stronie_glownej(self) -> None:
        strona = skladanie_interfejsu.zloz_szablon(KATALOG_PROGRAMU / "app" / "szablon" / "index.html")
        self.assertIn(".config-costs-konto", strona)
        self.assertIn(".config-releases-kroki", strona)


class UsterkiPlikow(unittest.TestCase):
    def test_pliki_jednostek_agregacji_istnieja_i_ograniczaja_pamiec(self) -> None:
        usluga = (KATALOG_PROGRAMU / "app" / "systemd" / "danaco-diagnostic-costs.service.szablon").read_text(encoding="utf-8")
        czasomierz = (KATALOG_PROGRAMU / "app" / "systemd" / "danaco-diagnostic-costs.timer.szablon").read_text(encoding="utf-8")
        self.assertIn("MemoryMax=64M", usluga)
        self.assertIn("ExecStart=/usr/local/sbin/danaco-diagnostic koszty", usluga)
        self.assertIn("OnUnitActiveSec=5min", czasomierz)


SCHEMAT_ROBOCZY = KATALOG_PROGRAMU / "diagnostic-config" / "limits.schema.json"


class FormularzLimitow(unittest.TestCase):
    def setUp(self) -> None:
        self.plik: dict = {}
        schemat = SCHEMAT_ROBOCZY.read_text(encoding="utf-8")
        podmiany = [
            mock.patch.object(config_zakres, "czytaj_tekst", side_effect=lambda u, sciezka: None if sciezka == config_limits.SCIEZKA_SCHEMATU else schemat),
            mock.patch.object(config_zakres, "czytaj_obiekt_json", side_effect=lambda u, sciezka: json.loads(json.dumps(self.plik))),
            mock.patch.object(config_zakres, "wersja_plikow", return_value="baza1"),
        ]
        for p in podmiany:
            p.start()
            self.addCleanup(p.stop)

    def test_pola_ze_schematu_a_nie_z_kodu_panelu(self) -> None:
        pola = config_limits.pola_schematu(json.loads(SCHEMAT_ROBOCZY.read_text(encoding="utf-8")))
        self.assertEqual(sorted(pola), ["defaults.minutes", "defaults.tokens_m", "defaults.turns", "defaults.usd", "team.usd", "warn_at"])
        self.assertEqual(pola["defaults.usd"]["grupa"], "Wartości domyślne pracy (praca-limit-on)")
        self.assertEqual((pola["defaults.usd"]["type"], pola["defaults.usd"]["nullable"]), ("number", True))  # `"type": ["number", "null"]` to pole z „bez limitu”, nie pomijane
        self.assertEqual((pola["defaults.turns"]["type"], pola["warn_at"]["nullable"]), ("integer", False))

    PLIK_A = {"version": 1, "defaults": {"usd": 40, "turns": None, "minutes": 240, "tokens_m": None}, "team": {"usd": 30}, "warn_at": 0.8}

    def test_odczyt_pokazuje_wartosci_jawne_i_pola_bez_limitu(self) -> None:
        self.plik = json.loads(json.dumps(self.PLIK_A))
        odczyt = config_limits.odczytaj_limity(None)
        self.assertEqual(odczyt["schemat"], "kopia-robocza")
        self.assertEqual(odczyt["wartosci"], {"defaults.usd": 40, "defaults.minutes": 240, "team.usd": 30, "warn_at": 0.8})  # null = bez limitu, nieobecne w wartościach efektywnych
        pola = {p["pole"]: p for p in odczyt["pola"]}
        self.assertTrue(pola["defaults.turns"]["jawna"])
        self.assertIsNone(pola["defaults.turns"]["wartosc"])
        self.assertEqual((pola["defaults.usd"]["min"], pola["defaults.usd"]["minWylacznie"], pola["defaults.usd"]["dopuszczaNull"]), (0, True, True))
        self.assertEqual((pola["warn_at"]["min"], pola["warn_at"]["max"], pola["warn_at"]["maxWylacznie"]), (0, 1, True))
        self.assertEqual(pola["defaults.usd"]["tytul"], "Koszt jednej pracy (USD)")

    def test_granice_ze_schematu(self) -> None:
        pola = config_limits.pola_schematu(json.loads(SCHEMAT_ROBOCZY.read_text(encoding="utf-8")))
        sprawdz = config_limits.sprawdz_wartosc
        self.assertEqual(sprawdz("defaults.usd", pola["defaults.usd"], 0.01), 0.01)
        self.assertEqual(sprawdz("defaults.turns", pola["defaults.turns"], 1), 1)
        self.assertIsNone(sprawdz("defaults.usd", pola["defaults.usd"], None))  # bez limitu
        for pole, zla in (("defaults.usd", 0), ("defaults.usd", -5), ("defaults.usd", "100"), ("defaults.usd", True), ("defaults.turns", 1.5), ("defaults.turns", 0),
                          ("warn_at", 1.0), ("warn_at", 0), ("warn_at", None), ("warn_at", True)):
            with self.assertRaises(BladAkcji, msg=f"{pole} {zla!r}"):
                sprawdz(pole, pola[pole], zla)
        self.assertEqual(sprawdz("warn_at", pola["warn_at"], 0.5), 0.5)

    def test_zmiana_daje_roznice_bylo_jest_i_nowy_plik(self) -> None:
        self.plik = json.loads(json.dumps(self.PLIK_A))
        zmiana = config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "baza": "baza1", "defaults.usd": 60, "warn_at": 0.9, "defaults.turns": 500})
        self.assertEqual(zmiana.rodzaj, "limits")
        self.assertEqual({r["etykieta"]: (r["bylo"], r["jest"]) for r in zmiana.roznice},
                         {"Koszt jednej pracy (USD)": (40, 60), "Próg ostrzeżenia (ułamek limitu)": (0.8, 0.9), "Tury jednej pracy": (None, 500)})
        nowy = json.loads(zmiana.pliki[config_zakres.PLIK_LIMITOW])
        self.assertEqual((nowy["defaults"]["usd"], nowy["defaults"]["turns"], nowy["warn_at"], nowy["version"]), (60, 500, 0.9, 1))
        self.assertEqual(zmiana.ryzyko["poziom"], "srednie")

    def test_wyczyszczenie_pola_to_bez_limitu_zapisane_jako_null(self) -> None:
        self.plik = json.loads(json.dumps(self.PLIK_A))
        zmiana = config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "defaults.usd": None})
        self.assertEqual([(r["bylo"], r["jest"]) for r in zmiana.roznice], [(40, None)])
        self.assertIsNone(json.loads(zmiana.pliki[config_zakres.PLIK_LIMITOW])["defaults"]["usd"])
        with self.assertRaises(BladAkcji):  # pole bez „null” w schemacie nie może być puste
            config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "warn_at": None})

    def test_zmiana_nie_zmienia_innych_kluczy_pliku_a_te_same_wartosci_nie_daja_zmiany(self) -> None:
        self.plik = {**json.loads(json.dumps(self.PLIK_A)), "wlasne": {"a": 1}}
        zmiana = config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "defaults.usd": 40, "defaults.turns": None})
        self.assertEqual((zmiana.pliki, zmiana.roznice), ({}, []))
        zmiana = config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "team.usd": 45})
        self.assertEqual(json.loads(zmiana.pliki[config_zakres.PLIK_LIMITOW])["wlasne"], {"a": 1})

    def test_pole_spoza_schematu_i_przestarzala_baza_to_odmowa(self) -> None:
        with self.assertRaises(BladAkcji) as ctx:
            config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "defaults.cos": 1})
        self.assertEqual(ctx.exception.kod, "cel-niedozwolony")
        with self.assertRaises(BladAkcji) as ctx:
            config_limits.zbuduj_limity(None, None, {"rodzaj": "limits", "baza": "stara", "team.usd": 45})
        self.assertEqual(ctx.exception.kod, "cel-zmienil-sie")

    def test_schemat_z_danaco_config_ma_pierwszenstwo(self) -> None:
        wlasny = json.dumps({"properties": {"x": {"type": "integer", "minimum": 1, "maximum": 5, "default": 2, "x-title": "X"}}})
        with mock.patch.object(config_zakres, "czytaj_tekst", return_value=wlasny):
            odczyt = config_limits.odczytaj_limity(None)
        self.assertEqual((odczyt["schemat"], list(odczyt["wartosci"])), ("danaco-config", ["x"]))

    def test_brak_schematu_wszedzie_to_odmowa(self) -> None:
        with mock.patch.object(config_zakres, "czytaj_tekst", return_value=None):
            with self.assertRaises(BladAkcji):
                config_limits.wczytaj_schemat(None, Path("/nie/ma/schematu.json"))

    def test_rodzaj_limits_w_potoku_zapisu(self) -> None:
        self.assertIn("limits", config_zakres.RODZAJE)
        self.assertEqual(config_zasoby.ETYKIETY_RODZAJOW["limits"], "Limity pracy")
        config_zakres.sprawdz_sciezke("limits", config_zakres.PLIK_LIMITOW)
        for zla in ("danaco-server-config/hooks/work-mode/agenci.json", "danaco-server-config/hooks/work-mode/../limits.json", "limits.json"):
            with self.assertRaises(BladAkcji, msg=zla):
                config_zakres.sprawdz_sciezke("limits", zla)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("podagenci", config_zakres.PLIK_LIMITOW)

    def test_kopia_schematu_ma_adnotacje_o_wlascicielu_i_pola_kontraktu_a(self) -> None:
        schemat = json.loads(SCHEMAT_ROBOCZY.read_text(encoding="utf-8"))
        self.assertIn("KOPIA kontraktu", schemat["x-adnotacja"])
        self.assertFalse(schemat["additionalProperties"])
        self.assertTrue(re.search(r"część[a-z]* A", schemat["x-adnotacja"]))
        self.assertEqual(sorted(schemat["properties"]), ["defaults", "team", "version", "warn_at"])


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        from danaco_diagnostic import serwer

        domena = importlib.import_module("danaco_diagnostic.domeny.koszty")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), serwer.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(serwer.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")


if __name__ == "__main__":
    unittest.main()
