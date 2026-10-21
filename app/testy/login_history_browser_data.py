"""Odczyt historii logowań prawdziwym kodem usługi na wycinkach dziennika, dla serwera próbnego przeglądarki (`przegladarka/stub-login-history.cjs`).

Uruchomienie: `python3 -m testy.login_history_browser_data` w katalogu `app`; na standardowe wejście idzie JSON `{"serwer": …, "parametry": {…}}`, na wyjście wraca odpowiedź odczytu
(`{"ok": true, …}`) albo błąd żądania (`{"ok": false, "kod": …, "komunikat": …}`). Baza lokalizacji i pliki konsoli powstają w katalogu tymczasowym."""

import json
import sys
import tempfile
from pathlib import Path

from danaco_diagnostic import odczyty_zarzadzania
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from . import mmdb_probny
from .login_history_helpers import TERAZ, dziennik_probny, zapisz_pliki_konsoli
from .podstawa import ustawienia_probne

GEO_MIASTA = {
    "198.51.100.0/24": {"city": {"names": {"en": "Warsaw"}}, "country": {"iso_code": "PL"}},
    "203.0.113.0/24": {"city": {"names": {"en": "Frankfurt am Main"}}, "country": {"iso_code": "DE"}},
    "192.0.2.0/24": {"city": {"names": {"en": "Prague"}}, "country": {"iso_code": "CZ"}},
}
GEO_ASN = {
    "198.51.100.0/24": {"autonomous_system_number": 64500, "autonomous_system_organization": "Scanner Net"},
    "203.0.113.0/24": {"autonomous_system_number": 64501, "autonomous_system_organization": "Przykładowy Operator"},
}


def odczytaj(serwer: str, parametry: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        katalog = Path(tmp)
        ustawienia = ustawienia_probne(katalog, serwer=serwer)
        geo = ustawienia.katalog_odwiedzin / "geo"
        geo.mkdir(parents=True)
        (geo / "dbip-city-lite.mmdb").write_bytes(mmdb_probny.zbuduj(GEO_MIASTA, typ="DBIP-City-Lite"))
        (geo / "dbip-asn-lite.mmdb").write_bytes(mmdb_probny.zbuduj(GEO_ASN, typ="DBIP-ASN-Lite"))
        korzen = katalog / "korzen"
        zapisz_pliki_konsoli(korzen)
        kontekst = Kontekst(ustawienia, wykonawca=lambda argv, czas_s: dziennik_probny(argv, czas_s), teraz=TERAZ, korzen=korzen)
        return odczyty_zarzadzania.odczytaj(kontekst, "logowania", parametry)


def main() -> int:
    zlecenie = json.loads(sys.stdin.read())
    try:
        wynik = {"ok": True, **odczytaj(zlecenie["serwer"], zlecenie.get("parametry") or {})}
    except BladAkcji as blad:
        wynik = {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}
    sys.stdout.write(json.dumps(wynik, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
