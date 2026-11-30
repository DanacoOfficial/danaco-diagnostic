# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Token weryfikatora tylko do odczytu: wydanie, wygaśnięcie, odwołanie, odmowa metod zapisu, odmowa spoza 127.0.0.1, brak sekretów w odpowiedziach,
dziennik użycia oraz lista tras POST będących czystymi odczytami."""

import argparse
import contextlib
import http.client
import io
import json
import os
import stat
import threading
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import activity_log, server, verifier_policy, verifier_redaction, verifier_token
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.login import Logowanie
from danaco_diagnostic.management_reads import ODCZYTY
from danaco_diagnostic.server import SerwerHTTP
from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.verifier_token import MAX_ACTIVE, MAX_LIFETIME_S, TOKEN_PREFIX, VerifierTokenStore

from .base import LIMIT_AWARYJNY_S, FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne
from .test_server import PodstawaSerwera


def naglowek(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


class MagazynTokenow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.stan = self.katalog / "stan"
        self.stan.mkdir()
        self.zegar = FalszywyZegar(1_790_000_000.0)
        self.magazyn = VerifierTokenStore(self.stan, self.zegar)

    def test_token_losowy_co_najmniej_256_bitow_a_w_magazynie_tylko_skrot(self) -> None:
        token, opis = self.magazyn.issue(note="próba", issued_by="danaco-official")
        self.assertTrue(token.startswith(TOKEN_PREFIX))
        # token_urlsafe(32) = 32 bajty = 256 bitów, zapisane w 43 znakach base64url
        self.assertGreaterEqual(len(token) - len(TOKEN_PREFIX), 43)
        self.assertNotEqual(token, self.magazyn.issue()[0])
        plik = (self.stan / verifier_token.STORE_NAME)
        tresc = plik.read_text(encoding="utf-8")
        self.assertNotIn(token, tresc)
        self.assertIn(verifier_token.hash_token(token), tresc)
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        self.assertEqual(opis["id"], verifier_token.hash_token(token)[:12])
        self.assertEqual((opis["state"], opis["note"], opis["issued_by"]), ("active", "próba", "danaco-official"))

    def test_waznosc_domyslnie_30_minut_i_nie_wiecej(self) -> None:
        token, _ = self.magazyn.issue()
        self.assertIsNotNone(self.magazyn.check(token))
        self.zegar.przesun(MAX_LIFETIME_S - 1)
        self.assertIsNotNone(self.magazyn.check(token))
        self.zegar.przesun(2)
        self.assertIsNone(self.magazyn.check(token))
        for minuty in (31, 30.1, 0.5, 0, -1, float("inf"), float("nan")):
            with self.subTest(minuty=minuty), self.assertRaises(BladAkcji) as kontekst:
                self.magazyn.issue(minuty)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_krotsza_waznosc(self) -> None:
        token, _ = self.magazyn.issue(5)
        self.zegar.przesun(299)
        self.assertIsNotNone(self.magazyn.check(token))
        self.zegar.przesun(2)
        self.assertIsNone(self.magazyn.check(token))

    def test_reczne_wydluzenie_pliku_nie_wydluza_tokenu(self) -> None:
        token, _ = self.magazyn.issue()
        plik = self.stan / verifier_token.STORE_NAME
        dane = json.loads(plik.read_text(encoding="utf-8"))
        dane["tokens"][0]["expires"] += 86_400
        plik.write_text(json.dumps(dane), encoding="utf-8")
        self.assertIsNotNone(self.magazyn.check(token))
        self.zegar.przesun(MAX_LIFETIME_S + 1)
        self.assertIsNone(self.magazyn.check(token))

    def test_odwolanie_po_identyfikatorze_poczatku_i_wszystkich(self) -> None:
        a, opis_a = self.magazyn.issue()
        b, _ = self.magazyn.issue()
        c, _ = self.magazyn.issue()
        self.assertEqual(self.magazyn.revoke(opis_a["id"]), [opis_a["id"]])
        self.assertIsNone(self.magazyn.check(a))
        self.assertIsNotNone(self.magazyn.check(b))
        self.assertEqual(len(self.magazyn.revoke(None)), 2)
        self.assertIsNone(self.magazyn.check(b))
        self.assertIsNone(self.magazyn.check(c))
        self.assertEqual({w["state"] for w in self.magazyn.listing()}, {"revoked"})
        for zly in ("zzzzzz", "ab", opis_a["id"]):
            with self.subTest(zly=zly), self.assertRaises(BladAkcji):
                self.magazyn.revoke(zly)

    def test_nieznany_pusty_i_obcy_token(self) -> None:
        token, _ = self.magazyn.issue()
        for zly in (None, "", "dvt1.", "dvt1." + "a" * 43, token + "x", token[:-1], "Bearer " + token, "x" * 500, TOKEN_PREFIX + "a" * 500):
            with self.subTest(zly=zly):
                self.assertIsNone(self.magazyn.check(zly))

    def test_limit_wazynych_tokenow(self) -> None:
        for _ in range(MAX_ACTIVE):
            self.magazyn.issue()
        with self.assertRaises(BladAkcji) as kontekst:
            self.magazyn.issue()
        self.assertEqual(kontekst.exception.kod, "limit-wpisow")
        self.magazyn.revoke(None)
        self.magazyn.issue()

    def test_uszkodzony_magazyn_nie_wpuszcza_nikogo(self) -> None:
        token, _ = self.magazyn.issue()
        (self.stan / verifier_token.STORE_NAME).write_text("{nie json", encoding="utf-8")
        with mock.patch.object(verifier_token, "dziennik", Dziennik(wyslij=lambda *_: None)):
            self.assertIsNone(VerifierTokenStore(self.stan, self.zegar).check(token))
        with self.assertRaises(BladAkcji):
            self.magazyn.issue()

    def test_stare_wpisy_sa_usuwane_przy_kolejnym_wydaniu(self) -> None:
        self.magazyn.issue()
        self.zegar.przesun(MAX_LIFETIME_S + verifier_token.RETENTION_S + 10)
        self.magazyn.issue()
        self.assertEqual(len(self.magazyn.listing()), 1)

    def test_wspolbiezne_wydania_nie_gubia_wpisow(self) -> None:
        wyniki: list[str] = []
        def wydaj() -> None:
            wyniki.append(VerifierTokenStore(self.stan, self.zegar).issue()[0])
        watki = [threading.Thread(target=wydaj) for _ in range(MAX_ACTIVE)]
        for watek in watki:
            watek.start()
        for watek in watki:
            watek.join(LIMIT_AWARYJNY_S)
        self.assertEqual(len(wyniki), MAX_ACTIVE)
        self.assertTrue(all(self.magazyn.check(t) is not None for t in wyniki))


class PoleceniePrzezKonto(PrzypadekZKatalogiem):
    """`danaco-diagnostic verifier-token`: wydanie tylko lokalnie, token na standardowe wyjście, bez tokenu w dzienniku."""

    def setUp(self) -> None:
        super().setUp()
        (self.katalog / "stan").mkdir()
        self.u = ustawienia_probne(self.katalog)
        self.wpisy: list[tuple[int, str]] = []
        zalozenie = mock.patch.object(verifier_token, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def uruchom(self, *argv: str) -> tuple[int, str, str]:
        parser = argparse.ArgumentParser()
        verifier_token.add_parser(parser.add_subparsers(dest="polecenie", required=True))
        argumenty = parser.parse_args(["verifier-token", *argv])
        wyjscie, bledy = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(wyjscie), contextlib.redirect_stderr(bledy):
            kod = verifier_token.run(self.u, argumenty)
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def test_wydanie_wypisuje_token_raz_i_nie_zapisuje_go_w_dzienniku(self) -> None:
        kod, wyjscie, opis = self.uruchom("issue", "--minutes", "20", "--note", "weryfikacja próbna")
        token = wyjscie.strip()
        self.assertEqual((kod, token.startswith(TOKEN_PREFIX), "\n" in token), (0, True, False))
        self.assertNotIn(token, opis)
        self.assertTrue(self.wpisy)
        self.assertFalse(any(token in tekst for _, tekst in self.wpisy))
        self.assertTrue(any("zdarzenie=token-weryfikatora" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))
        kod, wykaz, _ = self.uruchom("list")
        self.assertEqual(kod, 0)
        self.assertNotIn(token, wykaz)
        self.assertIn("active", wykaz)

    def test_json_i_odwolanie(self) -> None:
        _, wyjscie, _ = self.uruchom("issue", "--json")
        dane = json.loads(wyjscie)
        self.assertEqual(sorted(dane), ["expires", "id", "issued", "issued_by", "note", "state", "token"])
        self.assertEqual(self.uruchom("revoke", dane["id"])[0], 0)
        self.assertIsNone(VerifierTokenStore(self.u.katalog_stanu).check(dane["token"]))
        kod, _, blad = self.uruchom("revoke")
        self.assertEqual(kod, 1)
        self.assertIn("identyfikator", blad)
        self.assertEqual(self.uruchom("revoke", "--all")[0], 0)

    def test_inne_konto_niz_root_i_wlasciciel_katalogu_dostaje_odmowe(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=os.geteuid() + 12345):
            kod, wyjscie, blad = self.uruchom("issue")
        self.assertEqual((kod, wyjscie), (1, ""))
        self.assertIn("root albo konto usługi", blad)
        self.assertFalse((self.katalog / "stan" / verifier_token.STORE_NAME).exists())

    def test_bez_katalogu_stanu_usluga_nie_dziala(self) -> None:
        (self.katalog / "stan").rmdir()
        kod, _, blad = self.uruchom("issue")
        self.assertEqual(kod, 1)
        self.assertIn("nie działa", blad)

    def test_brak_trasy_http_do_wydawania(self) -> None:
        sciezki = {s for _, s in server.Obsluga._trasy(object.__new__(server.Obsluga))}
        self.assertFalse([s for s in sciezki if "verifier" in s or "weryfikator" in s])


class Spy:
    """Atrapa składnika usługi: zapisuje nazwę każdego wywołanego odczytu (metoda) i zwraca pusty wynik."""

    def __init__(self, nazwa: str, zapis: list[tuple[str, str, Any]], wynik: Any = None) -> None:
        self._nazwa, self._zapis, self._wynik = nazwa, zapis, wynik if wynik is not None else {}

    def __getattr__(self, metoda: str) -> Any:
        def wywolaj(*argumenty: Any, **nazwane: Any) -> Any:
            self._zapis.append((self._nazwa, metoda, (argumenty, nazwane)))
            return dict(self._wynik)
        return wywolaj


class SpyPliki:
    def __init__(self, zapis: list[tuple[str, str, Any]]) -> None:
        self._zapis = zapis

    def json(self, serwer_docelowy: str, operacja: str, parametry: dict[str, Any], wejscie: bytes | None = None, czas_s: float = 0.0) -> dict[str, Any]:
        self._zapis.append(("pliki", operacja, wejscie))
        return {"wpisy": []}


class SpyOdczyty:
    def __init__(self, zapis: list[tuple[str, str, Any]]) -> None:
        self._zapis = zapis

    def odczytaj(self, serwer_docelowy: str, nazwa: str, parametry: Any) -> dict[str, Any]:
        self._zapis.append(("odczyty", nazwa, parametry))
        return {"nazwa": nazwa}


class SpyPoczta:
    def __init__(self, zapis: list[tuple[str, str, Any]]) -> None:
        self._zapis = zapis

    def wykonaj(self, operacja: str, zadanie: dict[str, Any]) -> dict[str, Any]:
        self._zapis.append(("poczta", operacja, None))
        return {"konta": []}

    def przeglad_cloudflare(self) -> dict[str, Any]:
        self._zapis.append(("cloudflare", "przeglad", None))
        return {"strefy": []}


class SerwerZTokenem(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.u.katalog_stanu.mkdir(parents=True, exist_ok=True)
        self.magazyn = VerifierTokenStore(self.u.katalog_stanu, self.zegar_unix)
        self.usluga.weryfikator = self.magazyn
        self.usluga.zbiorczy = b'{"serwery":{"danaco-nexus":{"nazwa":"x"}}}'
        self.dziennik_akcji = self.katalog / "logi"
        server.dziennik.ustaw_katalog_akcji(self.dziennik_akcji)
        self.addCleanup(server.dziennik.ustaw_katalog_akcji, None)
        self.token, self.opis = self.magazyn.issue(note="test")

    def wpisy_dziennika(self) -> list[dict[str, Any]]:
        wynik = []
        for plik in sorted(self.dziennik_akcji.glob("akcje-*.jsonl")):
            wynik += [json.loads(w) for w in plik.read_text(encoding="utf-8").splitlines()]
        return wynik

    def wpisy_tokenu(self) -> list[dict[str, Any]]:
        return [w for w in self.wpisy_dziennika() if w.get("zdarzenie") == verifier_token.EVENT_NAME]

    def z_tokenem(self, metoda: str, sciezka: str, tresc: Any = None, naglowki: dict[str, str] | None = None) -> tuple[int, dict[str, str], Any]:
        status, glowki, surowe = self.zapytanie(metoda, sciezka, tresc, {**naglowek(self.token), **(naglowki or {})})
        try:
            return status, glowki, json.loads(surowe)
        except ValueError:
            return status, glowki, surowe


class TestMetodIAdresu(SerwerZTokenem):
    def test_get_i_head_z_tokenem_dzialaja(self) -> None:
        status, _, dane = self.z_tokenem("GET", "/api/stan")
        self.assertEqual((status, dane["serwery"]["danaco-nexus"]["nazwa"]), (200, "x"))
        status, glowki, tresc = self.zapytanie("HEAD", "/api/stan", naglowki=naglowek(self.token))
        self.assertEqual((status, tresc), (200, b""))
        # HEAD niesie Content-Length odpowiedzi GET (po filtrze pól), ale bez treści.
        self.assertEqual(int(glowki["content-length"]), len(self.zapytanie("GET", "/api/stan", naglowki=naglowek(self.token))[2]))
        self.assertEqual(self.z_tokenem("GET", "/api/zdrowie")[0], 200)

    def test_metody_zmieniajace_stan_daja_403_z_kodem(self) -> None:
        for metoda in ("POST", "PUT", "PATCH", "DELETE"):
            for sciezka in ("/api/akcje/wykonaj", "/api/akcje/przygotuj", "/api/pliki/zapisz", "/api/file-editor/save", "/api/kosz/usun", "/api/sesja/zaloguj",
                            "/api/stan", "/api/nie-ma-takiej-trasy"):
                with self.subTest(metoda=metoda, sciezka=sciezka):
                    status, _, dane = self.z_tokenem(metoda, sciezka, {} if metoda != "DELETE" else None)
                    self.assertEqual((status, dane["kod"], dane["ok"]), (403, "verifier-read-only", False))

    def test_zmiany_nie_docieraja_do_obslugi(self) -> None:
        with mock.patch.object(Akcje, "wykonaj") as wykonaj, mock.patch.object(Akcje, "przygotuj") as przygotuj, \
                mock.patch.object(Logowanie, "zaloguj") as zaloguj, mock.patch.object(Logowanie, "zmien_haslo") as haslo:
            for sciezka, tresc in (("/api/akcje/wykonaj", {"token": "x"}), ("/api/akcje/przygotuj", {"akcja": "restart-uslugi"}), ("/api/sesja/zaloguj", {"haslo": "x"}),
                                   ("/api/profil/haslo", {"obecne": "a", "nowe": "b"}), ("/api/kosz/oproznij", {"serwer": "danaco-nexus"})):
                self.assertEqual(self.z_tokenem("POST", sciezka, tresc)[2]["kod"], "verifier-read-only")
        for atrapa in (wykonaj, przygotuj, zaloguj, haslo):
            atrapa.assert_not_called()
        self.assertEqual(self.usluga.zmiany_kosza, [])

    def test_aktywnosc_sesji_pozostaje_odmowa(self) -> None:
        self.assertEqual(self.z_tokenem("POST", "/api/sesja/aktywnosc", {})[2]["kod"], "verifier-read-only")
        self.assertEqual(self.z_tokenem("POST", "/api/sesja/wyloguj", {})[2]["kod"], "verifier-read-only")

    def test_odmowa_spoza_localhost_nawet_z_waznym_tokenem(self) -> None:
        polaczenie = http.client.HTTPConnection("127.0.0.1", self.port, timeout=LIMIT_AWARYJNY_S, source_address=("127.0.0.2", 0))
        try:
            polaczenie.request("GET", "/api/stan", headers=naglowek(self.token))
            odpowiedz = polaczenie.getresponse()
            dane = json.loads(odpowiedz.read())
        finally:
            polaczenie.close()
        self.assertEqual((odpowiedz.status, dane["kod"]), (403, "verifier-local-only"))
        self.assertNotIn("serwery", dane)
        wpis = self.wpisy_tokenu()[-1]
        self.assertEqual((wpis["wynik"], wpis["zrodlo"], wpis["cel"]["kod_http"]), ("odmowa:verifier-local-only", "127.0.0.2", 403))

    def test_adres_w_naglowkach_nie_zmienia_decyzji(self) -> None:
        # Połączenie bezpośrednie: nagłówki serwera pośredniczącego odrzuca usługa, a adres bierze z gniazda.
        for glowka in ("X-Forwarded-For", "X-Real-IP", "Forwarded", "Via"):
            with self.subTest(glowka=glowka):
                status, _, dane = self.z_tokenem("GET", "/api/stan", naglowki={glowka: "127.0.0.1"})
                self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertEqual(self.z_tokenem("GET", "/api/stan")[0], 200)

    def test_nieprawidlowy_wygasly_i_odwolany_token(self) -> None:
        for token in ("dvt1.zly-token", TOKEN_PREFIX + "a" * 43):
            status, _, dane = self.zapytanie("GET", "/api/stan", naglowki=naglowek(token))
            self.assertEqual((status, json.loads(dane)["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.z_tokenem("GET", "/api/stan")[0], 200)
        self.magazyn.revoke(None)
        self.assertEqual(self.z_tokenem("GET", "/api/stan")[2]["kod"], "sesja-wygasla")
        nowy, _ = self.magazyn.issue()
        self.zegar_unix.przesun(MAX_LIFETIME_S + 1)
        status, _, dane = self.zapytanie("GET", "/api/stan", naglowki=naglowek(nowy))
        self.assertEqual((status, json.loads(dane)["kod"]), (401, "sesja-wygasla"))

    def test_niewazny_token_nie_psuje_tras_bez_sesji_ale_trafia_do_dziennika(self) -> None:
        # Strona wysyła klucz sesji w każdym żądaniu, także w /api/zdrowie, którego sprawdzenie przy ekranie logowania musi się udać.
        self.magazyn.revoke(None)
        status, _, dane = self.zapytanie("GET", "/api/zdrowie", naglowki=naglowek(self.token))
        self.assertEqual((status, json.loads(dane)["ok"]), (200, True))
        self.assertEqual(self.zapytanie("HEAD", "/api/stan", naglowki=naglowek(self.token))[0], 501)
        self.assertEqual(self.zapytanie("GET", "/api/stan", naglowki=naglowek(self.token))[0], 401)
        self.assertEqual([(w["cel"]["sciezka"], w["cel"]["kod_http"], w["wynik"]) for w in self.wpisy_tokenu()],
                         [("/api/zdrowie", 200, "odmowa:token-niewazny"), ("/api/stan", 501, "odmowa:token-niewazny"), ("/api/stan", 401, "odmowa:token-niewazny")])

    def test_zwykla_sesja_i_metody_bez_tokenu_bez_zmian(self) -> None:
        sesja = self.zaloguj()
        self.assertEqual(self.zapytanie("GET", "/api/stan", naglowki={"Origin": "null", "Authorization": "Bearer " + sesja})[0], 200)
        for metoda in ("HEAD", "PUT", "PATCH", "DELETE"):
            with self.subTest(metoda=metoda):
                self.assertEqual(self.zapytanie(metoda, "/api/stan")[0], 501)
        self.assertEqual(self.zapytanie("GET", "/api/stan", naglowki=naglowek("cokolwiek"))[0], 401)

    def test_trasy_spoza_listy_odczytow_sa_zamkniete(self) -> None:
        for sciezka in ("/api/pliki/plik", "/api/maszyny/wyniki/plik", "/api/poczta/zalacznik/plik", "/api/cloud/obiekt/plik", "/api/printer/scans/skan-1.pdf",
                        "/api/printer/scans/skan-1.pdf/preview", "/api/asystent/rozmowa", "/api/asystent/rozmowy", "/api/asystent/instrukcja", "/api/asystent/ustawienia",
                        "/api/asystent/glosy", "/api/stan/lokalny", "/api/strony/szczegoly/lokalne", "/api/preview-browser/frame/abc/index.html",
                        "/api/../etc/passwd", "/api//stan", "/api/%73tan", "/nic"):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.z_tokenem("GET", sciezka)
                self.assertEqual((status, dane["kod"]), (403, "verifier-route-denied"))

    def test_lista_tras_get_jest_zamknieta_i_nie_ma_w_niej_tresci_plikow(self) -> None:
        trasy = server.Obsluga._trasy(object.__new__(server.Obsluga))
        dozwolone = sorted(s for m, s in trasy if m == "GET" and verifier_policy.route_allowed(s))
        zamkniete = sorted(s for m, s in trasy if m == "GET" and not verifier_policy.route_allowed(s))
        self.assertGreater(len(dozwolone), 60)
        for sciezka in ("/api/pliki/plik", "/api/maszyny/wyniki/plik", "/api/poczta/zalacznik/plik", "/api/cloud/obiekt/plik", "/api/asystent/rozmowa", "/api/asystent/rozmowy",
                        "/api/asystent/instrukcja", "/api/asystent/instrukcja/wersja", "/api/asystent/ustawienia", "/api/asystent/glosy", "/api/asystent/diagnoza",
                        "/api/stan/lokalny", "/api/strony/szczegoly/lokalne"):
            self.assertIn(sciezka, zamkniete)
            self.assertNotIn(sciezka, dozwolone)
        for sciezka in ("/", "/api/stan", "/api/pakiet", "/api/profil", "/api/activity-log", "/api/sales/overview", "/api/odwiedziny/przeglad", "/api/danaco-config/raport",
                        "/api/platforms/list", "/api/projects", "/api/cloud/ovh", "/api/printer/status"):
            self.assertIn(sciezka, dozwolone)


class TestDziennika(SerwerZTokenem):
    def test_kazde_uzycie_jest_zapisane_z_czasem_sciezka_i_kodem(self) -> None:
        self.z_tokenem("GET", "/api/stan")
        self.z_tokenem("GET", "/api/profil")
        self.z_tokenem("POST", "/api/akcje/wykonaj", {})
        self.z_tokenem("GET", "/api/pliki/plik?sciezka=%2Fetc%2Fshadow")
        self.zapytanie("GET", "/api/stan", naglowki=naglowek("dvt1.zly"))
        wpisy = self.wpisy_tokenu()
        self.assertEqual([(w["cel"]["sciezka"], w["cel"]["metoda"], w["cel"]["kod_http"], w["wynik"]) for w in wpisy], [
            ("/api/stan", "GET", 200, "ok"), ("/api/profil", "GET", 200, "ok"), ("/api/akcje/wykonaj", "POST", 403, "odmowa:verifier-read-only"),
            ("/api/pliki/plik", "GET", 403, "odmowa:verifier-route-denied"), ("/api/stan", "GET", 401, "odmowa:token-niewazny")])
        self.assertTrue(all(w["czas"].endswith("Z") and w["zrodlo"] == "127.0.0.1" for w in wpisy))
        self.assertTrue(all(self.opis["id"] in w["komunikat"] for w in wpisy[:4]))

    def test_token_i_naglowek_nie_trafiaja_do_zadnego_dziennika(self) -> None:
        self.z_tokenem("GET", "/api/stan")
        self.z_tokenem("POST", "/api/akcje/wykonaj", {})
        calosc = json.dumps(self.wpisy_dziennika()) + " ".join(t for _, t in self.wpisy)
        self.assertNotIn(self.token, calosc)
        self.assertNotIn(self.token.removeprefix(TOKEN_PREFIX), calosc)
        self.assertNotIn("Authorization", calosc)

    def test_wpisy_sa_w_historii_czynnosci_jako_logowania(self) -> None:
        self.z_tokenem("GET", "/api/stan")
        self.z_tokenem("PUT", "/api/stan")
        znormalizowane = [activity_log.znormalizuj(w, "danaco-nexus") for w in self.wpisy_tokenu()]
        self.assertTrue(all(w is not None for w in znormalizowane))
        self.assertEqual([(w["source"], w["action"], w["result"], w["target"], w["actor"]) for w in znormalizowane],
                         [("login", "token-weryfikatora", "ok", "/api/stan", "agent"), ("login", "token-weryfikatora", "denied", "/api/stan", "agent")])
        self.assertIn("token-weryfikatora", activity_log.AKCJE_ZDARZEN)
        self.assertEqual(znormalizowane[1]["details"]["cel"], {"sciezka": "/api/stan", "metoda": "PUT", "kod_http": 403})


class TestSekretow(SerwerZTokenem):
    SEKRETY = {
        "stripe": "sk_live_" + "A1b2C3d4E5f6G7h8I9j0K1l2",
        "restricted": "rk_live_" + "Z9y8X7w6V5u4T3s2R1q0P9o8",
        "webhook": "whsec_" + "a1b2c3d4e5f6g7h8i9j0k1l2m3n4",
        "model": "sk-ant-oat01-" + "Qw3rTy7uIoPaSdFgHjKlZxCvBn",
        "github": "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789",
        "haslo": "Tajne-Haslo-123",
    }

    def stan_z_sekretami(self) -> dict[str, Any]:
        return {"serwery": {"danaco-nexus": {
            "nazwa": "danaco-nexus", "klucz": "usluga:ssh.service", "commit": "0123456789abcdef0123456789abcdef01234567", "passed": "tak",
            "konta": [{"nazwa": "model-1", "token": self.SEKRETY["model"], "api_key": self.SEKRETY["stripe"], "haslo": self.SEKRETY["haslo"], "haslo_ustawione": True,
                       "tokens": 1200, "ukryty": {"secret": {"a": "wartosc", "length": 12}}}],
            "klucz_model": {"token": {"prefix": "sk-ant-oat01-", "last4": "abcd", "length": 108}},
            "opis": f"Webhook {self.SEKRETY['webhook']} i klucz {self.SEKRETY['restricted']} oraz https://uzytkownik:{self.SEKRETY['haslo']}@host.example/repo",
            "naglowek": f"Authorization: Bearer {self.SEKRETY['github']}",
            "pem": "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkq\n-----END PRIVATE KEY-----",
        }}}

    def test_odpowiedzi_dla_tokenu_nie_maja_sekretow_a_pola_zamaskowane_zostaja(self) -> None:
        self.usluga.zbiorczy = json.dumps(self.stan_z_sekretami()).encode()
        status, _, dane = self.z_tokenem("GET", "/api/stan")
        surowe = json.dumps(dane)
        self.assertEqual(status, 200)
        for nazwa, sekret in self.SEKRETY.items():
            self.assertNotIn(sekret, surowe, nazwa)
        self.assertNotIn("BEGIN PRIVATE KEY", surowe)
        wezel = dane["serwery"]["danaco-nexus"]
        self.assertEqual(wezel["konta"][0]["token"], verifier_redaction.MASK)
        self.assertEqual(wezel["konta"][0]["haslo"], verifier_redaction.MASK)
        self.assertEqual(wezel["konta"][0]["api_key"], verifier_redaction.MASK)
        self.assertEqual(wezel["klucz_model"]["token"], {"prefix": "sk-ant-oat01-", "last4": "abcd", "length": 108})
        # pola niebędące sekretami zostają: identyfikator „klucz”, skrót commitu, liczby, wartości logiczne
        self.assertEqual((wezel["klucz"], wezel["commit"], wezel["passed"]), ("usluga:ssh.service", "0123456789abcdef0123456789abcdef01234567", "tak"))
        self.assertEqual((wezel["konta"][0]["tokens"], wezel["konta"][0]["haslo_ustawione"]), (1200, True))
        self.assertEqual(wezel["konta"][0]["ukryty"]["secret"], {"a": verifier_redaction.MASK, "length": 12})

    def test_filtr_nie_dotyczy_zwyklej_sesji(self) -> None:
        self.usluga.zbiorczy = json.dumps(self.stan_z_sekretami()).encode()
        sesja = self.zaloguj()
        _, _, dane = self.json("GET", "/api/stan", naglowki={"Origin": "null", "Authorization": "Bearer " + sesja})
        self.assertEqual(dane["serwery"]["danaco-nexus"]["konta"][0]["haslo"], self.SEKRETY["haslo"])

    def test_profil_ma_zamaskowany_adres_email(self) -> None:
        status, _, dane = self.z_tokenem("GET", "/api/profil")
        self.assertEqual(status, 200)
        self.assertNotIn("wlasciciel@example.pl", json.dumps(dane))
        self.assertTrue(dane["email"])

    def test_blad_filtra_to_odmowa_a_nie_odpowiedz_bez_filtra(self) -> None:
        self.usluga.zbiorczy = b"to nie jest json"
        status, _, dane = self.z_tokenem("GET", "/api/stan")
        self.assertEqual((status, dane["kod"]), (500, "verifier-redaction-failed"))
        self.assertNotIn("to nie jest json", json.dumps(dane))

    def test_filtr_wzorcow_i_nazw(self) -> None:
        maska = verifier_redaction.MASK
        redact = verifier_redaction.redact
        self.assertEqual(redact({"Authorization": "x", "cookie": "y", "client_secret": "z", "private_key": "k", "pw": "p", "pass_word": "q"}),
                         {"Authorization": maska, "cookie": maska, "client_secret": maska, "private_key": maska, "pw": maska, "pass_word": maska})
        self.assertEqual(redact({"passed": "ok", "bypass": "ok", "compass": "ok", "sort_key": "nazwa", "key": "id-1", "klucz": "wiersz-3"}),
                         {"passed": "ok", "bypass": "ok", "compass": "ok", "sort_key": "nazwa", "key": "id-1", "klucz": "wiersz-3"})
        self.assertEqual(redact({"token": ""}), {"token": ""})
        self.assertEqual(redact({"token": None, "password": False, "secret": 5}), {"token": None, "password": False, "secret": 5})
        self.assertEqual(redact(["sk_live_" + "A" * 24, {"a": "dvt1." + "b" * 43}]), [maska, {"a": maska}])
        self.assertEqual(redact("zwykły tekst bez sekretów, dłuższy niż szesnaście znaków"), "zwykły tekst bez sekretów, dłuższy niż szesnaście znaków")
        self.assertEqual(redact({"sk_live_" + "A" * 24: 1}), {maska: 1})
        with self.assertRaises(verifier_redaction.RedactionError):
            verifier_redaction.redact_json_bytes(b"{", "/api/stan")


CIALA_POST = {
    "/api/zadania/szczegoly": {"serwer": "danaco-nexus", "zadanie": "danaco-kopia.timer"},
    "/api/zarzadzanie/odczyt": {"serwer": "danaco-nexus", "odczyt": "konta"},
    "/api/kosz/lista": {"serwer": "danaco-nexus", "szukaj": "raport"},
    "/api/kosz/rozmiar": {"serwer": "danaco-nexus", "sciezki": ["/danaco-nexus/danaco-trash/a"]},
    "/api/pliki/lista": {"serwer": "danaco-nexus", "sciezka": "/srv/data"},
    "/api/pliki/wlasciwosci": {"serwer": "danaco-nexus", "sciezka": "/srv/data/a.txt"},
    "/api/pliki/wlasciwosci/rozmiar": {"serwer": "danaco-nexus", "sciezka": "/srv/data"},
    "/api/pliki/uprawnienia/odczyt": {"serwer": "danaco-nexus", "sciezki": ["/srv/data"]},
    "/api/pliki/historia": {"serwer": "danaco-nexus", "sciezka": "/srv/data/a.txt"},
    "/api/poczta/przeglad": {},
    "/api/poczta/domena-dns": {"domena_id": "d1"},
    "/api/poczta/cloudflare": {},
    "/api/backup-restore/zrodla": {"serwer": "danaco-nexus"},
    "/api/backup-restore/punkty": {"serwer": "danaco-nexus", "source": "pliki"},
    "/api/backup-restore/historia": {"serwer": "danaco-nexus"},
    "/api/konfiguracja/stan": {"serwer": "danaco-nexus"},
    "/api/konfiguracja/pliki": {"serwer": "danaco-nexus", "prefiks": "diagnostic"},
    "/api/konfiguracja/historia": {"serwer": "danaco-nexus", "limit": 5},
    "/api/connectivity/tunnel": {"serwer": "danaco-nexus"},
    "/api/connectivity/terminals": {"serwer": "danaco-nexus"},
    "/api/shared-files/overview": {},
}
# Trasy POST, które ten token ma odrzucać mimo że wyglądają na odczyty: treść plików, wiadomości i różnic, tokeny podglądu, montowanie i zadania pomiarowe.
POST_ZAMKNIETE = (
    "/api/pliki/tekst", "/api/pliki/pobierz", "/api/pliki/szukaj", "/api/pliki/sprawdz", "/api/pliki/uprawnienia/podglad", "/api/file-editor/state", "/api/konfiguracja/plik",
    "/api/konfiguracja/roznica", "/api/konfiguracja/zmiana", "/api/poczta/foldery", "/api/poczta/wiadomosci", "/api/poczta/wiadomosc", "/api/poczta/zalacznik",
    "/api/backup-restore/podglad", "/api/backup-restore/drzewo", "/api/backup-restore/porownaj", "/api/backup-restore/szukaj", "/api/backup-restore/przywroc-plan",
    "/api/kopie/punkt/stan", "/api/kopie/punkt/porownaj", "/api/kopie/punkt/przywroc/podglad", "/api/shared-files/search", "/api/shared-files/favorite",
    "/api/danaco-config/podglad", "/api/danaco-config/podglad-zasobu", "/api/danaco-config/hooki/validate", "/api/polaczenia/testuj", "/api/releases/check",
    "/api/dostep/sprawdz", "/api/procesy/porzadek", "/api/preview-browser/probe", "/api/preview-browser/screenshot", "/api/preview-browser/ticket",
    "/api/cloud/obiekt/pobierz", "/api/asystent/zapytanie", "/api/danaco-too/rozmowa", "/api/printer/print/validate",
    # Edytor plików w trybie porcjowym: fragmenty treści plików, szukanie w treści, sesje zapisu i porcje nowej treści (treść plików zostaje zamknięta dla tokenu).
    *("/api/file-editor/chunked/" + trasa for trasa in ("open", "read", "search", "line", "begin", "chunk", "prepare", "save", "cancel")),
)


class TestOdczytowPost(SerwerZTokenem):
    def setUp(self) -> None:
        super().setUp()
        self.zapis: list[tuple[str, str, Any]] = []
        self.usluga.pliki = SpyPliki(self.zapis)
        self.usluga.odczyty = SpyOdczyty(self.zapis)
        self.usluga.zarzadzanie_poczta = SpyPoczta(self.zapis)
        self.usluga.zadania_serwerow = Spy("zadania", self.zapis)
        self.usluga.pliki_wspolne = Spy("wspolne", self.zapis)
        self.trasy = server.Obsluga._trasy(object.__new__(server.Obsluga))

    def test_lista_odpowiada_trasom_obslugi_i_ma_uzasadnienia(self) -> None:
        self.assertEqual(sorted(CIALA_POST), sorted(verifier_policy.POST_READ_ROUTES))
        for sciezka, wpis in verifier_policy.POST_READ_ROUTES.items():
            self.assertIn(("POST", sciezka), self.trasy, sciezka)
            self.assertGreater(len(wpis.reason), 40, sciezka)
        self.assertTrue(verifier_policy.MANAGEMENT_READS <= set(ODCZYTY))
        self.assertNotIn("/api/sesja/aktywnosc", verifier_policy.POST_READ_ROUTES)

    def test_kazda_trasa_odczytu_dziala_i_wywoluje_tylko_odczyty(self) -> None:
        for sciezka, tresc in CIALA_POST.items():
            with self.subTest(sciezka=sciezka):
                self.zapis.clear()
                status, _, dane = self.z_tokenem("POST", sciezka, tresc)
                self.assertEqual(status, 200, dane)
                wpis = verifier_policy.POST_READ_ROUTES[sciezka]
                for zrodlo, operacja, wejscie in self.zapis:
                    if zrodlo in ("pliki", "poczta", "odczyty"):
                        if sciezka == "/api/zarzadzanie/odczyt":
                            self.assertIn(operacja, verifier_policy.MANAGEMENT_READS)
                        else:
                            self.assertIn(operacja, wpis.operations, f"{sciezka}: operacja {operacja}")
                    if zrodlo == "pliki":
                        self.assertIsNone(wejscie, "odczyt nie wysyła danych na wejście operacji")
                    self.assertIn(zrodlo, ("pliki", "poczta", "cloudflare", "odczyty", "zadania", "wspolne"))
                    self.assertIn(operacja, ("szczegoly", "przeglad", "przeglad_cloudflare") + tuple(wpis.operations) + tuple(verifier_policy.MANAGEMENT_READS))
                self.assertEqual(self.usluga.zmiany_kosza, [])

    def test_odczyty_nie_zapisuja_do_dziennika_akcji_poza_uzyciem_tokenu(self) -> None:
        for sciezka, tresc in CIALA_POST.items():
            self.z_tokenem("POST", sciezka, tresc)
        obce = [w for w in self.wpisy_dziennika() if w.get("zdarzenie") != verifier_token.EVENT_NAME]
        self.assertEqual(obce, [])
        self.assertEqual(len(self.wpisy_tokenu()), len(CIALA_POST))
        self.assertEqual({w["wynik"] for w in self.wpisy_tokenu()}, {"ok"})

    def test_zadne_wywolanie_nie_uzywa_akcji_ani_zapisow(self) -> None:
        with mock.patch.object(Akcje, "wykonaj") as wykonaj, mock.patch.object(Akcje, "przygotuj") as przygotuj, \
                mock.patch.object(Akcje, "wykonaj_podpisane") as podpisane:
            for sciezka, tresc in CIALA_POST.items():
                self.z_tokenem("POST", sciezka, tresc)
        for atrapa in (wykonaj, przygotuj, podpisane):
            atrapa.assert_not_called()

    def test_kazda_inna_trasa_post_daje_403_verifier_read_only(self) -> None:
        zamkniete = [s for m, s in self.trasy if m == "POST" and s not in verifier_policy.POST_READ_ROUTES]
        self.assertGreater(len(zamkniete), 100)
        self.zapis.clear()
        for sciezka in zamkniete:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.z_tokenem("POST", sciezka, {"serwer": "danaco-nexus", "sciezka": "/srv/data"})
                self.assertEqual((status, dane["kod"]), (403, "verifier-read-only"))
        self.assertEqual(self.zapis, [])
        for sciezka in POST_ZAMKNIETE:
            self.assertIn(("POST", sciezka), self.trasy, sciezka)
            self.assertNotIn(sciezka, verifier_policy.POST_READ_ROUTES, sciezka)
            self.assertIn(sciezka, zamkniete)

    def test_odczyty_zarzadzania_tylko_z_listy(self) -> None:
        for odczyt in sorted(verifier_policy.MANAGEMENT_READS):
            with self.subTest(odczyt=odczyt):
                self.assertEqual(self.z_tokenem("POST", "/api/zarzadzanie/odczyt", {"serwer": "danaco-nexus", "odczyt": odczyt})[0], 200)
        self.zapis.clear()
        for odczyt in ("pomiar-start", "dziennik", "kontener-dziennik", "sesja-opis", "sesja-przebieg", "sesje-claude", "tokeny-github", "git-diff", "git-status",
                       "strona-sprawdzenie", "caddy-sprawdzenie", "nieznany", "", None, 5):
            with self.subTest(odczyt=odczyt):
                status, _, dane = self.z_tokenem("POST", "/api/zarzadzanie/odczyt", {"serwer": "danaco-nexus", "odczyt": odczyt})
                self.assertEqual((status, dane["kod"]), (403, "verifier-read-only"))
        self.assertEqual(self.zapis, [])

    def test_sciezki_w_katalogu_punktu_kopii_i_z_kropkami_sa_zamkniete(self) -> None:
        punkt = str(self.u.katalog_danych / "backup-points" / "montaz" / "x")
        for sciezka, tresc in (("/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": punkt}), ("/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/srv/../etc"}),
                               ("/api/pliki/uprawnienia/odczyt", {"serwer": "danaco-nexus", "sciezki": ["/srv/data", punkt]}),
                               ("/api/pliki/wlasciwosci", {"serwer": "danaco-nexus", "sciezka": "/x/backup-points"})):
            with self.subTest(sciezka=sciezka, tresc=tresc):
                status, _, dane = self.z_tokenem("POST", sciezka, tresc)
                self.assertEqual((status, dane["kod"]), (403, "verifier-route-denied"))
        self.assertEqual(self.zapis, [])

    def test_zla_tresc_odczytu_nie_dociera_do_obslugi(self) -> None:
        status, _, dane = self.zapytanie("POST", "/api/pliki/lista", naglowki=naglowek(self.token), surowe=b"{")
        self.assertEqual((status, json.loads(dane)["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.zapytanie("POST", "/api/pliki/lista", naglowki={**naglowek(self.token), "Content-Type": "text/plain"}, surowe=b"{}")
        self.assertEqual((status, json.loads(dane)["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.z_tokenem("POST", "/api/pliki/lista", ["lista"])
        self.assertEqual((status, dane["kod"]), (403, "verifier-read-only"))
        self.assertEqual(self.zapis, [])

    def test_odczyty_post_tez_przechodza_przez_filtr_sekretow(self) -> None:
        sekret = "sk_live_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        self.usluga.odczyty = mock.Mock(odczytaj=mock.Mock(return_value={"zapora": {"haslo": "Tajne-Haslo-123", "regula": f"allow {sekret}"}}))
        _, _, dane = self.z_tokenem("POST", "/api/zarzadzanie/odczyt", {"serwer": "danaco-nexus", "odczyt": "zapora"})
        self.assertNotIn(sekret, json.dumps(dane))
        self.assertEqual(dane["zapora"]["haslo"], verifier_redaction.MASK)


class TestCaddy(PodstawaSerwera):
    """Przez gniazdo Caddy token nie jest przyjmowany, także gdy nagłówek źródła wskazuje 127.0.0.1."""

    def setUp(self) -> None:
        super().setUp()
        self.zatrzymaj()
        self.u.katalog_stanu.mkdir(parents=True, exist_ok=True)
        self.magazyn = VerifierTokenStore(self.u.katalog_stanu, self.zegar_unix)
        self.usluga.weryfikator = self.magazyn
        self.usluga.zbiorczy = b'{"serwery":{}}'
        self.serwer = SerwerHTTP(("127.0.0.1", 0), self.usluga, przez_caddy=True)
        self.port = self.serwer.server_address[1]
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()
        self.token, _ = self.magazyn.issue()

    def test_token_przez_caddy_jest_odrzucony(self) -> None:
        for xff in ("127.0.0.1", "::1", "203.0.113.5", "127.0.0.1, 203.0.113.5", ""):
            with self.subTest(xff=xff):
                status, _, dane = self.json("GET", "/api/stan", naglowki={**naglowek(self.token), "X-Forwarded-For": xff})
                self.assertEqual((status, dane["kod"]), (403, "verifier-local-only"))
        status, _, dane = self.json("POST", "/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/srv"}, {**naglowek(self.token), "X-Forwarded-For": "127.0.0.1"})
        self.assertEqual((status, dane["kod"]), (403, "verifier-local-only"))


if __name__ == "__main__":
    unittest.main()
