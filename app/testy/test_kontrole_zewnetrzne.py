import json
import os
from datetime import datetime, timezone

from danaco_diagnostic import alarmy, kontrole_zewnetrzne
from danaco_diagnostic.kontekst import iso

from .podstawa import PrzypadekZKatalogiem
from .test_alarmy import stan_zdrowy

TERAZ = datetime(2026, 10, 8, 12, 0, tzinfo=timezone.utc)


def wynik_monitora(*kontrole: dict, zmierzono: float | None = None, waznosc_s: int = 300, zrodlo: str = "e-kancelaria") -> dict:
    return {"wersja": 1, "zrodlo": zrodlo, "nazwa": "e-kancelaria.app", "zmierzono": iso(zmierzono or TERAZ.timestamp() - 30),
            "waznosc_s": waznosc_s, "kontrole": list(kontrole)}


def kontrola(klucz: str = "proxy", stan: str = "blad", **pola) -> dict:
    return {"klucz": klucz, "nazwa": "Proxy analiz (127.0.0.1:3100)", "stan": stan,
            "tekst": "Proxy analiz nie odpowiada na /stan od 2 prób z rzędu." if stan != "ok" else None,
            "rada": "Sprawdź usługę ekancelaria-analysis-proxy.", "od": "2026-10-08T11:58:00Z", **pola}


