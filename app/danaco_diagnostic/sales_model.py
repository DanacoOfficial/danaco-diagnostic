# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Model danych strony „Sprzedaż”: normalizacja obiektów Stripe, rozpoznanie platformy i produktu, maskowanie klienta oraz zestawienia (czysta logika bez sieci i plików).

Kwoty w wynikach są w groszach (liczby całkowite): `kwota` w walucie transakcji (najmniejsza jednostka Stripe), `kwota_pln` po przeliczeniu kursem NBP
(`None`, gdy waluta nie ma kursu). Kwoty Stripe są kwotami brutto (z VAT), więc zestawienia nazywają je „przychodem brutto”.
Dane osobowe nie opuszczają tego modułu: klient jest maskowany do kształtu `ja***@e***.pl` albo `klient …1a2b`, nazwiska i pełne adresy nie trafiają do wyniku.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .sales_nbp import KursyNBP

STREFA = ZoneInfo("Europe/Warsaw")
OKRESY = ("dzis", "7", "30", "miesiac")
OKRESY_LISTY = (*OKRESY, "wszystko")
NAZWY_OKRESOW = {"dzis": "Dziś", "7": "7 dni", "30": "30 dni", "miesiac": "Bieżący miesiąc", "wszystko": "Cały pobrany okres"}
STATUSY = ("udana", "oczekuje", "nieudana", "zwrocona", "zwrot_czesciowy", "spor")
STATUSY_UDANE = ("udana", "zwrocona", "zwrot_czesciowy", "spor")
NAZWY_STATUSOW = {"udana": "Udana", "oczekuje": "Oczekuje", "nieudana": "Nieudana", "zwrocona": "Zwrócona", "zwrot_czesciowy": "Zwrot częściowy", "spor": "Spór"}
RODZAJE = ("subskrypcja", "jednorazowa")
SORTOWANIA = ("ts", "kwota_pln", "produkt", "platforma", "status", "waluta")
NA_STRONIE = (10, 25, 50, 100, 500)
KLUCZE_PLATFORMY = ("platforma", "serwis", "witryna", "aplikacja", "app", "source", "site")
MAKS_PRODUKT = 80
BLEDY_PLATNOSCI = {
    "card_declined": "Karta odrzucona", "insufficient_funds": "Brak środków", "expired_card": "Karta wygasła", "incorrect_cvc": "Błędny kod CVC",
    "processing_error": "Błąd przetwarzania", "authentication_required": "Wymagane potwierdzenie (3D Secure)", "lost_card": "Karta zastrzeżona", "stolen_card": "Karta zastrzeżona",
    "incorrect_number": "Błędny numer karty", "generic_decline": "Karta odrzucona", "do_not_honor": "Karta odrzucona",
}
CZYNNIK_MIESIECZNY = {"month": 1.0, "year": 1 / 12, "week": 52 / 12, "day": 365 / 12}


@dataclass(frozen=True)
class Platforma:
    """Platforma firmy: `znaczniki` to pary (klucz metadanych Stripe, wartość albo `*`), `slowa` to fragmenty nazw produktów, `hosty` łączą sprzedaż z odwiedzinami."""

    id: str
    nazwa: str
    hosty: tuple[str, ...]
    znaczniki: tuple[tuple[str, str], ...] = ()
    slowa: tuple[str, ...] = ()


PLATFORMY_DOMYSLNE = (
    Platforma("e-kancelaria", "e-kancelaria.app", ("e-kancelaria.app",), (("serwis", "e-kancelaria"), ("caseId", "*"), ("zamowienieId", "*"), ("planId", "*")), ("kancelari",)),
    Platforma("lex", "Danaco Lex", ("danaco-lex.pl",), (("witryna", "danaco-lex.pl"), ("serwis", "lex")), ("lex",)),
    Platforma("nexus", "Danaco Nexus", ("danaco-nexus.pl", "nexus.danaco-nexus.pl"), (("nexus", "*"), ("uzytkownik", "*"), ("serwis", "nexus")), ("nexus",)),
)
PLATFORMA_INNA = ("inne", "Inne")


# --- rozpoznanie ----------------------------------------------------------------------------------


def _meta(*zrodla: Any) -> dict[str, str]:
    """Metadane z kilku obiektów: wcześniejsze mają pierwszeństwo przed późniejszymi."""
    wynik: dict[str, str] = {}
    for zrodlo in zrodla:
        if isinstance(zrodlo, dict):
            for klucz, wartosc in zrodlo.items():
                if isinstance(klucz, str) and isinstance(wartosc, (str, int, float)) and klucz not in wynik:
                    wynik[klucz] = str(wartosc)
    return wynik


