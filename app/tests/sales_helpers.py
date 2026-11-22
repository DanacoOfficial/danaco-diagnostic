# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dane próbne strony „Sprzedaż”: obiekty w kształcie API Stripe (wersja 2024-06-20), mock transportu Stripe/NBP i ustawienia z plikiem klucza.

Czas zegara testów to 21.10.2026 12:00 czasu polskiego (środa), więc okna „dziś”, „7 dni”, „30 dni” i „miesiąc” mają przewidywalne granice.
Klucze w testach są wymyślone (kształt `rk_test_…`/`sk_live_…`), nigdy prawdziwe.
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

STREFA = ZoneInfo("Europe/Warsaw")
TERAZ_DT = datetime(2026, 10, 21, 12, 0, 0, tzinfo=STREFA)
TERAZ = TERAZ_DT.timestamp()
KLUCZ_OGRANICZONY_TESTOWY = "rk_test_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
KLUCZ_PELNY_PRODUKCYJNY = "sk_live_" + "Z9y8X7w6V5u4T3s2R1q0P9o8"
KLUCZ_OGRANICZONY_PRODUKCYJNY = "rk_live_" + "Q1w2E3r4T5y6U7i8O9p0L1k2"


def czas(dni_wstecz: float = 0, godzina: int = 12, minuta: int = 0) -> int:
    """Znacznik Unix chwili `dni_wstecz` dni przed dzisiejszym dniem o podanej godzinie (czas polski)."""
    dzien = (TERAZ_DT - timedelta(days=dni_wstecz)).replace(hour=godzina, minute=minuta, second=0, microsecond=0)
    return int(dzien.timestamp())


PRODUKTY = [
    {"id": "prod_nexus_pro", "name": "Nexus Pro"}, {"id": "prod_lex_pro", "name": "Lex Pro"}, {"id": "prod_pakiet", "name": "Pakiet rodzinny"},
]


def klient(identyfikator: str, email: str, **metadane: str) -> dict[str, Any]:
    return {"id": identyfikator, "object": "customer", "email": email, "name": "Jan Kowalski", "metadata": metadane}


def faktura(powod: str, produkt: str, opis: str, subskrypcja: str = "sub_nexus", **meta: str) -> dict[str, Any]:
    return {
        "id": "in_" + produkt[-5:], "object": "invoice", "billing_reason": powod, "subscription": subskrypcja, "metadata": meta,
        "lines": {"data": [{"description": opis, "price": {"product": produkt, "nickname": None}, "metadata": {}}]},
    }


def oplata(
    identyfikator: str, utworzono: int, kwota: int, waluta: str = "pln", status: str = "succeeded", klient_: dict[str, Any] | None = None,
    faktura_: dict[str, Any] | None = None, **reszta: Any,
) -> dict[str, Any]:
    wynik = {
        "id": identyfikator, "object": "charge", "created": utworzono, "amount": kwota, "currency": waluta, "status": status, "paid": status == "succeeded",
        "refunded": False, "amount_refunded": 0, "disputed": False, "description": None, "metadata": {}, "livemode": False,
        "customer": klient_, "invoice": faktura_, "billing_details": {"email": None, "name": "Jan Kowalski"}, "failure_code": None,
    }
    wynik.update(reszta)
    return wynik


