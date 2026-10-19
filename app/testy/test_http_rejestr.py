"""Warstwa HTTP (`danaco_diagnostic/http/`): rejestr tras i deklaracje `Trasa`, scalone kody błędów, limity, `Zadanie` i granice warstwy.

Zamrożony odpis rejestru (`kontrakt/trasy-api.json`) i tablicy kodów (`kontrakt/kody-bledow.json`) pilnują testy kontraktowe; tu sprawdzamy
niezmienniki deklaracji (każda trasa POST ze strony sprawdza źródło, konto próbne nie wywoła zapisu), spójność limitów z limitami domen,
brak kolizji kodów między domenami, rozmiary modułów oraz to, że tylko trasy i `bledy.py` znają domeny."""

import ast
import io
import threading
import types
import unittest
from http import HTTPStatus
from pathlib import Path
from unittest import mock

from danaco_diagnostic import serwer as serwer_zgodnosci
from danaco_diagnostic.domeny.asystent import usluga as asystent
from danaco_diagnostic.domeny.asystent import zalaczniki
from danaco_diagnostic.domeny.pliki import archiwum_zip, kopiowanie, punkty_kopii, wlasciwosci
from danaco_diagnostic.domeny.wlasciciel import uwierzytelnianie
from danaco_diagnostic.http import bledy, limity, obsluga, rejestr_tras, trasy, zadanie
from danaco_diagnostic.http import serwer as http_serwer
from danaco_diagnostic.http.rejestr_tras import Sesja, Trasa, Tresc, trasa

from .test_serwer import PodstawaSerwera

KATALOG_HTTP = Path(trasy.__file__).resolve().parents[1]
KATALOG_DOMEN = KATALOG_HTTP.parent / "domeny"
MAKS_WIERSZY_MODULU_TRAS = 300
MAKS_WIERSZY_OBSLUGI = 300
# Trasy POST, które nie sprawdzają nagłówka Origin: polecenia sąsiadów (podpis HMAC, bez przeglądarki) i Danaco Too (chroni je wymagana sesja,
# czyli nagłówek Authorization, którego obca strona nie ustawi).
POST_BEZ_ZRODLA_STRONY = {
    "/api/wewnetrzne/akcja": "polecenie od innego serwera Danaco, podpisane HMAC; przeglądarka go nie wysyła, a nagłówek Origin jest odrzucany",
    "/api/danaco-too/akcja": "wymagana sesja (nagłówek Authorization), którego obca strona nie ustawi",
    "/api/danaco-too/rozmowa": "wymagana sesja (nagłówek Authorization), którego obca strona nie ustawi",
}
# Trasy ze sprawdzeniem źródła, których odmowy nie trafiają do dziennika akcji (pliki, nagrania i surowe treści: odmowę widzi klient, wpis dopiero po wykonaniu).
BEZ_ZDARZENIA_W_DZIENNIKU = {"/api/pliki/wyslij", "/api/asystent/rozpoznaj", "/api/asystent/plik"}
# Jedyne żądania POST dostępne dla konta próbnego: podglądy i kontrole, które niczego nie zmieniają (sesja próbna, przygotowanie akcji do okna skutków).
POST_DLA_KONTA_PROBNEGO = {
    "/api/sesja/aktywnosc", "/api/sesja/wyloguj", "/api/akcje/przygotuj", "/api/releases/check", "/api/danaco-config/podglad",
    "/api/danaco-config/podglad-zasobu", "/api/danaco-config/hooki/validate", "/api/polaczenia/testuj",
}


def trasy_modulu(modul: types.ModuleType) -> list[Trasa]:
    """Trasy, których funkcja leży w danym module (także zarejestrowane przez `partial`)."""
    return [t for t in trasy.TRASY if (t.obsluga.func if hasattr(t.obsluga, "func") else t.obsluga).__module__ == modul.__name__]


class IzolowanyRejestr:
    """Pusty rejestr na czas testu dekoratora, żeby próbne trasy nie trafiały do prawdziwej tablicy."""

    def __enter__(self) -> None:
        self.zalozenia = [mock.patch.object(rejestr_tras, "TRASY", []), mock.patch.object(rejestr_tras, "_INDEKS", {}), mock.patch.object(rejestr_tras, "_SCIEZKI", set())]
        for zalozenie in self.zalozenia:
            zalozenie.start()

    def __exit__(self, *_: object) -> None:
        for zalozenie in reversed(self.zalozenia):
            zalozenie.stop()