def rozpoznaj_platforme(metadane: dict[str, str], tekst: str, platformy: tuple[Platforma, ...]) -> str:
    """Identyfikator platformy: jawny znacznik w metadanych, potem znaczniki platform, potem słowa w nazwie produktu; inaczej `inne`."""
    male = {k: v.strip().lower() for k, v in metadane.items()}
    for klucz in KLUCZE_PLATFORMY:
        wartosc = male.get(klucz)
        if not wartosc:
            continue
        for p in platformy:
            if wartosc == p.id or wartosc == p.nazwa.lower() or any(wartosc == h or h in wartosc for h in p.hosty):
                return p.id
    for p in platformy:
        for klucz, wartosc in p.znaczniki:
            obecna = male.get(klucz.lower()) if klucz.lower() in male else next((v for k, v in male.items() if k.lower() == klucz.lower()), None)
            if obecna is not None and obecna != "" and (wartosc == "*" or obecna == wartosc.lower()):
                return p.id
    maly = tekst.lower()
    for p in platformy:
        if any(slowo in maly for slowo in p.slowa):
            return p.id
    return PLATFORMA_INNA[0]


def czysta_nazwa(opis: str) -> str:
    """Opis pozycji faktury Stripe bez ilości i ceny: „1 × Nexus Pro (at 49,00 zł / month)” → „Nexus Pro”."""
    tekst = re.sub(r"^\s*\d+\s*[×x]\s*", "", opis.strip())
    tekst = re.sub(r"\s*\((?:at|po)\s+[^)]*\)\s*$", "", tekst)
    tekst = re.sub(r"\s+", " ", tekst).strip()
    return tekst[:MAKS_PRODUKT]


def _ladna_etykieta(identyfikator: str) -> str:
    return re.sub(r"[-_]+", " ", identyfikator).strip().capitalize()[:MAKS_PRODUKT]


def _linie(faktura: Any) -> list[dict[str, Any]]:
    if not isinstance(faktura, dict):
        return []
    linie = faktura.get("lines")
    dane = linie.get("data") if isinstance(linie, dict) else None
    return [x for x in dane if isinstance(x, dict)] if isinstance(dane, list) else []


def nazwa_produktu(oplata: dict[str, Any], produkty: dict[str, str]) -> str:
    """Produkt: nazwa z katalogu Stripe dla pozycji faktury, opis pozycji, metadane zamówienia, opis opłaty; inaczej „Płatność jednorazowa”."""
    faktura = oplata.get("invoice")
    for linia in _linie(faktura):
        cena = linia.get("price") if isinstance(linia.get("price"), dict) else {}
        produkt = cena.get("product")
        if isinstance(produkt, dict):
            produkt = produkt.get("id")
        if isinstance(produkt, str) and produkty.get(produkt):
            return produkty[produkt][:MAKS_PRODUKT]
        if isinstance(cena.get("nickname"), str) and cena["nickname"]:
            return cena["nickname"][:MAKS_PRODUKT]
        if isinstance(linia.get("description"), str) and czysta_nazwa(linia["description"]):
            return czysta_nazwa(linia["description"])
    meta = oplata.get("metadata") if isinstance(oplata.get("metadata"), dict) else {}
    for klucz in ("produktId", "planId", "plan", "product"):
        if isinstance(meta.get(klucz), str) and meta[klucz]:
            return _ladna_etykieta(meta[klucz])
    opis = oplata.get("description")
    if isinstance(opis, str) and opis.strip():
        if opis.strip().lower().startswith("subscription"):
            return "Subskrypcja"
        return czysta_nazwa(opis)
    return "Płatność jednorazowa"


def maskuj_klienta(email: Any, identyfikator: Any = None) -> str:
    """Klient bez danych osobowych: `ja***@e***.pl` z adresu e-mail, a bez niego `klient …1a2b` z końcówki identyfikatora Stripe."""
    if isinstance(email, str) and "@" in email and len(email) <= 254:
        lokalna, _, domena = email.strip().rpartition("@")
        nazwa_domeny, _, koncowka = domena.rpartition(".")
        if lokalna and nazwa_domeny and koncowka:
            return f"{lokalna[:2]}***@{nazwa_domeny[:1]}***.{koncowka[:6]}"
    if isinstance(identyfikator, str) and len(identyfikator) >= 4:
        return "klient …" + identyfikator[-4:]
    return "gość"


def _email_klienta(oplata: dict[str, Any]) -> tuple[Any, Any]:
    klient = oplata.get("customer")
    identyfikator = klient.get("id") if isinstance(klient, dict) else klient
    szczegoly = oplata.get("billing_details") if isinstance(oplata.get("billing_details"), dict) else {}
    email = (klient.get("email") if isinstance(klient, dict) else None) or szczegoly.get("email") or oplata.get("receipt_email")
    return email, identyfikator


# --- normalizacja ---------------------------------------------------------------------------------


def _int(wartosc: Any) -> int:
    return int(wartosc) if isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool) else 0


