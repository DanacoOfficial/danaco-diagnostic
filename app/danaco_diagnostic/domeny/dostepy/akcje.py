"""Ekran „Dostępy”: odczyt, podgląd zmiany, zapis z kluczami i wdrożenie skutków na serwerze.

* odczyt (`odczyt`) — pola wyboru z modelu, opisy konsol, automatów, kont technicznych i kluczy (bez kluczy prywatnych); bez modelu w repozytorium
  ekran startuje od wartości startowych programu (`diagnostic-config/dostepy.json`), które zapisują się dopiero zapisem;
* podgląd (rodzaj `dostepy` potoku `config_zasoby`) — nowy model z pól wyboru, skutki w plikach danaco-config (`dostepy_skutki`), różnice i ryzyko;
* `zapisz-dostepy` (tylko serwer zapisu konfiguracji, zawsze po haśle Danaco Official) — brakujące klucze powstają na swoich serwerach źródłowych
  (ten serwer: `dostepy_klucze`; inny serwer: akcja `dostepy-klucze` kanałem podpisanym), skutki są budowane ponownie z kluczami publicznymi, potem jedno
  zatwierdzenie (stopka `Zakres: dostepy/dostepy`), złożenie dotkniętych miejsc Code CLI i publikacja; następne kroki to `wdroz-dostepy` na każdym serwerze;
* `wdroz-dostepy` (każdy serwer osobno, po haśle) — kroki `wdrozenie` z modelu: pobranie konfiguracji, konta techniczne, pliki z manifestu, klucze.
* `zastosuj-dostepy` (serwer zapisu, jedno hasło) — zapis (gdy jest zmiana), wdrożenie na tym serwerze, a po udanych kontrolach na pozostałych
  serwerach modelu, kolejno (kanałem podpisanym `wdroz-dostepy`); błąd zatrzymuje kolejne serwery;
* `dostepy-klucze` — założenie brakujących kluczy tego serwera i zwrot kluczy publicznych (bez hasła: sam klucz niczego nie otwiera, dopóki
  nie trafi do rejestru zapisem po haśle).
"""

import json
import os
import pwd
import shutil
import stat
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ... import acl_posix, config_zakres as z, config_zapis, config_zasoby
from . import klucze as dostepy_klucze, model as d, skutki as dostepy_skutki
from ...config_git import blokada_zapisu, sprawdz_stan_repozytorium
from ...kontekst import SRODOWISKO_POLECEN, BladZrodla, Kontekst, unix_z_iso
from ...opis_akcji import OpisAkcji
from ...dziennik import dziennik
from ...poza_sandbox import ostatni_wiersz, uruchom as uruchom_poza_sandbox
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

RODZAJ = "dostepy"
IDENTYFIKATOR = "dostepy"
KLUCZE = "dostepy-klucze"
ZAPISZ = "zapisz-dostepy"
WDROZ = "wdroz-dostepy"
ZASTOSUJ = "zastosuj-dostepy"
AKCJE = (KLUCZE, ZAPISZ, WDROZ, ZASTOSUJ)
LOKALNE = (ZAPISZ, ZASTOSUJ)
WYMAGAJA_HASLA = (ZAPISZ, WDROZ, ZASTOSUJ)
# Wdrożenie innego serwera Danaco kanałem podpisanym: kroki modelu (każdy do LIMIT_KROKU_WDROZENIA_S) z zapasem na pobranie konfiguracji.
LIMIT_WDROZENIA_ZDALNEGO_S = 1800.0
LIMIT_KLUCZY_ZDALNYCH_S = 120.0
LIMIT_KROKU_WDROZENIA_S = 600.0
PLIK_STARTOWY = "dostepy.json"
# Wartości startowe: `app/diagnostic-config` (program zainstalowany) albo `diagnostic-config` obok `app` (repozytorium); moduł leży w
# `app/danaco_diagnostic/domeny/dostepy/`, więc `app` to `parents[3]`.
KANDYDACI_STARTOWI = (Path(__file__).resolve().parents[3] / "diagnostic-config", Path(__file__).resolve().parents[4] / "diagnostic-config")


# --- odczyt --------------------------------------------------------------------------------------------------------------------------


def _tekst_startowy() -> str:
    for katalog in KANDYDACI_STARTOWI:
        sciezka = katalog / PLIK_STARTOWY
        if sciezka.is_file():
            return sciezka.read_text(encoding="utf-8")
    raise BladAkcji("dostepy-niedostepne", "Brak modelu dostępów w repozytorium konfiguracji i brak wartości startowych programu.")


def model_biezacy(u: Ustawienia) -> tuple[d.Model | None, d.Model, str]:
    """(model z repozytorium albo None, model do edycji, źródło: „repozytorium” albo „wartosci-startowe”)."""
    tekst = d.tekst_modelu(u)
    if tekst is not None:
        m = d.z_tekstu(tekst)
        return m, m, "repozytorium"
    return None, d.z_tekstu(_tekst_startowy()), "wartosci-startowe"


def _czytaj(u: Ustawienia) -> dostepy_skutki.Czytaj:
    return lambda sciezka: z.czytaj_tekst(u, sciezka)


def publiczne_z_repozytorium(m: d.Model, czytaj: dostepy_skutki.Czytaj) -> dict[str, dostepy_skutki.KluczPubliczny]:
    """Klucze modelu, które już są w rejestrze: wiersz `keys.tsv` z odciskiem i plik `keys/<id>.pub` z tą samą linią klucza."""
    rejestr = czytaj(m.pliki.klucze) or ""
    odciski = {w.split("\t")[0]: w.split("\t")[2] for w in rejestr.splitlines() if w and not w.startswith("#") and len(w.split("\t")) > 7 and w.split("\t")[7] != "do-usuniecia"}
    wynik = {}
    for k in d.klucze_modelu(m):
        linia = czytaj(f"{m.pliki.katalog_publicznych}/{k.id}.pub")
        if k.id in odciski and odciski[k.id].startswith("SHA256:") and linia and dostepy_klucze.WZOR_LINII.match(linia.strip()):
            wynik[k.id] = dostepy_skutki.KluczPubliczny(linia.strip(), odciski[k.id])
    return wynik