def funkcja_proby(z: zadanie.Zadanie) -> zadanie.Odpowiedz:
    return zadanie.odpowiedz_json({"ok": True})


class TestDeklaracjiTras(unittest.TestCase):
    def test_rejestr_ma_trasy_z_kazdego_modulu_a_kazdy_modul_jest_w_pakiecie(self) -> None:
        pliki = {p.stem for p in (KATALOG_HTTP / "trasy").glob("*.py")} - {"__init__", "pomocnicze"}
        self.assertEqual(pliki, {m.__name__.rsplit(".", 1)[-1] for m in trasy.MODULY}, "Moduł tras spoza `MODULY` nie zarejestruje swoich tras.")
        for modul in trasy.MODULY:
            with self.subTest(modul=modul.__name__):
                self.assertTrue(trasy_modulu(modul), "moduł tras bez żadnej trasy")

    def test_para_metoda_sciezka_jest_w_rejestrze_raz(self) -> None:
        pary = [(t.metoda, t.sciezka) for t in trasy.TRASY]
        self.assertEqual(len(pary), len(set(pary)))
        for metoda, sciezka in pary:
            self.assertIs(rejestr_tras.znajdz(metoda, sciezka), next(t for t in trasy.TRASY if (t.metoda, t.sciezka) == (metoda, sciezka)))
            self.assertTrue(rejestr_tras.sciezka_istnieje(sciezka))
        self.assertIsNone(rejestr_tras.znajdz("GET", "/nie-ma"))
        self.assertFalse(rejestr_tras.sciezka_istnieje("/nie-ma"))

    def test_deklaracje_sa_spojne_z_rodzajem_tresci(self) -> None:
        for t in trasy.TRASY:
            with self.subTest(trasa=(t.metoda, t.sciezka)):
                self.assertIn(t.metoda, ("GET", "POST"))
                self.assertTrue(t.sciezka.startswith("/"))
                self.assertIsInstance(t.sesja, Sesja)
                self.assertIsInstance(t.tresc, Tresc)
                if t.tresc in (Tresc.JSON, Tresc.SUROWA):
                    self.assertIsInstance(t.maks_tresci_b, int)
                    self.assertGreater(t.maks_tresci_b, 0)
                else:
                    self.assertIsNone(t.maks_tresci_b)
                if t.metoda == "GET":
                    self.assertIs(t.tresc, Tresc.BRAK, "GET nie czyta treści")
                    self.assertFalse(t.zrodlo_strony, "kontrola źródła dotyczy żądań POST")

    def test_kazda_trasa_post_sprawdza_zrodlo_strony_albo_jest_na_liscie_wyjatkow(self) -> None:
        """A02-18: nowy POST bez kontroli nagłówka Origin trzeba świadomie dopisać do listy wyjątków (z powodem)."""
        bez_zrodla = {t.sciezka for t in trasy.TRASY if t.metoda == "POST" and not t.zrodlo_strony}
        self.assertEqual(bez_zrodla, set(POST_BEZ_ZRODLA_STRONY))
        for t in trasy.TRASY:
            if t.sciezka in POST_BEZ_ZRODLA_STRONY:
                self.assertTrue(t.tylko_z_sasiada or t.sesja.sprawdza and not t.sesja.opcjonalna, t.sciezka)

    def test_odmowy_zrodla_i_tresci_trafiaja_do_dziennika_akcji_poza_wymienionymi_trasami(self) -> None:
        for t in trasy.TRASY:
            with self.subTest(trasa=(t.metoda, t.sciezka)):
                if t.sciezka in BEZ_ZDARZENIA_W_DZIENNIKU or t.sciezka in ("/api/danaco-too/akcja", "/api/danaco-too/rozmowa"):
                    self.assertIsNone(t.zdarzenie)
                elif t.zrodlo_strony or t.sciezka == "/api/wewnetrzne/akcja":
                    self.assertTrue(t.zdarzenie, "trasa ze sprawdzeniem źródła ma nazwę zdarzenia dla odmów w dzienniku akcji")
                else:
                    self.assertIsNone(t.zdarzenie)

    def test_trasy_tylko_dla_sasiadow_maja_komunikat_i_nie_maja_sesji(self) -> None:
        sasiedzi = [t for t in trasy.TRASY if t.tylko_z_sasiada]
        self.assertEqual(sorted(t.sciezka for t in sasiedzi), ["/api/stan/lokalny", "/api/strony/szczegoly/lokalne", "/api/wewnetrzne/akcja"])
        for t in sasiedzi:
            with self.subTest(trasa=t.sciezka):
                self.assertTrue(t.odmowa_sasiada)
                self.assertIs(t.sesja, Sesja.BRAK)
                self.assertFalse(t.dowody)

    def test_konto_probne_nie_wywola_zapisu(self) -> None:
        otwarte_post = {t.sciezka for t in trasy.TRASY if t.metoda == "POST" and t.dowody}
        self.assertEqual(otwarte_post, POST_DLA_KONTA_PROBNEGO)
        for sciezka in ("/api/pliki/zapisz", "/api/akcje/wykonaj", "/api/terminal/otworz", "/api/asystent/zapytanie", "/api/pliki/lista"):
            self.assertFalse(rejestr_tras.trasa_dla_dowodow("POST", sciezka), sciezka)

    def test_trasy_z_sesja_opcjonalna_to_odczyty_stanu_i_akcje_naprawcze(self) -> None:
        opcjonalne = sorted(t.sciezka for t in trasy.TRASY if t.sesja.opcjonalna)
        self.assertEqual(opcjonalne, ["/api/akcje/dziennik", "/api/akcje/przygotuj", "/api/akcje/wykonaj", "/api/stan", "/api/strony/szczegoly"])

    def test_nazwa_obslugi_to_nazwa_funkcji_takze_dla_partial(self) -> None:
        t = rejestr_tras.znajdz("POST", "/api/pliki/przenies")
        self.assertEqual(t.nazwa_obslugi, "_pliki_wpis")
        self.assertEqual(rejestr_tras.znajdz("GET", "/api/zdrowie").nazwa_obslugi, "_zdrowie")