def status_oplaty(oplata: dict[str, Any]) -> str:
    stan = oplata.get("status")
    if stan == "failed":
        return "nieudana"
    if stan == "pending":
        return "oczekuje"
    if oplata.get("disputed"):
        return "spor"
    kwota, zwrocono = _int(oplata.get("amount")), _int(oplata.get("amount_refunded"))
    if oplata.get("refunded") or (kwota > 0 and zwrocono >= kwota):
        return "zwrocona"
    return "zwrot_czesciowy" if zwrocono > 0 else "udana"


def normalizuj_oplate(oplata: dict[str, Any], produkty: dict[str, str], platformy: tuple[Platforma, ...]) -> dict[str, Any] | None:
    """Opłata Stripe → wiersz transakcji (bez danych osobowych); `None`, gdy to nie jest opłata."""
    if not isinstance(oplata.get("id"), str) or not isinstance(oplata.get("created"), int):
        return None
    faktura = oplata.get("invoice") if isinstance(oplata.get("invoice"), dict) else {}
    klient = oplata.get("customer") if isinstance(oplata.get("customer"), dict) else {}
    szczegoly_subskrypcji = faktura.get("subscription_details") if isinstance(faktura.get("subscription_details"), dict) else {}
    linie_meta = [linia.get("metadata") for linia in _linie(faktura)]
    meta = _meta(oplata.get("metadata"), szczegoly_subskrypcji.get("metadata"), *linie_meta, faktura.get("metadata"), klient.get("metadata"))
    produkt = nazwa_produktu(oplata, produkty)
    powod = faktura.get("billing_reason") if isinstance(faktura.get("billing_reason"), str) else None
    abonament = bool(faktura.get("subscription")) or powod in ("subscription_create", "subscription_cycle", "subscription_update")
    email, identyfikator = _email_klienta(oplata)
    kod_bledu = oplata.get("failure_code") if isinstance(oplata.get("failure_code"), str) else None
    stan = status_oplaty(oplata)
    return {
        "id": oplata["id"], "ts": oplata["created"], "kwota": _int(oplata.get("amount")), "waluta": str(oplata.get("currency") or "pln").upper(), "status": stan,
        "zwrocono": _int(oplata.get("amount_refunded")), "produkt": produkt, "platforma": rozpoznaj_platforme(meta, produkt, platformy),
        "rodzaj": "subskrypcja" if abonament else "jednorazowa", "powod": powod, "klient": maskuj_klienta(email, identyfikator),
        "tryb": "live" if oplata.get("livemode") else "test",
        "blad": (BLEDY_PLATNOSCI.get(kod_bledu, "Nieudana płatność") if kod_bledu or stan == "nieudana" else None),
    }


def normalizuj_zwrot(zwrot: dict[str, Any], platformy: tuple[Platforma, ...], produkty: dict[str, str]) -> dict[str, Any] | None:
    if not isinstance(zwrot.get("id"), str) or not isinstance(zwrot.get("created"), int):
        return None
    oplata = zwrot.get("charge") if isinstance(zwrot.get("charge"), dict) else {}
    meta = _meta(zwrot.get("metadata"), oplata.get("metadata"))
    produkt = nazwa_produktu(oplata, produkty) if oplata else "Płatność jednorazowa"
    return {
        "id": zwrot["id"], "ts": zwrot["created"], "kwota": _int(zwrot.get("amount")), "waluta": str(zwrot.get("currency") or "pln").upper(),
        "status": str(zwrot.get("status") or ""), "oplata": oplata.get("id") if oplata else (zwrot.get("charge") if isinstance(zwrot.get("charge"), str) else None),
        "produkt": produkt, "platforma": rozpoznaj_platforme(meta, produkt, platformy),
    }


def mrr_subskrypcji(subskrypcja: dict[str, Any]) -> int | None:
    """Miesięczny przychód cykliczny subskrypcji w najmniejszej jednostce jej waluty; `None`, gdy cena nie ma stałej kwoty (stopniowana albo mierzona)."""
    pozycje = subskrypcja.get("items", {}).get("data") if isinstance(subskrypcja.get("items"), dict) else None
    if not isinstance(pozycje, list) or not pozycje:
        return None
    razem = 0.0
    for pozycja in pozycje:
        cena = pozycja.get("price") if isinstance(pozycja, dict) and isinstance(pozycja.get("price"), dict) else None
        cykl = cena.get("recurring") if cena and isinstance(cena.get("recurring"), dict) else None
        kwota = cena.get("unit_amount") if cena else None
        if cena is None or cykl is None or not isinstance(kwota, int) or cena.get("billing_scheme") == "tiered" or cykl.get("usage_type") == "metered":
            return None
        czynnik = CZYNNIK_MIESIECZNY.get(str(cykl.get("interval")))
        if czynnik is None:
            return None
        razem += kwota * (pozycja.get("quantity") or 1) * czynnik / max(1, _int(cykl.get("interval_count")) or 1)
    rabat = subskrypcja.get("discount")
    kupon = rabat.get("coupon") if isinstance(rabat, dict) and isinstance(rabat.get("coupon"), dict) else None
    if kupon and isinstance(kupon.get("percent_off"), (int, float)) and kupon.get("duration") in ("forever", "repeating"):
        razem *= max(0.0, 1 - float(kupon["percent_off"]) / 100)
    return int(round(razem))