def _konsola_dostepna(polecenie: tuple[str, ...]) -> bool:
    """Program konsoli jest na tym serwerze; przy `/usr/bin/env program` decyduje PATH usługi (jak w jednostce terminala)."""
    if polecenie[0].endswith("/env") and len(polecenie) > 1:
        return shutil.which(polecenie[1], path=SRODOWISKO_POLECEN["PATH"]) is not None
    return os.access(polecenie[0], os.X_OK)


def konta_do_komputera(m: d.Model, czytaj: dostepy_skutki.Czytaj) -> list[tuple[str, str, str]]:
    """Konta przełącznika wspólnego klucza komputera: (serwer, konto, rodzaj) z accounts.tsv dla rodzajów z modelu (klucze-ssh 4.3; bez ręcznej listy)."""
    if m.konta_komputera is None:
        return []
    po_katalogu = {s.katalog: s.nazwa for s in m.serwery.values()}
    wynik: list[tuple[str, str, str]] = []
    for w in (czytaj(m.pliki.konta) or "").splitlines():
        pola = w.split("\t")
        if w.startswith("#") or len(pola) < 7 or pola[0] not in po_katalogu or pola[6] not in m.konta_komputera.rodzaje:
            continue
        pozycja = (po_katalogu[pola[0]], pola[1], pola[6])
        if not any(x[:2] == pozycja[:2] for x in wynik):
            wynik.append(pozycja)
    for konto in m.konta_komputera.dodatkowe:
        for serwer in m.serwery:
            if not any(x[:2] == (serwer, konto) for x in wynik):
                wynik.append((serwer, konto, "dodatkowe"))
    return wynik


def _domyslne_konta(m: d.Model, czytaj: dostepy_skutki.Czytaj) -> dict[tuple[str, str], str]:
    """Stały dostęp na start (D12): konta z `domyslnie`, które nie mają jeszcze wiersza wspólnego klucza w pc-access.tsv."""
    kk = m.konta_komputera
    if kk is None or not kk.domyslnie or not m.pliki.dostep_komputera:
        return {}
    obecne = dostepy_skutki.czytaj_dostep_komputera(czytaj(m.pliki.dostep_komputera))
    return {(m.serwery[serwer].katalog, konto): "tak" for serwer, konto, _ in konta_do_komputera(m, czytaj)
            if konto in kk.domyslnie and konto != m.asystent.konto and (m.serwery[serwer].katalog, konto, kk.klucz) not in obecne}


def _acl_kont(sciezka: str) -> set[str] | None:
    """Konta z prawem odczytu w ACL pliku klucza (na tym serwerze); None, gdy usługa nie może jej odczytać."""
    try:
        acl = acl_posix.parsuj(os.getxattr(sciezka, "system.posix_acl_access"))
    except OSError:
        return None
    except acl_posix.AclUszkodzone:
        return None
    wynik = set()
    for uid, prawa in acl.konta.items():
        if prawa & 4:
            try:
                wynik.add(pwd.getpwuid(uid).pw_name)
            except KeyError:
                wynik.add(str(uid))
    return wynik


def _wiersz_komputera(m: d.Model, czytaj: dostepy_skutki.Czytaj, rozwin: Any) -> list[str]:
    kk, pk = m.konta_komputera, m.asystent.polaczenie_komputera
    linia = czytaj(f"{m.pliki.katalog_publicznych}/{kk.klucz}.pub") if kk else None
    if not linia or pk is None:
        return []
    return [f'from="{rozwin(pk.zrodla_from())}" {linia.strip()}']


MAKS_DORAZNYCH = 50


def _dostep_dorazny_wazny(wpis: dict[str, Any], teraz: float) -> bool:
    """Dostęp doraźny jest ważny tylko z poprawnym, przyszłym `wygasa` (porównanie po sekundach, nie tekstowo); wpis bez końca ważności
    albo z nieczytelną datą nie otwiera dostępu (A05-21)."""
    wygasa = wpis.get("wygasa")
    koniec = unix_z_iso(wygasa) if isinstance(wygasa, str) else None
    return koniec is not None and koniec > teraz


def _dorazne(kk: d.KontaKomputera, konto: str) -> list[dict[str, Any]]:
    """Dostęp doraźny konta (D11) z pliku <dorazne>/<konto>/<id sesji>.json tego serwera; tylko odczyt, uszkodzone pliki są pomijane."""
    if not kk.dorazne:
        return []
    katalog = Path(kk.dorazne) / konto
    wynik = []
    try:
        pliki = sorted(katalog.glob("*.json"))[:MAKS_DORAZNYCH]
    except OSError:
        return []
    for plik in pliki:
        try:
            dane = json.loads(plik.read_text(encoding="utf-8")[:4096])
        except (OSError, ValueError):
            continue
        if isinstance(dane, dict) and dane.get("konto") == konto:
            wynik.append({"sesja": str(dane.get("sesja", plik.stem))[:80], "od": dane.get("od"), "wygasa": dane.get("wygasa"), "serwer": dane.get("serwer")})
    return wynik


def _sudo_do_widoku(wzorzec: str) -> str | None:
    try:
        return d.polecenie_sudo(wzorzec)
    except BladAkcji as blad:
        return f"(nie do zapisania w sudoers: {blad.komunikat})"


