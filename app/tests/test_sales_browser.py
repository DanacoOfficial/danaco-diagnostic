# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strony „Sprzedaż” i „Analityka” w prawdziwej przeglądarce: pakiet na żądanie, Przegląd, Transakcje (filtry w adresie, sortowanie, panel, CSV), Subskrypcje, Źródła,
brak klucza, tryb testowy, odczyt nieaktualny, konwersja, nawigacja, telefon i axe-core. Odpowiedzi API `/api/sales/…` daje mock `browser/sales_mock.cjs`
z danych zapisanych tu z prawdziwego kodu (`Sales` na mocku Stripe i NBP)."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from danaco_diagnostic import sales_model as model
from danaco_diagnostic.sales import DECYZJE_STRIPE, Sales
from danaco_diagnostic.page import wygeneruj

from .base import ustawienia_probne
from .sales_helpers import KLUCZ_OGRANICZONY_TESTOWY, TERAZ, MockStripe, czas, oplata, oplaty_probne, transport_nbp, zapisz_klucz
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "sales.cjs"
OKRESY = ("dzis", "7", "30", "miesiac")
ODWIEDZINY_PROBNE = {"hierarchia": [
    {"host": "e-kancelaria.app", "wizyty": 180, "goscie": 150, "ma_dane": True},
    {"host": "danaco-lex.pl", "wizyty": 60, "goscie": 50, "ma_dane": True},
    {"host": "danaco-nexus.pl", "wizyty": 400, "goscie": 320, "ma_dane": True},
]}


def dodatkowe_oplaty() -> list[dict[str, Any]]:
    """Trzydzieści drobnych płatności jednorazowych e-kancelaria z ostatnich 25 dni, żeby lista miała kilka stron."""
    return [
        oplata(f"ch_dod_{i:02d}", czas(1 + (i % 25), 8 + (i % 9)), 1900 + 100 * (i % 4), metadata={"zamowienieId": f"z-{i}", "produktId": "pakiet-podstawowy", "serwis": "e-kancelaria"})
        for i in range(30)
    ]


def zbuduj_dane(katalog: Path) -> dict[str, Any]:
    """Odpowiedzi usługi dla mocka: przegląd, subskrypcje i konwersja dla czterech okresów, pełna lista transakcji, źródła i okna czasu."""
    klucz = zapisz_klucz(katalog / "sekrety", KLUCZ_OGRANICZONY_TESTOWY)
    sekret = katalog / "sekrety" / "worker-secret"
    sekret.write_text("sekret-probny\n", encoding="utf-8")
    ustawienia = ustawienia_probne(katalog / "u", sales={"stripe": {"key_file": str(klucz)}, "ekancelaria": {"server": "danaco-nexus", "secret_file": str(sekret)}})

    def worker(adres: str, naglowki: dict[str, str], limit: float) -> tuple[int, bytes]:
        return 200, json.dumps({"spraw": 42, "oplaconych": 30, "oczekujacych": 5, "zwroconych": 2, "doWyjasnienia": 1, "porzucone": 9}).encode()

    oplaty = sorted(oplaty_probne() + dodatkowe_oplaty(), key=lambda o: -o["created"])
    usluga = Sales(lambda: ustawienia, odwiedziny=lambda nazwa, parametry: ODWIEDZINY_PROBNE, zegar=lambda: TERAZ, transport_stripe=MockStripe(oplaty=oplaty), transport_nbp=transport_nbp(), transport_ekancelarii=worker)
    wszystkie = usluga.lokalnie("transactions", {"okres": "wszystko", "na_stronie": 500})
    okna = model.okna(TERAZ)
    return {
        "overview": {o: usluga.lokalnie("overview", {"okres": o}) for o in OKRESY},
        "subscriptions": {o: usluga.lokalnie("subscriptions", {"okres": o}) for o in OKRESY},
        "conversion": {o: usluga.wykonaj("conversion", {"okres": o}) for o in OKRESY},
        "sources": usluga.wykonaj("sources", {}),
        "transactions": wszystkie["transakcje"], "products": wszystkie["produkty"], "platforms": wszystkie["platformy"],
        "windows": {o: [okna[o]["od"], okna[o]["do"]] for o in OKRESY}, "key_decision": DECYZJE_STRIPE[0],
    }


def przygotuj_katalog_scenariuszy(katalog: Path, port: int) -> None:
    teraz = datetime.now(timezone.utc)
    stan = stan_zbiorczy([f"http://127.0.0.1:{port}"], teraz)
    (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
    (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(teraz), ensure_ascii=False), encoding="utf-8")
    (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
    (katalog / "sales.json").write_text(json.dumps(zbuduj_dane(katalog), ensure_ascii=False), encoding="utf-8")


class TestSprzedazWPrzegladarce(unittest.TestCase):
    def test_scenariusze_stron_sprzedazy_i_analityki_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        if "AXE_CORE" not in srodowisko:
            for kandydat in (Path(moduly) / "axe-core" / "axe.min.js", Path(moduly) / "@axe-core" / "cli" / "node_modules" / "axe-core" / "axe.min.js"):
                if kandydat.is_file():
                    srodowisko["AXE_CORE"] = str(kandydat)
                    break
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            przygotuj_katalog_scenariuszy(katalog, port)
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