def normalizuj_subskrypcje(sub: dict[str, Any], produkty: dict[str, str], platformy: tuple[Platforma, ...]) -> dict[str, Any] | None:
    if not isinstance(sub.get("id"), str) or not isinstance(sub.get("created"), int):
        return None
    klient = sub.get("customer") if isinstance(sub.get("customer"), dict) else {}
    meta = _meta(sub.get("metadata"), klient.get("metadata"))
    nazwy: list[str] = []
    pozycje = sub.get("items", {}).get("data") if isinstance(sub.get("items"), dict) else []
    for pozycja in pozycje if isinstance(pozycje, list) else []:
        cena = pozycja.get("price") if isinstance(pozycja, dict) and isinstance(pozycja.get("price"), dict) else {}
        produkt = cena.get("product")
        if isinstance(produkt, dict):
            produkt = produkt.get("id")
        nazwa = produkty.get(produkt) if isinstance(produkt, str) else None
        nazwa = nazwa or (cena.get("nickname") if isinstance(cena.get("nickname"), str) else None)
        if nazwa and nazwa not in nazwy:
            nazwy.append(nazwa[:MAKS_PRODUKT])
    produkt = ", ".join(nazwy)[:MAKS_PRODUKT] or "Subskrypcja"
    return {
        "id": sub["id"], "status": str(sub.get("status") or ""), "utworzono": sub["created"], "anulowano": sub.get("canceled_at") if isinstance(sub.get("canceled_at"), int) else None,
        "koniec": sub.get("ended_at") if isinstance(sub.get("ended_at"), int) else None, "do_konca_okresu": bool(sub.get("cancel_at_period_end")),
        "waluta": str(sub.get("currency") or "pln").upper(), "mrr": mrr_subskrypcji(sub), "produkt": produkt, "platforma": rozpoznaj_platforme(meta, produkt, platformy),
        "klient": maskuj_klienta(klient.get("email"), klient.get("id") or (sub.get("customer") if isinstance(sub.get("customer"), str) else None)),
        "tryb": "live" if sub.get("livemode") else "test",
    }


def normalizuj_odczyt(odczyt: Any, platformy: tuple[Platforma, ...]) -> dict[str, Any]:
    """Zbiór danych do pamięci podręcznej z surowego odczytu Stripe (`sales_stripe.OdczytStripe`)."""
    oplaty = [x for x in (normalizuj_oplate(o, odczyt.produkty, platformy) for o in odczyt.oplaty) if x]
    zwroty = [x for x in (normalizuj_zwrot(z, platformy, odczyt.produkty) for z in odczyt.zwroty) if x]
    subskrypcje = [x for x in (normalizuj_subskrypcje(s, odczyt.produkty, platformy) for s in odczyt.subskrypcje) if x]
    oplaty.sort(key=lambda x: (-x["ts"], x["id"]))
    zwroty.sort(key=lambda x: (-x["ts"], x["id"]))
    return {"oplaty": oplaty, "zwroty": zwroty, "subskrypcje": subskrypcje, "obciete": dict(odczyt.obciete), "bledy": list(odczyt.bledy)}


# --- okna czasu -----------------------------------------------------------------------------------


def dzien_lokalny(ts: float) -> date:
    return datetime.fromtimestamp(ts, STREFA).date()


def okna(teraz: float) -> dict[str, dict[str, float]]:
    """Okna czasu (znaczniki Unix) w strefie Europe/Warsaw: bieżące i poprzednie o tej samej długości, przesunięte o swoją rozpiętość."""
    t = datetime.fromtimestamp(teraz, STREFA)
    poczatek_dnia = t.replace(hour=0, minute=0, second=0, microsecond=0)
    wynik: dict[str, dict[str, float]] = {}

    def dodaj(nazwa: str, od: datetime, do: datetime, pod: datetime, pdo: datetime) -> None:
        wynik[nazwa] = {"od": od.timestamp(), "do": do.timestamp(), "pod": pod.timestamp(), "pdo": pdo.timestamp()}

    dodaj("dzis", poczatek_dnia, t, poczatek_dnia - timedelta(days=1), t - timedelta(days=1))
    for dni in (7, 30):
        od = poczatek_dnia - timedelta(days=dni - 1)
        dodaj(str(dni), od, t, od - timedelta(days=dni), t - timedelta(days=dni))
    pierwszy = poczatek_dnia.replace(day=1)
    poprzedni_pierwszy = (pierwszy - timedelta(days=1)).replace(day=1)
    koniec_poprzedniego = min(poprzedni_pierwszy + (t - pierwszy), pierwszy - timedelta(seconds=1))
    dodaj("miesiac", pierwszy, t, poprzedni_pierwszy, koniec_poprzedniego)
    return wynik


