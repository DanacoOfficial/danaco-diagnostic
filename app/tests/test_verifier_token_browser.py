# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Token weryfikatora w prawdziwej przeglądarce (Chromium, Playwright): usługa próbna z prawdziwym kodem tras, token wydany poleceniem lokalnym
`danaco-diagnostic verifier-token issue`, scenariusz `browser/verifier-token.cjs`. Wolny, więc tylko z `DANACO_TESTY_PRZEGLADARKA=1`
(na staging i serwerze próbnym: danaco-nexus, gdzie jest Chromium)."""

import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from danaco_diagnostic import server
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.app import Aplikacja
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.server import SerwerHTTP
from danaco_diagnostic.page import wygeneruj
from danaco_diagnostic.settings import wczytaj
from danaco_diagnostic.authentication import Uwierzytelnianie
from danaco_diagnostic.verifier_token import TOKEN_PREFIX, VerifierTokenStore

from .sample_state import stan_zbiorczy
from .test_actions import FalszywiSasiedzi
from .test_server import FalszywaUsluga

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
SZABLON = KATALOG_APLIKACJI / "template" / "index.html"
SCENARIUSZ = Path(__file__).resolve().parent / "browser" / "verifier-token.cjs"
MODULY_NODE = "/danaco-nexus/danaco-programs/kod/node/lib/node_modules"
PRZEGLADARKI = "/danaco-nexus/danaco-cache/playwright"
ZMIENNA_WLACZAJACA = "DANACO_TESTY_PRZEGLADARKA"
KOD_BRAK_PRZEGLADARKI = 3
LIMIT_SCENARIUSZA_S = 600
SEKRET = "Tajne-Haslo-Z-Testu-4711"


class SpyPlikow:
    """Odczyty plików usługi próbnej: lista pusta; zapisuje nazwy operacji."""

    def __init__(self) -> None:
        self.operacje: list[str] = []

    def json(self, serwer_docelowy: str, operacja: str, parametry: dict[str, Any], wejscie: bytes | None = None, czas_s: float = 0.0) -> dict[str, Any]:
        self.operacje.append(operacja)
        return {"dostepny": True, "wpisy": [], "korzenie": []}


class UslugaPrzegladarkowa(FalszywaUsluga):
    """Prawdziwe trasy i obsługa tokenu; stan, strona i odczyty plików są próbne."""

    def __init__(self, ustawienia: Any, akcje: Akcje, uw: Uwierzytelnianie) -> None:
        super().__init__(ustawienia, akcje, uw)
        self.weryfikator = VerifierTokenStore(ustawienia.katalog_stanu)
        self.aplikacja = Aplikacja(ustawienia.katalog_aplikacji)
        self.odczyty = None
        self.pliki = SpyPlikow()
        self.logowanie = SimpleNamespace(widok_profilu=lambda *_: {"ok": True, "email": "wlasciciel@example.pl", "urzadzenia": [], "sesje": [], "dodawanie_urzadzen": False})
        self.asystent = SimpleNamespace(widok_stanu=lambda: {"ok": True, "dostepny": False, "powod": "Asystent jest wyłączony w usłudze próbnej."})


def ustawienia_json(katalog: Path, port: int) -> dict[str, Any]:
    return {
        "serwer": "danaco-nexus", "wyjscie": str(katalog / "wyjscie"), "port": port, "nasluch": ["127.0.0.1"], "serwer_akcji": "danaco-nexus",
        "adresy_strony": [f"http://127.0.0.1:{port}"], "sasiedzi": [], "haslo_modul": None, "srodowiska_kod": None, "kosz": str(katalog / "kosz"), "sesje": str(katalog / "sesje"),
        "konfiguracje_claude": [], "klucz_serwerow": str(katalog / "klucz"), "katalog_stanu": str(katalog / "stan"), "katalog_logow": str(katalog / "logi"),
        "profil": str(katalog / "wlasciciel.json"), "siec": {"monitoring_json": None},
        "danaco_config": {"korzen": str(katalog / "danaco-config"), "magazyn": str(katalog / "code-cli"), "program": str(katalog / "danaco-code-cli"),
                          "katalogi_kodu": [str(katalog / "projekty")], "przechwytywanie": False},
    }


class TestTokenuWPrzegladarce(unittest.TestCase):
    def polecenie(self, plik_ustawien: Path, *argumenty: str) -> subprocess.CompletedProcess[str]:
        srodowisko = dict(os.environ, PYTHONPATH=str(KATALOG_APLIKACJI), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, "-s", "-m", "danaco_diagnostic", "--ustawienia", str(plik_ustawien), "verifier-token", *argumenty],
                              capture_output=True, text=True, timeout=60, env=srodowisko, check=False)

    def test_strona_z_danymi_po_wejsciu_z_tokenem(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly, DANACO_TEST_SEKRET=SEKRET)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        zrzuty = os.environ.get("DANACO_ZRZUTY") or ""
        if zrzuty:
            Path(zrzuty).mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="verifier-test-") as tmp:
            katalog = Path(tmp)
            for podkatalog in ("wyjscie", "stan", "logi"):
                (katalog / podkatalog).mkdir()
            (katalog / "wyjscie" / "app").symlink_to(KATALOG_APLIKACJI)
            with socket.socket() as probnik:
                probnik.bind(("127.0.0.1", 0))
                port = probnik.getsockname()[1]
            plik_ustawien = katalog / "settings.json"
            plik_ustawien.write_text(json.dumps(ustawienia_json(katalog, port)), encoding="utf-8")
            ustawienia = wczytaj(plik_ustawien)
            uw = Uwierzytelnianie(ustawienia)
            usluga = UslugaPrzegladarkowa(ustawienia, Akcje(ustawienia, uw, FalszywiSasiedzi(), sciezka_zrzutu_pamieci=str(katalog / "drop_caches")), uw)
            czysty = stan_zbiorczy([f"http://127.0.0.1:{port}"], datetime.now(timezone.utc))
            nazwy = sorted(czysty["serwery"])
            usluga.html = wygeneruj(czysty, SZABLON).encode("utf-8")
            ze_sekretem = json.loads(json.dumps(czysty))
            ze_sekretem["serwery"][nazwy[0]]["konto_probne"] = {"haslo": SEKRET, "token": "sk_live_" + "A1b2C3d4E5f6G7h8I9j0K1l2", "prefix": "sk_live_", "last4": "K1l2"}
            usluga.zbiorczy = json.dumps(ze_sekretem).encode("utf-8")
            usluga.lokalny = json.dumps({"serwer": nazwy[0]}).encode("utf-8")
            dziennik = Dziennik(wyslij=lambda *_: None)
            dziennik.ustaw_katalog_akcji(katalog / "logi")
            with mock.patch.object(server, "dziennik", dziennik), SerwerHTTP(("127.0.0.1", port), usluga) as http:
                watek = threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
                watek.start()
                try:
                    wydanie = self.polecenie(plik_ustawien, "issue", "--minutes", "10", "--note", "próba przeglądarkowa")
                    self.assertEqual(wydanie.returncode, 0, wydanie.stderr)
                    token = wydanie.stdout.strip()
                    self.assertTrue(token.startswith(TOKEN_PREFIX))
                    plik_tokenu = katalog / "token"
                    descriptor = os.open(plik_tokenu, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(descriptor, "w", encoding="utf-8") as cel:
                        cel.write(token)
                    self.assertEqual(stat.S_IMODE(plik_tokenu.stat().st_mode), 0o600)
                    argumenty = [wezel, str(SCENARIUSZ), f"http://127.0.0.1:{port}", str(plik_tokenu), ",".join(nazwy)]
                    kod, wyjscie = self.scenariusz([*argumenty, "dane", zrzuty], srodowisko)
                    if kod == KOD_BRAK_PRZEGLADARKI or "Executable doesn't exist" in wyjscie:
                        self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
                    print(wyjscie)
                    self.assertEqual(kod, 0, wyjscie)
                    self.assertNotIn(token, wyjscie)
                    # Dziennik akcji ma użycia tokenu (czas, ścieżka, kod), ale nie sam token.
                    wpisy = [json.loads(w) for p in (katalog / "logi").glob("akcje-*.jsonl") for w in p.read_text(encoding="utf-8").splitlines()]
                    uzycia = [w for w in wpisy if w.get("zdarzenie") == "token-weryfikatora"]
                    self.assertGreaterEqual(len(uzycia), 20)
                    self.assertTrue(all({"czas", "zrodlo", "wynik", "cel"} <= set(w) and {"sciezka", "kod_http"} <= set(w["cel"]) for w in uzycia))
                    self.assertNotIn(token, json.dumps(wpisy))
                    self.assertEqual(usluga.pliki.operacje, ["kosz-lista"])
                    # Odwołanie poleceniem lokalnym: ta sama przeglądarka dostaje ekran logowania.
                    odwolanie = self.polecenie(plik_ustawien, "revoke", "--all")
                    self.assertEqual(odwolanie.returncode, 0, odwolanie.stderr)
                    kod, wyjscie = self.scenariusz([*argumenty, "odwolany", ""], srodowisko)
                    print(wyjscie)
                    self.assertEqual(kod, 0, wyjscie)
                finally:
                    http.shutdown()

    @staticmethod
    def scenariusz(polecenie: list[str], srodowisko: dict[str, str]) -> tuple[int, str]:
        wynik = subprocess.run(polecenie, env=srodowisko, capture_output=True, text=True, timeout=LIMIT_SCENARIUSZA_S, check=False)
        return wynik.returncode, wynik.stdout + wynik.stderr


if __name__ == "__main__":
    unittest.main()