def odczyt(u: Ustawienia) -> dict[str, Any]:
    zapisany, m, zrodlo = model_biezacy(u)
    publiczne = publiczne_z_repozytorium(m, _czytaj(u))
    czytaj = _czytaj(u)
    polecenia = d.czytaj_polecenia(czytaj(m.pliki.polecenia_zdalne)) if m.pliki.polecenia_zdalne else []
    dostep_pc = dostepy_skutki.czytaj_dostep_komputera(czytaj(m.pliki.dostep_komputera)) if m.pliki.dostep_komputera else {}
    pk = m.asystent.polaczenie_komputera
    sieci = dostepy_skutki.czytaj_sieci(czytaj(m.pliki.sieci)) if m.pliki.sieci else {}

    def rozwin(tekst: str) -> str:
        try:
            return dostepy_skutki.rozwin_sieci(tekst, sieci)
        except BladAkcji:
            return tekst

    kk = m.konta_komputera
    acl = _acl_kont(m.sciezka_klucza(kk.klucz)) if kk is not None else None
    katalogi = {s.nazwa: s.katalog for s in m.serwery.values()}
    return {
        "serwer": u.serwer, "serwer_zapisu": u.serwer_akcji, "ten_serwer_zapisuje": u.serwer_wydaje_polecenia, "zrodlo": zrodlo, "plik": d.PLIK_MODELU,
        "baza": z.wersja_plikow(u, [d.PLIK_MODELU]), "wybory": d.wybory(m), "wlasciciel": {"nazwa": m.wlasciciel.nazwa, "konto": m.wlasciciel.konto},
        "serwery": [{"nazwa": s.nazwa, "adres_vrack": rozwin(s.zrodlo_from())} for s in m.serwery.values()],
        "konsole": [{"id": k.id, "etykieta": k.etykieta, "polecenie": list(k.polecenie), "wlaczona": k.wlaczona, "dostepna_tutaj": _konsola_dostepna(k.polecenie)} for k in m.terminal.konsole],
        "konta_techniczne": [{"nazwa": k.nazwa, "uid": k.uid, "opis": k.opis, "serwery": list(k.serwery),
                              "sudo": [x for x in (_sudo_do_widoku(q.wzorzec) for q in polecenia if q.konto == k.nazwa) if x]} for k in m.konta_techniczne],
        "automaty": [{"id": a.id, "etykieta": a.etykieta, "opis": a.opis, "konto_zrodla": a.konto_zrodla, "konto": a.konto, "kierunki": [list(x) for x in a.kierunki]} for a in m.automaty],
        "klucze": [{"id": k.id, "zrodlo": k.zrodlo, "cel": k.cel_serwer, "konto": k.cel_konto, "wlasciciel": k.wlasciciel, "opis": k.opis, "opcje": rozwin(k.opcje),
                    "stan": "jest" if k.id in publiczne else "do-wygenerowania"} for k in d.klucze_modelu(m)],
        "zapisany": zapisany is not None,
        "polecenia": [{"serwer": x.serwer, "konto": x.konto, "wzorzec": x.wzorzec, "opis": x.opis} for x in polecenia],
        "plik_polecen": m.pliki.polecenia_zdalne or None,
        "dostep_komputera": [{"serwer": s.nazwa, "pozycja": m.asystent.konto, "klucz": kk.klucz, "dostep": dostep_pc.get((s.katalog, m.asystent.konto, kk.klucz))}
                             for s in m.serwery.values()] if pk and kk else [],
        # Przełącznik kont do wspólnego klucza komputera: stan z pc-access.tsv; ACL na dysku (tylko ten serwer) do porównania — ustawia ją generator kluczy.
        "konta_komputera": {"klucz": kk.klucz, "acl_odczytana": acl is not None, "konta": [
            {"serwer": serwer, "konto": konto, "rodzaj": rodzaj, "dostep": dostep_pc.get((katalogi[serwer], konto, kk.klucz)), "domyslnie": konto in kk.domyslnie,
             "asystent": konto == m.asystent.konto, "dorazne": _dorazne(kk, konto) if serwer == u.serwer else [],
             "acl": (konto in acl) if acl is not None and serwer == u.serwer else None} for serwer, konto, rodzaj in konta_do_komputera(m, czytaj)]} if kk else None,
        # Komputer właściciela: serwer tam nie pisze; ekran pokazuje wiersz wspólnego klucza do dopisania w administrators_authorized_keys.
        "komputer_dopisz": _wiersz_komputera(m, czytaj, rozwin),
        # Ostatnie zastosowanie (zapis i wdrożenie po kolei w tle): stan, etap, wynik każdego serwera; strona odpytuje odczyt, póki trwa.
        "zadanie": stan_zadania(),
    }


# --- podgląd (rodzaj `dostepy` w config_zasoby) ---------------------------------------------------------------------------------------


def _nowy_model(u: Ustawienia, zadanie: dict[str, Any]) -> tuple[d.Model | None, d.Model, str]:
    zapisany, edytowany, _ = model_biezacy(u)
    if "model" in zadanie:
        dane = zadanie["model"]
        if not isinstance(dane, dict):
            raise BladAkcji("zle-zadanie", "Pole „model” to cały model dostępów (obiekt JSON).")
    else:
        dane = d.zastosuj_wybory(edytowany, zadanie.get("zmiany", {}))
    nowy = d.z_danych(dane)
    return zapisany, nowy, dostepy_skutki.serializuj_model(dane)


def _konta_komputera_z_zadania(m: d.Model, czytaj: dostepy_skutki.Czytaj, dane: Any) -> dict[tuple[str, str], str] | None:
    """`{"<serwer>/<konto>": true|false}` z ekranu → (katalog serwera, konto) → dostęp; tylko konta z listy przełącznika i wartości różne od obecnych."""
    if dane is None:
        return None
    if m.konta_komputera is None or not m.pliki.dostep_komputera:
        raise BladAkcji("zle-zadanie", "Model dostępów nie ma przełącznika kont do komputera (konta_komputera, pliki.dostep_komputera).")
    if not isinstance(dane, dict) or len(dane) > 200:
        raise BladAkcji("zle-zadanie", "Przełącznik kont do komputera to obiekt „serwer/konto” → tak, haslo albo nie.")
    # Konto asystenta ma dostęp z pola „komputer” asystenta, nie z przełącznika.
    dozwolone = {f"{serwer}/{konto}" for serwer, konto, _ in konta_do_komputera(m, czytaj) if konto != m.asystent.konto}
    obecne = dostepy_skutki.czytaj_dostep_komputera(czytaj(m.pliki.dostep_komputera))
    wynik = {}
    for klucz, wartosc in dane.items():
        if klucz not in dozwolone:
            raise BladAkcji("zle-zadanie", f"Konta „{str(klucz)[:80]}” nie ma na liście przełącznika dostępu do komputera.")
        if wartosc not in dostepy_skutki.DOSTEPY_KOMPUTERA:
            raise BladAkcji("zle-zadanie", f"Dostęp konta „{str(klucz)[:80]}” do komputera to tak, haslo albo nie.")
        serwer, _, konto = klucz.partition("/")
        katalog = m.serwery[serwer].katalog
        if obecne.get((katalog, konto, m.konta_komputera.klucz)) != wartosc:
            wynik[(katalog, konto)] = wartosc
    return wynik