class TestDekoratoraTrasy(unittest.TestCase):
    def test_rejestruje_trase_i_wylicza_rodzaj_tresci_z_limitu(self) -> None:
        with IzolowanyRejestr():
            self.assertIs(trasa("POST", "/a", maks_tresci_b=10, sesja=Sesja.WYMAGANA)(funkcja_proby), funkcja_proby)
            trasa("GET", "/b")(funkcja_proby)
            trasa("POST", "/c", tresc=Tresc.STRUMIEN)(funkcja_proby)
            trasa("POST", "/d", tresc=Tresc.SUROWA, maks_tresci_b=5)(funkcja_proby)
            self.assertEqual([(t.sciezka, t.tresc, t.maks_tresci_b) for t in rejestr_tras.TRASY],
                             [("/a", Tresc.JSON, 10), ("/b", Tresc.BRAK, None), ("/c", Tresc.STRUMIEN, None), ("/d", Tresc.SUROWA, 5)])
            self.assertTrue(rejestr_tras.sciezka_istnieje("/a"))
            self.assertTrue(rejestr_tras.znajdz("POST", "/a").sesja.przedluza)

    def test_druga_rejestracja_tej_samej_pary_to_blad_importu(self) -> None:
        with IzolowanyRejestr():
            trasa("GET", "/a")(funkcja_proby)
            with self.assertRaises(ValueError):
                trasa("GET", "/a")(funkcja_proby)
            trasa("POST", "/a")(funkcja_proby)

    def test_niepoprawne_deklaracje_sa_odrzucane(self) -> None:
        with IzolowanyRejestr():
            for argumenty, nazwane in (
                (("PUT", "/a"), {}), (("GET", "a"), {}), (("POST", "/a"), {"tresc": Tresc.JSON}), (("POST", "/a"), {"tresc": Tresc.STRUMIEN, "maks_tresci_b": 5}),
                (("GET", "/a"), {"maks_tresci_b": 5, "tresc": Tresc.BRAK}), (("GET", "/a"), {"tylko_z_sasiada": True}), (("GET", "/a"), {"odmowa_sasiada": "x"}),
            ):
                with self.subTest(argumenty=argumenty, nazwane=nazwane), self.assertRaises(ValueError):
                    trasa(*argumenty, **nazwane)(funkcja_proby)
            self.assertEqual(rejestr_tras.TRASY, [])

    def test_wlasciwosci_wymagan_sesji(self) -> None:
        oczekiwane = {
            Sesja.BRAK: (False, False, False), Sesja.WYMAGANA: (True, True, False), Sesja.WYMAGANA_BEZ_PRZEDLUZENIA: (True, False, False),
            Sesja.ZALOGOWANY_OPCJONALNIE: (True, True, True), Sesja.ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA: (True, False, True),
        }
        self.assertEqual({s: (s.sprawdza, s.przedluza, s.opcjonalna) for s in Sesja}, oczekiwane)