def oplaty_probne() -> list[dict[str, Any]]:
    nexus = klient("cus_nexus1", "jan.kowalski@example.com", uzytkownik="3f1c0b52-aaaa-bbbb-cccc-000000000001")
    lex = klient("cus_lex0001", "anna.nowak@firma.example.pl", witryna="danaco-lex.pl", uzytkownik_id="u-7")
    ek = klient("cus_ek000001", "ola@poczta.example.org")
    return sorted([
        # dziś 09:00: odnowienie subskrypcji Nexus Pro (PLN)
        oplata("ch_dzis_nexus", czas(0, 9), 14900, klient_=nexus, faktura_=faktura("subscription_cycle", "prod_nexus_pro", "1 × Nexus Pro (at 149,00 zł / month)")),
        # dziś 10:30: zamówienie e-kancelaria (metadane serwis)
        oplata("ch_dzis_ek", czas(0, 10, 30), 4900, klient_=ek, metadata={"zamowienieId": "z-1", "produktId": "pakiet-rodzinny", "serwis": "e-kancelaria"}),
        # wczoraj 11:00: nowa subskrypcja Lex Pro
        oplata("ch_wczoraj_lex", czas(1, 11), 19900, klient_=lex, faktura_=faktura("subscription_create", "prod_lex_pro", "1 × Lex Pro (at 199,00 zł / month)", "sub_lex")),
        # 3 dni temu: zakup w USD (przeliczany kursem NBP), platforma Nexus
        oplata("ch_usd", czas(3, 14), 2000, "usd", klient_=nexus, faktura_=faktura("subscription_update", "prod_nexus_pro", "1 × Nexus Pro (USD)")),
        # 4 dni temu: nieudana płatność e-kancelaria
        oplata("ch_nieudana", czas(4, 8), 4900, "pln", "failed", klient_=ek, metadata={"caseId": "c-9", "planId": "standard"}, failure_code="card_declined"),
        # 5 dni temu: w całości zwrócona (zwrot sprzed 4 dni)
        oplata("ch_zwrocona", czas(5, 16), 9900, klient_=ek, metadata={"caseId": "c-7", "planId": "pro"}, refunded=True, amount_refunded=9900),
        # 8 dni temu: częściowy zwrot (zwrot sprzed 7 dni)
        oplata("ch_czesciowy", czas(8, 10), 4900, klient_=ek, metadata={"caseId": "c-6", "planId": "basic"}, amount_refunded=1000),
        # 12 dni temu: spór
        oplata("ch_spor", czas(12, 10), 2900, klient_=lex, faktura_=faktura("manual", "prod_lex_pro", "Lex Pro jednorazowo", "sub_lex"), disputed=True),
        # 40 dni temu: poprzedni okres 30-dniowy
        oplata("ch_stara_nexus", czas(40, 9), 14900, klient_=nexus, faktura_=faktura("subscription_cycle", "prod_nexus_pro", "1 × Nexus Pro")),
        # 45 dni temu: bez żadnych znaczników (platforma „inne”), bez klienta
        oplata("ch_obca", czas(45, 9), 1500, description="Dowolna płatność", metadata={}),
    ], key=lambda o: -o["created"])


def zwroty_probne() -> list[dict[str, Any]]:
    zwrocona = next(o for o in oplaty_probne() if o["id"] == "ch_zwrocona")
    czesciowy = next(o for o in oplaty_probne() if o["id"] == "ch_czesciowy")
    return [
        {"id": "re_pelny", "object": "refund", "created": czas(4, 9), "amount": 9900, "currency": "pln", "status": "succeeded", "charge": zwrocona, "metadata": {}},
        {"id": "re_czesc", "object": "refund", "created": czas(7, 9), "amount": 1000, "currency": "pln", "status": "succeeded", "charge": czesciowy, "metadata": {}},
    ]


def subskrypcja(identyfikator: str, status: str, utworzono: int, produkt: str, kwota: int, interwal: str = "month", **reszta: Any) -> dict[str, Any]:
    wynik = {
        "id": identyfikator, "object": "subscription", "status": status, "created": utworzono, "canceled_at": None, "ended_at": None, "cancel_at_period_end": False,
        "currency": "pln", "livemode": False, "metadata": {}, "customer": klient("cus_" + identyfikator[-6:], "ktos@example.com"),
        "items": {"data": [{"quantity": 1, "price": {"unit_amount": kwota, "recurring": {"interval": interwal, "interval_count": 1}, "product": produkt, "nickname": None}}]},
    }
    wynik.update(reszta)
    return wynik


def subskrypcje_probne() -> list[dict[str, Any]]:
    return [
        subskrypcja("sub_nexus", "active", czas(40), "prod_nexus_pro", 14900, metadata={"uzytkownik": "u-1"}),
        subskrypcja("sub_lex", "active", czas(1, 11), "prod_lex_pro", 238800, "year", metadata={"witryna": "danaco-lex.pl"}),
        subskrypcja("sub_anulowana", "canceled", czas(60), "prod_nexus_pro", 14900, canceled_at=czas(0, 8), ended_at=czas(0, 8), metadata={"uzytkownik": "u-2"}),
        subskrypcja("sub_probna", "trialing", czas(2), "prod_lex_pro", 19900, metadata={"witryna": "danaco-lex.pl"}),
    ]