def _dzis() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def _ryzyko(m: d.Model, klucze: list[d.Klucz]) -> dict[str, str]:
    # Konto właściciela (Danaco Official) ma sudo bez hasła: jego klucze i konsole to pełne uprawnienia na serwerach.
    pelne = {m.wlasciciel.konto, "root"}
    if any(k.cel_konto in pelne for k in klucze) or m.asystent.konto in pelne or m.terminal.konto in pelne:
        return {"poziom": "wysokie", "powod": f"zmiana dotyczy dostępu z pełnymi uprawnieniami ({m.wlasciciel.nazwa}) na serwerach albo kluczy, które go otwierają; przejęcie panelu daje wtedy pełne uprawnienia na wszystkich serwerach."}
    return {"poziom": "srednie", "powod": "zmiana kont i kluczy połączeń automatów między serwerami."}


def _uwagi(m: d.Model, skutki: dostepy_skutki.Skutki) -> list[str]:
    uwagi = [f"Klucz {k.id} powstanie przy zapisie na serwerze {k.zrodlo} (prywatny tylko tam, właściciel {k.wlasciciel}, 0600); w rejestrze pojawi się klucz publiczny."
             for k in skutki.brakujace]
    uwagi += [f"Klucz {i} nie jest już potrzebny: dostaje stan do-usuniecia, a jego wpisy authorized_keys znikną przy wdrożeniu kluczy." for i in skutki.wycofane]
    uwagi.append("Po zapisie każdy serwer wdraża skutki osobno akcją „Wdróż dostępy” (najpierw ten serwer, potem pozostałe; jeden serwer naraz).")
    return uwagi