def iso_lokalne(ts: float) -> str:
    return datetime.fromtimestamp(ts, STREFA).isoformat(timespec="seconds")


# --- zestawienia ----------------------------------------------------------------------------------


def przelicz(zbior: dict[str, Any], kursy: KursyNBP, teraz: float) -> dict[str, Any]:
    """Kopia zbioru z kwotami w złotych (`kwota_pln`, `kurs`) i MRR w złotych (kurs z dnia `teraz`); nie zmienia zbioru z pamięci podręcznej."""
    oplaty = []
    for o in zbior["oplaty"]:
        pln, kurs = kursy.na_zlote(o["kwota"], o["waluta"], dzien_lokalny(o["ts"]))
        oplaty.append({**o, "kwota_pln": pln if kurs is not None else None, "kurs": str(kurs) if kurs is not None and o["waluta"] != "PLN" else None})
    zwroty = []
    for z in zbior["zwroty"]:
        pln, kurs = kursy.na_zlote(z["kwota"], z["waluta"], dzien_lokalny(z["ts"]))
        zwroty.append({**z, "kwota_pln": pln if kurs is not None else None})
    subskrypcje = []
    for s in zbior["subskrypcje"]:
        mrr_pln = None
        if s["mrr"] is not None:
            pln, kurs = kursy.na_zlote(s["mrr"], s["waluta"], dzien_lokalny(teraz))
            mrr_pln = pln if kurs is not None else None
        subskrypcje.append({**s, "mrr_pln": mrr_pln})
    return {**zbior, "oplaty": oplaty, "zwroty": zwroty, "subskrypcje": subskrypcje}


def _w_oknie(ts: int | None, od: float, do: float) -> bool:
    return ts is not None and od <= ts <= do


def metryki(zbior: dict[str, Any], od: float, do: float) -> dict[str, Any]:
    """Liczby okresu z przeliczonego zbioru: przychód brutto, zwroty, transakcje, nieudane płatności i ruch w subskrypcjach."""
    udane = [o for o in zbior["oplaty"] if o["status"] in STATUSY_UDANE and _w_oknie(o["ts"], od, do)]
    brutto = sum(o["kwota_pln"] or 0 for o in udane)
    zwroty = [z for z in zbior["zwroty"] if z["status"] in ("succeeded", "pending") and _w_oknie(z["ts"], od, do)]
    suma_zwrotow = sum(z["kwota_pln"] or 0 for z in zwroty)
    nieudane = [o for o in zbior["oplaty"] if o["status"] == "nieudana" and _w_oknie(o["ts"], od, do)]
    nowe = [s for s in zbior["subskrypcje"] if _w_oknie(s["utworzono"], od, do)]
    anulowane = [s for s in zbior["subskrypcje"] if _w_oknie(s["anulowano"], od, do)]
    return {
        "przychod_brutto": brutto, "zwroty": suma_zwrotow, "zwroty_liczba": len(zwroty), "przychod": brutto - suma_zwrotow, "transakcje": len(udane),
        "sredni_koszyk": round(brutto / len(udane)) if udane else None,
        "nieudane": len(nieudane), "nieudane_kwota": sum(o["kwota_pln"] or 0 for o in nieudane),
        "spory": len([o for o in udane if o["status"] == "spor"]),
        "nowe": len(nowe), "odnowione": len([o for o in udane if o["powod"] == "subscription_cycle"]), "anulowane": len(anulowane),
        "mrr_nowe": sum(s["mrr_pln"] or 0 for s in nowe), "mrr_utracone": sum(s["mrr_pln"] or 0 for s in anulowane),
        "bez_kursu": len([o for o in udane if o["kwota_pln"] is None]),
    }


def zmiana_procent(biezaca: int | float | None, poprzednia: int | float | None) -> int | None:
    """Zmiana w procentach (zaokrąglona); `None`, gdy poprzednia wartość to zero albo brak."""
    if biezaca is None or poprzednia is None or poprzednia == 0:
        return None
    return int(round(100 * (biezaca - poprzednia) / abs(poprzednia)))