NOTOWANIA_USD = {"2026-10-14": "3.9000", "2026-10-16": "3.9100", "2026-10-19": "3.9200", "2026-10-20": "3.9300", "2026-10-21": "3.9400"}


def transport_nbp(zadania: list[str] | None = None) -> Callable[[str, float], tuple[int, bytes]]:
    """Mock API NBP: tabela A dla USD i EUR, 404 dla reszty."""
    def transport(adres: str, limit_s: float) -> tuple[int, bytes]:
        if zadania is not None:
            zadania.append(adres)
        czesci = adres.split("/rates/a/")[1].split("/")
        waluta, od, do = czesci[0], czesci[1], czesci[2]
        if waluta not in ("usd", "eur"):
            return 404, b"404 NotFound - Not Found"
        baza = NOTOWANIA_USD if waluta == "usd" else {k: "4.3000" for k in NOTOWANIA_USD}
        rates = [{"no": f"{i}/A/NBP/2026", "effectiveDate": d, "mid": float(m)} for i, (d, m) in enumerate(sorted(baza.items())) if od <= d <= do]
        if not rates:
            return 404, b"404 NotFound - Not Found"
        return 200, json.dumps({"table": "A", "currency": waluta.upper(), "code": waluta.upper(), "rates": rates}).encode()
    return transport


class MockStripe:
    """Transport Stripe w pamięci: odpowiada na listy z obiektów próbnych (z `has_more`), zapisuje zapytania i potrafi udawać błędy."""

    def __init__(self, rozmiar_strony: int = 100, oplaty: list[dict[str, Any]] | None = None, **kolejne: Any) -> None:
        self.rozmiar = rozmiar_strony
        self.zapytania: list[tuple[str, dict[str, str], dict[str, list[str]]]] = []
        self.tabele = {
            "/v1/charges": oplaty if oplaty is not None else oplaty_probne(), "/v1/refunds": zwroty_probne(),
            "/v1/subscriptions": subskrypcje_probne(), "/v1/products": [dict(p) for p in PRODUKTY],
        }
        self.tabele.update(kolejne)
        self.awaria: tuple[int, dict[str, Any]] | None = None
        self.odmowa_dla: set[str] = set()

    def __call__(self, adres: str, naglowki: dict[str, str], limit_s: float) -> tuple[int, bytes]:
        czesci = urlsplit(adres)
        zapytanie = parse_qs(czesci.query)
        self.zapytania.append((czesci.path, dict(naglowki), zapytanie))
        if self.awaria is not None:
            status, cialo = self.awaria
            return status, json.dumps(cialo).encode()
        if czesci.path in self.odmowa_dla:
            return 403, json.dumps({"error": {"message": "This API call cannot be made with a restricted key (" + KLUCZ_OGRANICZONY_TESTOWY + ")."}}).encode()
        wiersze = list(self.tabele[czesci.path])
        od = int(zapytanie["created[gte]"][0]) if "created[gte]" in zapytanie else None
        if od is not None:
            wiersze = [w for w in wiersze if w["created"] >= od]
        start = 0
        if "starting_after" in zapytanie:
            start = next(i for i, w in enumerate(wiersze) if w["id"] == zapytanie["starting_after"][0]) + 1
        limit = min(int(zapytanie.get("limit", ["10"])[0]), self.rozmiar)
        strona = wiersze[start:start + limit]
        return 200, json.dumps({"object": "list", "data": strona, "has_more": start + limit < len(wiersze)}).encode()


def zapisz_klucz(katalog: Path, wartosc: str, nazwa: str = "stripe-readonly-key") -> Path:
    sciezka = katalog / nazwa
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(wartosc + "\n", encoding="utf-8")
    sciezka.chmod(0o600)
    return sciezka