class TestKontroliZewnetrznych(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = self.kontekst(teraz=TERAZ, wykonawca=lambda argv, czas_s: (0, ""))
        self.katalog_kontroli = kontrole_zewnetrzne.katalog(self.k.ustawienia)
        self.katalog_kontroli.mkdir(parents=True)

    def zapisz(self, dane, nazwa: str = "e-kancelaria.json", prawa: int = 0o644) -> None:
        plik = self.katalog_kontroli / nazwa
        plik.write_text(dane if isinstance(dane, str) else json.dumps(dane), encoding="utf-8")
        plik.chmod(prawa)

    def alarmy(self) -> list[dict]:
        stan = stan_zdrowy()
        stan["kontrole"] = kontrole_zewnetrzne.zbierz(self.k)
        return [a for a in alarmy.zbierz(self.k, stan) if a["obszar"] == "kontrola"]

    def test_brak_katalogu_i_plikow_nie_daje_alarmow(self) -> None:
        self.katalog_kontroli.rmdir()
        self.assertEqual(kontrole_zewnetrzne.zbierz(self.k)["zrodla"], [])
        self.assertEqual(self.alarmy(), [])

    def test_blad_kontroli_to_alarm_krytyczny_a_uwaga_ostrzezenie(self) -> None:
        self.zapisz(wynik_monitora(kontrola(), kontrola("kolejka", "uwaga", tekst="Kolejka rośnie."), kontrola("pdf", "ok")))
        wynik = {a["id"]: a for a in self.alarmy()}
        self.assertEqual(set(wynik), {"kontrola:e-kancelaria:proxy:krytyczny", "kontrola:e-kancelaria:kolejka:ostrzezenie"})
        krytyczny = wynik["kontrola:e-kancelaria:proxy:krytyczny"]
        self.assertEqual(krytyczny["tekst"], "e-kancelaria.app: Proxy analiz nie odpowiada na /stan od 2 prób z rzędu.")
        self.assertEqual(krytyczny["rada"], "Sprawdź usługę ekancelaria-analysis-proxy.")
        self.assertEqual(krytyczny["od"], "2026-10-08T11:58:00Z")
        self.assertEqual(krytyczny["cel"], "e-kancelaria")

    def test_nieswiezy_wynik_to_alarm_krytyczny_bez_starych_kontroli(self) -> None:
        self.zapisz(wynik_monitora(kontrola(), zmierzono=TERAZ.timestamp() - 600))
        wynik = self.alarmy()
        self.assertEqual([a["id"] for a in wynik], ["kontrola:e-kancelaria:brak-wyniku:krytyczny"])
        self.assertIn("nie przysłał wyniku kontroli od 10 min", wynik[0]["tekst"])

    def test_plik_nieczytelny_albo_niebezpieczny_to_alarm_krytyczny(self) -> None:
        przypadki = {
            "zly.json": ("{nie json", 0o644),
            "zapisywalny.json": (json.dumps(wynik_monitora(zrodlo="zapisywalny")), 0o666),
            "inne-zrodlo.json": (json.dumps(wynik_monitora()), 0o644),
            "zly-stan.json": (json.dumps(wynik_monitora(kontrola(stan="awaria"), zrodlo="zly-stan")), 0o644),
            "zly-klucz.json": (json.dumps(wynik_monitora(kontrola("Zły klucz"), zrodlo="zly-klucz")), 0o644),
            "waznosc.json": (json.dumps(wynik_monitora(waznosc_s=5, zrodlo="waznosc")), 0o644),
        }
        for nazwa, (tresc, prawa) in przypadki.items():
            self.zapisz(tresc, nazwa, prawa)
        wynik = {a["cel"]: a for a in self.alarmy()}
        self.assertEqual(set(wynik), {n.removesuffix(".json") for n in przypadki})
        self.assertTrue(all(a["poziom"] == "krytyczny" and a["id"].endswith(":plik:krytyczny") for a in wynik.values()))
        self.assertIn("zapisywalny dla grupy", wynik["zapisywalny"]["tekst"])

    def test_pola_nieobowiazkowe_puste_albo_pominiete_nie_daja_alarmu(self) -> None:
        """U-B1: pusta albo pominięta rada i pusty tekst w stanie „ok” to brak pola, a nie nieczytelny plik."""
        bez_rady = kontrola("pdf", "ok")
        del bez_rady["rada"]
        self.zapisz(wynik_monitora(kontrola("orders", "ok", rada="", tekst=""), kontrola("kolejka", "ok", rada="  "), bez_rady))
        zrodlo = kontrole_zewnetrzne.zbierz(self.k)["zrodla"][0]
        self.assertIsNone(zrodlo["blad"])
        self.assertEqual([(k["stan"], k["tekst"], k["rada"]) for k in zrodlo["kontrole"]], [("ok", None, None)] * 3)
        self.assertEqual(self.alarmy(), [])

    def test_awaria_bez_opisu_nadal_daje_alarm_krytyczny(self) -> None:
        self.zapisz(wynik_monitora(kontrola(tekst="", rada="")))
        wynik = self.alarmy()
        self.assertEqual([a["id"] for a in wynik], ["kontrola:e-kancelaria:plik:krytyczny"])
        self.assertIn("pole tekst musi być niepustym tekstem", wynik[0]["tekst"])
        self.zapisz(wynik_monitora(kontrola(rada="")))
        wynik = self.alarmy()
        self.assertEqual([(a["id"], a["rada"]) for a in wynik], [("kontrola:e-kancelaria:proxy:krytyczny", wynik[0]["rada"])])
        self.assertEqual(wynik[0]["poziom"], "krytyczny")

    def test_dowiazanie_i_obce_nazwy_sa_pomijane_albo_odrzucane(self) -> None:
        self.zapisz(wynik_monitora(kontrola()), "cel.dane")
        os.symlink(self.katalog_kontroli / "cel.dane", self.katalog_kontroli / "e-kancelaria.json")
        self.zapisz(wynik_monitora(kontrola()), "Duze-Litery.json")
        zrodla = kontrole_zewnetrzne.zbierz(self.k)["zrodla"]
        self.assertEqual([z["zrodlo"] for z in zrodla], ["e-kancelaria"])
        self.assertIsNotNone(zrodla[0]["blad"])

    def test_dlugi_tekst_jest_przyciety(self) -> None:
        self.zapisz(wynik_monitora(kontrola(tekst="x" * 2000)))
        tekst = kontrole_zewnetrzne.zbierz(self.k)["zrodla"][0]["kontrole"][0]["tekst"]
        self.assertEqual(len(tekst), kontrole_zewnetrzne.MAKS_TEKST)
        self.assertTrue(tekst.endswith("…"))