class TestKodowBledowHttp(unittest.TestCase):
    def test_scalenie_odrzuca_kod_z_dwoma_statusami_i_przyjmuje_ten_sam_status(self) -> None:
        self.assertEqual(bledy.scal({"b": HTTPStatus.CONFLICT}, {"a": HTTPStatus.NOT_FOUND, "b": HTTPStatus.CONFLICT}),
                         {"a": HTTPStatus.NOT_FOUND, "b": HTTPStatus.CONFLICT})
        with self.assertRaises(ValueError):
            bledy.scal({"a": HTTPStatus.CONFLICT}, {"a": HTTPStatus.NOT_FOUND})

    def test_tabele_domen_nie_maja_kolizji_statusow(self) -> None:
        statusy: dict[str, tuple[str, HTTPStatus]] = {}
        for domena, tabela in bledy.KODY_DOMEN.items():
            for kod, status in tabela.items():
                self.assertEqual(statusy.setdefault(kod, (domena, status))[1], status, f"{kod}: {statusy[kod][0]} i {domena}")

    def test_kazda_domena_z_katalogu_ma_tabele_kodow(self) -> None:
        domeny = {p.name for p in KATALOG_DOMEN.iterdir() if (p / "__init__.py").is_file()}
        zarejestrowane = {nazwa.split(".")[0] for nazwa in bledy.KODY_DOMEN}
        self.assertEqual(domeny, zarejestrowane, "Nowa domena musi dopisać swoją tabelę `KODY_BLEDOW` w `http/bledy.py`.")

    def test_kody_bez_domeny_nie_sa_juz_zadeklarowane_przez_zadna_domene(self) -> None:
        """Kod przejęty przez domenę znika z `KODY_BEZ_DOMENY` (inaczej lista kłamie o tym, kto go zgłasza)."""
        for kod in bledy.KODY_BEZ_DOMENY:
            with self.subTest(kod=kod):
                self.assertEqual([d for d, tabela in bledy.KODY_DOMEN.items() if kod in tabela], [])

    def test_kody_warstwy_http_i_domen_sumuja_sie_do_tablicy(self) -> None:
        suma = set(bledy.KODY_HTTP) | set(bledy.KODY_BEZ_DOMENY)
        for tabela in bledy.KODY_DOMEN.values():
            suma |= set(tabela)
        self.assertEqual(suma, set(bledy.KODY_BLEDOW))
        self.assertEqual(list(bledy.KODY_BLEDOW), sorted(bledy.KODY_BLEDOW))

    def test_blad_akcji_pochodzi_z_domeny_wlasciciela(self) -> None:
        self.assertIs(bledy.BladAkcji, uwierzytelnianie.BladAkcji)

    def test_rola_konta_probnego_w_zadaniu_to_rola_z_uwierzytelniania(self) -> None:
        self.assertEqual(zadanie.ROLA_KONTA_PROBNEGO, uwierzytelnianie.ROLA_DOWODY)