def _rozbicie(zbior: dict[str, Any], od: float, do: float, pole: str, nazwy: dict[str, str] | None = None) -> list[dict[str, Any]]:
    wiersze: dict[str, dict[str, Any]] = defaultdict(lambda: {"przychod_brutto": 0, "zwroty": 0, "transakcje": 0, "odnowione": 0, "nieudane": 0})
    for o in zbior["oplaty"]:
        if not _w_oknie(o["ts"], od, do):
            continue
        w = wiersze[o[pole]]
        if o["status"] in STATUSY_UDANE:
            w["przychod_brutto"] += o["kwota_pln"] or 0
            w["transakcje"] += 1
            w["odnowione"] += 1 if o["powod"] == "subscription_cycle" else 0
        elif o["status"] == "nieudana":
            w["nieudane"] += 1
    for z in zbior["zwroty"]:
        if _w_oknie(z["ts"], od, do) and z["status"] in ("succeeded", "pending"):
            wiersze[z[pole]]["zwroty"] += z["kwota_pln"] or 0
    wynik = []
    for klucz, w in wiersze.items():
        przychod = w["przychod_brutto"] - w["zwroty"]
        wynik.append({"id": klucz, "nazwa": (nazwy or {}).get(klucz, klucz), **w, "przychod": przychod})
    wynik.sort(key=lambda x: (-x["przychod"], -x["transakcje"], x["nazwa"].lower()))
    return wynik


def _szereg(zbior: dict[str, Any], okno: dict[str, float], godzinowy: bool) -> dict[str, Any]:
    """Punkty wykresu: dzień (albo godzina dla „Dziś”) → przychód po zwrotach i liczba transakcji; poprzedni okres wyrównany po numerze punktu."""
    def klucz(ts: float) -> str:
        t = datetime.fromtimestamp(ts, STREFA)
        return t.strftime("%Y-%m-%d %H") if godzinowy else t.strftime("%Y-%m-%d")

    def zbierz(od: float, do: float) -> dict[str, dict[str, int]]:
        punkty: dict[str, dict[str, int]] = {}
        for o in zbior["oplaty"]:
            if o["status"] in STATUSY_UDANE and _w_oknie(o["ts"], od, do):
                p = punkty.setdefault(klucz(o["ts"]), {"przychod": 0, "transakcje": 0})
                p["przychod"] += o["kwota_pln"] or 0
                p["transakcje"] += 1
        for z in zbior["zwroty"]:
            if z["status"] in ("succeeded", "pending") and _w_oknie(z["ts"], od, do):
                punkty.setdefault(klucz(z["ts"]), {"przychod": 0, "transakcje": 0})["przychod"] -= z["kwota_pln"] or 0
        return punkty

    def etykiety(od: float, do: float) -> list[str]:
        krok = timedelta(hours=1) if godzinowy else timedelta(days=1)
        t = datetime.fromtimestamp(od, STREFA)
        t = t.replace(minute=0, second=0, microsecond=0) if godzinowy else t.replace(hour=0, minute=0, second=0, microsecond=0)
        wynik = []
        while t.timestamp() <= do:
            wynik.append(t.strftime("%Y-%m-%d %H") if godzinowy else t.strftime("%Y-%m-%d"))
            t += krok
        return wynik

    teraz = zbierz(okno["od"], okno["do"])
    wczesniej = zbierz(okno["pod"], okno["pdo"])
    poprzednie_klucze = etykiety(okno["pod"], okno["pdo"])
    punkty = []
    for i, k in enumerate(etykiety(okno["od"], okno["do"])):
        pk = poprzednie_klucze[i] if i < len(poprzednie_klucze) else None
        punkty.append({"t": k, "przychod": teraz.get(k, {}).get("przychod", 0), "transakcje": teraz.get(k, {}).get("transakcje", 0),
                       "poprzedni": wczesniej.get(pk, {}).get("przychod", 0) if pk else None})
    return {"krok": "godzina" if godzinowy else "dzien", "punkty": punkty}


def mrr(zbior: dict[str, Any], nazwy_platform: dict[str, str]) -> dict[str, Any]:
    """MRR z aktywnych subskrypcji (aktywne i zaległe w płatności; próbne nie wchodzą), z podziałem na platformy i produkty."""
    aktywne = [s for s in zbior["subskrypcje"] if s["status"] in ("active", "past_due")]
    z_kwota = [s for s in aktywne if s["mrr_pln"] is not None]
    po_platformie: dict[str, dict[str, int]] = defaultdict(lambda: {"mrr": 0, "subskrypcje": 0})
    po_produkcie: dict[str, dict[str, int]] = defaultdict(lambda: {"mrr": 0, "subskrypcje": 0})
    for s in aktywne:
        for slownik, klucz in ((po_platformie, s["platforma"]), (po_produkcie, s["produkt"])):
            slownik[klucz]["mrr"] += s["mrr_pln"] or 0
            slownik[klucz]["subskrypcje"] += 1
    return {
        "razem": sum(s["mrr_pln"] for s in z_kwota), "subskrypcje_aktywne": len(aktywne), "zalegle": len([s for s in aktywne if s["status"] == "past_due"]),
        "probne": len([s for s in zbior["subskrypcje"] if s["status"] == "trialing"]), "pominiete": len(aktywne) - len(z_kwota),
        "wg_platform": sorted(({"id": k, "nazwa": nazwy_platform.get(k, k), **v} for k, v in po_platformie.items()), key=lambda x: -x["mrr"]),
        "wg_produktu": sorted(({"id": k, "nazwa": k, **v} for k, v in po_produkcie.items()), key=lambda x: -x["mrr"]),
    }