def zbuduj_zmiane(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> z.Zmiana:
    if set(zadanie) - {"rodzaj", "baza", "autor", "zmiany", "model", "polecenia", "konta_komputera"}:
        raise BladAkcji("zle-zadanie", "Podgląd dostępów przyjmuje zmiany pól wyboru (zmiany) albo cały model (model) i listę poleceń kont technicznych (polecenia).")
    if zadanie.get("baza") is not None and zadanie["baza"] != z.wersja_plikow(u, [d.PLIK_MODELU]):
        raise BladAkcji("cel-zmienil-sie", "Model dostępów zmienił się od odczytu. Odśwież ekran.")
    zapisany, nowy, tekst = _nowy_model(u, zadanie)
    czytaj = _czytaj(u)
    polecenia = None
    if zadanie.get("polecenia") is not None:
        if not nowy.pliki.polecenia_zdalne:
            raise BladAkcji("zle-zadanie", "Model dostępów nie wskazuje pliku poleceń kont technicznych (pliki.polecenia_zdalne).")
        polecenia = d.sprawdz_polecenia(nowy, zadanie["polecenia"])
    konta = {**_domyslne_konta(nowy, czytaj), **(_konta_komputera_z_zadania(nowy, czytaj, zadanie.get("konta_komputera")) or {})} or None
    skutki = dostepy_skutki.zbuduj(nowy, tekst, czytaj, publiczne_z_repozytorium(nowy, czytaj), polecenia, _dzis(), konta)
    roznice = dostepy_skutki.roznice_wyborow(zapisany, nowy)
    roznice += [{"etykieta": f"Klucz {kl.id}", "bylo": None, "jest": f"do wygenerowania na {kl.zrodlo}"} for kl in skutki.brakujace]
    opisy = {"tak": "stały dostęp", "haslo": "dostęp po /haslo", "nie": "bez dostępu"}
    for (katalog, konto), dostep in sorted((konta or {}).items()):
        roznice.append({"etykieta": f"Komputer: konto {konto} ({katalog})", "bylo": None, "jest": opisy[dostep]})
    if polecenia is not None and nowy.pliki.polecenia_zdalne in skutki.pliki:
        roznice.append({"etykieta": "Polecenia kont technicznych", "bylo": len(d.czytaj_polecenia(czytaj(nowy.pliki.polecenia_zdalne))), "jest": len(polecenia)})
    if not roznice:
        roznice = [{"etykieta": "Pliki konfiguracji", "bylo": "niezgodne z modelem", "jest": "zgodne z modelem"}]
    return z.Zmiana(RODZAJ, IDENTYFIKATOR, skutki.pliki, skutki.miejsca, roznice, _ryzyko(nowy, skutki.klucze), serwery=list(nowy.serwery),
                    uwagi=[*_uwagi(nowy, skutki), *skutki.uwagi])


# --- akcje ---------------------------------------------------------------------------------------------------------------------------


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == KLUCZE:
        return dostepy_klucze.waliduj_klucze(cel)
    if akcja == ZASTOSUJ:
        if not isinstance(cel, dict) or set(cel) - {"propozycja"}:
            raise BladAkcji("zle-zadanie", "Zastosowanie dostępów przyjmuje tylko przygotowany podgląd (propozycja) albo nic (ponowne wdrożenie).")
        if cel.get("propozycja") is None:
            return {}
        config_zapis.sprawdz_identyfikator_propozycji(cel["propozycja"])
        return {"propozycja": cel["propozycja"]}
    if akcja == ZAPISZ:
        if not isinstance(cel, dict) or set(cel) != {"propozycja"}:
            raise BladAkcji("zle-zadanie", "Zapis dostępów wskazuje przygotowany podgląd (propozycja).")
        config_zapis.sprawdz_identyfikator_propozycji(cel["propozycja"])
        return {"propozycja": cel["propozycja"]}
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Wdrożenie dostępów nie przyjmuje parametrów.")
    return {}


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    return akcja in WYMAGAJA_HASLA


def _propozycja(u: Ustawienia, identyfikator: str) -> dict[str, Any]:
    propozycja = config_zasoby.wczytaj_propozycje(u, identyfikator)
    if propozycja.get("rodzaj") != RODZAJ:
        raise BladAkcji("zle-zadanie", "To nie jest propozycja zmiany dostępów.")
    return propozycja


def _model_propozycji(propozycja: dict[str, Any]) -> tuple[d.Model, str]:
    tekst = propozycja["pliki"].get(d.PLIK_MODELU)
    if tekst is None:
        raise BladAkcji("zle-zadanie", "Propozycja dostępów nie zawiera modelu.")
    return d.z_tekstu(tekst), tekst


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja == KLUCZE:
        return OpisAkcji(f"Przygotować klucze SSH dostępów na serwerze {ustawienia.serwer}?", ["Brakujące pary kluczy powstaną w katalogu sekretów; istniejące zostają."],
                         "niskie", "klucz niczego nie otwiera, dopóki nie trafi do rejestru zapisem po haśle.", "tak", "Usunięcie pliku klucza.",
                         [("Klucze", ", ".join(x["id"] for x in cel["klucze"])[:300])])
    if akcja == ZASTOSUJ:
        return _opis_zastosowania(ustawienia, cel)
    if akcja == ZAPISZ:
        if not ustawienia.serwer_wydaje_polecenia:
            raise BladAkcji("cel-niedozwolony", f"Dostępy zapisuje się na serwerze {ustawienia.serwer_akcji}, który prowadzi historię konfiguracji.")
        propozycja = _propozycja(ustawienia, cel["propozycja"])
        if z.wersja_plikow(ustawienia, sorted(propozycja["pliki"])) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Pliki tej zmiany zmieniły się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        zmiany = [(r["etykieta"], f"{r['bylo']} → {r['jest']}") for r in propozycja["roznice"][:16]]
        return OpisAkcji(
            "Zapisać konfigurację dostępów?",
            ["Brakujące klucze powstaną na swoich serwerach źródłowych; klucz prywatny nie opuszcza serwera.",
             "Zmiana zostanie zatwierdzona w repozytorium konfiguracji jednym zatwierdzeniem i wysłana do repozytorium zdalnego.",
             "Na serwerach nic się jeszcze nie zmienia: skutki (konta, sudoers, authorized_keys) wdraża osobno akcja „Wdróż dostępy” na każdym serwerze.",
             *propozycja.get("uwagi", [])],
            propozycja["ryzyko"]["poziom"], propozycja["ryzyko"]["powod"], "tak", "Danaco Config › Historia zmian: „Cofnij” przy tej zmianie, potem „Wdróż dostępy”.",
            [("Pliki", ", ".join(propozycja["pliki"])[:400]), *zmiany], wymaga_hasla=True,
        )
    return OpisAkcji(
        f"Wdrożyć dostępy na serwerze {ustawienia.serwer}?",
        ["Kroki wdrożenia z modelu: pobranie konfiguracji, konta techniczne, pliki z manifestu (sudoers, sshd, ustawienia, straże) i wpisy authorized_keys.",
         "Wdrażaj jeden serwer naraz i sprawdź połączenia, zanim przejdziesz do następnego."],
        "wysokie", "zmienia konta, sudo i klucze SSH tego serwera.", "tak", "Cofnięcie zmiany dostępów w historii i ponowne wdrożenie.",
        [("Serwer", ustawienia.serwer)], wymaga_hasla=True,
    )


def _kolejnosc_serwerow(u: Ustawienia, m: d.Model) -> list[str]:
    """Serwery wdrożenia: najpierw ten (zapisuje i sprawdza), potem pozostałe w kolejności modelu."""
    return [u.serwer, *[s for s in m.serwery if s != u.serwer]] if u.serwer in m.serwery else list(m.serwery)


def _opis_zastosowania(u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    if not u.serwer_wydaje_polecenia:
        raise BladAkcji("cel-niedozwolony", f"Dostępy zapisuje się na serwerze {u.serwer_akcji}, który prowadzi historię konfiguracji.")
    if cel.get("propozycja"):
        propozycja = _propozycja(u, cel["propozycja"])
        if z.wersja_plikow(u, sorted(propozycja["pliki"])) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Pliki tej zmiany zmieniły się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        m, _ = _model_propozycji(propozycja)
        zmiany = [(r["etykieta"], f"{r['bylo']} → {r['jest']}") for r in propozycja["roznice"][:16]]
        ryzyko = propozycja["ryzyko"]
        uwagi = list(propozycja.get("uwagi", []))
    else:
        m, zmiany, ryzyko, uwagi = d.wczytaj(u), [], {"poziom": "wysokie", "powod": "zmienia konta, sudo i klucze SSH serwerów."}, []
    serwery = _kolejnosc_serwerow(u, m)
    return OpisAkcji(
        "Zastosować dostępy?" if cel.get("propozycja") else "Wdrożyć dostępy ponownie?",
        [*(["Brakujące klucze powstaną na swoich serwerach, a zmiana trafi do danaco-config jednym zatwierdzeniem."] if cel.get("propozycja") else []),
         f"Potem wdrożenie po kolei: {' → '.join(serwery)}. Każdy serwer kończy się kontrolą; gdy coś się nie uda, następne serwery zostają bez zmian.",
         *uwagi],
        ryzyko["poziom"], ryzyko["powod"], "tak", "Danaco Config › Historia zmian: „Cofnij” przy tej zmianie, potem ponowne zastosowanie.",
        [("Serwery", " → ".join(serwery)), *zmiany], wymaga_hasla=True,
    )


# Zastosowanie trwa dłużej niż jedno żądanie strony (wdrożenie na dwóch serwerach), więc działa w wątku usługi, a stan postępu czyta odczyt
# (`zadanie` w GET /api/dostepy). Jedno zastosowanie naraz; stan ostatniego zostaje do następnego (po restarcie usługi znika).
_BLOKADA_ZADANIA = threading.Lock()
_ZADANIE: dict[str, Any] = {}


def stan_zadania() -> dict[str, Any] | None:
    with _BLOKADA_ZADANIA:
        if not _ZADANIE:
            return None
        kopia = json.loads(json.dumps(_ZADANIE))
    return kopia


def _zmien_zadanie(**pola: Any) -> None:
    with _BLOKADA_ZADANIA:
        _ZADANIE.update(pola)


def _zastosuj(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    """Zapis (gdy jest propozycja), potem wdrożenie na tym serwerze i kolejno na pozostałych. Stan każdego etapu trafia do `_ZADANIE` na bieżąco."""
    zapis = None
    if cel.get("propozycja"):
        _zmien_zadanie(etap="zapis")
        zapis = _zapisz(k, u, cel)
        _zmien_zadanie(zapis={"stan": "ok", "zatwierdzenie": (zapis.get("szczegoly") or {}).get("zatwierdzenie")})
    m = d.wczytaj(u)
    kolejnosc = _kolejnosc_serwerow(u, m)
    serwery: list[dict[str, Any]] = [{"serwer": s, "stan": "czeka", "kroki": []} for s in kolejnosc]
    _zmien_zadanie(serwery=serwery)

    def stop(wpis: dict[str, Any], blad: BladAkcji) -> BladAkcji:
        with _BLOKADA_ZADANIA:
            wpis.update(stan="blad", komunikat=blad.komunikat, biezacy=None)
            if not wpis["kroki"]:
                wpis["kroki"] = list(blad.dodatkowe.get("kroki", []))
            for inny in serwery:
                if inny["stan"] == "czeka":
                    inny["stan"] = "pominiety"
        pominiete = [x["serwer"] for x in serwery if x["stan"] == "pominiety"]
        tekst = (f"Zapisano zmianę, ale wdrożenie zatrzymało się na serwerze {wpis['serwer']}: {blad.komunikat}" if zapis else
                 f"Wdrożenie zatrzymało się na serwerze {wpis['serwer']}: {blad.komunikat}")
        if pominiete:
            tekst += f" Bez zmian zostały: {', '.join(pominiete)}."
        return BladAkcji("blad-wykonania", tekst, serwery=serwery, pominiete=pominiete, zapisano=zapis is not None)

    for wpis in serwery:
        serwer = wpis["serwer"]
        _zmien_zadanie(etap=serwer)
        with _BLOKADA_ZADANIA:
            wpis["stan"] = "trwa"
        if serwer == u.serwer:
            try:
                _wdroz(k, u, wpis)
            except BladAkcji as blad:
                raise stop(wpis, blad) from blad
        else:
            if k.polecenie_sasiada is None or u.sasiad(serwer) is None:
                raise stop(wpis, BladAkcji("serwer-niedostepny", f"Panel nie ma połączenia z serwerem {serwer}."))
            with _BLOKADA_ZADANIA:
                wpis["biezacy"] = "Kroki wdrożenia na tym serwerze (wynik po zakończeniu)"
            try:
                odpowiedz = k.polecenie_sasiada(serwer, {"akcja": WDROZ, "cel": {}, "tryb": "wykonaj"}, LIMIT_WDROZENIA_ZDALNEGO_S)
            except BladAkcji as blad:
                raise stop(wpis, blad) from blad
            szczegoly = odpowiedz.get("szczegoly") if isinstance(odpowiedz, dict) and isinstance(odpowiedz.get("szczegoly"), dict) else {}
            with _BLOKADA_ZADANIA:
                wpis["kroki"] = [x for x in szczegoly.get("kroki", []) if isinstance(x, dict)][:50]
            if not isinstance(odpowiedz, dict) or not odpowiedz.get("ok"):
                raise stop(wpis, BladAkcji("blad-wykonania", str(odpowiedz.get("komunikat", "brak odpowiedzi")) if isinstance(odpowiedz, dict) else "brak odpowiedzi"))
        with _BLOKADA_ZADANIA:
            wpis.update(stan="ok", biezacy=None)
    komunikat = ("Zapisano i wdrożono dostępy" if zapis else "Wdrożono dostępy") + f" na serwerach: {', '.join(kolejnosc)}."
    return {"komunikat": komunikat, "szczegoly": {**(zapis["szczegoly"] if zapis else {}), "serwery": serwery, "zapisano": zapis is not None}}


def _zastosuj_w_tle(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    """Startuje zastosowanie w wątku i od razu wraca; wynik (i wpis w dzienniku akcji) pojawia się po zakończeniu."""
    identyfikator = uuid.uuid4().hex[:12]
    with _BLOKADA_ZADANIA:
        if _ZADANIE.get("stan") == "trwa":
            raise BladAkcji("cel-zajety", "Poprzednie zastosowanie dostępów jeszcze trwa. Poczekaj na jego wynik.")
        _ZADANIE.clear()
        _ZADANIE.update(id=identyfikator, stan="trwa", etap="start", od=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), do=None,
                        zapis={"stan": "trwa"} if cel.get("propozycja") else None, serwery=[], komunikat=None)

    def praca() -> None:
        try:
            wynik = _zastosuj(k, u, cel)
            _zmien_zadanie(stan="ok", etap=None, komunikat=wynik["komunikat"])
            dziennik.akcja("uwaga", zdarzenie="wykonanie", akcja=ZASTOSUJ, serwer=u.serwer, wynik="ok", komunikat=wynik["komunikat"], zadanie=identyfikator)
        except BladAkcji as blad:
            with _BLOKADA_ZADANIA:
                if (_ZADANIE.get("zapis") or {}).get("stan") == "trwa":
                    _ZADANIE["zapis"] = {"stan": "blad"}
                _ZADANIE.update(stan="blad", etap=None, komunikat=blad.komunikat)
            dziennik.akcja("ostrzezenie", zdarzenie="wykonanie", akcja=ZASTOSUJ, serwer=u.serwer, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat, zadanie=identyfikator)
        except Exception as blad:  # noqa: BLE001 — wątek nie może zginąć po cichu: stan zadania mówi, co się stało
            _zmien_zadanie(stan="blad", etap=None, komunikat=f"Nieoczekiwany błąd zastosowania: {type(blad).__name__}.")
            dziennik.akcja("ostrzezenie", zdarzenie="wykonanie", akcja=ZASTOSUJ, serwer=u.serwer, wynik="blad", komunikat=repr(blad)[:300], zadanie=identyfikator)
        finally:
            _zmien_zadanie(do=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    threading.Thread(target=praca, name=f"dostepy-{identyfikator}", daemon=True).start()
    return {"komunikat": "Zastosowanie dostępów ruszyło. Postęp i wynik pokaże ekran Dostępy.", "szczegoly": {"zadanie": identyfikator, "w_tle": True}}


def _klucze_do_zalozenia(k: Kontekst, u: Ustawienia, m: d.Model, brakujace: list[d.Klucz]) -> dict[str, dostepy_skutki.KluczPubliczny]:
    wynik: dict[str, dostepy_skutki.KluczPubliczny] = {}
    for serwer in m.serwery:
        tutaj = [kl for kl in brakujace if kl.zrodlo == serwer]
        if not tutaj:
            continue
        cel = dostepy_klucze.cel_dla(m.katalog_kluczy, tutaj)
        if serwer == u.serwer:
            wynik.update(dostepy_klucze.zapewnij(k, dostepy_klucze.waliduj_klucze(cel)))
            continue
        if k.polecenie_sasiada is None or u.sasiad(serwer) is None:
            raise BladAkcji("serwer-niedostepny", f"Klucze z serwera {serwer} powstają na nim samym, a panel nie ma z nim połączenia.")
        odpowiedz = k.polecenie_sasiada(serwer, {"akcja": "dostepy-klucze", "cel": cel, "tryb": "wykonaj"}, LIMIT_KLUCZY_ZDALNYCH_S)
        if not isinstance(odpowiedz, dict) or not odpowiedz.get("ok"):
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} nie przygotował kluczy: {(odpowiedz or {}).get('komunikat', 'brak odpowiedzi')}")
        wynik.update(dostepy_klucze.z_odpowiedzi(odpowiedz.get("szczegoly"), [kl.id for kl in tutaj]))
    return wynik


def _zapisz(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    if not u.serwer_wydaje_polecenia:
        raise BladAkcji("cel-niedozwolony", f"Dostępy zapisuje się na serwerze {u.serwer_akcji}, który prowadzi historię konfiguracji.")
    propozycja = _propozycja(u, cel["propozycja"])
    m, tekst = _model_propozycji(propozycja)
    with blokada_zapisu(u):
        sprawdz_stan_repozytorium(u, "", sciezki=sorted(propozycja["pliki"]))
        if z.wersja_plikow(u, sorted(propozycja["pliki"])) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Pliki tej zmiany zmieniły się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        czytaj = _czytaj(u)
        publiczne = publiczne_z_repozytorium(m, czytaj)
        brakujace = [kl for kl in d.klucze_modelu(m) if kl.id not in publiczne]
        publiczne.update(_klucze_do_zalozenia(k, u, m, brakujace))
        polecenia = d.czytaj_polecenia(propozycja["pliki"][m.pliki.polecenia_zdalne]) if m.pliki.polecenia_zdalne in propozycja["pliki"] else None
        konta = None
        if m.konta_komputera is not None and m.pliki.dostep_komputera in propozycja["pliki"]:
            wiersze = dostepy_skutki.czytaj_dostep_komputera(propozycja["pliki"][m.pliki.dostep_komputera])
            konta = {(katalog, konto): dostep for (katalog, konto, klucz), dostep in wiersze.items()
                     if klucz == m.konta_komputera.klucz and dostep in dostepy_skutki.DOSTEPY_KOMPUTERA}
        skutki = dostepy_skutki.zbuduj(m, tekst, czytaj, publiczne, polecenia, _dzis(), konta)
        if skutki.brakujace:
            raise BladAkcji("blad-wykonania", f"Nie powstały klucze: {', '.join(kl.id for kl in skutki.brakujace)}.")
        for sciezka in skutki.pliki:
            z.sprawdz_sciezke(RODZAJ, sciezka)
        nowe = sorted(set(skutki.pliki) - set(propozycja["pliki"]))
        sprawdz_stan_repozytorium(u, "", sciezki=sorted(skutki.pliki))
        lokalne = z.lokalne(u, skutki.miejsca, skutki.pliki)
        zatwierdzenie = config_zasoby.zatwierdz_i_zloz(k, u, RODZAJ, IDENTYFIKATOR, skutki.pliki, lokalne, propozycja["temat"], propozycja["autor"], {},
                                                       kontrola=lambda: _kontrole(k, u, m))
        config_zapis.usun_propozycje(u, propozycja["id"])
    wynik = config_zasoby._wynik(u, RODZAJ, IDENTYFIKATOR, zatwierdzenie, skutki.miejsca, list(m.serwery), propozycja["roznice"], skutki.pliki)
    wynik["szczegoly"]["klucze_zalozone"] = sorted(kl.id for kl in brakujace)
    wynik["szczegoly"]["pliki_kluczy"] = nowe
    return wynik


def _argumenty(u: Ustawienia, polecenie: tuple[str, ...], opis: str, konto: str | None = None) -> list[str]:
    argv = [a.replace("{korzen}", str(u.danaco_config.korzen)).replace("{serwer}", u.serwer).replace("{konto}", konto or "") for a in polecenie]
    if any("{" in a or "}" in a for a in argv):
        raise BladAkcji("zle-zadanie", f"Krok „{opis}” ma nieznane pole w nawiasach klamrowych.")
    return argv


def _argumenty_kroku(u: Ustawienia, krok: d.KrokWdrozenia, konto: str | None) -> list[str]:
    return _argumenty(u, krok.polecenie, krok.opis, konto)


def _kontrole(k: Kontekst, u: Ustawienia, m: d.Model) -> None:
    """Polecenia `kontrole` z modelu (np. tests/ssh-keys) na zapisanych plikach, przed zatwierdzeniem; niepowodzenie to odmowa (pliki wracają)."""
    for polecenie in m.kontrole:
        argv = _argumenty(u, polecenie, "kontrola")
        sprawdz_programy(argv)
        try:
            kod, wyjscie = uruchom_poza_sandbox(k, argv, LIMIT_KROKU_WDROZENIA_S)
        except BladZrodla as blad:
            kod, wyjscie = 1, str(blad)
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Kontrola {' '.join(argv)} nie przeszła, więc zmiana nie została zatwierdzona: {config_zapis.ostatnie_wiersze(wyjscie, 3)}")


def sprawdz_programy(argv: list[str]) -> None:
    """Każdy argument polecenia będący ścieżką bezwzględną — program, skrypt podany interpreterowi (`python3 -I <skrypt>`), plik wejściowy —
    przechodzi tę samą kontrolę co program: krok działa jako root poza sandboxem, więc nie może uruchomić pliku z klonu danaco-config,
    który ktoś podmienił zatwierdzeniem w repozytorium zdalnym (A05-08, decyzja D-54)."""
    for argument in argv:
        if argument.startswith("/"):
            sprawdz_program(argument)


def sprawdz_program(sciezka: str) -> None:
    """Program kroku wdrożenia: ścieżka bezwzględna do zwykłego pliku roota, którego nikt poza rootem nie może zmienić (po rozwinięciu dowiązań)."""
    if not sciezka.startswith("/"):
        raise BladAkcji("cel-niedozwolony", f"Program wdrożenia {sciezka} nie jest ścieżką bezwzględną.")
    try:
        rzeczywista = os.path.realpath(sciezka)
        st = os.stat(rzeczywista)
    except OSError as blad:
        raise BladAkcji("cel-niedozwolony", f"Brak programu wdrożenia {sciezka}: {blad.strerror}.") from blad
    if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise BladAkcji("cel-niedozwolony", f"Program wdrożenia {sciezka} musi być plikiem roota bez prawa zapisu dla innych.")


def _wdroz(k: Kontekst, u: Ustawienia, postep: dict[str, Any] | None = None) -> dict[str, Any]:
    """Kroki `wdrozenie` z modelu na tym serwerze. `postep` (wpis serwera w zadaniu zastosowania) dostaje bieżący krok i listę kroków na żywo."""
    kroki: list[dict[str, Any]] = postep["kroki"] if postep is not None else []

    def biezacy(opis: str | None) -> None:
        if postep is not None:
            with _BLOKADA_ZADANIA:
                postep["biezacy"] = opis

    m: d.Model | None = None
    with blokada_zapisu(u):
        try:
            m = d.wczytaj(u)
            plan = list(m.wdrozenie)
            if not plan:
                raise BladAkcji("zle-zadanie", "Model dostępów nie ma kroków wdrożenia (pole wdrozenie).")
            for krok in plan:
                biezacy(krok.opis)
                poczatek = time.monotonic()
                if krok.pobierz:
                    config_zapis.pobierz_konfiguracje(u)
                    m = d.wczytaj(u)
                    kroki.append({"opis": krok.opis, "wynik": "ok", "czas_s": round(time.monotonic() - poczatek, 1)})
                    continue
                if krok.klucze:
                    # Klucze tego serwera: brakujące powstają, a klucze założone przed kontem technicznym przechodzą na właściciela z modelu.
                    tutaj = [kl for kl in d.klucze_modelu(m) if kl.zrodlo == u.serwer]
                    if tutaj:
                        dostepy_klucze.zapewnij(k, dostepy_klucze.waliduj_klucze(dostepy_klucze.cel_dla(m.katalog_kluczy, tutaj)))
                    kroki.append({"opis": krok.opis, "wynik": "ok", "klucze": len(tutaj), "czas_s": round(time.monotonic() - poczatek, 1)})
                    continue
                konta = [kt.nazwa for kt in m.konta_techniczne if u.serwer in kt.serwery] if krok.dla_kont else [None]
                for konto in konta:
                    argv = _argumenty_kroku(u, krok, konto)
                    sprawdz_programy(argv)
                    try:
                        kod, wyjscie = uruchom_poza_sandbox(k, argv, LIMIT_KROKU_WDROZENIA_S)
                    except BladZrodla as blad:
                        kod, wyjscie = 1, str(blad)
                    kroki.append({"opis": krok.opis + (f" ({konto})" if konto else ""), "wynik": "ok" if kod == 0 else "blad", "kod": kod,
                                  "wyjscie": config_zapis.ostatnie_wiersze(wyjscie, 5), "czas_s": round(time.monotonic() - poczatek, 1)})
                    if kod != 0:
                        raise BladAkcji("blad-wykonania", f"Wdrożenie dostępów zatrzymane na kroku „{krok.opis}”{f' ({konto})' if konto else ''}: {ostatni_wiersz(wyjscie)}",
                                        kroki=kroki)
        except BladAkcji as blad:
            if "kroki" not in blad.dodatkowe:
                blad.dodatkowe["kroki"] = kroki
            raise
    return {"komunikat": f"Wdrożono dostępy na serwerze {u.serwer} ({len(kroki)} kroków). Sprawdź połączenia, zanim wdrożysz następny serwer.", "szczegoly": {"kroki": kroki}}


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja == KLUCZE:
        klucze = dostepy_klucze.zapewnij(k, cel)
        return {"komunikat": f"Klucze gotowe na serwerze {ustawienia.serwer}: {len(klucze)}.",
                "szczegoly": {"klucze": {i: {"linia": kl.linia, "odcisk": kl.odcisk} for i, kl in klucze.items()}}}
    if akcja == ZAPISZ:
        return _zapisz(k, ustawienia, cel)
    if akcja == ZASTOSUJ:
        return _zastosuj_w_tle(k, ustawienia, cel)
    return _wdroz(k, ustawienia)


# --- kontrola przed połączeniem z komputerem właściciela (ProxyCommand) ------------------------------------------------------------


def dostep_do_komputera(u: Ustawienia, konto: str | None = None) -> tuple[bool, str, d.PolaczenieKomputera | None]:
    """Czy konto (domyślnie: konto procesu) może teraz połączyć się z komputerem wspólnym kluczem: wiersz (serwer, konto, klucz) w pc-access.tsv
    z `dostep` = tak, albo `dostep` = haslo i ważny dostęp doraźny po /haslo (D11). Konta z sudo czytają klucz mimo ACL, więc o dostępie decyduje ta kontrola przed każdym połączeniem
    i straż pc_admin_connect."""
    m = d.wczytaj(u)
    pk, kk = m.asystent.polaczenie_komputera, m.konta_komputera
    konto = konto or pwd.getpwuid(os.getuid()).pw_name
    if pk is None or kk is None or u.serwer not in m.serwery or not m.pliki.dostep_komputera:
        return False, "Model dostępów nie wskazuje wspólnego klucza ani rejestru dostępu do komputera (pc-access.tsv) dla tego serwera.", pk
    wiersze = dostepy_skutki.czytaj_dostep_komputera(z.czytaj_tekst(u, m.pliki.dostep_komputera))
    dostep = wiersze.get((m.serwery[u.serwer].katalog, konto, kk.klucz))
    if dostep == "tak":
        return True, "", pk
    if dostep == "haslo" and any(_dostep_dorazny_wazny(x, time.time()) for x in _dorazne(kk, konto)):
        return True, "", pk
    if dostep == "haslo":
        return False, f"Konto {konto} na {u.serwer} ma dostęp do komputera tylko po /haslo, a nie ma ważnego dostępu doraźnego.", pk
    return False, f"Konto {konto} na {u.serwer} nie ma dostępu do komputera ({m.pliki.dostep_komputera}: dostep={dostep or 'brak wiersza'}).", pk