class TestLimitow(unittest.TestCase):
    def test_limity_uslugi_maja_zapas_nad_limitami_domen(self) -> None:
        self.assertEqual(limity.LIMIT_ROZMIARU_KATALOGU_S, wlasciwosci.LIMIT_ROZMIARU_S + 40)
        self.assertEqual(limity.LIMIT_SUMY_PLIKU_S, wlasciwosci.LIMIT_SUMY_S + 60)
        self.assertEqual(limity.LIMIT_KOPIOWANIA_PLIKOW_S, kopiowanie.LIMIT_KOPIOWANIA_S + 100)
        self.assertEqual(limity.LIMIT_PAKOWANIA_PLIKOW_S, archiwum_zip.LIMIT_PAKOWANIA_S + 100)
        self.assertEqual(limity.LIMIT_MONTOWANIA_PUNKTU_S, punkty_kopii.LIMIT_MONTOWANIA_S + 60)

    def test_limity_tresci_asystenta_zgodne_z_domena(self) -> None:
        self.assertEqual(limity.MAKS_NAGRANIA_ASYSTENTA_B, asystent.MAKS_NAGRANIA_B)
        self.assertEqual(limity.MAKS_ZALACZNIKA_ASYSTENTA_B, zalaczniki.MAKS_ZALACZNIKA_B)
        self.assertEqual(limity.MAKS_ODRZUCANEJ_TRESCI_B, 3 * zalaczniki.MAKS_ZALACZNIKA_B)

    def test_limity_tresci_mieszcza_sie_w_granicach_caddy(self) -> None:
        self.assertLess(limity.MAKS_TRESC_ZAPISU_B, 12_000_000)
        self.assertLess(limity.MAKS_NAGRANIA_ASYSTENTA_B, 8_000_000)
        for stala in ("MAKS_TRESC_ASYSTENTA_B", "MAKS_TRESC_KONFIGURACJI_B", "MAKS_TRESC_TERMINALA_B"):
            self.assertLess(getattr(limity, stala), 64 * 1024, stala)

    def test_wartosci_polaczen_i_zwyklej_tresci(self) -> None:
        self.assertEqual((limity.MAKS_POLACZEN, limity.LIMIT_CZASU_POLACZENIA_S, limity.MAKS_TRESC_B), (64, 20, 16 * 1024))

    def test_limity_trasy_rownaja_sie_stalym_z_limity(self) -> None:
        for sciezka, stala in (("/api/pliki/zapisz", "MAKS_TRESC_ZAPISU_B"), ("/api/asystent/zapytanie", "MAKS_TRESC_ASYSTENTA_B"),
                               ("/api/danaco-config/podglad-zasobu", "MAKS_TRESC_KONFIGURACJI_B"), ("/api/terminal/wejscie", "MAKS_TRESC_TERMINALA_B"),
                               ("/api/asystent/rozpoznaj", "MAKS_NAGRANIA_ASYSTENTA_B"), ("/api/asystent/plik", "MAKS_ZALACZNIKA_ASYSTENTA_B"),
                               ("/api/pliki/lista", "MAKS_TRESC_B")):
            self.assertEqual(rejestr_tras.znajdz("POST", sciezka).maks_tresci_b, getattr(limity, stala), sciezka)


class TestGranicWarstwy(unittest.TestCase):
    @staticmethod
    def importy_domen(plik: Path) -> list[str]:
        drzewo = ast.parse(plik.read_text(encoding="utf-8"))
        return [ast.unparse(w) for w in ast.walk(drzewo) if isinstance(w, ast.ImportFrom) and "domeny" in ((w.module or "").split(".") + [a.name for a in w.names])]

    def test_domeny_importuja_tylko_trasy_i_kody_bledow(self) -> None:
        for plik in sorted(KATALOG_HTTP.glob("*.py")):
            if plik.name == "bledy.py":
                continue
            with self.subTest(plik=plik.name):
                self.assertEqual(self.importy_domen(plik), [], "Poza `trasy/` i `bledy.py` warstwa HTTP nie zna domen.")

    def test_rozmiary_modulow(self) -> None:
        self.assertLessEqual(len((KATALOG_HTTP / "obsluga.py").read_text(encoding="utf-8").splitlines()), MAKS_WIERSZY_OBSLUGI)
        for plik in sorted((KATALOG_HTTP / "trasy").glob("*.py")):
            with self.subTest(plik=plik.name):
                self.assertLessEqual(len(plik.read_text(encoding="utf-8").splitlines()), MAKS_WIERSZY_MODULU_TRAS)

    def test_szerokie_except_tylko_w_obsludze(self) -> None:
        for plik in sorted(KATALOG_HTTP.rglob("*.py")):
            if "except Exception" in plik.read_text(encoding="utf-8"):
                self.assertEqual(plik.name, "obsluga.py", "Szerokie `except Exception` w HTTP tylko na granicy, w `Obsluga`.")

    def test_trasy_nie_importuja_obslugi_ani_serwerow(self) -> None:
        for plik in sorted((KATALOG_HTTP / "trasy").glob("*.py")):
            tekst = plik.read_text(encoding="utf-8")
            self.assertNotIn("obsluga import", tekst)
            self.assertNotIn("serwer import", tekst)

    def test_dawna_sciezka_serwera_reeksportuje_te_same_obiekty(self) -> None:
        self.assertIs(serwer_zgodnosci.Obsluga, obsluga.Obsluga)
        self.assertIs(serwer_zgodnosci.SerwerHTTP, http_serwer.SerwerHTTP)
        self.assertIs(serwer_zgodnosci.SerwerHTTPGniazdo, http_serwer.SerwerHTTPGniazdo)
        self.assertIs(serwer_zgodnosci.STATUSY_BLEDOW, bledy.KODY_BLEDOW)
        self.assertIs(serwer_zgodnosci.adresy_sasiadow, zadanie.adresy_sasiadow)
        self.assertIs(serwer_zgodnosci.dozwolone_zrodla, zadanie.dozwolone_zrodla)
        self.assertIs(serwer_zgodnosci.trasa_dla_dowodow, rejestr_tras.trasa_dla_dowodow)
        for nazwa in dir(limity):
            if nazwa.startswith(("MAKS_", "LIMIT_")):
                self.assertEqual(getattr(serwer_zgodnosci, nazwa), getattr(limity, nazwa), nazwa)