def przeglad(zbior: dict[str, Any], teraz: float, okres: str, nazwy_platform: dict[str, str]) -> dict[str, Any]:
    """Zestawienie strony głównej: liczby czterech okresów z porównaniem do poprzedniego oraz rozbicie i wykres dla wybranego okresu. `zbior` jest już przeliczony."""
    wszystkie = okna(teraz)
    okresy: dict[str, Any] = {}
    for nazwa, okno in wszystkie.items():
        biezace = metryki(zbior, okno["od"], okno["do"])
        poprzednie = metryki(zbior, okno["pod"], okno["pdo"])
        okresy[nazwa] = {
            "od": iso_lokalne(okno["od"]), "do": iso_lokalne(okno["do"]), "poprzedni_od": iso_lokalne(okno["pod"]), "poprzedni_do": iso_lokalne(okno["pdo"]),
            "biezace": biezace, "poprzednie": poprzednie,
            "zmiany": {pole: zmiana_procent(biezace[pole], poprzednie[pole]) for pole in ("przychod", "transakcje", "nowe", "odnowione", "anulowane", "zwroty", "nieudane")},
        }
    okno = wszystkie[okres]
    return {
        "okresy": okresy, "okres": okres,
        "wg_platform": _z_udzialami(_rozbicie(zbior, okno["od"], okno["do"], "platforma", nazwy_platform)),
        "wg_produktu": _z_udzialami(_rozbicie(zbior, okno["od"], okno["do"], "produkt")),
        "szereg": _szereg(zbior, okno, okres == "dzis"), "mrr": mrr(zbior, nazwy_platform),
    }