class AtrapaObslugi:
    """Minimalny odpowiednik uchwytu żądania dla `Zadanie`: nagłówki, treść, adres klienta i serwer z usługą."""

    def __init__(self, naglowki: dict[str, str] | None = None, tresc: bytes = b"", metoda: str = "POST", sciezka: str = "/api/proba?a=1&b=2", adres: str = "127.0.0.1",
                 przez_caddy: bool = False, ustawienia: object | None = None) -> None:
        self.command, self.path, self.headers = metoda, sciezka, dict(naglowki or {})
        self.rfile, self.client_address = io.BytesIO(tresc), (adres, 40000)
        ustawienia = ustawienia or types.SimpleNamespace(adresy_strony=("http://127.0.0.1:18999",), adres_publiczny="", sasiedzi=[], serwer_wydaje_polecenia=True,
                                                         serwer_akcji="danaco-nexus", serwer="danaco-nexus")
        self.server = types.SimpleNamespace(usluga=types.SimpleNamespace(ustawienia=ustawienia, uwierzytelnianie=mock.Mock()), przez_caddy=przez_caddy)


class TestZadania(unittest.TestCase):
    def setUp(self) -> None:
        self.wpisy: list[dict] = []
        zalozenie = mock.patch.object(zadanie.dziennik, "akcja", lambda poziom, **pola: self.wpisy.append({"poziom": poziom, **pola}))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def json_z(self, tresc: bytes, naglowki: dict[str, str] | None = None, maks_b: int | None = None, zdarzenie: str | None = "proba") -> zadanie.Zadanie:
        z = zadanie.Zadanie(AtrapaObslugi({"Content-Type": "application/json", "Content-Length": str(len(tresc)), **(naglowki or {})}, tresc))
        z.zdarzenie, z.maks_tresci_b = zdarzenie, maks_b
        return z

    def test_json_jest_czytany_raz_i_zapamietuje_odbior_tresci(self) -> None:
        z = self.json_z(b'{"a": 1}')
        self.assertFalse(z.tresc_odczytana)
        self.assertEqual(z.json(), {"a": 1})
        self.assertTrue(z.tresc_odczytana)
        self.assertIs(z.json(), z.json())

    def test_zla_tresc_to_odmowa_zapisana_w_dzienniku_pod_nazwa_zdarzenia(self) -> None:
        for tresc, naglowki, komunikat in (
            (b"nie json", None, "Treść żądania nie jest poprawnym JSON."), (b"[1]", None, "Treść żądania musi być obiektem JSON."),
            (b"{}", {"Content-Type": "text/plain"}, "Żądanie musi mieć typ application/json."), (b" " * 20, {"Content-Length": "x"}, "Żądanie nie ma długości treści."),
            (b"{" + b" " * 40 + b"}", None, "Treść żądania jest za duża (limit 16 B)."),
        ):
            with self.subTest(tresc=tresc, naglowki=naglowki):
                self.wpisy.clear()
                z = self.json_z(tresc, naglowki, maks_b=16)
                with self.assertRaises(bledy.BladAkcji) as odmowa:
                    z.json()
                self.assertEqual((odmowa.exception.kod, odmowa.exception.komunikat), ("zle-zadanie", komunikat))
                self.assertEqual([(w["poziom"], w["zdarzenie"], w["wynik"]) for w in self.wpisy], [("ostrzezenie", "proba", "odmowa:zle-zadanie")])

    def test_bez_nazwy_zdarzenia_odmowa_nie_jest_zapisywana(self) -> None:
        z = self.json_z(b"nie json", zdarzenie=None)
        with self.assertRaises(bledy.BladAkcji):
            z.json()
        self.assertEqual(self.wpisy, [])

    def test_domyslny_limit_json_to_zwykla_tresc(self) -> None:
        z = self.json_z(b"{" + b" " * limity.MAKS_TRESC_B + b"}")
        with self.assertRaises(bledy.BladAkcji):
            z.json()

    def test_zrodlo_przez_caddy_z_naglowka_a_lokalnie_z_adresu_polaczenia(self) -> None:
        self.assertEqual(zadanie.Zadanie(AtrapaObslugi({"X-Forwarded-For": "203.0.113.5, 10.0.0.1"}, przez_caddy=True)).zrodlo(), "203.0.113.5")
        self.assertEqual(zadanie.Zadanie(AtrapaObslugi(przez_caddy=True)).zrodlo(), "nieznany")
        self.assertEqual(zadanie.Zadanie(AtrapaObslugi(adres="10.77.0.2")).zrodlo(), "10.77.0.2")

    def test_klucz_sesji_tylko_z_naglowka_bearer(self) -> None:
        for naglowek, oczekiwany in (("Bearer abc", "abc"), ("Bearer  abc ", "abc"), ("Basic abc", None), ("Bearer", None), ("", None)):
            with self.subTest(naglowek=naglowek):
                self.assertEqual(zadanie.Zadanie(AtrapaObslugi({"Authorization": naglowek})).klucz_sesji, oczekiwany)
        self.assertIsNone(zadanie.Zadanie(AtrapaObslugi()).klucz_sesji)

    def test_parametry_adresu(self) -> None:
        z = zadanie.Zadanie(AtrapaObslugi(sciezka="/api/proba?a=1&b=2&a=3&c="))
        self.assertEqual(z.sciezka, "/api/proba")
        self.assertEqual((z.parametry(), z.parametr("a"), z.parametr("brak"), z.zapytanie()["a"]), ({"a": "1", "b": "2"}, "1", "", ["1", "3"]))

    def test_kontrola_zrodla_strony(self) -> None:
        z = zadanie.Zadanie(AtrapaObslugi({"Origin": "http://127.0.0.1:18999"}))
        z.sprawdz_zrodlo()
        zadanie.Zadanie(AtrapaObslugi({"Origin": "null"})).sprawdz_zrodlo()
        zadanie.Zadanie(AtrapaObslugi()).sprawdz_zrodlo()
        for atrapa in (AtrapaObslugi({"Origin": "http://zly.example"}), AtrapaObslugi(adres="10.77.0.2"), AtrapaObslugi(przez_caddy=True),
                       AtrapaObslugi({"Origin": "null"}, przez_caddy=True)):
            with self.subTest(naglowki=atrapa.headers, adres=atrapa.client_address[0], caddy=atrapa.server.przez_caddy):
                with self.assertRaises(bledy.BladAkcji) as odmowa:
                    zadanie.Zadanie(atrapa).sprawdz_zrodlo()
                self.assertEqual(odmowa.exception.kod, "zrodlo-niedozwolone")

    def test_narzedzie_lokalne_bez_sesji_przechodzi_tylko_na_127_0_0_1_bez_origin(self) -> None:
        self.assertFalse(zadanie.Zadanie(AtrapaObslugi()).sprawdz_sesje(True))
        for atrapa in (AtrapaObslugi({"Origin": "null"}), AtrapaObslugi(przez_caddy=True), AtrapaObslugi({"Authorization": "Bearer k"})):
            z = zadanie.Zadanie(atrapa)
            self.assertTrue(z.sprawdz_sesje(False))
            z.usluga.uwierzytelnianie.sprawdz_sesje.assert_called_once_with(z.klucz_sesji, "127.0.0.1" if not atrapa.server.przez_caddy else "nieznany", False)

    def test_serwer_naprawczy_nie_przyjmuje_sesji(self) -> None:
        ustawienia = types.SimpleNamespace(serwer_wydaje_polecenia=False, serwer_akcji="danaco-nexus")
        with self.assertRaises(bledy.BladAkcji) as odmowa:
            zadanie.Zadanie(AtrapaObslugi({"Origin": "null"}, ustawienia=ustawienia)).sprawdz_sesje(True)
        self.assertEqual((odmowa.exception.kod, "danaco-nexus" in odmowa.exception.komunikat), ("zrodlo-niedozwolone", True))

    def test_dlugosc_tresci_tylko_z_cyfr_ascii(self) -> None:
        for naglowek, oczekiwana in (("12", 12), ("", None), ("x", None), ("²", None), ("-1", None)):
            with self.subTest(naglowek=naglowek):
                self.assertEqual(zadanie.Zadanie(AtrapaObslugi({"Content-Length": naglowek})).dlugosc_tresci(), oczekiwana)
        self.assertIsNone(zadanie.Zadanie(AtrapaObslugi()).dlugosc_tresci())

    def test_strumien_tresci_i_czytanie_oznaczaja_odbior(self) -> None:
        z = zadanie.Zadanie(AtrapaObslugi(tresc=b"abcdef"))
        self.assertEqual(z.czytaj_tresc(3), b"abc")
        self.assertTrue(z.tresc_odczytana)
        z2 = zadanie.Zadanie(AtrapaObslugi(tresc=b"abcdef"))
        self.assertEqual(z2.strumien_tresci().read(), b"abcdef")
        self.assertTrue(z2.tresc_odczytana)

    def test_odpowiedz_blad_ma_status_z_tablicy_kodow(self) -> None:
        odpowiedz = zadanie.odpowiedz_blad("nie-ma", "Nie ma takiej strony.", cors=False, pole=1)
        self.assertEqual((odpowiedz.status, odpowiedz.cors), (HTTPStatus.NOT_FOUND, False))
        self.assertIn(b'"pole": 1', odpowiedz.tresc)


class TestStrumieniaOdpowiedzi(PodstawaSerwera):
    """Strumień zwrócony przez trasę: nagłówki, kawałki bajtów i zdarzeń, zakończenie wykonywane zawsze, błąd w trakcie jako ostatnie zdarzenie."""

    def zarejestruj(self, sciezka: str, odpowiedz: zadanie.Odpowiedz) -> None:
        wpis = Trasa("GET", sciezka, lambda z: odpowiedz)
        for nazwa, wartosc in (("_INDEKS", {**rejestr_tras._INDEKS, ("GET", sciezka): wpis}), ("_SCIEZKI", {*rejestr_tras._SCIEZKI, sciezka})):
            zalozenie = mock.patch.object(rejestr_tras, nazwa, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def test_kawalki_bajtow_z_dlugoscia_i_zakonczeniem(self) -> None:
        zakonczono = threading.Event()  # zakończenie wykonuje wątek serwera po ostatnim zapisie, więc klient może skończyć odczyt przed nim
        strumien = zadanie.Strumien(iter([b"ab", b"cd"]), zakonczono.set, dlugosc=4)
        self.zarejestruj("/api/proba/plik", zadanie.Odpowiedz(HTTPStatus.OK, strumien, "application/gzip", [("Content-Disposition", 'attachment; filename="a.gz"')]))
        status, naglowki, tresc = self.zapytanie("GET", "/api/proba/plik")
        self.assertEqual((status, tresc, naglowki["content-length"], naglowki["content-type"]), (200, b"abcd", "4", "application/gzip"))
        self.assertEqual(naglowki["content-disposition"], 'attachment; filename="a.gz"')
        self.assertEqual(naglowki["cache-control"], "no-store")
        self.assertTrue(zakonczono.wait(5))

    def test_zdarzenia_i_sygnal_zycia(self) -> None:
        strumien = zadanie.Strumien(iter([{"typ": "start"}, None, {"typ": "koniec"}]))
        self.zarejestruj("/api/proba/zdarzenia", zadanie.Odpowiedz(HTTPStatus.OK, strumien, "text/event-stream; charset=utf-8"))
        status, naglowki, tresc = self.zapytanie("GET", "/api/proba/zdarzenia")
        self.assertEqual((status, naglowki["content-type"], "content-length" in naglowki), (200, "text/event-stream; charset=utf-8", False))
        self.assertEqual(tresc, b'data: {"typ": "start"}\n\n: zycie\n\ndata: {"typ": "koniec"}\n\n')

    def test_blad_w_trakcie_strumienia_konczy_zdarzeniem_bledu_i_zamyka_strumien(self) -> None:
        zakonczono = threading.Event()

        def kawalki():
            yield {"typ": "start"}
            raise RuntimeError("TAJNY-SLAD")

        strumien = zadanie.Strumien(kawalki(), zakonczono.set, zdarzenie_bledu={"typ": "blad", "kod": "blad-proby", "komunikat": "Błąd."})
        self.zarejestruj("/api/proba/blad", zadanie.Odpowiedz(HTTPStatus.OK, strumien, "text/event-stream; charset=utf-8"))
        status, _, tresc = self.zapytanie("GET", "/api/proba/blad")
        self.assertEqual(status, 200)
        self.assertEqual(tresc, 'data: {"typ": "start"}\n\ndata: {"typ": "blad", "kod": "blad-proby", "komunikat": "Błąd."}\n\n'.encode())
        self.assertNotIn(b"TAJNY", tresc)
        self.assertTrue(zakonczono.wait(5))
        self.assertTrue(any("RuntimeError" in t and "/api/proba/blad" in t for _, t in self.wpisy))


if __name__ == "__main__":
    unittest.main()