def _z_udzialami(wiersze: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Udział każdego wiersza w przychodzie okresu w procentach (wiersze o ujemnym przychodzie liczą się jako zero)."""
    razem = sum(max(0, w["przychod"]) for w in wiersze)
    for w in wiersze:
        w["udzial"] = round(100 * max(0, w["przychod"]) / razem) if razem else 0
    return wiersze


# --- lista transakcji -----------------------------------------------------------------------------


def _wartosc_sortowania(oplata: dict[str, Any], pole: str) -> Any:
    if pole == "kwota_pln":
        return oplata["kwota_pln"] if oplata["kwota_pln"] is not None else -1
    if pole in ("produkt", "platforma", "status", "waluta"):
        return str(oplata[pole]).lower()
    return oplata["ts"]


def filtry_transakcji(parametry: dict[str, Any]) -> dict[str, Any]:
    """Sprawdzone parametry listy; nieprawidłowa wartość to błąd `ValueError` z komunikatem po polsku."""
    okres = str(parametry.get("okres") or "30")
    if okres not in OKRESY_LISTY:
        raise ValueError("Nieznany okres.")
    status = str(parametry.get("status") or "")
    if status and status not in STATUSY:
        raise ValueError("Nieznany status.")
    rodzaj = str(parametry.get("rodzaj") or "")
    if rodzaj and rodzaj not in RODZAJE:
        raise ValueError("Nieznany rodzaj płatności.")
    sortuj = str(parametry.get("sortuj") or "-ts")
    if sortuj.lstrip("-") not in SORTOWANIA:
        raise ValueError("Nieznane sortowanie.")
    na_stronie = parametry.get("na_stronie", 25)
    strona = parametry.get("strona", 1)
    if isinstance(na_stronie, bool) or na_stronie not in NA_STRONIE:
        raise ValueError("Niepoprawna liczba pozycji na stronie.")
    if isinstance(strona, bool) or not isinstance(strona, int) or strona < 1 or strona > 10000:
        raise ValueError("Niepoprawny numer strony.")
    return {
        "okres": okres, "status": status, "rodzaj": rodzaj, "platforma": str(parametry.get("platforma") or "")[:40], "produkt": str(parametry.get("produkt") or "")[:MAKS_PRODUKT],
        "q": str(parametry.get("q") or "").strip().lower()[:100], "sortuj": sortuj, "na_stronie": na_stronie, "strona": strona,
    }


def transakcje(zbior: dict[str, Any], teraz: float, parametry: dict[str, Any], nazwy_platform: dict[str, str]) -> dict[str, Any]:
    """Strona listy transakcji z filtrami, sortowaniem i podsumowaniem całego wyniku filtra."""
    f = filtry_transakcji(parametry)
    if f["okres"] == "wszystko":
        od, do = 0.0, teraz + 1
    else:
        okno = okna(teraz)[f["okres"]]
        od, do = okno["od"], okno["do"]
    wiersze = [o for o in zbior["oplaty"] if od <= o["ts"] <= do]
    if f["status"]:
        wiersze = [o for o in wiersze if o["status"] == f["status"]]
    if f["rodzaj"]:
        wiersze = [o for o in wiersze if o["rodzaj"] == f["rodzaj"]]
    if f["platforma"]:
        wiersze = [o for o in wiersze if o["platforma"] == f["platforma"]]
    if f["produkt"]:
        wiersze = [o for o in wiersze if o["produkt"] == f["produkt"]]
    if f["q"]:
        wiersze = [o for o in wiersze if f["q"] in (o["produkt"] + " " + o["klient"] + " " + o["id"] + " " + nazwy_platform.get(o["platforma"], "")).lower()]
    pole = f["sortuj"].lstrip("-")
    wiersze.sort(key=lambda o: (_wartosc_sortowania(o, pole), o["ts"], o["id"]), reverse=f["sortuj"].startswith("-"))
    razem = len(wiersze)
    udane = [o for o in wiersze if o["status"] in STATUSY_UDANE]
    poczatek = (f["strona"] - 1) * f["na_stronie"]
    strona = [{**o, "platforma_nazwa": nazwy_platform.get(o["platforma"], o["platforma"]), "status_nazwa": NAZWY_STATUSOW[o["status"]]} for o in wiersze[poczatek:poczatek + f["na_stronie"]]]
    return {
        "filtr": {k: f[k] for k in ("okres", "status", "rodzaj", "platforma", "produkt", "q", "sortuj")}, "razem": razem, "strona": f["strona"], "na_stronie": f["na_stronie"],
        "suma_pln": sum(o["kwota_pln"] or 0 for o in udane), "udane": len(udane), "bez_kursu": len([o for o in udane if o["kwota_pln"] is None]),
        "transakcje": strona,
        "produkty": sorted({o["produkt"] for o in zbior["oplaty"]}),
        "platformy": sorted(({"id": p, "nazwa": nazwy_platform.get(p, p)} for p in {o["platforma"] for o in zbior["oplaty"]}), key=lambda x: x["nazwa"].lower()),
    }


def zdarzenia_subskrypcji(zbior: dict[str, Any], teraz: float, okres: str, nazwy_platform: dict[str, str], limit: int = 200) -> list[dict[str, Any]]:
    """Nowe, odnowione i anulowane subskrypcje okresu (najnowsze pierwsze), bez danych osobowych."""
    okno = okna(teraz)[okres]
    od, do = okno["od"], okno["do"]
    zdarzenia: list[dict[str, Any]] = []
    for s in zbior["subskrypcje"]:
        podstawa = {"produkt": s["produkt"], "platforma": s["platforma"], "platforma_nazwa": nazwy_platform.get(s["platforma"], s["platforma"]), "klient": s["klient"], "kwota_pln": s["mrr_pln"]}
        if _w_oknie(s["utworzono"], od, do):
            zdarzenia.append({**podstawa, "rodzaj": "nowa", "ts": s["utworzono"], "id": s["id"] + ":nowa", "status": s["status"]})
        if _w_oknie(s["anulowano"], od, do):
            zdarzenia.append({**podstawa, "rodzaj": "anulowana", "ts": s["anulowano"], "id": s["id"] + ":anulowana", "status": s["status"]})
    for o in zbior["oplaty"]:
        if o["status"] in STATUSY_UDANE and o["powod"] == "subscription_cycle" and _w_oknie(o["ts"], od, do):
            zdarzenia.append({"rodzaj": "odnowiona", "ts": o["ts"], "id": o["id"], "produkt": o["produkt"], "platforma": o["platforma"],
                              "platforma_nazwa": nazwy_platform.get(o["platforma"], o["platforma"]), "klient": o["klient"], "kwota_pln": o["kwota_pln"], "status": o["status"]})
    zdarzenia.sort(key=lambda x: (-x["ts"], x["id"]))
    return zdarzenia[:limit]


def tryb_zbioru(zbior: dict[str, Any], tryb_klucza: str) -> str:
    """Tryb Stripe: z klucza; obiekty z `livemode` różnym od trybu klucza oznaczają mieszane dane (nie powinno się zdarzyć)."""
    tryby = {o["tryb"] for o in zbior["oplaty"]} | {s["tryb"] for s in zbior["subskrypcje"]}
    if tryby and tryby != {tryb_klucza}:
        return "mieszany"
    return tryb_klucza
