# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Serwer HTTP usługi: trasy API (kontrakt, rozdz. 5), CORS dla strony otwartej z dysku, nagłówki bezpieczeństwa."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Serwer HTTP usługi: trasy API (README, „API HTTP”), CORS dla strony otwartej z dysku, nagłówki bezpieczeństwa."""

import base64
import binascii
import contextlib
import grp
import json
import os
import re
import secrets
import socket
import socketserver
import threading
from collections.abc import Callable
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from . import WERSJA_KONTRAKTU, wersja_programu
from .service_permissions import moze_zmieniac_wlasciciela
from .app import ADRES_EDYTORA, ADRES_LICENCJI_EDYTORA, ADRES_LICENCJI_TERMINALA, ADRES_TERMINALA, TYP_EDYTORA, TYP_LICENCJI_EDYTORA
from .app import PLIKI as PLIKI_APLIKACJI
from . import cloud_routes, connectivity_routes, preview_browser_routes
from . import activity_log, zip_archive as archiwum_zip, assistant as asystent, backup_restore, config_accounts, costs, danaco_too, accesses_actions as dostepy_akcje, repair_history as historia_napraw, path_history as historia_sciezki, syntax_check as kontrola_skladni, copying as kopiowanie, trash_entries as kosz_wpisy, vms as maszyny, orders, paging, platforms_routes, printer_routes, projects_routes, backup_points as punkty_kopii, releases, interface_assembly as skladanie_interfejsu, config_deployment as wdrozenie_konfiguracji, properties as wlasciwosci
from .assistant_attachments import MAKS_ZALACZNIKA_B
from .assistant import przygotuj_zapytanie
from .log import dziennik
from .file_editor_chunked_service import ID_PATTERN as WZOR_SESJI_EDYTORA
from .file_editor_chunked_service import MAX_CHUNK_B
from .server_files import LIMIT_OPERACJI_S, zamknij_wyjscia
from .permissions_previews import POLA_ZMIANY, WAZNOSC_S
from .page import NAZWA_SZABLONU
from .authentication import ROLA_DOWODY, BladAkcji
from . import verifier_policy, verifier_redaction
from .verifier_token import EVENT_NAME as ZDARZENIE_WERYFIKATORA, Grant, looks_like_token

MAKS_TRESC_B = 16 * 1024
# Zapis pliku tekstowego z eksploratora: do 2 MiB tekstu, w JSON nawet kilka razy więcej przez znaki ucieczki.
# Caddy przepuszcza w tej trasie 12 MB (12 000 000 B); limit usługi jest mniejszy, więc odmowę zawsze daje usługa z czytelnym komunikatem.
MAKS_TRESC_ZAPISU_B = 11 * 1000 * 1000
# Edytor plików w trybie porcjowym (/api/file-editor/chunked/*): treść JSON do 48 KiB (lista do 200 łat; Caddy przepuszcza tam 64 KB), a porcja nowej treści
# (/api/file-editor/chunked/chunk) to surowe bajty UTF-8 do 8 MiB, dla których Caddy ma osobny limit 9 MiB (porcja i zapas na nagłówki).
MAKS_TRESC_PORCJOWEGO_B = 48 * 1024
MAKS_PORCJA_EDYTORA_B = MAX_CHUNK_B
# Caddy przepuszcza w trasach asystenta pytania i mowy 64 KB (65 536 B), więc pytanie z opisem ekranu musi się w tym zmieścić;
# nagranie do rozpoznania ma w Caddy osobny limit 8 MB (8 000 000 B), a usługa przyjmuje mniej, żeby odmowę dawała ona, a nie Caddy.
MAKS_TRESC_ASYSTENTA_B = 60 * 1000
# Podgląd zmiany treści instrukcji, bloków i polityki serwera: ta sama granica Caddy (64 KB); największy blok wspólny (zasady nexusa) ma 37 KB.
MAKS_TRESC_KONFIGURACJI_B = 60 * 1000
# Katalog startowy terminala w dzienniku odmów: tyle, ile pomieści ścieżka systemu (dłuższy i tak zostaje odrzucony).
MAKS_KATALOG_W_DZIENNIKU = 4096
# Pakowanie zaznaczonych: do dziennika akcji trafia początek listy nazw i ich liczba.
MAKS_NAZW_W_DZIENNIKU = 50
# Wpisanie do terminala: do 32 KiB bajtów w base64 w JSON, czyli poniżej granicy 64 KB w Caddy.
MAKS_TRESC_TERMINALA_B = 60 * 1000
MAKS_NAGRANIA_ASYSTENTA_B = asystent.MAKS_NAGRANIA_B
# Plik dołączony do rozmowy z asystentem: do 5 MB; trasa wymaga w Caddy osobnego limitu treści (jak nagranie), bo pozostałe mają 64 KB.
MAKS_ZALACZNIKA_ASYSTENTA_B = MAKS_ZALACZNIKA_B
MAKS_ODRZUCANEJ_TRESCI_B = 3 * MAKS_ZALACZNIKA_B
LIMIT_WYSYLANIA_S = 600
LIMIT_SZUKANIA_S = 60
LIMIT_KOSZA_S = 60
LIMIT_PRZYWRACANIA_S = 3700
LIMIT_PODGLADU_UPRAWNIEN_S = 130
# Limity usługi są większe od limitów operacji na serwerze docelowym o czas na połączenie SSH i odpowiedź.
LIMIT_ROZMIARU_KATALOGU_S = wlasciwosci.LIMIT_ROZMIARU_S + 40
LIMIT_SUMY_PLIKU_S = wlasciwosci.LIMIT_SUMY_S + 60
LIMIT_KOPIOWANIA_PLIKOW_S = kopiowanie.LIMIT_KOPIOWANIA_S + 100
LIMIT_PAKOWANIA_PLIKOW_S = archiwum_zip.LIMIT_PAKOWANIA_S + 100
LIMIT_ZMIANY_UPRAWNIEN_S = 1100
LIMIT_MONTOWANIA_PUNKTU_S = punkty_kopii.LIMIT_MONTOWANIA_S + 60
LIMIT_ODCZYTU_PUNKTU_S = 120
LIMIT_SZUKANIA_W_KOPIACH_S = 90
# Pola żądań strony Przywracanie (operacje `kopie-*` w pliki_serwerow): tylko te trafiają do operacji na serwerze.
POLA_PRZYWRACANIA = {
    "kopie-zrodla": (), "kopie-punkty": ("source",), "kopie-drzewo": ("point", "path"), "kopie-podglad": ("point", "path"), "kopie-porownaj": ("point", "path", "target"),
    "kopie-szukaj": ("pattern", "source"), "kopie-przywroc-plan": ("point", "paths", "mode", "directory", "targets"),
}
LIMITY_PRZYWRACANIA_S = {"kopie-szukaj": LIMIT_SZUKANIA_W_KOPIACH_S}
MAKS_TRESC_PRZYWRACANIA_B = 60 * 1000
# Operacje repozytorium konfiguracji: odczyty i kontrola trwają krótko; zapis, cofnięcie i wdrożenie dostają czas testów i narzędzi wdrożenia.
LIMIT_KONFIGURACJI_S = 120
LIMIT_DODATKOWY_KONFIGURACJI_S = 60
POLA_ODCZYTU_KONFIGURACJI = {
    "stan": (), "pliki": ("rewizja", "prefiks"), "plik": ("sciezka", "rewizja"), "historia": ("sciezka", "limit", "pomin"), "zmiana": ("rewizja",),
    "roznica": ("sciezka", "od", "do", "od_sciezka", "do_sciezka", "kontekst"),
}
POLA_ZAPISU_KONFIGURACJI = ("sciezka", "komunikat", "zmieniono_ns", "testy", "wdroz", "potwierdzam", "pomin_kontrole")
POLA_USUNIECIA_KONFIGURACJI = ("sciezka", "komunikat", "zmieniono_ns", "potwierdzam")
POLA_COFNIECIA_KONFIGURACJI = ("rewizja", "komunikat", "testy", "wdroz", "potwierdzam")
POLA_WDROZENIA_KONFIGURACJI = ("katalog", "tryb", "obszary")
POLA_UPRAWNIEN = POLA_ZMIANY
WAZNOSC_PODGLADU_S = WAZNOSC_S


def tablica_bledow(wynik: dict[str, Any]) -> list[dict[str, Any]]:
    bledy = wynik.get("bledy")
    return [b for b in bledy if isinstance(b, dict)] if isinstance(bledy, list) else []
IP_FREEBIND = getattr(socket, "IP_FREEBIND", 15)
MAKS_POLACZEN = 64
MAKS_DLUGOSC_ID_CELU = 300
LIMIT_CZASU_POLACZENIA_S = 20
STATUSY_BLEDOW = {
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
    # Moduł „Drukarka” (kody z kontraktu API drukarki, także w akcjach `printer.*`).
    "printer_unavailable": HTTPStatus.SERVICE_UNAVAILABLE,
    "printer_auth": HTTPStatus.BAD_GATEWAY,
    "printer_form": HTTPStatus.BAD_REQUEST,
    "printer_backup": HTTPStatus.BAD_GATEWAY,
    "printer_backup_integrity": HTTPStatus.BAD_GATEWAY,
    "printer_sftp": HTTPStatus.BAD_GATEWAY,
    "printer_scan": HTTPStatus.BAD_GATEWAY,
    "printer_scan_busy": HTTPStatus.CONFLICT,
    "printer_scan_not_found": HTTPStatus.NOT_FOUND,
    "printer_scan_trash": HTTPStatus.CONFLICT,
    "printer_scan_preview": HTTPStatus.UNPROCESSABLE_ENTITY,
    "not_implemented": HTTPStatus.NOT_IMPLEMENTED,
    # Strona „Sprzedaż” (Stripe tylko do odczytu).
    "stripe-no-key": HTTPStatus.SERVICE_UNAVAILABLE,
    "stripe-full-key": HTTPStatus.CONFLICT,
    "stripe-bad-key": HTTPStatus.CONFLICT,
    "stripe-denied": HTTPStatus.BAD_GATEWAY,
    "stripe-unreachable": HTTPStatus.BAD_GATEWAY,
    "stripe-error": HTTPStatus.BAD_GATEWAY,
    "stripe-rate-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "sales-disabled": HTTPStatus.SERVICE_UNAVAILABLE,
    "visits-unavailable": HTTPStatus.SERVICE_UNAVAILABLE,
    "zle-haslo": HTTPStatus.FORBIDDEN,
    "haslo-nieustawione": HTTPStatus.CONFLICT,
    "haslo-zablokowane": HTTPStatus.LOCKED,
    "haslo-wymagane": HTTPStatus.FORBIDDEN,
    "bilet-niewazny": HTTPStatus.GONE,
    "token-niewazny": HTTPStatus.FORBIDDEN,
    "sesja-wygasla": HTTPStatus.UNAUTHORIZED,
    "logowanie-wygaslo": HTTPStatus.UNAUTHORIZED,
    "kod-zly": HTTPStatus.FORBIDDEN,
    "kod-niewazny": HTTPStatus.FORBIDDEN,
    "kod-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "klucz-niepoprawny": HTTPStatus.FORBIDDEN,
    "poczta-niedostepna": HTTPStatus.SERVICE_UNAVAILABLE,
    "haslo-za-krotkie": HTTPStatus.BAD_REQUEST,
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "proces-zakonczony": HTTPStatus.CONFLICT,
    "numer-przejety": HTTPStatus.CONFLICT,
    "akcja-nieznana": HTTPStatus.BAD_REQUEST,
    "serwer-nieznany": HTTPStatus.NOT_FOUND,
    "zadanie-nieznane": HTTPStatus.NOT_FOUND,
    "serwer-niedostepny": HTTPStatus.BAD_GATEWAY,
    "akcje-niedostepne": HTTPStatus.SERVICE_UNAVAILABLE,
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "zrodlo-niedozwolone": HTTPStatus.FORBIDDEN,
    # Token weryfikatora (sesja tylko do odczytu, tylko z 127.0.0.1): metoda zmieniająca stan, obce źródło, trasa spoza listy odczytów, błąd filtra pól.
    verifier_policy.ERROR_READ_ONLY: HTTPStatus.FORBIDDEN,
    verifier_policy.ERROR_LOCAL_ONLY: HTTPStatus.FORBIDDEN,
    verifier_policy.ERROR_ROUTE_DENIED: HTTPStatus.FORBIDDEN,
    verifier_policy.ERROR_REDACTION: HTTPStatus.INTERNAL_SERVER_ERROR,
    "stan-niegotowy": HTTPStatus.SERVICE_UNAVAILABLE,
    "nie-ma": HTTPStatus.NOT_FOUND,
    "zla-metoda": HTTPStatus.METHOD_NOT_ALLOWED,
    "dane-niepoprawne": HTTPStatus.BAD_REQUEST,
    "nazwa-niepoprawna": HTTPStatus.BAD_REQUEST,
    "adres-niepoprawny": HTTPStatus.BAD_REQUEST,
    "konto-niepoprawne": HTTPStatus.BAD_REQUEST,
    "nazwa-zajeta": HTTPStatus.CONFLICT,
    "dodawanie-trwa": HTTPStatus.CONFLICT,
    "odinstalowanie-nieudane": HTTPStatus.BAD_GATEWAY,
    "sciezka-niepoprawna": HTTPStatus.BAD_REQUEST,
    "operacja-nieznana": HTTPStatus.BAD_REQUEST,
    "nie-katalog": HTTPStatus.CONFLICT,
    "nie-plik": HTTPStatus.CONFLICT,
    "istnieje": HTTPStatus.CONFLICT,
    "plik-zmieniony": HTTPStatus.CONFLICT,
    "walidacja-nieudana": HTTPStatus.UNPROCESSABLE_ENTITY,
    "walidator-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "plik-binarny": HTTPStatus.CONFLICT,
    "za-duzy": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "brak-dostepu": HTTPStatus.FORBIDDEN,
    "sciezka-chroniona": HTTPStatus.FORBIDDEN,
    "usuwanie-nieudane": HTTPStatus.INTERNAL_SERVER_ERROR,
    "przerwane": HTTPStatus.BAD_REQUEST,
    "blad-systemu": HTTPStatus.INTERNAL_SERVER_ERROR,
    "podglad-niedostepny": HTTPStatus.CONFLICT,
    "bez-kosza": HTTPStatus.CONFLICT,
    "brak-kosza": HTTPStatus.CONFLICT,
    "inny-dysk": HTTPStatus.CONFLICT,
    "kosz-tylko-odczyt": HTTPStatus.FORBIDDEN,
    "poza-koszem": HTTPStatus.BAD_REQUEST,
    "sciezka-w-koszu": HTTPStatus.CONFLICT,
    "wpis-zniknal": HTTPStatus.NOT_FOUND,
    "brak-miejsca": HTTPStatus.INSUFFICIENT_STORAGE,
    "kopiowanie-nieudane": HTTPStatus.INTERNAL_SERVER_ERROR,
    "push-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "subskrypcja-niepoprawna": HTTPStatus.BAD_REQUEST,
    "limit-subskrypcji": HTTPStatus.CONFLICT,
    "uprawnienia-dowiazanie": HTTPStatus.FORBIDDEN,
    "uprawnienia-twarde-dowiazanie": HTTPStatus.FORBIDDEN,
    "to-samo-miejsce": HTTPStatus.CONFLICT,
    "cel-w-zrodle": HTTPStatus.CONFLICT,
    "punkt-montowania": HTTPStatus.CONFLICT,
    "katalog-niebezpieczny": HTTPStatus.FORBIDDEN,
    "program-przestarzaly": HTTPStatus.BAD_GATEWAY,
    "podglad-niewazny": HTTPStatus.CONFLICT,
    "uprawnienia-rodzaj": HTTPStatus.CONFLICT,
    "brak-zmian": HTTPStatus.BAD_REQUEST,
    "brak-podgladu": HTTPStatus.CONFLICT,
    "zmiana-drzewa": HTTPStatus.CONFLICT,
    "zmiana-w-trakcie": HTTPStatus.CONFLICT,
    "acl-niedostepne": HTTPStatus.CONFLICT,
    "limit-wpisow": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "limit-czasu": HTTPStatus.GATEWAY_TIMEOUT,
    "poczta-nieskonfigurowana": HTTPStatus.SERVICE_UNAVAILABLE,
    "stalwart-niedostepny": HTTPStatus.BAD_GATEWAY,
    "stalwart-odmowa": HTTPStatus.BAD_GATEWAY,
    "stalwart-blad": HTTPStatus.BAD_GATEWAY,
    "konto-nieznane": HTTPStatus.NOT_FOUND,
    "domena-nieznana": HTTPStatus.NOT_FOUND,
    "alias-nieznany": HTTPStatus.NOT_FOUND,
    "wiadomosc-nieznana": HTTPStatus.NOT_FOUND,
    "zalacznik-nieznany": HTTPStatus.NOT_FOUND,
    "konto-chronione": HTTPStatus.CONFLICT,
    "domena-niepusta": HTTPStatus.CONFLICT,
    "cloudflare-brak-tokenu": HTTPStatus.SERVICE_UNAVAILABLE,
    "cloudflare-odmowa": HTTPStatus.BAD_GATEWAY,
    "cloudflare-blad": HTTPStatus.BAD_GATEWAY,
    "cloudflare-niedostepny": HTTPStatus.BAD_GATEWAY,
    "asystent-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "asystent-zajety": HTTPStatus.CONFLICT,
    "rozmowa-trwa": HTTPStatus.CONFLICT,
    "rozmowa-nieznana": HTTPStatus.NOT_FOUND,
    "instrukcja-niepoprawna": HTTPStatus.UNPROCESSABLE_ENTITY,
    "instrukcja-zmieniona": HTTPStatus.CONFLICT,
    "wersja-nieznana": HTTPStatus.NOT_FOUND,
    "brak-kont": HTTPStatus.SERVICE_UNAVAILABLE,
    "mowa-wylaczona": HTTPStatus.SERVICE_UNAVAILABLE,
    "mowa-zajeta": HTTPStatus.CONFLICT,
    "mowa-blad": HTTPStatus.BAD_GATEWAY,
    "zalacznik-niedozwolony": HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
    "zalacznik-za-duzy": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "zalacznik-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "serwer-wylaczony": HTTPStatus.CONFLICT,
    "terminal-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "terminal-nieznany": HTTPStatus.NOT_FOUND,
    "terminal-zamkniety": HTTPStatus.GONE,
    "terminal-zajety": HTTPStatus.CONFLICT,
    "terminal-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "dostepy-niedostepne": HTTPStatus.SERVICE_UNAVAILABLE,
    "dodawanie-wylaczone": HTTPStatus.CONFLICT,
    "kopia-tylko-odczyt": HTTPStatus.FORBIDDEN,
    "poza-punktem": HTTPStatus.FORBIDDEN,
    "polecenie-zabronione": HTTPStatus.FORBIDDEN,
    "punkt-niezamontowany": HTTPStatus.CONFLICT,
    "punkt-zajety": HTTPStatus.CONFLICT,
    "inny-punkt-zamontowany": HTTPStatus.CONFLICT,
    "punkt-uszkodzony": HTTPStatus.CONFLICT,
    "nie-ma-punktu": HTTPStatus.NOT_FOUND,
    "zrodlo-nieznane": HTTPStatus.NOT_FOUND,
    "caly-wolumin": HTTPStatus.BAD_REQUEST,
    "brak-celu": HTTPStatus.BAD_REQUEST,
    "fuse-niezgodny": HTTPStatus.BAD_GATEWAY,
    "blad-montowania": HTTPStatus.BAD_GATEWAY,
    "agent-niedostepny": HTTPStatus.BAD_GATEWAY,
    "brak-agenta": HTTPStatus.SERVICE_UNAVAILABLE,
    "odmontowanie-nieudane": HTTPStatus.INTERNAL_SERVER_ERROR,
    "konfiguracja-niedostepna": HTTPStatus.SERVICE_UNAVAILABLE,
    "narzedzie-niedostepne": HTTPStatus.SERVICE_UNAVAILABLE,
    "rewizja-niepoprawna": HTTPStatus.BAD_REQUEST,
    "rewizja-nieznana": HTTPStatus.NOT_FOUND,
    "git-blad": HTTPStatus.INTERNAL_SERVER_ERROR,
    "operacja-git-w-toku": HTTPStatus.CONFLICT,
    "galaz-odlaczona": HTTPStatus.CONFLICT,
    "robocze-zmiany": HTTPStatus.CONFLICT,
    "konflikt-cofniecia": HTTPStatus.CONFLICT,
    "cofniecie-niemozliwe": HTTPStatus.CONFLICT,
    "przywrocenie-nieudane": HTTPStatus.INTERNAL_SERVER_ERROR,
    "dowiazanie": HTTPStatus.CONFLICT,
    # Edytor plików w trybie porcjowym (pliki do 1 GiB).
    "file-critical": HTTPStatus.CONFLICT,
    "hard-links": HTTPStatus.CONFLICT,
    "not-utf8": HTTPStatus.CONFLICT,
    "session-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "session-busy": HTTPStatus.CONFLICT,
    "chunk-out-of-order": HTTPStatus.CONFLICT,
    "chunk-too-large": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "upload-incomplete": HTTPStatus.CONFLICT,
    # Strona „Chmura”: dostawcy chmury (OVH, Cloudflare, Hugging Face S3).
    "chmura-brak-danych": HTTPStatus.SERVICE_UNAVAILABLE,
    "chmura-odmowa": HTTPStatus.BAD_GATEWAY,
    "chmura-blad": HTTPStatus.BAD_GATEWAY,
    "chmura-niedostepny": HTTPStatus.BAD_GATEWAY,
    "chmura-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "chmura-nie-ma": HTTPStatus.NOT_FOUND,
}
OPERACJE_POCZTY_ODCZYTU = ("przeglad", "domena-dns", "foldery", "wiadomosci", "wiadomosc")
OPERACJE_ODCZYTU_CUDZEJ_POCZTY = frozenset({"foldery", "wiadomosci", "wiadomosc"})
OPERACJE_POCZTY_ZMIANY = ("konto-utworz", "konto-haslo", "konto-limit", "alias-dodaj", "alias-usun", "konto-wlacz", "konto-usun", "domena-dodaj", "domena-usun")
OPERACJE_CLOUDFLARE = ("regula-dodaj", "regula-usun", "adres-dodaj", "adres-usun")
WZOR_AKCJI_DZIENNIKA = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
WZOR_SERWERA_DZIENNIKA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
WZOR_LIMITU_DZIENNIKA = re.compile(r"[0-9]{1,4}")
LIMIT_SUROWEGO_DZIENNIKA = 30
POLA_CELU_POCZTY = ("id", "nazwa", "domena_id", "limit_b", "wlaczone", "konto")
POLA_CELU_CLOUDFLARE = ("strefa_id", "regula_id", "konto_id", "adres_id", "adres", "email", "cele")
NAGLOWKI_STALE = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
)
# Usługa słucha na pętli zwrotnej i w tunelu, nigdy za serwerem pośredniczącym HTTP. Za nim adres źródłowy to
# 127.0.0.1 (serwer pośredniczący), więc reguły „tylko z localhost” przepuściłyby żądanie z internetu.
NAGLOWKI_PROXY = ("X-Forwarded-For", "X-Forwarded-Host", "X-Real-IP", "Forwarded", "Via")
# Konto próbne (rola „dowody”): odczyt widoków do dowodów i zrzutów, pomiar kroków aż do okna potwierdzenia; bez wykonania
# napraw, zapisów, terminala, plików, asystenta i zarządzania. Lista dozwolonych tras — nowa trasa jest dla tej roli zamknięta, dopóki jej tu nie dopisać.
TRASY_DOWODOW = frozenset({
    ("GET", "/"), ("GET", "/api/zdrowie"), ("GET", "/api/stan"), ("GET", "/api/akcje/dziennik"), ("GET", "/api/strony/szczegoly"),
    ("GET", "/api/pakiet"), ("GET", "/api/profil"), ("GET", "/api/profil/powiadomienia"), ("GET", "/api/asystent/stan"), ("GET", "/api/activity-log"),
    ("POST", "/api/sesja/aktywnosc"), ("POST", "/api/sesja/wyloguj"), ("POST", "/api/akcje/przygotuj"), ("POST", "/api/releases/check"),
    ("POST", "/api/danaco-config/podglad"), ("POST", "/api/danaco-config/podglad-zasobu"), ("POST", "/api/danaco-config/hooki/validate"), ("POST", "/api/polaczenia/testuj"),
})
PRZEDROSTKI_DOWODOW = ("/api/danaco-config/", "/api/orders/", "/api/costs/", "/api/releases/", "/api/odwiedziny/", "/api/projects", "/api/repositories", "/api/platforms/")


def trasa_dla_dowodow(metoda: str, sciezka: str) -> bool:
    """Czy konto próbne (rola „dowody”) może wywołać trasę: lista `TRASY_DOWODOW`, pliki strony i odczyty (GET) obszarów z `PRZEDROSTKI_DOWODOW`."""
    if (metoda, sciezka) in TRASY_DOWODOW or (metoda == "GET" and sciezka in PLIKI_APLIKACJI):
        return True
    return metoda == "GET" and sciezka.startswith(PRZEDROSTKI_DOWODOW)


def _blad_json(kod: str, komunikat: str, **dodatkowe: Any) -> tuple[HTTPStatus, bytes]:
    tresc = {"ok": False, "kod": kod, "komunikat": komunikat, **dodatkowe}
    return STATUSY_BLEDOW.get(kod, HTTPStatus.INTERNAL_SERVER_ERROR), json.dumps(tresc, ensure_ascii=False).encode("utf-8")


def _liczba_ascii(tekst: str) -> bool:
    """Same cyfry 0–9; `str.isdigit` przepuszcza też cyfry Unicode (np. „²”), których `int()` nie przyjmuje."""
    return tekst.isascii() and tekst.isdigit()


def dozwolone_zrodla(adresy_strony: tuple[str, ...]) -> set[str]:
    """Źródła (nagłówek Origin) przyjmowane przez API: plik otwarty z dysku (`null`) i adresy strony."""
    zrodla = {"null"}
    for adres in adresy_strony:
        czesci = urlsplit(adres)
        zrodla.add(f"{czesci.scheme}://{czesci.netloc}")
        if czesci.hostname == "127.0.0.1":
            zrodla.add(f"{czesci.scheme}://localhost:{czesci.port}" if czesci.port else f"{czesci.scheme}://localhost")
    return zrodla


def adresy_sasiadow(ustawienia: Any) -> set[str]:
    adresy = {"127.0.0.1"}
    for sasiad in ustawienia.sasiedzi:
        for adres in sasiad.adresy:
            host = urlsplit(adres).hostname
            if host:
                adresy.add(host)
    return adresy


class Obsluga(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    timeout = LIMIT_CZASU_POLACZENIA_S
    server_version = "danaco-diagnostic"
    sys_version = ""
    # Sesja z tokenem weryfikatora tego żądania (ustawia `_odmow_weryfikatora`) i kod ostatniej odpowiedzi (do dziennika użycia tokenu).
    _weryfikator: Grant | None = None
    _kod_odpowiedzi: int | None = None
    _tresc_wstepna: bytes | None = None
    _tresc_odczytana: bool = False
    _token_niewazny: bool = False
    _powod_dziennika: str | None = None
    _uzycie_zapisane: bool = False

    def log_message(self, *_: Any) -> None:
        return

    def log_error(self, *_: Any) -> None:
        return

    @property
    def usluga(self) -> Any:
        return self.server.usluga  # type: ignore[attr-defined]

    @property
    def przez_caddy(self) -> bool:
        """Żądanie przyszło przez Caddy z internetu — bez wyjątków dla narzędzi lokalnych."""
        return bool(getattr(self.server, "przez_caddy", False))

    def zrodlo(self) -> str:
        if self.przez_caddy:
            # Caddy zastępuje X-Forwarded-For od klienta własnym wpisem z adresem połączenia.
            pierwszy = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            return pierwszy or "nieznany"
        return self.client_address[0]

    def _zrodla_strony(self) -> set[str]:
        ustawienia = self.usluga.ustawienia
        return dozwolone_zrodla(tuple(ustawienia.adresy_strony) + ((ustawienia.adres_publiczny,) if ustawienia.adres_publiczny else ()))

    # --- odpowiedzi ----------------------------------------------------------------------------

    def _naglowki_cors(self) -> list[tuple[str, str]]:
        origin = self.headers.get("Origin")
        if origin is None or origin not in self._zrodla_strony():
            return []
        return [
            ("Access-Control-Allow-Origin", origin),
            ("Vary", "Origin"),
            ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
            ("Access-Control-Allow-Headers", "Content-Type, Authorization"),
            ("Access-Control-Allow-Private-Network", "true"),
            ("Access-Control-Max-Age", "600"),
        ]

    def _filtr_weryfikatora(self, status: HTTPStatus, tresc: bytes) -> tuple[HTTPStatus, bytes]:
        """Odpowiedź JSON dla sesji weryfikatora przechodzi przez filtr pól sekretnych; gdy filtra nie da się zastosować, odpowiedzi nie ma (fail closed)."""
        try:
            return status, verifier_redaction.redact_json_bytes(tresc, urlsplit(self.path).path)
        except verifier_redaction.RedactionError:
            return _blad_json(verifier_policy.ERROR_REDACTION, "Odpowiedź nie dała się przefiltrować, więc nie została wysłana do weryfikatora.")

    def _wyslij(self, status: HTTPStatus, tresc: bytes, typ: str = "application/json; charset=utf-8", dodatkowe: list[tuple[str, str]] | None = None, cors: bool = True) -> None:
        if self._weryfikator is not None and typ.startswith("application/json"):
            status, tresc = self._filtr_weryfikatora(status, tresc)
        self._kod_odpowiedzi = int(status)
        self._zapisz_uzycie_tokenu(int(status))
        try:
            self.send_response(status)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(tresc)))
            self.send_header("Connection", "close")
            nadpisane = {nazwa.lower() for nazwa, _ in dodatkowe or []}
            for nazwa, wartosc in NAGLOWKI_STALE:
                if nazwa.lower() not in nadpisane:
                    self.send_header(nazwa, wartosc)
            for nazwa, wartosc in (self._naglowki_cors() if cors else []) + (dodatkowe or []):
                self.send_header(nazwa, wartosc)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(tresc)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return

    def _wyslij_strumien(self, plik: Any, rozmiar: int, typ: str, dodatkowe: list[tuple[str, str]] | None = None) -> None:
        """Odpowiedź 200 z treścią czytaną z otwartego pliku po 1 MiB (duże pliki bez wczytywania do pamięci); `rozmiar` trafia do Content-Length."""
        if self._weryfikator is not None:
            # Treść plików nie przechodzi przez filtr pól, więc sesja weryfikatora jej nie dostaje (lista tras ich też nie przepuszcza).
            self._blad(verifier_policy.ERROR_ROUTE_DENIED, "Token weryfikatora nie odczytuje treści plików.")
            return
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(rozmiar))
            self.send_header("Connection", "close")
            for nazwa, wartosc in list(NAGLOWKI_STALE) + self._naglowki_cors() + (dodatkowe or []):
                self.send_header(nazwa, wartosc)
            self.end_headers()
            while kawalek := plik.read(1024 * 1024):
                self.wfile.write(kawalek)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return

    def _json(self, dane: Any, status: HTTPStatus = HTTPStatus.OK, cors: bool = True) -> None:
        self._wyslij(status, json.dumps(dane, ensure_ascii=False).encode("utf-8"), cors=cors)

    def _blad(self, kod: str, komunikat: str, cors: bool = True, **dodatkowe: Any) -> None:
        status, tresc = _blad_json(kod, komunikat, **dodatkowe)
        self._wyslij(status, tresc, cors=cors)

    # --- wejście -------------------------------------------------------------------------------

    def _tresc_json(self, maks_b: int = MAKS_TRESC_B) -> dict[str, Any]:
        typ = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if typ != "application/json":
            raise BladAkcji("zle-zadanie", "Żądanie musi mieć typ application/json.")
        if self._tresc_wstepna is not None:
            # Treść POST sesji weryfikatora została już wczytana i sprawdzona (`_odmow_weryfikatora`): obsługa dostaje dokładnie tę samą.
            if len(self._tresc_wstepna) > maks_b:
                raise BladAkcji("zle-zadanie", f"Żądanie jest puste albo zbyt duże (limit {maks_b // 1024} KiB).")
            surowe = self._tresc_wstepna
        else:
            dlugosc = self.headers.get("Content-Length", "")
            if not _liczba_ascii(dlugosc) or int(dlugosc) > maks_b:
                raise BladAkcji("zle-zadanie", f"Żądanie jest puste albo zbyt duże (limit {maks_b // 1024} KiB).")
            surowe = self.rfile.read(int(dlugosc))
        try:
            dane = json.loads(surowe)
        except ValueError as blad:
            raise BladAkcji("zle-zadanie", "Treść żądania nie jest poprawnym JSON.") from blad
        if not isinstance(dane, dict):
            raise BladAkcji("zle-zadanie", "Treść żądania musi być obiektem JSON.")
        return dane

    def _sprawdz_zrodlo_post(self) -> None:
        """POST z przeglądarki wymaga dozwolonego Origin; bez Origin wolno tylko z 127.0.0.1 (curl, testy)."""
        origin = self.headers.get("Origin")
        if origin is None:
            if self.przez_caddy or self.zrodlo() != "127.0.0.1":
                raise BladAkcji("zrodlo-niedozwolone", "To żądanie nie pochodzi ze strony diagnostyki.")
        elif origin not in self._zrodla_strony() or (self.przez_caddy and origin == "null"):
            # „null” wysyła plik otwarty z dysku, ale też obca strona w ramce z sandbox — przez Caddy go nie przyjmujemy.
            raise BladAkcji("zrodlo-niedozwolone", "To żądanie pochodzi z niedozwolonej strony.")

    # --- sesja logowania ------------------------------------------------------------------------

    def _klucz_sesji(self) -> str | None:
        naglowek = self.headers.get("Authorization") or ""
        rodzaj, _, klucz = naglowek.partition(" ")
        return klucz.strip() if rodzaj == "Bearer" and klucz.strip() else None

    def _zalogowany(self, aktywnosc: bool) -> bool:
        """True przy ważnej sesji; False tylko dla narzędzi lokalnych (127.0.0.1 bez Origin i bez sesji).
        Każde inne żądanie bez ważnej sesji kończy się odmową `sesja-wygasla`.
        Sesja z tokenem weryfikatora (sprawdzona w `_odmow_weryfikatora`: adres, metoda, trasa) jest ważna w tym żądaniu; nic nie przedłuża."""
        if self._weryfikator is not None:
            return True
        klucz = self._klucz_sesji()
        if not self.przez_caddy and klucz is None and self.headers.get("Origin") is None and self.zrodlo() == "127.0.0.1":
            return False
        if not self.usluga.ustawienia.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Logowanie i podgląd stanu działają przez serwer {self.usluga.ustawienia.serwer_akcji}.")
        self.usluga.uwierzytelnianie.sprawdz_sesje(klucz, self.zrodlo(), aktywnosc)
        return True

    def _wymagaj_sesji(self, aktywnosc: bool) -> None:
        """Ważna sesja bez wyjątku dla narzędzi lokalnych: profil, serwery i pliki zmieniają tylko zalogowani
        (inaczej każdy proces na tym serwerze mógłby np. wysłać klucz serwerów pod obcy adres przez „Dodaj serwer”)."""
        if not self._zalogowany(aktywnosc):
            raise BladAkcji("sesja-wygasla", "Zaloguj się na stronie diagnostyki.")

    # --- trasy ---------------------------------------------------------------------------------

    def _zdrowie(self) -> None:
        mozliwe, powod = self.usluga.akcje_dostepne()
        self._json({
            "ok": True, "serwer": self.usluga.ustawienia.serwer, "wersja_programu": wersja_programu(),
            "wersja_kontraktu": WERSJA_KONTRAKTU, "akcje_mozliwe": mozliwe, "akcje_powod": powod,
        })

    def _stan(self, lokalny: bool) -> None:
        if lokalny:
            if self.przez_caddy or self.headers.get("Origin") is not None or self.zrodlo() not in adresy_sasiadow(self.usluga.ustawienia):
                raise BladAkcji("zrodlo-niedozwolone", "Stan tego serwera odczytuje tylko drugi serwer.")
        else:
            self._zalogowany(aktywnosc=False)
        tresc = self.usluga.stan_lokalny_json() if lokalny else self.usluga.stan_zbiorczy_json()
        if tresc is None:
            self._blad("stan-niegotowy", "Usługa dopiero zbiera pierwszy stan. Spróbuj za kilka sekund.")
            return
        self._wyslij(HTTPStatus.OK, tresc)

    def _id_celu_stron(self) -> str:
        id_celu = (parse_qs(urlsplit(self.path).query).get("cel") or [""])[0]
        if not id_celu or len(id_celu) > MAKS_DLUGOSC_ID_CELU:
            raise BladAkcji("zle-zadanie", "Brakuje identyfikatora strony albo usługi.")
        return id_celu

    def _strony_szczegoly(self) -> None:
        self._zalogowany(aktywnosc=False)
        id_celu = self._id_celu_stron()
        szczegoly = {self.usluga.ustawienia.serwer: self.usluga.monitor_stron.szczegoly(id_celu)}
        szczegoly.update(self.usluga.sasiedzi.szczegoly_stron(id_celu))
        self._json({"ok": True, "szczegoly": szczegoly})

    def _strony_szczegoly_lokalne(self) -> None:
        if self.przez_caddy or self.headers.get("Origin") is not None or self.zrodlo() not in adresy_sasiadow(self.usluga.ustawienia):
            raise BladAkcji("zrodlo-niedozwolone", "Szczegóły stron tego serwera odczytuje tylko drugi serwer.")
        self._json({"ok": True, "serwer": self.usluga.ustawienia.serwer, "szczegoly": self.usluga.monitor_stron.szczegoly(self._id_celu_stron())}, cors=False)

    def _strona(self) -> None:
        tresc = self.usluga.strona_html()
        if tresc is None:
            self._blad("stan-niegotowy", "Strona nie jest jeszcze gotowa. Spróbuj za kilka sekund.")
            return
        self._wyslij(HTTPStatus.OK, tresc, "text/html; charset=utf-8", [("Content-Security-Policy", "frame-ancestors 'none'")], cors=False)

    def _plik_aplikacji(self, sciezka: str) -> None:
        """Manifest, service worker i ikony: jawne pliki aplikacji instalowanej, bez sesji."""
        try:
            wpis = self.usluga.aplikacja.odczytaj(sciezka)
        except OSError as blad:
            dziennik.blad_zrodla("aplikacja", blad)
            self._blad("stan-niegotowy", "Plik aplikacji nie jest dostępny. Spróbuj za kilka sekund.", cors=False)
            return
        tresc, typ = wpis
        self._wyslij(HTTPStatus.OK, tresc, typ, cors=False)

    def _edytor_licencje(self) -> None:
        self._pakiet_strony(self.usluga.aplikacja.edytor, "edytor", "Edytor", licencje=True)

    def _edytor(self) -> None:
        self._pakiet_strony(self.usluga.aplikacja.edytor, "edytor", "Edytor")

    def _terminal_licencje(self) -> None:
        self._pakiet_strony(self.usluga.aplikacja.terminal, "terminal", "Terminal", licencje=True)

    def _terminal_pakiet(self) -> None:
        self._pakiet_strony(self.usluga.aplikacja.terminal, "terminal", "Terminal")

    def _pakiet_strony(self, odczyt: Callable[[bool], tuple[bytes, str]], nazwa: str, tytul: str, licencje: bool = False) -> None:
        """Pakiet skryptu strony (edytor kodu, terminal): jawny; polityka treści strony zna jego skrót, więc przeglądarka zawsze pyta
        o ETag (no-cache), a nieaktualnej kopii nie użyje."""
        try:
            tresc, skrot = odczyt(licencje)
        except OSError as blad:
            dziennik.blad_zrodla(nazwa, blad)
            self._blad("stan-niegotowy", f"{tytul} nie jest dostępny. Spróbuj za kilka sekund.")
            return
        typ = TYP_LICENCJI_EDYTORA if licencje else TYP_EDYTORA
        etag = f'"{skrot[:32]}"'
        naglowki = [("Cache-Control", "no-cache"), ("ETag", etag)]
        if self.headers.get("If-None-Match") == etag:
            self._wyslij(HTTPStatus.NOT_MODIFIED, b"", typ, naglowki)
            return
        self._wyslij(HTTPStatus.OK, tresc, typ, naglowki)

    def _dziennik_akcji(self) -> None:
        """Historia napraw z filtrami z adresu: `akcja`, `serwer`, `wynik` (`ok`, `nieudane`, `czesciowo`) i `limit`.

        `wszystkie=1` daje dawny widok dla agentów: surowe wpisy dziennika akcji od najnowszego (także logowania i przygotowania),
        bez łączenia serii, `limit` domyślnie 30; filtry historii napraw nie łączą się z tym widokiem."""
        self._zalogowany(aktywnosc=False)
        zapytanie = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        akcja, serwer, wynik, limit = zapytanie.get("akcja") or None, zapytanie.get("serwer") or None, zapytanie.get("wynik") or None, zapytanie.get("limit")
        wszystkie = zapytanie.get("wszystkie")
        z_kolejki = zapytanie.get("kolejka")
        if (akcja is not None and not WZOR_AKCJI_DZIENNIKA.fullmatch(akcja)) or (serwer is not None and not WZOR_SERWERA_DZIENNIKA.fullmatch(serwer)) \
                or (wynik is not None and wynik not in historia_napraw.WYNIKI) or (wszystkie not in (None, "0", "1")) or (z_kolejki not in (None, "0", "1")) \
                or (wszystkie == "1" and (akcja or serwer or wynik or z_kolejki)) \
                or (limit is not None and not (WZOR_LIMITU_DZIENNIKA.fullmatch(limit) and 1 <= int(limit) <= historia_napraw.MAKS_LIMIT)):
            raise BladAkcji("dane-niepoprawne", "Niepoprawny filtr historii napraw.")
        if wszystkie == "1":
            self._json({"ok": True, "wpisy": dziennik.ostatnie_akcje(int(limit or LIMIT_SUROWEGO_DZIENNIKA))})
            return
        akcje = dziennik.ostatnie_akcje(historia_napraw.MAKS_PRZEGLADANYCH_WPISOW)
        pozycje = self.usluga.pozycje_kolejki() if any(isinstance(w.get("kolejka"), str) for w in akcje) else None
        self._json({"ok": True, **historia_napraw.historia(akcje, akcja=akcja, serwer=serwer, wynik=wynik, limit=int(limit or historia_napraw.DOMYSLNY_LIMIT),
                                                            niepelna=len(akcje) >= historia_napraw.MAKS_PRZEGLADANYCH_WPISOW,
                                                            z_kolejki=None if z_kolejki is None else z_kolejki == "1", pozycje=pozycje)})

    def _activity_log(self) -> None:
        """Historia czynności obu serwerów (naprawy, pliki, kosz, Danaco Config, drukarka, polecenia podpisane, logowania, wydania) w jednym formacie, z filtrami
        (`serwer`, `rodzaj`, `wynik`, `osoba`, `od`, `do`, `q`), sortowaniem (`sortuj`, `kierunek`) i stronicowaniem (`strona`, `na_stronie`); `eksport=1` daje do 5000 wpisów.
        Sam odczyt, więc nie przedłuża sesji."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        self._json({"ok": True, **activity_log.zbierz(self.usluga.ustawienia, self.usluga.odczyty, parametry)})

    def _zadanie_akcji(self, zdarzenie: str, maks_b: int = MAKS_TRESC_B) -> dict[str, Any]:
        """Treść żądania akcji ze strony; odmowa już tutaj (obce źródło, zły format) też trafia do dziennika akcji."""
        try:
            self._sprawdz_zrodlo_post()
            return self._tresc_json(maks_b)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", zdarzenie=zdarzenie, zrodlo=self.zrodlo(), wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise

    def _przygotuj(self) -> None:
        zadanie = self._zadanie_akcji("przygotuj")
        self._zalogowany(aktywnosc=True)
        self._json(self.usluga.akcje.przygotuj(zadanie, self.zrodlo()))

    def _wykonaj(self) -> None:
        zadanie = self._zadanie_akcji("wykonanie")
        zalogowany = self._zalogowany(aktywnosc=True)
        # Opis sesji trafia do zatwierdzenia naprawy z kolejki („kto zatwierdził”); bez sesji (hasło w żądaniu) pozycja dostaje opis hasła.
        opis_sesji = self.usluga.uwierzytelnianie.opis_sesji(self._klucz_sesji()) if zalogowany else ""
        self._json(self.usluga.akcje.wykonaj(zadanie, self.zrodlo(), zalogowany=zalogowany, zatwierdzil=opis_sesji))

    def _zaloguj(self) -> None:
        self._json(self.usluga.logowanie.zaloguj(self._zadanie_akcji("logowanie"), self.zrodlo(), self.headers.get("Origin")))

    def _zaloguj_kluczem(self) -> None:
        self._json(self.usluga.logowanie.zaloguj_kluczem(self._zadanie_akcji("logowanie"), self.zrodlo(), self.headers.get("Origin")))

    def _wyslij_kod(self) -> None:
        self._json(self.usluga.logowanie.wyslij_kod(self._zadanie_akcji("kod-email"), self.zrodlo()))

    def _zaloguj_kodem(self) -> None:
        self._json(self.usluga.logowanie.zaloguj_kodem(self._zadanie_akcji("logowanie"), self.zrodlo()))

    def _opcje_urzadzenia(self) -> None:
        self._zadanie_akcji("urzadzenie")
        self._wymagaj_sesji(aktywnosc=True)
        self._json(self.usluga.logowanie.opcje_urzadzenia(self._klucz_sesji(), self.zrodlo(), self.headers.get("Origin")))

    def _profil_zalogowany(self, zdarzenie: str) -> dict[str, Any]:
        zadanie = self._zadanie_akcji(zdarzenie)
        self._wymagaj_sesji(aktywnosc=True)
        return zadanie

    def _profil(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json(self.usluga.logowanie.widok_profilu(self._klucz_sesji(), self.zrodlo(), self.headers.get("Origin")))

    def _powiadomienia(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json(self.usluga.push.widok())

    def _dodaj_subskrypcje(self) -> None:
        zadanie = self._profil_zalogowany("powiadomienia")
        self._json(self.usluga.push.zapisz_subskrypcje(zadanie, self.zrodlo()))

    def _usun_subskrypcje(self) -> None:
        zadanie = self._profil_zalogowany("powiadomienia")
        self._json(self.usluga.push.usun(zadanie, self.zrodlo()))

    def _proba_powiadomienia(self) -> None:
        self._profil_zalogowany("powiadomienia")
        self._json(self.usluga.push.proba(self.zrodlo()))

    def _dodawanie_serwera(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, "dodawanie": self.usluga.dodawanie.stan()})

    def _dodaj_serwer(self) -> None:
        zadanie = self._profil_zalogowany("dodanie-serwera")
        self._json({"ok": True, "dodawanie": self.usluga.dodawanie.rozpocznij(zadanie, self.zrodlo())})

    def _usun_serwer(self) -> None:
        zadanie = self._profil_zalogowany("usuniecie-serwera")
        self.usluga.dodawanie.usun(zadanie, self.zrodlo())
        self._json({"ok": True})

    # --- zadania zaplanowane -----------------------------------------------------------------------

    def _zadania_szczegoly(self) -> None:
        """Historia przebiegów i dziennik zadania na wskazanym serwerze; sam odczyt, więc nie przedłuża sesji."""
        zadanie = self._zadanie_akcji("zadania")
        self._wymagaj_sesji(aktywnosc=False)
        serwer, timer = zadanie.get("serwer"), zadanie.get("zadanie")
        if not isinstance(serwer, str) or not isinstance(timer, str):
            raise BladAkcji("zle-zadanie", "Żądanie musi zawierać serwer i zadanie.")
        self._json({"ok": True, **self.usluga.zadania_serwerow.szczegoly(serwer, timer)})

    # --- zarządzanie serwerem: odczyty na żądanie --------------------------------------------------

    def _zarzadzanie_odczyt(self) -> None:
        """Konta, zapora, dziennik systemowy, dziennik kontenera, witryny i dyski: odczyt wymaga sesji, ale jej nie przedłuża."""
        zadanie = self._zadanie_akcji("zarzadzanie")
        self._wymagaj_sesji(aktywnosc=False)
        serwer, odczyt, parametry = zadanie.get("serwer"), zadanie.get("odczyt"), zadanie.get("parametry")
        wynik = self.usluga.odczyty.odczytaj(serwer, odczyt, parametry)
        if odczyt == "pomiar-start":
            dziennik.akcja("info", akcja="pomiar-katalogu", serwer=serwer, cel={"sciezka": wynik.get("sciezka")}, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        self._json({"ok": True, **wynik})

    # --- eksplorator plików ------------------------------------------------------------------------

    def _pliki_zalogowany(self, zdarzenie: str, maks_b: int = MAKS_TRESC_B) -> tuple[dict[str, Any], str]:
        """Treść żądania eksploratora i serwer docelowy; wymaga sesji (bez wyjątku dla narzędzi lokalnych)."""
        zadanie = self._zadanie_akcji(zdarzenie, maks_b)
        self._wymagaj_sesji(aktywnosc=True)
        serwer = zadanie.get("serwer")
        if not isinstance(serwer, str):
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        return zadanie, serwer

    def _pliki_zmiana(self, operacja: str, parametry: dict[str, Any], serwer: str, wejscie: bytes | None = None,
                      czas_s: float = LIMIT_OPERACJI_S) -> dict[str, Any]:
        """Operacja zmieniająca pliki: wynik albo odmowa trafia do dziennika akcji. Konflikt nazwy (`status: konflikt`) niczego nie
        zmienia, więc nie jest zapisywany; miejsce po zmianie (`cel` w wyniku) trafia do dziennika jako `do`."""
        cel = {k: v for k, v in parametry.items() if k in ("sciezka", "katalog", "nazwa", "nowa", "trwale", "konflikt")}
        if isinstance(parametry.get("nazwy"), list):
            cel["nazwy"] = parametry["nazwy"][:MAKS_NAZW_W_DZIENNIKU]
            cel["liczba"] = len(parametry["nazwy"])
        try:
            wynik = self.usluga.pliki.json(serwer, operacja, parametry, wejscie, czas_s=czas_s)
        except BladAkcji as blad:
            # Usunięcie poza koszem bez `trwale` to pytanie, a nie odmowa: strona pokazuje ostrzeżenie z przyciskiem „Usuń trwale”
            # i dopiero to usunięcie trafia do dziennika, więc pytanie nie zapisuje się jako błąd.
            if not (operacja == "usun" and blad.kod == "bez-kosza" and not parametry.get("trwale")):
                dziennik.akcja("ostrzezenie", akcja="pliki-" + operacja, serwer=serwer, cel=cel, zrodlo=self.zrodlo(),
                               wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        if wynik.get("status") == "konflikt":
            return wynik
        if isinstance(wynik.get("cel"), str):
            cel["do"] = wynik["cel"]
        if isinstance(wynik.get("punkt"), dict):
            cel["punkt"] = {k: wynik["punkt"].get(k) for k in ("id", "utworzono")}
        dziennik.akcja("info", akcja="pliki-" + operacja, serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        if operacja == "usun" and not parametry.get("trwale"):
            self.usluga.po_zmianie_kosza(serwer, czekaj=False)
        return wynik

    def _pliki_lista(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "lista", {"sciezka": zadanie.get("sciezka")})})

    def _pliki_tekst(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "tekst", {"sciezka": zadanie.get("sciezka")})})

    def _pliki_zapisz(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki", MAKS_TRESC_ZAPISU_B)
        tresc = zadanie.get("tresc")
        if not isinstance(tresc, str):
            raise BladAkcji("dane-niepoprawne", "Brak treści pliku.")
        # Pliki chronione hasłem (np. /etc, settings.json) zapisuje tylko edytor plików z potwierdzeniem: serwer docelowy odrzuca je tu kodem `haslo-wymagane`.
        parametry = {"sciezka": zadanie.get("sciezka"), "zmieniono_ns": zadanie.get("zmieniono_ns"), "chronione": list(self.usluga.ustawienia.edytor_plikow.chronione)}
        self._json({"ok": True, **self._pliki_zmiana("zapisz", parametry, serwer, tresc.encode("utf-8"))})

    # --- edytor plików: stan, podgląd zapisu, zapis z potwierdzeniem, formatowanie -----------------------------

    def _edytor_zadanie(self, maks_b: int, aktywnosc: bool = True) -> tuple[dict[str, Any], str]:
        zadanie = self._zadanie_akcji("edytor-plikow", maks_b)
        self._wymagaj_sesji(aktywnosc=aktywnosc)
        serwer = zadanie.get("serwer")
        if not isinstance(serwer, str):
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        return zadanie, serwer

    def _edytor_stan(self) -> None:
        """Sprawdzenie pliku na dysku w trakcie edycji (co kilkanaście sekund): sam odczyt, więc nie przedłuża sesji."""
        zadanie, serwer = self._edytor_zadanie(MAKS_TRESC_B, aktywnosc=False)
        self._json({"ok": True, **self.usluga.edytor_plikow.stan(serwer, zadanie)})

    def _edytor_przygotuj(self) -> None:
        zadanie, serwer = self._edytor_zadanie(MAKS_TRESC_ZAPISU_B)
        self._json({"ok": True, **self.usluga.edytor_plikow.przygotuj(serwer, zadanie, self.zrodlo())})

    def _edytor_zapisz(self) -> None:
        zadanie, serwer = self._edytor_zadanie(MAKS_TRESC_ZAPISU_B)
        wynik = self.usluga.edytor_plikow.zapisz(serwer, zadanie, self.zrodlo())
        if isinstance(wynik.get("kopia"), dict):
            self.usluga.po_zmianie_kosza(serwer, czekaj=False)
        self._json({"ok": True, **wynik})

    # --- edytor plików w trybie porcjowym: odczyt fragmentów, szukanie i sesja zapisu z porcjami (pliki do 1 GiB) ---------------

    def _porcjowy_zadanie(self, serwer_wymagany: bool = True) -> tuple[dict[str, Any], str]:
        zadanie = self._zadanie_akcji("edytor-plikow-porcjowy", MAKS_TRESC_PORCJOWEGO_B)
        self._wymagaj_sesji(aktywnosc=True)
        serwer = zadanie.get("serwer")
        if not isinstance(serwer, str) and serwer_wymagany:
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        return zadanie, serwer if isinstance(serwer, str) else ""

    def _porcjowy_odczyt(self, operacja: str) -> None:
        zadanie, serwer = self._porcjowy_zadanie()
        usluga = self.usluga.edytor_porcjowy
        self._json({"ok": True, **{"open": usluga.open, "read": usluga.read, "search": usluga.search, "line": usluga.line}[operacja](serwer, zadanie)})

    def _porcjowy_zacznij(self) -> None:
        zadanie, serwer = self._porcjowy_zadanie()
        self._json({"ok": True, **self.usluga.edytor_porcjowy.begin(serwer, zadanie, self.zrodlo())})

    def _porcjowy_porcja(self) -> None:
        """Porcja nowej treści łaty jako surowe bajty (`application/octet-stream`); sesja zapisu, numer porcji i numer łaty są w adresie. Sesja jest
        sprawdzana przed odczytem treści, żeby niezalogowany nie kazał czytać 8 MiB."""
        self._sprawdz_zrodlo_post()
        self._wymagaj_sesji(aktywnosc=True)
        zapytanie = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        sesja, numer, lata = zapytanie.get("sesja", ""), zapytanie.get("numer", ""), zapytanie.get("lata", "")
        if not WZOR_SESJI_EDYTORA.match(sesja) or not _liczba_ascii(numer) or not _liczba_ascii(lata) or len(numer) > 9 or len(lata) > 4:
            raise BladAkcji("zle-zadanie", "Adres porcji musi zawierać sesję, numer porcji i numer zmiany.")
        typ = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        dlugosc = self.headers.get("Content-Length", "")
        if typ != "application/octet-stream":
            raise BladAkcji("zle-zadanie", "Porcja musi mieć typ application/octet-stream.")
        if not _liczba_ascii(dlugosc) or int(dlugosc) == 0:
            raise BladAkcji("zle-zadanie", "Porcja jest pusta.")
        if int(dlugosc) > MAKS_PORCJA_EDYTORA_B:
            raise BladAkcji("za-duzy", f"Porcja jest za duża (limit {MAKS_PORCJA_EDYTORA_B // (1024 * 1024)} MiB).")
        dane = self.rfile.read(int(dlugosc))
        if len(dane) != int(dlugosc):
            raise BladAkcji("przerwane", "Przesyłanie porcji zostało przerwane.")
        self._json({"ok": True, **self.usluga.edytor_porcjowy.chunk(sesja, int(numer), int(lata), dane, self.zrodlo())})

    def _porcjowy_przygotuj(self) -> None:
        zadanie, _ = self._porcjowy_zadanie(serwer_wymagany=False)
        self._json({"ok": True, **self.usluga.edytor_porcjowy.prepare(zadanie.get("sesja"), self.zrodlo())})

    def _porcjowy_zapisz(self) -> None:
        zadanie, serwer = self._porcjowy_zadanie()
        wynik = self.usluga.edytor_porcjowy.save(serwer, zadanie, self.zrodlo())
        if isinstance(wynik.get("kopia"), dict):
            self.usluga.po_zmianie_kosza(serwer, czekaj=False)
        self._json({"ok": True, **wynik})

    def _porcjowy_anuluj(self) -> None:
        zadanie, _ = self._porcjowy_zadanie(serwer_wymagany=False)
        self._json({"ok": True, **self.usluga.edytor_porcjowy.cancel(zadanie.get("sesja"), self.zrodlo())})

    # --- repozytorium plików (katalogi wspólne z ustawień) ----------------------------------------------------

    def _wspolne_zadanie(self, aktywnosc: bool) -> dict[str, Any]:
        zadanie = self._zadanie_akcji("pliki-wspolne")
        self._wymagaj_sesji(aktywnosc=aktywnosc)
        return zadanie

    def _wspolne_przeglad(self) -> None:
        """Stan katalogów repozytorium plików i ulubione: sam odczyt, więc nie przedłuża sesji."""
        self._wspolne_zadanie(aktywnosc=False)
        self._json({"ok": True, **self.usluga.pliki_wspolne.przeglad()})

    def _wspolne_szukaj(self) -> None:
        self._json({"ok": True, **self.usluga.pliki_wspolne.wyszukaj(self._wspolne_zadanie(aktywnosc=False))})

    def _wspolne_ulubiony(self) -> None:
        self._json({"ok": True, **self.usluga.pliki_wspolne.ustaw_ulubiony(self._wspolne_zadanie(aktywnosc=True))})

    def _edytor_formatuj(self) -> None:
        zadanie, _ = self._edytor_zadanie(MAKS_TRESC_ZAPISU_B, aktywnosc=False)
        self._json({"ok": True, **self.usluga.edytor_plikow.formatuj(zadanie)})

    def _pliki_sprawdz(self) -> None:
        """Kontrola składni treści przed zapisem w edytorze plików (JSON, YAML, TOML, Python, bash, sh): sama analiza tekstu, bez zapisu i bez
        wykonania, więc liczy się tu, także dla pliku drugiego serwera (wynik zależy tylko od nazwy i treści)."""
        zadanie, _ = self._pliki_zalogowany("pliki", MAKS_TRESC_ZAPISU_B)
        tresc, sciezka = zadanie.get("tresc"), zadanie.get("sciezka")
        if not isinstance(tresc, str) or not isinstance(sciezka, str):
            raise BladAkcji("dane-niepoprawne", "Brak ścieżki albo treści pliku.")
        self._json({"ok": True, "kontrola": kontrola_skladni.sprawdz(sciezka, tresc.encode("utf-8"))})

    def _pliki_katalog(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        self._json({"ok": True, **self._pliki_zmiana("katalog", {"sciezka": zadanie.get("sciezka")}, serwer)})

    def _pliki_nazwa(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        self._json({"ok": True, **self._pliki_zmiana("nazwa", {"sciezka": zadanie.get("sciezka"), "nowa": zadanie.get("nowa")}, serwer)})

    def _pliki_usun(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {"sciezka": zadanie.get("sciezka"), **({"trwale": True} if zadanie.get("trwale") is True else {})}
        self._json({"ok": True, **self._pliki_zmiana("usun", parametry, serwer)})

    def _pliki_wpis(self, operacja: str, czas_s: float, zmiana: bool = False) -> None:
        """Właściwości wpisu i operacje na nim: `sciezka` oraz (dla przeniesienia, kopiowania i pakowania) `katalog`, `nazwa`, `konflikt`;
        pakowanie przyjmuje też `nazwy` (kilka wpisów katalogu `sciezka` w jednym archiwum)."""
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in ("sciezka", "katalog", "nazwa", "konflikt", *(("nazwy",) if operacja == "spakuj" else ())) if k in zadanie}
        if zmiana:
            self._json({"ok": True, **self._pliki_zmiana(operacja, parametry, serwer, czas_s=czas_s)})
        else:
            self._json({"ok": True, **self.usluga.pliki.json(serwer, operacja, {"sciezka": zadanie.get("sciezka")}, czas_s=czas_s)})

    # --- restore points Veeam -----------------------------------------------------------------

    def _punkt_odczyt(self, operacja: str) -> None:
        zadanie, serwer = self._pliki_zalogowany("kopie")
        parametry = {k: zadanie[k] for k in ("sciezka", "katalog", "nazwa", "cel") if k in zadanie}
        self._json({"ok": True, **self.usluga.pliki.json(serwer, operacja, parametry, czas_s=LIMIT_ODCZYTU_PUNKTU_S)})

    def _punkt_zmiana(self, operacja: str, czas_s: float) -> None:
        """Montowanie i odmontowanie punktu kopii: wynik albo odmowa trafia do dziennika akcji."""
        zadanie, serwer = self._pliki_zalogowany("kopie")
        parametry = {k: zadanie[k] for k in ("id",) if k in zadanie}
        akcja = "kopie-" + operacja
        try:
            wynik = self.usluga.pliki.json(serwer, operacja, parametry, czas_s=czas_s)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja=akcja, serwer=serwer, cel={"punkt": parametry.get("id")}, zrodlo=self.zrodlo(), wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        punkt = wynik.get("zamontowany") or {}
        dziennik.akcja("info", akcja=akcja, serwer=serwer, cel={"punkt": parametry.get("id") or wynik.get("punkt"), "utworzono": punkt.get("utworzono") or wynik.get("utworzono"),
                                                                  "czas_s": wynik.get("czas_montowania_s")}, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        self._json({"ok": True, **wynik})

    # --- strona Przywracanie: źródła kopii, punkty, przeglądanie, wyszukiwanie, plan i historia ----------------------

    def _przywracanie_odczyt(self, operacja: str) -> None:
        """Odczyt na serwerze docelowym (operacje `kopie-*`, jako root); nic nie zmienia, więc nie trafia do dziennika akcji. Przywracanie idzie akcją `przywroc-z-kopii`."""
        zadanie, serwer = self._pliki_zalogowany("kopie", MAKS_TRESC_PRZYWRACANIA_B)
        parametry = {k: zadanie[k] for k in POLA_PRZYWRACANIA[operacja] if k in zadanie}
        self._json({"ok": True, **self.usluga.pliki.json(serwer, operacja, parametry, czas_s=LIMITY_PRZYWRACANIA_S.get(operacja, LIMIT_ODCZYTU_PUNKTU_S))})

    def _przywracanie_historia(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("kopie")
        self._json({"ok": True, "wpisy": backup_restore.history_entries(dziennik.ostatnie_akcje(backup_restore.MAX_HISTORY_SCAN), serwer)})

    def _punkt_przywroc(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("kopie")
        parametry = {k: zadanie[k] for k in ("sciezka", "katalog", "nazwa", "konflikt") if k in zadanie}
        self._json({"ok": True, **self._pliki_zmiana("punkt-przywroc", parametry, serwer, czas_s=LIMIT_KOPIOWANIA_PLIKOW_S)})

    def _pliki_historia(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        sciezka = zadanie.get("sciezka")
        if not isinstance(sciezka, str) or not sciezka.startswith("/"):
            raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka.")
        akcje = dziennik.ostatnie_akcje(historia_sciezki.MAKS_PRZEGLADANYCH_WPISOW)
        self._json({"ok": True, "wpisy": historia_sciezki.wpisy_dla_sciezki(akcje, serwer, sciezka)})

    # --- repozytorium konfiguracji serwera (/<serwer>/danaco-config): podgląd, historia, różnice, zapis, cofnięcie, wdrożenie -----

    def _konfiguracja_odczyt(self, operacja: str) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in POLA_ODCZYTU_KONFIGURACJI[operacja] if k in zadanie}
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "konfig-" + operacja, parametry, czas_s=LIMIT_KONFIGURACJI_S)})

    def _konfiguracja_sprawdz(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki", MAKS_TRESC_ZAPISU_B)
        tresc = zadanie.get("tresc")
        if not isinstance(tresc, str):
            raise BladAkcji("dane-niepoprawne", "Brak treści pliku.")
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "konfig-sprawdz", {"sciezka": zadanie.get("sciezka")}, tresc.encode("utf-8"), czas_s=LIMIT_KONFIGURACJI_S)})

    def _konfiguracja_czas(self, zadanie: dict[str, Any], wdrozenie: bool = False) -> float:
        czas = LIMIT_KONFIGURACJI_S
        if zadanie.get("testy"):
            czas += wdrozenie_konfiguracji.LIMIT_TESTOW_S + LIMIT_DODATKOWY_KONFIGURACJI_S
        if zadanie.get("wdroz") is True or wdrozenie:
            czas += wdrozenie_konfiguracji.LIMIT_WDROZENIA_S + LIMIT_DODATKOWY_KONFIGURACJI_S
        return czas

    def _konfiguracja_zmiana(self, operacja: str, rodzaj: str, cel: dict[str, Any], parametry: dict[str, Any], serwer: str, czas_s: float,
                             wejscie: bytes | None = None) -> dict[str, Any]:
        """Zmiana w repozytorium konfiguracji: wynik albo odmowa trafia do dziennika akcji jako zapis pliku (`rodzaj` w celu: zapis,
        cofniecie, wdrozenie). Wynik wymagający decyzji (`wymaga-potwierdzenia`) niczego nie zmienia, więc nie jest zapisywany."""
        cel = {**cel, "repozytorium": "danaco-config", "rodzaj": rodzaj}
        try:
            wynik = self.usluga.pliki.json(serwer, "konfig-" + operacja, parametry, wejscie, czas_s=czas_s)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        status = wynik.get("status")
        if status == "wymaga-potwierdzenia":
            return wynik
        wdrozenie = [{"katalog": w.get("katalog"), "kod": w.get("kod"), "ok": w.get("ok")} for w in wynik.get("wdrozenie") or [] if isinstance(w, dict)]
        if operacja == "wdroz":
            wdrozenie = [{"katalog": wynik.get("katalog"), "kod": wynik.get("kod"), "ok": wynik.get("ok")}]
            cel["tryb"] = wynik.get("tryb")
        for pole in ("rewizja", "cofnieta"):
            if isinstance(wynik.get(pole), str):
                cel[pole] = wynik[pole]
        if isinstance(wynik.get("sciezka_bezwzgledna"), str):
            cel["sciezka"] = wynik["sciezka_bezwzgledna"]
        if wdrozenie:
            cel["wdrozenie"] = wdrozenie
        if operacja == "testy" and isinstance(wynik.get("nazwy"), list):
            cel["testy"] = wynik["nazwy"][:MAKS_NAZW_W_DZIENNIKU]
        udane = wynik.get("zapisano") is True or (operacja in ("wdroz", "testy") and wynik.get("ok") is True)
        if operacja == "usun":
            cel["w_koszu"] = wynik.get("w_koszu") is True
        if udane and all(w.get("ok") is not False for w in wdrozenie):
            dziennik.akcja("info", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        else:
            powod = status if isinstance(status, str) and status != "zapisano" else "testy-nieudane" if operacja == "testy" else "wdrozenie-nieudane"
            dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="blad:" + powod, zdarzenie="wykonanie")
        return wynik

    def _konfiguracja_zapisz(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki", MAKS_TRESC_ZAPISU_B)
        tresc = zadanie.get("tresc")
        if not isinstance(tresc, str):
            raise BladAkcji("dane-niepoprawne", "Brak treści pliku.")
        parametry = {k: zadanie[k] for k in POLA_ZAPISU_KONFIGURACJI if k in zadanie}
        cel = {"sciezka": parametry.get("sciezka"), "komunikat": str(parametry.get("komunikat"))[:200]}
        self._json({"ok": True, **self._konfiguracja_zmiana("zapisz", "zapis", cel, parametry, serwer, self._konfiguracja_czas(zadanie), tresc.encode("utf-8"))})

    def _konfiguracja_usun(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in POLA_USUNIECIA_KONFIGURACJI if k in zadanie}
        cel = {"sciezka": parametry.get("sciezka"), "komunikat": str(parametry.get("komunikat"))[:200]}
        self._json({"ok": True, **self._konfiguracja_zmiana("usun", "usuniecie", cel, parametry, serwer, LIMIT_KONFIGURACJI_S)})

    def _konfiguracja_cofnij(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in POLA_COFNIECIA_KONFIGURACJI if k in zadanie}
        cel = {"cofnieta": parametry.get("rewizja")}
        self._json({"ok": True, **self._konfiguracja_zmiana("cofnij", "cofniecie", cel, parametry, serwer, self._konfiguracja_czas(zadanie))})

    def _konfiguracja_wdroz(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in POLA_WDROZENIA_KONFIGURACJI if k in zadanie}
        if parametry.get("tryb") == "sprawdz":
            self._json({"ok": True, **self.usluga.pliki.json(serwer, "konfig-wdroz", parametry, czas_s=self._konfiguracja_czas(zadanie, True))})
            return
        self._json({"ok": True, **self._konfiguracja_zmiana("wdroz", "wdrozenie", {"sciezka": parametry.get("katalog")}, parametry, serwer, self._konfiguracja_czas(zadanie, True))})

    def _konfiguracja_testy(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {"katalog": zadanie.get("katalog"), **({"nazwy": zadanie["nazwy"]} if "nazwy" in zadanie else {})}
        czas = wdrozenie_konfiguracji.LIMIT_TESTOW_S + LIMIT_KONFIGURACJI_S
        self._json({"ok": True, **self._konfiguracja_zmiana("testy", "testy", {"sciezka": parametry["katalog"]}, parametry, serwer, czas)})

    def _uprawnienia_odczyt(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "uprawnienia-odczyt", {"sciezki": zadanie.get("sciezki")})})

    def _uprawnienia_podglad(self) -> None:
        """Podgląd zmiany i jednorazowy token, bez którego `ustaw` odmawia (parametry zmiany muszą być te same)."""
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in POLA_UPRAWNIEN if k in zadanie}
        wynik = self.usluga.pliki.json(serwer, "uprawnienia-podglad", parametry, czas_s=LIMIT_PODGLADU_UPRAWNIEN_S)
        token = self.usluga.podglady_uprawnien.wydaj(serwer, parametry, wynik)
        self._json({"ok": True, **wynik, "token_podgladu": token, "wazny_s": WAZNOSC_PODGLADU_S})

    def _uprawnienia_ustaw(self) -> None:
        """Zmiana uprawnień jednego wpisu po podglądzie. Dziennik akcji: wpis „start”, potem wynik ze stanem przed i po, listą
        błędów pojedynczych wpisów i plikiem cofania (stan zmienianych wpisów sprzed zmiany, zapisywany na serwerze docelowym)."""
        zadanie, serwer = self._pliki_zalogowany("pliki")
        parametry = {k: zadanie[k] for k in POLA_UPRAWNIEN if k in zadanie}
        cel = {"sciezka": parametry.get("sciezka"), "rekurencja": parametry.get("rekurencja") is True}
        try:
            zapis = self.usluga.podglady_uprawnien.zuzyj(zadanie.get("token_podgladu"), serwer, parametry)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="blad:" + blad.kod,
                           zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        identyfikator = secrets.token_hex(8)
        zdalne = {**parametry, "oczekiwany_ino": zapis.ino, "oczekiwany_dev": zapis.urzadzenie, "podglad_wpisow": zapis.wpisy, "id_operacji": identyfikator}
        cel["id"] = identyfikator
        dziennik.akcja("info", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel={**cel, "zadanie": {k: v for k, v in parametry.items() if k != "sciezka"}},
                       zrodlo=self.zrodlo(), wynik="start", zdarzenie="start")
        try:
            wynik = self.usluga.pliki.json(serwer, "uprawnienia-ustaw", zdalne, czas_s=LIMIT_ZMIANY_UPRAWNIEN_S)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="blad:" + blad.kod, zdarzenie="wykonanie",
                           komunikat=blad.komunikat + f" Zmienione wpisy z ich stanem sprzed zmiany są w pliku uprawnienia-cofanie-*-{identyfikator}.jsonl w katalogu dziennika serwera.")
            raise
        cel.update(bylo=wynik.get("bylo"), jest=wynik.get("jest"), zmieniono=wynik.get("zmieniono"), pominiete=wynik.get("pominiete"), uwagi=wynik.get("uwagi"),
                   bledow=wynik.get("liczba_bledow"), bledy=[{"sciezka": b.get("sciezka"), "kod": b.get("kod")} for b in tablica_bledow(wynik)],
                   dziennik_cofania=wynik.get("dziennik_cofania"))
        dziennik.akcja("ostrzezenie" if wynik.get("liczba_bledow") else "info", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel=cel, zrodlo=self.zrodlo(),
                       wynik="ok" if not wynik.get("liczba_bledow") else "czesciowo", zdarzenie="wykonanie")
        self._json({"ok": True, **wynik})

    def _kosz_lista(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("kosz")
        parametry = {"szukaj": zadanie["szukaj"]} if "szukaj" in zadanie else {}
        try:  # porcje listy: błędne `limit`, `offset` i `before` kończą się 400 jeszcze przed połączeniem z serwerem
            paging.read_window(zadanie, max_limit=kosz_wpisy.MAKS_LIMIT_PORCJI, max_end=kosz_wpisy.MAKS_WPISOW_LISTY, default_limit=kosz_wpisy.DOMYSLNY_LIMIT_PORCJI)
            paging.read_before(zadanie.get("before"))
        except paging.PagingError as blad:
            raise BladAkcji("zle-zadanie", str(blad)) from blad
        parametry.update({pole: zadanie[pole] for pole in paging.PARAMETERS if zadanie.get(pole) is not None})
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "kosz-lista", parametry, czas_s=LIMIT_KOSZA_S)})

    def _kosz_rozmiar(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("kosz")
        self._json({"ok": True, **self.usluga.pliki.json(serwer, "kosz-rozmiar", {"sciezki": zadanie.get("sciezki")}, czas_s=LIMIT_KOSZA_S)})

    def _kosz_zmiana(self, operacja: str, parametry: dict[str, Any], serwer: str, czas_s: float) -> dict[str, Any]:
        """Przywrócenie albo usunięcie wpisów kosza: cała paczka to jeden wpis dziennika akcji z listą elementów i wynikiem każdego."""
        try:
            wynik = self.usluga.pliki.json(serwer, operacja, parametry, czas_s=czas_s)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja=operacja, serwer=serwer, cel={"wpisy": len(parametry["wpisy"]) if isinstance(parametry.get("wpisy"), list) else 0} if "wpisy" in parametry else {}, zrodlo=self.zrodlo(),
                           wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        paczka = kosz_wpisy.wpis_dziennika_paczki(wynik.get("wyniki"), obcieto=bool(wynik["obcieto"]) if operacja == "kosz-oproznij" and "obcieto" in wynik else None)
        if paczka is not None:
            dziennik.akcja(paczka["poziom"], akcja=operacja, serwer=serwer, cel=paczka["cel"], zrodlo=self.zrodlo(), wynik=paczka["wynik"],
                           zdarzenie="wykonanie", komunikat=paczka["komunikat"])
            self.usluga.po_zmianie_kosza(serwer)
        return wynik

    def _kosz_przywroc(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("kosz")
        parametry = {"wpisy": zadanie.get("wpisy"), "konflikt": zadanie.get("konflikt", "zapytaj")}
        self._json({"ok": True, **self._kosz_zmiana("kosz-przywroc", parametry, serwer, LIMIT_PRZYWRACANIA_S)})

    def _kosz_usun(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("kosz")
        self._json({"ok": True, **self._kosz_zmiana("kosz-usun", {"wpisy": zadanie.get("wpisy")}, serwer, LIMIT_PRZYWRACANIA_S)})

    def _kosz_oproznij(self) -> None:
        _, serwer = self._pliki_zalogowany("kosz")
        self._json({"ok": True, **self._kosz_zmiana("kosz-oproznij", {}, serwer, LIMIT_PRZYWRACANIA_S)})

    def _pliki_pobierz(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        sciezka = zadanie.get("sciezka")
        if not isinstance(sciezka, str) or not sciezka.startswith("/"):
            raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka.")
        self.usluga.pliki.polecenie(serwer, "pobierz")  # nieznany serwer: odmowa od razu
        podglad = zadanie.get("podglad") is True
        self._json({"ok": True, "token": self.usluga.pliki.token_pobrania(serwer, sciezka, self.zrodlo(), podglad)})

    def _maszyny_wyniki_przygotuj(self) -> None:
        """Zbiera wyniki z maszyny uruchomionej z tej strony do archiwum i wydaje link do jego pobrania (sesja jest wymagana)."""
        zadanie, serwer = self._pliki_zalogowany("maszyny")
        strefa, gniazdo = zadanie.get("strefa"), zadanie.get("gniazdo")
        cel = {
            "strefa": strefa if isinstance(strefa, str) and maszyny.WZOR_STREFY.fullmatch(strefa) else None,
            "gniazdo": gniazdo if isinstance(gniazdo, int) and not isinstance(gniazdo, bool) and 1 <= gniazdo <= maszyny.MAKS_NUMER_GNIAZDA else None,
        }
        try:
            if serwer != self.usluga.ustawienia.serwer:
                raise BladAkcji("serwer-nieznany", f"Maszyny wirtualne ma tylko serwer {self.usluga.ustawienia.serwer}.")
            if cel["strefa"] is None or cel["gniazdo"] is None:
                raise BladAkcji("zle-zadanie", "Maszynę trzeba wskazać strefą i numerem gniazda.")
            wynik = self.usluga.wyniki_maszyn.przygotuj(cel["strefa"], cel["gniazdo"], zadanie.get("sciezki"), self.zrodlo())
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="pobierz-wyniki-maszyny", serwer=serwer, cel=cel, zrodlo=self.zrodlo(), wynik="blad:" + blad.kod,
                           zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        dziennik.akcja("info", akcja="pobierz-wyniki-maszyny", serwer=serwer, cel={**cel, "sciezki": zadanie["sciezki"][:MAKS_NAZW_W_DZIENNIKU], "bajtow": wynik["rozmiar"]},
                       zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        self._json({"ok": True, **wynik})

    def _maszyny_wyniki_plik(self) -> None:
        """Pobranie archiwum wyników jednorazowym linkiem (przeglądarka otwiera go bez nagłówka Authorization); plik znika po wysłaniu."""
        token = (parse_qs(urlsplit(self.path).query).get("t") or [""])[0]
        wynik = self.usluga.wyniki_maszyn.odbierz(token, self.zrodlo())
        try:
            with wynik.plik.open("rb") as plik:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/gzip")
                self.send_header("Content-Length", str(wynik.rozmiar))
                self.send_header("Content-Disposition", f"attachment; filename=\"{wynik.nazwa}\"")
                self.send_header("Connection", "close")
                for nazwa_naglowka, wartosc in list(NAGLOWKI_STALE) + self._naglowki_cors():
                    self.send_header(nazwa_naglowka, wartosc)
                self.end_headers()
                while kawalek := plik.read(1024 * 1024):
                    self.wfile.write(kawalek)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        finally:
            wynik.plik.unlink(missing_ok=True)

    def _pliki_szukaj(self) -> None:
        zadanie, serwer = self._pliki_zalogowany("pliki")
        wynik = self.usluga.pliki.json(serwer, "szukaj", {"sciezka": zadanie.get("sciezka"), "wzor": zadanie.get("wzor")}, czas_s=LIMIT_SZUKANIA_S)
        self._json({"ok": True, **wynik})

    def _pliki_plik(self) -> None:
        self._przeslij_pobranie(self.usluga.pliki, "pliki-pobierz")

    def _przeslij_pobranie(self, pobrania: Any, akcja: str) -> None:
        """Pobranie pliku linkiem z jednorazowym tokenem (przeglądarka otwiera go bez nagłówka Authorization)."""
        token = (parse_qs(urlsplit(self.path).query).get("t") or [""])[0]
        pobranie = pobrania.odbierz_pobranie(token, self.zrodlo())
        proces, naglowek = pobrania.otworz_pobranie(pobranie)
        dziennik.akcja("info", akcja=akcja, serwer=pobranie.serwer, cel={"sciezka": pobranie.sciezka}, zrodlo=self.zrodlo(),
                       wynik="ok", zdarzenie="wykonanie")
        nazwa = naglowek["nazwa"]
        typ = naglowek.get("typ") if pobranie.podglad else None
        zastepcza = "".join(z if z.isascii() and z.isprintable() and z not in '"\\' else "_" for z in nazwa) or "plik"
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", typ or "application/octet-stream")
            self.send_header("Content-Length", str(naglowek["rozmiar"]))
            sposob = "inline" if typ else "attachment"
            self.send_header("Content-Disposition", f"{sposob}; filename=\"{zastepcza}\"; filename*=UTF-8''{quote(nazwa, safe='')}")
            self.send_header("Connection", "close")
            # Podgląd obrazu strona pobiera przez fetch (zamienia go na adres data:), więc odpowiedź niesie nagłówki CORS.
            for nazwa_naglowka, wartosc in list(NAGLOWKI_STALE) + self._naglowki_cors():
                self.send_header(nazwa_naglowka, wartosc)
            self.end_headers()
            while kawalek := proces.stdout.read(1024 * 1024):
                self.wfile.write(kawalek)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        finally:
            proces.kill()
            proces.wait()
            zamknij_wyjscia(proces)

    def _pliki_wyslij(self) -> None:
        """Wysłanie pliku: surowa treść żądania, parametry w adresie (`serwer`, `katalog`, `nazwa`, `nadpisz`)."""
        self._sprawdz_zrodlo_post()
        self._wymagaj_sesji(aktywnosc=True)
        zapytanie = parse_qs(urlsplit(self.path).query)
        def parametr(nazwa: str) -> str:
            return (zapytanie.get(nazwa) or [""])[0]
        dlugosc = self.headers.get("Content-Length", "")
        if not _liczba_ascii(dlugosc):
            raise BladAkcji("zle-zadanie", "Brak długości przesyłanego pliku.")
        serwer, katalog, nazwa = parametr("serwer"), parametr("katalog"), parametr("nazwa")
        parametry = {"katalog": katalog, "nazwa": nazwa}
        nadpisz = parametr("nadpisz") == "1"
        wspolne = parametr("wspolne")
        try:
            if wspolne:
                # Repozytorium plików: tylko do jego katalogów, w limicie rozmiaru i bez nadpisywania istniejącego pliku.
                parametry["wspolne"] = wspolne
                nadpisz = False
                self.usluga.pliki_wspolne.sprawdz_wysylanie(wspolne, serwer, katalog, int(dlugosc))
            wynik = self.usluga.pliki.wyslij(serwer, katalog, nazwa, int(dlugosc), nadpisz, self.rfile, LIMIT_WYSYLANIA_S)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="pliki-wyslij", serwer=serwer, cel=parametry, zrodlo=self.zrodlo(),
                           wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        dziennik.akcja("info", akcja="pliki-wyslij", serwer=serwer, cel=parametry, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        self._json({"ok": True, **wynik})

    # --- poczta ------------------------------------------------------------------------------------------------

    def _poczta_odczyt(self, operacja: str) -> None:
        """Odczyt z serwera pocztowego (domeny, konta, DNS, skrzynki); sam odczyt, więc nie przedłuża sesji."""
        zadanie = self._zadanie_akcji("poczta")
        self._wymagaj_sesji(aktywnosc=False)
        if operacja not in OPERACJE_ODCZYTU_CUDZEJ_POCZTY:
            self._json({"ok": True, **self.usluga.zarzadzanie_poczta.wykonaj(operacja, zadanie)})
            return
        # Odczyt cudzej skrzynki zostawia ślad: konto i identyfikator wiadomości, nigdy temat ani treść.
        cel = {k: zadanie[k] for k in ("konto", "folder") if isinstance(zadanie.get(k), str)}
        if isinstance(zadanie.get("id"), str):
            cel["wiadomosc"] = zadanie["id"]
        try:
            wynik = self.usluga.zarzadzanie_poczta.wykonaj(operacja, zadanie)
        except BladAkcji as blad:
            self._dziennik_poczty(operacja, cel, blad)
            raise
        self._dziennik_poczty(operacja, cel, None)
        self._json({"ok": True, **wynik})

    def _dziennik_poczty(self, operacja: str, cel: dict[str, Any], blad: BladAkcji | None) -> None:
        """Wpis o zmianie poczty; w celu są tylko adresy i identyfikatory, nigdy hasła."""
        if blad is None:
            dziennik.akcja("info", akcja="poczta-" + operacja, cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        else:
            dziennik.akcja("ostrzezenie", akcja="poczta-" + operacja, cel=cel, zrodlo=self.zrodlo(), wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)

    def _poczta_zmiana(self, operacja: str) -> None:
        zadanie = self._zadanie_akcji("poczta")
        self._wymagaj_sesji(aktywnosc=True)
        cel = {k: zadanie[k] for k in POLA_CELU_POCZTY if k in zadanie}
        try:
            wynik = self.usluga.zarzadzanie_poczta.wykonaj(operacja, zadanie)
        except BladAkcji as blad:
            self._dziennik_poczty(operacja, cel, blad)
            raise
        self._dziennik_poczty(operacja, {**cel, **{k: wynik[k] for k in ("adres", "alias", "nazwa") if k in wynik}}, None)
        self._json({"ok": True, **wynik})

    def _poczta_zalacznik(self) -> None:
        zadanie = self._zadanie_akcji("poczta")
        self._wymagaj_sesji(aktywnosc=False)
        konto, blob = zadanie.get("konto"), zadanie.get("blob")
        if not isinstance(konto, str) or not isinstance(blob, str):
            raise BladAkcji("dane-niepoprawne", "Nie wskazano załącznika.")
        nazwa, typ = zadanie.get("nazwa"), zadanie.get("typ")
        token = self.usluga.zarzadzanie_poczta.token_zalacznika(self.zrodlo(), konto, blob, nazwa if isinstance(nazwa, str) else "", typ if isinstance(typ, str) else "")
        self._json({"ok": True, "token": token})

    def _poczta_zalacznik_plik(self) -> None:
        self._przeslij_pobranie(self.usluga.zarzadzanie_poczta, "poczta-zalacznik")

    def _cloudflare_odczyt(self) -> None:
        self._zadanie_akcji("poczta")
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, **self.usluga.zarzadzanie_poczta.przeglad_cloudflare()})

    def _cloudflare_zmiana(self, operacja: str) -> None:
        zadanie = self._zadanie_akcji("poczta")
        self._wymagaj_sesji(aktywnosc=True)
        cel = {k: zadanie[k] for k in POLA_CELU_CLOUDFLARE if k in zadanie}
        try:
            cf = self.usluga.zarzadzanie_poczta.cloudflare()
            if operacja == "regula-dodaj":
                wynik = cf.regula_dodaj(zadanie.get("strefa_id"), zadanie.get("adres"), zadanie.get("cele"), zadanie.get("nazwa"))
            elif operacja == "regula-usun":
                wynik = cf.regula_usun(zadanie.get("strefa_id"), zadanie.get("regula_id"))
            elif operacja == "adres-dodaj":
                wynik = cf.adres_dodaj(zadanie.get("konto_id"), zadanie.get("email"))
            else:
                wynik = cf.adres_usun(zadanie.get("konto_id"), zadanie.get("adres_id"))
        except BladAkcji as blad:
            self._dziennik_poczty("cloudflare-" + operacja, cel, blad)
            raise
        self._dziennik_poczty("cloudflare-" + operacja, cel, None)
        self._json({"ok": True, **wynik})

    # --- asystent AI -------------------------------------------------------------------------------

    def _asystent_stan(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json(self.usluga.asystent.widok_stanu())

    def _asystent_diagnoza(self) -> None:
        """Diagnoza toru rozmowy (stan „Głos”): kontrole serwera bez modelu, w tym próbny start jednostki asystenta."""
        self._wymagaj_sesji(aktywnosc=False)
        self._json(self.usluga.asystent.diagnoza())

    def _asystent_zapytanie(self) -> None:
        """Odpowiedź asystenta jako strumień zdarzeń (text/event-stream); kończy się zdarzeniem `koniec` albo `blad`."""
        zadanie = self._zadanie_akcji("asystent", MAKS_TRESC_ASYSTENTA_B)
        self._wymagaj_sesji(aktywnosc=True)
        przebieg = self.usluga.asystent.rozpocznij(przygotuj_zapytanie(zadanie))
        strumien = przebieg.zdarzenia()
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            for nazwa, wartosc in NAGLOWKI_STALE + tuple(self._naglowki_cors()):
                self.send_header(nazwa, wartosc)
            self.end_headers()
            for zdarzenie in strumien:
                self._zdarzenie_strumienia(zdarzenie)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception as blad:  # noqa: BLE001 — nagłówki poszły już do strony, więc błąd trafia do niej jako zdarzenie
            dziennik.blad_zrodla("http:/api/asystent/zapytanie", blad)
            with contextlib.suppress(OSError):
                self._zdarzenie_strumienia({"typ": "blad", "kod": "blad-asystenta", "komunikat": "Wystąpił nieoczekiwany błąd asystenta."})
        finally:
            # Zamknięcie strumienia od razu (np. po zerwaniu połączenia) zapisuje przerwaną odpowiedź w historii rozmowy.
            strumien.close()
            przebieg.zakoncz()

    def _zdarzenie_strumienia(self, zdarzenie: dict[str, Any]) -> None:
        self.wfile.write(b"data: " + json.dumps(zdarzenie, ensure_ascii=False).encode("utf-8") + b"\n\n")
        self.wfile.flush()

    def _asystent_rozmowa(self) -> None:
        """Historia rozmowy do odtworzenia panelu po przeładowaniu strony; nieznany, zapomniany albo przeterminowany identyfikator daje `rozmowa: null`."""
        self._wymagaj_sesji(aktywnosc=False)
        identyfikator = (parse_qs(urlsplit(self.path).query).get("id") or [""])[0]
        if not asystent.WZOR_ROZMOWY.match(identyfikator):
            raise BladAkcji("zle-zadanie", "Identyfikator rozmowy jest niepoprawny.")
        wiadomosci = self.usluga.asystent.historia(identyfikator)
        self._json({"ok": True, "rozmowa": identyfikator if wiadomosci is not None else None, "wiadomosci": wiadomosci or []})

    def _asystent_zatrzymaj(self) -> None:
        self._zadanie_akcji("asystent")
        self._wymagaj_sesji(aktywnosc=True)
        self._json({"ok": True, "zatrzymano": self.usluga.asystent.zatrzymaj()})

    def _asystent_rozpoznaj(self) -> None:
        self._sprawdz_zrodlo_post()
        self._wymagaj_sesji(aktywnosc=True)
        dlugosc = self.headers.get("Content-Length", "")
        if not _liczba_ascii(dlugosc) or not 0 < int(dlugosc) <= MAKS_NAGRANIA_ASYSTENTA_B:
            raise BladAkcji("zle-zadanie", "Nagranie jest puste albo za długie.")
        tekst, engine = self.usluga.asystent.mowa.rozpoznaj(self.rfile.read(int(dlugosc)))
        self._json({"ok": True, "tekst": tekst, "engine": engine})

    def _odrzuc_tresc(self, dlugosc: int) -> None:
        """Czyta i porzuca treść odrzuconego żądania, żeby klient dostał odpowiedź 413, a nie zerwanie połączenia przy dalszym wysyłaniu; przy bardzo dużej treści zamyka połączenie."""
        do_odczytu = min(dlugosc, MAKS_ODRZUCANEJ_TRESCI_B)
        while do_odczytu > 0:
            kawalek = self.rfile.read(min(do_odczytu, 65536))
            if not kawalek:
                break
            do_odczytu -= len(kawalek)
        if dlugosc > MAKS_ODRZUCANEJ_TRESCI_B:
            self.close_connection = True

    def _asystent_plik(self) -> None:
        """Plik dołączony do rozmowy (treść żądania to bajty pliku; nazwa i rozmowa w adresie): zapis w katalogu roboczym rozmowy."""
        self._sprawdz_zrodlo_post()
        self._wymagaj_sesji(aktywnosc=True)
        dlugosc = self.headers.get("Content-Length", "")
        if not _liczba_ascii(dlugosc) or not 0 < int(dlugosc) <= MAKS_ZALACZNIKA_ASYSTENTA_B:
            za_duzy = _liczba_ascii(dlugosc) and int(dlugosc) > 0
            if za_duzy:
                self._odrzuc_tresc(int(dlugosc))
            raise BladAkcji("zalacznik-za-duzy" if za_duzy else "zle-zadanie", "Plik jest pusty albo za duży.")
        parametry = parse_qs(urlsplit(self.path).query)
        nazwa, rozmowa = (parametry.get("nazwa") or [""])[0], (parametry.get("rozmowa") or [""])[0] or None
        if not nazwa or (rozmowa is not None and not asystent.WZOR_ROZMOWY.match(rozmowa)):
            raise BladAkcji("zle-zadanie", "Brakuje nazwy pliku albo identyfikator rozmowy jest niepoprawny.")
        self._json({"ok": True, **self.usluga.asystent.dodaj_zalacznik(rozmowa, nazwa, self.rfile.read(int(dlugosc)))})

    def _asystent_mowa(self) -> None:
        zadanie = self._zadanie_akcji("asystent", MAKS_TRESC_ASYSTENTA_B)
        self._wymagaj_sesji(aktywnosc=True)
        # Bez tempa w żądaniu obowiązuje tempo z ustawień właściciela.
        tekst, glos, tempo = zadanie.get("tekst"), zadanie.get("glos", ""), zadanie.get("tempo")
        if not isinstance(tekst, str):
            raise BladAkcji("zle-zadanie", "Brakuje tekstu do przeczytania.")
        if not isinstance(glos, str) or (tempo is not None and (isinstance(tempo, bool) or not isinstance(tempo, (int, float)) or not 0.5 <= tempo <= 2.0)):
            raise BladAkcji("zle-zadanie", "Głos albo tempo mowy jest niepoprawne.")
        dzwiek, typ = self.usluga.asystent.mowa.syntezuj(tekst, glos, None if tempo is None else float(tempo))
        self._wyslij(HTTPStatus.OK, dzwiek, typ)

    def _asystent_glosy(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, **self.usluga.asystent.mowa.konfiguracja()})

    # --- ustawienia asystenta: ustawienia właściciela, rozmowy i instrukcja systemowa ---------------------

    def _dziennik_asystenta(self, akcja: str, cel: dict[str, Any], blad: BladAkcji | None) -> None:
        """Wpis o zmianie w oknie ustawień asystenta; instrukcja trafia do dziennika tylko jako skróty i rozmiar, rozmowy jako identyfikatory."""
        if blad is None:
            dziennik.akcja("info", akcja=akcja, cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="wykonanie")
        else:
            dziennik.akcja("ostrzezenie", akcja=akcja, cel=cel, zrodlo=self.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)

    def _zmiana_asystenta(self, akcja: str, cel: dict[str, Any], dzialanie: Callable[[], Any]) -> Any:
        try:
            wynik = dzialanie()
        except BladAkcji as blad:
            self._dziennik_asystenta(akcja, cel, blad)
            raise
        return wynik

    def _asystent_ustawienia(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, **self.usluga.asystent.widok_ustawien()})

    def _asystent_ustawienia_zapisz(self) -> None:
        zadanie = self._zadanie_akcji("asystent-ustawienia")
        self._wymagaj_sesji(aktywnosc=True)
        zmiany = zadanie.get("ustawienia")
        cel = {"pola": sorted(str(k)[:40] for k in zmiany)[:20]} if isinstance(zmiany, dict) else {}
        nowe, roznice = self._zmiana_asystenta("asystent-ustawienia", cel, lambda: self.usluga.asystent.zmien_ustawienia(zmiany))
        if roznice:
            self._dziennik_asystenta("asystent-ustawienia", {"zmiany": roznice}, None)
        self._json({"ok": True, "ustawienia": nowe.slownik(), "zmienione": sorted(roznice)})

    def _asystent_rozmowy(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, "rozmowy": self.usluga.asystent.lista_rozmow()})

    def _asystent_rozmowy_usun(self) -> None:
        """Usunięcie jednej rozmowy (`id`) albo wszystkich (`wszystkie: true`) razem z sesjami Code CLI i załącznikami."""
        zadanie = self._zadanie_akcji("asystent-rozmowy")
        self._wymagaj_sesji(aktywnosc=True)
        identyfikator, wszystkie = zadanie.get("id"), zadanie.get("wszystkie")
        if wszystkie is True and identyfikator is None:
            liczba = self._zmiana_asystenta("asystent-rozmowy-usun", {"wszystkie": True}, self.usluga.asystent.usun_wszystkie_rozmowy)
            self._dziennik_asystenta("asystent-rozmowy-usun", {"wszystkie": True, "liczba": liczba}, None)
            self._json({"ok": True, "usuniete": liczba})
            return
        if wszystkie is not None or not isinstance(identyfikator, str) or not asystent.WZOR_ROZMOWY.match(identyfikator):
            raise BladAkcji("zle-zadanie", "Podaj identyfikator jednej rozmowy albo wybierz usunięcie wszystkich.")
        self._zmiana_asystenta("asystent-rozmowa-usun", {"rozmowa": identyfikator}, lambda: self.usluga.asystent.usun_rozmowe(identyfikator))
        self._dziennik_asystenta("asystent-rozmowa-usun", {"rozmowa": identyfikator}, None)
        self._json({"ok": True, "usuniete": 1})

    def _asystent_instrukcja(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, **self.usluga.asystent.instrukcja_wlasciciela.odczyt()})

    def _asystent_instrukcja_wersja(self) -> None:
        self._wymagaj_sesji(aktywnosc=False)
        identyfikator = (parse_qs(urlsplit(self.path).query).get("id") or [""])[0]
        self._json({"ok": True, "id": identyfikator, "tekst": self.usluga.asystent.instrukcja_wlasciciela.tekst_wersji(identyfikator)})

    def _asystent_instrukcja_zapisz(self) -> None:
        """Nowa instrukcja systemowa asystenta (model z pełnymi uprawnieniami): sesja z aktywnością, źródło strony, pełna walidacja i zgodność wersji."""
        zadanie = self._zadanie_akcji("asystent-instrukcja", MAKS_TRESC_ASYSTENTA_B)
        self._wymagaj_sesji(aktywnosc=True)
        instrukcja = self.usluga.asystent.instrukcja_wlasciciela
        odczyt, zmiana = self._zmiana_asystenta("asystent-instrukcja", {"wersja": str(zadanie.get("wersja"))[:16]}, lambda: instrukcja.zapisz(zadanie.get("tekst"), zadanie.get("wersja")))
        self._dziennik_asystenta("asystent-instrukcja", zmiana, None)
        self._json({"ok": True, **odczyt})

    def _asystent_instrukcja_przywroc(self) -> None:
        """Przywrócenie poprzedniej wersji albo domyślnej (`id`: identyfikator wersji albo „domyslna”); obecna trafia do historii jak przy zapisie."""
        zadanie = self._zadanie_akcji("asystent-instrukcja")
        self._wymagaj_sesji(aktywnosc=True)
        instrukcja = self.usluga.asystent.instrukcja_wlasciciela
        identyfikator = zadanie.get("id")
        cel = {"przywroc": str(identyfikator)[:40]}
        odczyt, zmiana = self._zmiana_asystenta("asystent-instrukcja-przywroc", cel,
                                                lambda: instrukcja.zapisz(instrukcja.tekst_wersji(identyfikator if isinstance(identyfikator, str) else ""), zadanie.get("wersja")))
        self._dziennik_asystenta("asystent-instrukcja-przywroc", {**cel, **zmiana}, None)
        self._json({"ok": True, **odczyt})

    # --- Danaco Config: miejsca Code CLI, ich konfiguracja i wersje -----------------------------------------------

    def _parametry_adresu(self) -> dict[str, str]:
        return {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}

    def _config_odczyt(self, odczyt: str) -> None:
        """Odczyty zakładki Danaco Config (raport, katalog opcji, miejsce, historia, zmiana, wersje oraz instrukcje, bloki, narzędzia MCP, programy, polityka serwera,
        szablony, publikacja, historia i szczegóły zmian instrukcji, narzędzi i polityki): wymagają sesji, ale jej nie przedłużają."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = self._parametry_adresu()
        config = self.usluga.config
        if odczyt == "raport":
            wynik = config.raport()
        elif odczyt == "katalog":
            wynik = config.katalog()
        elif odczyt == "miejsce":
            wynik = config.miejsce(parametry.get("id"))
        elif odczyt == "historia":
            limit = parametry.get("limit")
            if limit is not None and not (limit.isascii() and limit.isdigit()):
                raise BladAkcji("zle-zadanie", "Limit musi być liczbą.")
            wynik = config.historia({**{k: parametry[k] for k in ("miejsce", "po") if k in parametry}, **({"limit": int(limit)} if limit is not None else {})})
        elif odczyt == "zmiana":
            wynik = config.zmiana(parametry.get("commit"))
        elif odczyt == "wersje":
            wynik = config.wersje()
        elif odczyt == "instrukcja":
            wynik = config.instrukcja(parametry.get("id"))
        elif odczyt == "bloki":
            wynik = config.bloki()
        elif odczyt == "blok":
            wynik = config.blok(parametry.get("nazwa"))
        elif odczyt == "layers":
            wynik = config.layers()
        elif odczyt == "layer-blocks":
            wynik = config.layer_blocks(parametry.get("id"))
        elif odczyt == "mcp":
            wynik = config.mcp(parametry.get("id"))
        elif odczyt == "programy":
            wynik = config.programy()
        elif odczyt == "polityka-serwera":
            wynik = config.polityka(parametry.get("serwer"))
        elif odczyt == "podagenci":
            wynik = config.podagenci()
        elif odczyt == "zmienne-danaco":
            wynik = config.zmienne_danaco()
        elif odczyt == "hooki":
            wynik = config.hooki()
        elif odczyt == "hooki/scope":
            wynik = config.hooki_zasieg()
        elif odczyt == "hooki/journal":
            wynik = config.hooki_dziennik(parametry.get("rule"), parametry.get("since"))
        elif odczyt == "hooki/notifications":
            wynik = config.hooki_powiadomienia(parametry.get("since"))
        elif odczyt == "hooki/zainstalowane":
            wynik = config.hooki_zainstalowane()
        elif odczyt == "hooki/trial-24h":
            wynik = config.hooki_proba_24h_wynik(parametry.get("id"))
        elif odczyt == "szablony":
            wynik = config.szablony()
        elif odczyt == "publikacja":
            wynik = config.publikacja()
        elif odczyt == "zmiana-zasobu":
            wynik = config.zmiana_zasobu(parametry.get("commit"))
        else:
            limit = parametry.get("limit")
            if limit is not None and not (limit.isascii() and limit.isdigit()):
                raise BladAkcji("zle-zadanie", "Limit musi być liczbą.")
            wynik = config.historia_zasobow({"limit": int(limit)} if limit is not None else {})
        self._json({"ok": True, **wynik})

    # --- Wydania z panelu i koszty -----------------------------------------------------------------------

    def _pakiet_na_zadanie(self) -> None:
        """Pakiet widoków poza stroną główną (budżet bajtów strony): kod funkcji składany z modułów interfejsu; wymaga sesji, ale jej nie przedłuża."""
        self._wymagaj_sesji(aktywnosc=False)
        nazwa = self._parametry_adresu().get("nazwa", "")
        if nazwa not in skladanie_interfejsu.PAKIETY_NA_ZADANIE:
            raise BladAkcji("zle-zadanie", "Nie znam takiego pakietu widoków.")
        index = self.usluga.ustawienia.katalog_aplikacji / NAZWA_SZABLONU
        kod = skladanie_interfejsu.zloz_pakiet(index, nazwa)
        arkusz = skladanie_interfejsu.arkusz_pakietu(index, nazwa)
        self._json({"ok": True, "nazwa": nazwa, "wersja": wersja_programu(), "kod": kod, "arkusz": arkusz})

    def _releases_odczyt(self, odczyt: str) -> None:
        """Odczyty ekranu Wydania (stan, podgląd, zrzut ekranu z testu, postęp zadania): wymagają sesji, ale jej nie przedłużają; projekt leży tylko na danaco-server."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = self._parametry_adresu()
        korzen = releases.projekt()
        try:
            if odczyt == "state":
                wynik = releases.stan(korzen, self.usluga.ustawienia.katalog_danych)
            elif odczyt == "preview":
                wynik = releases.podglad(korzen, parametry.get("version"))
            elif odczyt == "progress":
                wynik = releases.postep(korzen, parametry.get("id", ""))
            else:
                obraz = releases.zrzut(korzen, parametry.get("version", ""), parametry.get("name", ""))
                wynik = {"nazwa": parametry["name"], "typ": "image/png", "dane": base64.b64encode(obraz).decode("ascii")}
        except releases.BladWydania as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        self._json({"ok": True, **wynik})

    def _releases_kontrola(self) -> None:
        """Kontrola przed wydaniem (nic nie zmienia poza zapisem jej wyniku w katalogu danych usługi)."""
        self._zadanie_akcji("releases-check")
        self._wymagaj_sesji(aktywnosc=True)
        try:
            wynik = releases.kontrola(releases.projekt(), self.usluga.ustawienia.katalog_danych)
        except releases.BladWydania as blad:
            dziennik.akcja("ostrzezenie", akcja="releases-check", zrodlo=self.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        dziennik.akcja("info", akcja="releases-check", zrodlo=self.zrodlo(), wynik="ok" if wynik["ok"] else "uwaga", zdarzenie="przygotuj")
        self._json({"ok": True, **wynik})

    def _orders_odczyt(self, odczyt: str) -> None:
        """Odczyty Centrum zleceń (zespoły, agenci, sprawy, szczegóły zlecenia, ogon przebiegu): wymagają sesji, ale jej nie przedłużają; stan agentów jest lokalny dla serwera strony."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = self._parametry_adresu()
        cache = orders.CACHE
        try:
            if odczyt == "list":
                wynik = orders.lista(cache, self.usluga.ustawienia.katalog_danych)
            elif odczyt == "agents":
                wynik = {"serwer": orders.SERWER, "agenci": orders.agenci(cache)}
            elif odczyt == "decisions":
                wynik = {"serwer": orders.SERWER, "sprawy": orders.sprawy(cache)}
            elif odczyt == "details":
                wynik = orders.szczegoly(cache, parametry.get("id", ""))
            else:
                wynik = orders.slad(cache, parametry.get("id", ""), parametry.get("nr"), parametry.get("since"))
        except orders.BladZlecen as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        wynik.setdefault("serwer", orders.SERWER)
        self._json({"ok": True, **wynik})

    def _costs_odczyt(self, odczyt: str) -> None:
        """Odczyty ekranu Koszty (konta modelu, zużycie, limity): wymagają sesji; agregacja kosztów leży w pliku wyniku procesu `danaco-diagnostic-costs`."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = self._parametry_adresu()
        try:
            if odczyt == "accounts":
                wynik = costs.konta(self.usluga.ustawienia.katalog_danych)
            elif odczyt == "usage":
                wynik = costs.zuzycie(self.usluga.ustawienia.katalog_danych, parametry.get("group", "session"), parametry.get("from"), parametry.get("to"))
            else:
                wynik = costs.limity(self.usluga.ustawienia.katalog_danych, self.usluga.config.odczyt_limitow())
        except costs.BladKosztow as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        self._json({"ok": True, **wynik})

    def _dostepy_odczyt(self) -> None:
        """Ekran „Dostępy”: pola wyboru modelu dostępów, konsole, automaty, konta techniczne i stan kluczy (bez kluczy prywatnych)."""
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, **dostepy_akcje.odczyt(self.usluga.ustawienia)})

    def _konta_modelu_odczyt(self) -> None:
        """Widok „Konta modelu”: stan z pomiaru bramy API, organizacje, maski tokenów (pełnego tokenu panel nie odczytuje), etykiety kont."""
        self._wymagaj_sesji(aktywnosc=False)
        self._json({"ok": True, **config_accounts.read_accounts(self.usluga.ustawienia)})

    def _config_podglad_zasobu(self) -> None:
        """Podgląd zmiany spoza katalogu miejsca (instrukcja, blok, narzędzia MCP, polityka serwera, nowe miejsce): kontrola i złożenie kandydata bez zapisu."""
        zadanie = self._zadanie_akcji("config-podglad-zasobu", MAKS_TRESC_KONFIGURACJI_B)
        self._wymagaj_sesji(aktywnosc=True)
        cel = {"rodzaj": str(zadanie.get("rodzaj"))[:30], "zakres": str(zadanie.get("miejsce") or zadanie.get("nazwa") or zadanie.get("serwer") or zadanie.get("projekt"))[:80]}
        try:
            wynik = self.usluga.config.podglad_zasobu(zadanie)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="config-podglad-zasobu", cel=cel, zrodlo=self.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
            raise
        dziennik.akcja("info", akcja="config-podglad-zasobu", cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="przygotuj")
        self._json({"ok": True, **wynik})

    def _config_hooki_zapis(self, nazwa: str) -> None:
        """Walidacja reguł hooków i próby reguły (`validate`, `trial`, `trial-24h`): wywołują CLI silnika reguł, niczego nie zapisują w repozytorium konfiguracji."""
        zdarzenie = "config-hooki-" + nazwa
        zadanie = self._zadanie_akcji(zdarzenie, MAKS_TRESC_KONFIGURACJI_B)
        self._wymagaj_sesji(aktywnosc=True)
        config = self.usluga.config
        wywolanie = {"validate": config.hooki_walidacja, "trial": config.hooki_proba, "trial-24h": config.hooki_proba_24h}[nazwa]
        regula = zadanie.get("rule") if isinstance(zadanie.get("rule"), dict) else {}
        cel = {"rodzaj": "hook-rules", "zakres": str(zadanie.get("rule_id") or regula.get("id") or "reguly")[:80] if nazwa != "validate" else "reguly"}
        try:
            wynik = wywolanie(zadanie)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja=zdarzenie, cel=cel, zrodlo=self.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
            raise
        dziennik.akcja("info", akcja=zdarzenie, cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="przygotuj")
        self._json({"ok": True, **wynik})

    def _config_podglad(self) -> None:
        """Podgląd zmiany konfiguracji miejsca: kontrola i złożenie kandydata bez zapisu; wynik niesie identyfikator propozycji dla akcji zapisu."""
        zadanie = self._zadanie_akcji("config-podglad", MAKS_TRESC_ASYSTENTA_B)
        self._wymagaj_sesji(aktywnosc=True)
        cel = {"miejsce": str(zadanie.get("miejsce"))[:80], "pola": sorted(str(k)[:100] for k in zadanie.get("pola") or {})[:30] if isinstance(zadanie.get("pola"), dict) else [],
               "sekcje": sorted(str(k)[:20] for k in zadanie.get("tresc") or {})[:10] if isinstance(zadanie.get("tresc"), dict) else []}
        try:
            wynik = self.usluga.config.podglad(zadanie)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="config-podglad", cel=cel, zrodlo=self.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
            raise
        dziennik.akcja("info", akcja="config-podglad", cel=cel, zrodlo=self.zrodlo(), wynik="ok", zdarzenie="przygotuj")
        self._json({"ok": True, **wynik})

    # --- terminal w przeglądarce -------------------------------------------------------------------

    def _terminal_zadanie(self, aktywnosc: bool = True) -> dict[str, Any]:
        zadanie = self._zadanie_akcji("terminal", MAKS_TRESC_TERMINALA_B)
        self._wymagaj_sesji(aktywnosc=aktywnosc)
        return zadanie

    def _terminal_otworz(self) -> None:
        zadanie = self._terminal_zadanie()
        serwer = zadanie.get("serwer")
        try:
            wynik = self.usluga.terminale.otworz(serwer, zadanie.get("kolumny"), zadanie.get("wiersze"), self._klucz_sesji(), self.zrodlo(),
                                                zadanie.get("katalog"), zadanie.get("konsola"))
        except BladAkcji as blad:
            katalog = zadanie.get("katalog")
            dziennik.akcja("ostrzezenie", akcja="terminal-otwarcie", serwer=serwer if isinstance(serwer, str) else None, zrodlo=self.zrodlo(),
                           cel={"katalog": katalog[:MAKS_KATALOG_W_DZIENNIKU]} if isinstance(katalog, str) else None,
                           wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        self._json({"ok": True, **wynik})

    def _terminal_wyjscie(self) -> None:
        """Wyjście terminala jako strumień zdarzeń (text/event-stream) od podanego bajtu; kończy się zdarzeniem `koniec` albo `zastapiony`."""
        zadanie = self._terminal_zadanie(aktywnosc=False)
        strumien = self.usluga.terminale.strumien(zadanie.get("id"), self._klucz_sesji(), zadanie.get("od", 0))
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            for nazwa, wartosc in NAGLOWKI_STALE + tuple(self._naglowki_cors()):
                self.send_header(nazwa, wartosc)
            self.end_headers()
            for zdarzenie in strumien:
                if zdarzenie is None:
                    self.wfile.write(b": zycie\n\n")
                else:
                    self.wfile.write(b"data: " + json.dumps(zdarzenie, ensure_ascii=False).encode("utf-8") + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        finally:
            strumien.close()

    def _terminal_wejscie(self) -> None:
        zadanie = self._terminal_zadanie()
        dane = zadanie.get("d")
        try:
            surowe = base64.b64decode(dane, validate=True) if isinstance(dane, str) else None
        except (binascii.Error, ValueError):
            surowe = None
        if surowe is None:
            raise BladAkcji("zle-zadanie", "Wpisywane znaki muszą być zakodowane w base64.")
        przyjete = self.usluga.terminale.wejscie(zadanie.get("id"), self._klucz_sesji(), zadanie.get("o"), surowe)
        self._json({"ok": True, "przyjete": przyjete})

    def _terminal_rozmiar(self) -> None:
        zadanie = self._terminal_zadanie()
        self.usluga.terminale.rozmiar(zadanie.get("id"), self._klucz_sesji(), zadanie.get("kolumny"), zadanie.get("wiersze"))
        self._json({"ok": True})

    def _terminal_zamknij(self) -> None:
        zadanie = self._terminal_zadanie()
        self.usluga.terminale.zamknij(zadanie.get("id"), self._klucz_sesji())
        self._json({"ok": True})

    # --- odwiedziny ------------------------------------------------------------------------------

    def _odwiedziny(self, nazwa: str) -> None:
        """Zestawienia odwiedzin obu serwerów (parametry w adresie); wymaga sesji, także od narzędzi lokalnych."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = {k: (v[0] if k not in ("strona", "na_stronie") or not _liczba_ascii(v[0]) else int(v[0])) for k, v in parse_qs(urlsplit(self.path).query).items()}
        self._json({"ok": True, **{k: w for k, w in self.usluga.odwiedziny.wykonaj(nazwa, parametry).items() if k != "ok"}})

    # --- sprzedaż --------------------------------------------------------------------------------

    def _sales(self, nazwa: str) -> None:
        """Zestawienia sprzedaży ze Stripe (parametry w adresie); wymaga sesji, także od narzędzi lokalnych. Sam odczyt, więc nie przedłuża sesji."""
        self._wymagaj_sesji(aktywnosc=False)
        parametry = {k: (v[0] if k not in ("strona", "na_stronie") or not _liczba_ascii(v[0]) else int(v[0])) for k, v in parse_qs(urlsplit(self.path).query).items()}
        self._json({"ok": True, **{k: w for k, w in self.usluga.sales.wykonaj(nazwa, parametry).items() if k != "ok"}})

    def _dostep_sprawdz(self) -> None:
        zadanie = self._zadanie_akcji("dostep")
        self._wymagaj_sesji(aktywnosc=True)
        serwer = zadanie.get("serwer")
        if not isinstance(serwer, str):
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        self._json({"ok": True, "serwer": serwer, "dostep": self.usluga.akcje.sprawdz_dostep(serwer)})

    def _polaczenia_testuj(self) -> None:
        """Test połączeń wskazanego serwera (SSH, sieć prywatna, tunel, usługi sieciowe, Danaco Too); sam odczyt, bez wpisu w dzienniku napraw."""
        zadanie = self._zadanie_akcji("polaczenia")
        self._wymagaj_sesji(aktywnosc=True)
        serwer = zadanie.get("serwer")
        if not isinstance(serwer, str):
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        self._json({"ok": True, **self.usluga.akcje.testuj_polaczenia(serwer)})

    def _porzadek_procesow(self) -> None:
        """Grupy procesów z powiązaniem z sesjami wskazanego serwera; sam odczyt, więc nie przedłuża sesji logowania."""
        zadanie = self._zadanie_akcji("porzadek")
        self._wymagaj_sesji(aktywnosc=False)
        serwer = zadanie.get("serwer")
        if not isinstance(serwer, str):
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        self._json({"ok": True, **self.usluga.akcje.porzadek_serwera(serwer)})

    def _wylacz_serwer(self) -> None:
        zadanie = self._profil_zalogowany("wylaczenie-serwera")
        self.usluga.dodawanie.ustaw_wylaczony(zadanie, self.zrodlo())
        self._json({"ok": True})

    def _zmien_haslo(self) -> None:
        zadanie = self._profil_zalogowany("zmiana-hasla")
        self._json(self.usluga.logowanie.zmien_haslo(zadanie, self._klucz_sesji(), self.zrodlo()))

    def _kod_nowego_emaila(self) -> None:
        zadanie = self._profil_zalogowany("zmiana-email")
        self._json(self.usluga.logowanie.kod_nowego_emaila(zadanie, self._klucz_sesji(), self.zrodlo()))

    def _potwierdz_email(self) -> None:
        zadanie = self._profil_zalogowany("zmiana-email")
        self._json(self.usluga.logowanie.potwierdz_email(zadanie, self._klucz_sesji(), self.zrodlo()))

    def _usun_urzadzenie(self) -> None:
        self._json(self.usluga.logowanie.usun_urzadzenie(self._profil_zalogowany("urzadzenie"), self.zrodlo()))

    def _wyloguj_sesje(self) -> None:
        self._json(self.usluga.logowanie.wyloguj_sesje(self._profil_zalogowany("wylogowanie"), self.zrodlo()))

    def _reset_kod(self) -> None:
        self._zadanie_akcji("reset-hasla")
        self._json(self.usluga.logowanie.rozpocznij_reset(self.zrodlo(), self.headers.get("Origin")))

    def _reset_bilet(self) -> None:
        self._json(self.usluga.logowanie.uzyj_biletu(self._zadanie_akcji("reset-hasla"), self.zrodlo(), self.headers.get("Origin")))

    def _reset(self) -> None:
        self._json(self.usluga.logowanie.ustaw_zapomniane(self._zadanie_akcji("reset-hasla"), self.zrodlo(), self.headers.get("Origin")))

    def _dodaj_urzadzenie(self) -> None:
        zadanie = self._zadanie_akcji("urzadzenie")
        self._wymagaj_sesji(aktywnosc=True)
        self._json(self.usluga.logowanie.dodaj_urzadzenie(zadanie, self._klucz_sesji(), self.zrodlo(), self.headers.get("Origin")))

    def _wyloguj(self) -> None:
        self._zadanie_akcji("wylogowanie")
        self._json(self.usluga.akcje.wyloguj(self._klucz_sesji(), self.zrodlo()))

    def _aktywnosc(self) -> None:
        self._zadanie_akcji("aktywnosc")
        self._wymagaj_sesji(aktywnosc=True)
        self._json({"ok": True})

    def _wewnetrzna(self) -> None:
        typ = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        dlugosc = self.headers.get("Content-Length", "")
        try:
            if self.headers.get("Origin") is not None or self.zrodlo() not in adresy_sasiadow(self.usluga.ustawienia):
                raise BladAkcji("zrodlo-niedozwolone", "To polecenie można wysłać tylko z drugiego serwera.")
            if typ != "application/json" or not _liczba_ascii(dlugosc) or not 0 < int(dlugosc) <= MAKS_TRESC_B:
                raise BladAkcji("zle-zadanie", "Polecenie musi być JSON o rozmiarze do 16 KiB.")
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", zdarzenie="polecenie-podpisane", zrodlo=self.zrodlo(), wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise
        tresc = self.rfile.read(int(dlugosc)).decode("utf-8", errors="replace")
        self._json(self.usluga.akcje.wykonaj_podpisane(tresc, self.headers.get("X-Danaco-Diagnostic-Podpis", ""), self.zrodlo()), cors=False)

    def _trasy(self) -> dict[tuple[str, str], Callable[[], None]]:
        return {
            ("GET", "/api/zdrowie"): self._zdrowie,
            ("GET", "/api/stan"): lambda: self._stan(lokalny=False),
            ("GET", "/api/stan/lokalny"): lambda: self._stan(lokalny=True),
            ("GET", "/api/akcje/dziennik"): self._dziennik_akcji,
            ("GET", "/api/activity-log"): self._activity_log,
            ("GET", "/api/strony/szczegoly"): self._strony_szczegoly,
            ("GET", "/api/strony/szczegoly/lokalne"): self._strony_szczegoly_lokalne,
            ("GET", "/"): self._strona,
            ("GET", ADRES_EDYTORA): self._edytor,
            ("GET", ADRES_LICENCJI_EDYTORA): self._edytor_licencje,
            ("GET", ADRES_TERMINALA): self._terminal_pakiet,
            ("GET", ADRES_LICENCJI_TERMINALA): self._terminal_licencje,
            ("POST", "/api/akcje/przygotuj"): self._przygotuj,
            ("POST", "/api/akcje/wykonaj"): self._wykonaj,
            ("POST", "/api/sesja/zaloguj"): self._zaloguj,
            ("POST", "/api/sesja/klucz"): self._zaloguj_kluczem,
            ("POST", "/api/sesja/kod/wyslij"): self._wyslij_kod,
            ("POST", "/api/sesja/kod"): self._zaloguj_kodem,
            ("POST", "/api/profil/urzadzenie/opcje"): self._opcje_urzadzenia,
            ("POST", "/api/profil/urzadzenie"): self._dodaj_urzadzenie,
            ("GET", "/api/profil"): self._profil,
            ("POST", "/api/profil/haslo"): self._zmien_haslo,
            ("POST", "/api/profil/email/kod"): self._kod_nowego_emaila,
            ("POST", "/api/profil/email"): self._potwierdz_email,
            ("POST", "/api/profil/urzadzenie/usun"): self._usun_urzadzenie,
            ("POST", "/api/profil/sesja/wyloguj"): self._wyloguj_sesje,
            ("GET", "/api/profil/powiadomienia"): self._powiadomienia,
            ("POST", "/api/profil/powiadomienia/subskrypcja"): self._dodaj_subskrypcje,
            ("POST", "/api/profil/powiadomienia/usun"): self._usun_subskrypcje,
            ("POST", "/api/profil/powiadomienia/proba"): self._proba_powiadomienia,
            ("POST", "/api/sesja/reset/kod"): self._reset_kod,
            ("POST", "/api/sesja/reset/bilet"): self._reset_bilet,
            ("POST", "/api/sesja/reset"): self._reset,
            ("POST", "/api/sesja/wyloguj"): self._wyloguj,
            ("GET", "/api/serwery/dodawanie"): self._dodawanie_serwera,
            ("POST", "/api/zadania/szczegoly"): self._zadania_szczegoly,
            ("POST", "/api/zarzadzanie/odczyt"): self._zarzadzanie_odczyt,
            ("POST", "/api/pliki/lista"): self._pliki_lista,
            ("POST", "/api/pliki/tekst"): self._pliki_tekst,
            ("POST", "/api/pliki/zapisz"): self._pliki_zapisz,
            ("POST", "/api/pliki/sprawdz"): self._pliki_sprawdz,
            ("POST", "/api/file-editor/state"): self._edytor_stan,
            ("POST", "/api/file-editor/prepare"): self._edytor_przygotuj,
            ("POST", "/api/file-editor/save"): self._edytor_zapisz,
            ("POST", "/api/file-editor/format"): self._edytor_formatuj,
            **{("POST", "/api/file-editor/chunked/" + operacja): partial(self._porcjowy_odczyt, operacja) for operacja in ("open", "read", "search", "line")},
            ("POST", "/api/file-editor/chunked/begin"): self._porcjowy_zacznij,
            ("POST", "/api/file-editor/chunked/chunk"): self._porcjowy_porcja,
            ("POST", "/api/file-editor/chunked/prepare"): self._porcjowy_przygotuj,
            ("POST", "/api/file-editor/chunked/save"): self._porcjowy_zapisz,
            ("POST", "/api/file-editor/chunked/cancel"): self._porcjowy_anuluj,
            ("POST", "/api/shared-files/overview"): self._wspolne_przeglad,
            ("POST", "/api/shared-files/search"): self._wspolne_szukaj,
            ("POST", "/api/shared-files/favorite"): self._wspolne_ulubiony,
            ("POST", "/api/pliki/katalog"): self._pliki_katalog,
            ("POST", "/api/pliki/nazwa"): self._pliki_nazwa,
            ("POST", "/api/pliki/usun"): self._pliki_usun,
            ("POST", "/api/pliki/pobierz"): self._pliki_pobierz,
            ("POST", "/api/pliki/szukaj"): self._pliki_szukaj,
            ("POST", "/api/pliki/wlasciwosci"): partial(self._pliki_wpis, "wlasciwosci-odczyt", LIMIT_OPERACJI_S),
            ("POST", "/api/pliki/wlasciwosci/rozmiar"): partial(self._pliki_wpis, "wlasciwosci-rozmiar", LIMIT_ROZMIARU_KATALOGU_S),
            ("POST", "/api/pliki/wlasciwosci/suma"): partial(self._pliki_wpis, "wlasciwosci-suma", LIMIT_SUMY_PLIKU_S),
            ("POST", "/api/pliki/historia"): self._pliki_historia,
            ("POST", "/api/pliki/przenies"): partial(self._pliki_wpis, "przenies", LIMIT_KOPIOWANIA_PLIKOW_S, True),
            ("POST", "/api/pliki/kopiuj"): partial(self._pliki_wpis, "kopiuj", LIMIT_KOPIOWANIA_PLIKOW_S, True),
            ("POST", "/api/pliki/spakuj"): partial(self._pliki_wpis, "spakuj", LIMIT_PAKOWANIA_PLIKOW_S, True),
            ("POST", "/api/kopie/punkt/stan"): partial(self._punkt_odczyt, "punkt-stan"),
            ("POST", "/api/kopie/punkt/montuj"): partial(self._punkt_zmiana, "punkt-montuj", LIMIT_MONTOWANIA_PUNKTU_S),
            ("POST", "/api/kopie/punkt/odmontuj"): partial(self._punkt_zmiana, "punkt-odmontuj", LIMIT_ODCZYTU_PUNKTU_S),
            ("POST", "/api/kopie/punkt/przywroc/podglad"): partial(self._punkt_odczyt, "punkt-przywroc-podglad"),
            ("POST", "/api/kopie/punkt/przywroc"): self._punkt_przywroc,
            ("POST", "/api/kopie/punkt/porownaj"): partial(self._punkt_odczyt, "punkt-porownaj"),
            **{("POST", "/api/backup-restore/" + o.removeprefix("kopie-")): partial(self._przywracanie_odczyt, o) for o in POLA_PRZYWRACANIA},
            ("POST", "/api/backup-restore/historia"): self._przywracanie_historia,
            **{("POST", "/api/konfiguracja/" + o): partial(self._konfiguracja_odczyt, o) for o in POLA_ODCZYTU_KONFIGURACJI},
            ("POST", "/api/konfiguracja/sprawdz"): self._konfiguracja_sprawdz,
            ("POST", "/api/konfiguracja/zapisz"): self._konfiguracja_zapisz,
            ("POST", "/api/konfiguracja/usun"): self._konfiguracja_usun,
            ("POST", "/api/konfiguracja/cofnij"): self._konfiguracja_cofnij,
            ("POST", "/api/konfiguracja/wdroz"): self._konfiguracja_wdroz,
            ("POST", "/api/konfiguracja/testy"): self._konfiguracja_testy,
            ("POST", "/api/pliki/uprawnienia/odczyt"): self._uprawnienia_odczyt,
            ("POST", "/api/pliki/uprawnienia/podglad"): self._uprawnienia_podglad,
            ("POST", "/api/pliki/uprawnienia/ustaw"): self._uprawnienia_ustaw,
            ("POST", "/api/kosz/lista"): self._kosz_lista,
            ("POST", "/api/kosz/rozmiar"): self._kosz_rozmiar,
            ("POST", "/api/kosz/przywroc"): self._kosz_przywroc,
            ("POST", "/api/kosz/usun"): self._kosz_usun,
            ("POST", "/api/kosz/oproznij"): self._kosz_oproznij,
            ("GET", "/api/pliki/plik"): self._pliki_plik,
            ("POST", "/api/pliki/wyslij"): self._pliki_wyslij,
            **{("POST", "/api/poczta/" + o): partial(self._poczta_odczyt, o) for o in OPERACJE_POCZTY_ODCZYTU},
            **{("POST", "/api/poczta/" + o): partial(self._poczta_zmiana, o) for o in OPERACJE_POCZTY_ZMIANY},
            ("POST", "/api/poczta/zalacznik"): self._poczta_zalacznik,
            ("GET", "/api/poczta/zalacznik/plik"): self._poczta_zalacznik_plik,
            ("POST", "/api/poczta/cloudflare"): self._cloudflare_odczyt,
            **{("POST", "/api/poczta/cloudflare/" + o): partial(self._cloudflare_zmiana, o) for o in OPERACJE_CLOUDFLARE},
            ("POST", "/api/serwery/dodaj"): self._dodaj_serwer,
            ("POST", "/api/serwery/usun"): self._usun_serwer,
            ("POST", "/api/serwery/wylacz"): self._wylacz_serwer,
            ("POST", "/api/dostep/sprawdz"): self._dostep_sprawdz,
            ("POST", "/api/procesy/porzadek"): self._porzadek_procesow,
            ("POST", "/api/polaczenia/testuj"): self._polaczenia_testuj,
            ("GET", "/api/odwiedziny/witryny"): lambda: self._odwiedziny("witryny"),
            ("GET", "/api/odwiedziny/przeglad"): lambda: self._odwiedziny("przeglad"),
            ("GET", "/api/odwiedziny/wizyty"): lambda: self._odwiedziny("wizyty"),
            ("GET", "/api/odwiedziny/wizyta"): lambda: self._odwiedziny("wizyta"),
            ("GET", "/api/odwiedziny/teraz"): lambda: self._odwiedziny("teraz"),
            ("GET", "/api/odwiedziny/google"): lambda: self._odwiedziny("google"),
            **{("GET", "/api/sales/" + nazwa): partial(self._sales, nazwa) for nazwa in ("overview", "transactions", "subscriptions", "sources", "conversion")},
            ("GET", "/api/asystent/stan"): self._asystent_stan,
            ("GET", "/api/asystent/diagnoza"): self._asystent_diagnoza,
            ("GET", "/api/asystent/rozmowa"): self._asystent_rozmowa,
            ("POST", "/api/asystent/zapytanie"): self._asystent_zapytanie,
            ("POST", "/api/asystent/zatrzymaj"): self._asystent_zatrzymaj,
            ("POST", "/api/asystent/rozpoznaj"): self._asystent_rozpoznaj,
            ("POST", "/api/asystent/plik"): self._asystent_plik,
            ("GET", "/api/asystent/glosy"): self._asystent_glosy,
            ("POST", "/api/asystent/mowa"): self._asystent_mowa,
            ("GET", "/api/asystent/ustawienia"): self._asystent_ustawienia,
            ("POST", "/api/asystent/ustawienia"): self._asystent_ustawienia_zapisz,
            ("GET", "/api/asystent/rozmowy"): self._asystent_rozmowy,
            ("POST", "/api/asystent/rozmowy/usun"): self._asystent_rozmowy_usun,
            ("GET", "/api/asystent/instrukcja"): self._asystent_instrukcja,
            ("GET", "/api/asystent/instrukcja/wersja"): self._asystent_instrukcja_wersja,
            ("POST", "/api/asystent/instrukcja"): self._asystent_instrukcja_zapisz,
            ("POST", "/api/asystent/instrukcja/przywroc"): self._asystent_instrukcja_przywroc,
            **{("GET", "/api/danaco-config/" + o): partial(self._config_odczyt, o) for o in (
                "raport", "katalog", "miejsce", "historia", "zmiana", "wersje", "instrukcja", "bloki", "blok", "layers", "layer-blocks", "mcp", "programy", "polityka-serwera", "szablony", "publikacja",
                "historia-zasobow", "zmiana-zasobu", "podagenci", "zmienne-danaco", "hooki", "hooki/scope", "hooki/journal", "hooki/notifications", "hooki/trial-24h", "hooki/zainstalowane")},
            ("POST", "/api/danaco-config/hooki/validate"): partial(self._config_hooki_zapis, "validate"),
            ("POST", "/api/danaco-config/hooki/trial"): partial(self._config_hooki_zapis, "trial"),
            ("POST", "/api/danaco-config/hooki/trial-24h"): partial(self._config_hooki_zapis, "trial-24h"),
            # Wydania z panelu i koszty (odczyty wymagają sesji, kontrola wydań jest żądaniem POST)
            **{("GET", "/api/releases/" + o): partial(self._releases_odczyt, o) for o in ("state", "preview", "screenshot", "progress")},
            ("POST", "/api/releases/check"): self._releases_kontrola,
            ("GET", "/api/pakiet"): self._pakiet_na_zadanie,
            **{("GET", "/api/orders/" + o): partial(self._orders_odczyt, o) for o in ("list", "details", "agents", "decisions", "trace")},
            **{("GET", "/api/costs/" + o): partial(self._costs_odczyt, o) for o in ("accounts", "usage", "limits")},
            ("GET", "/api/model-accounts"): self._konta_modelu_odczyt,
            ("GET", "/api/dostepy"): self._dostepy_odczyt,
            **danaco_too.trasy(self),  # Danaco Too: stan, akcje, rozmowa z asystentem (komponent danaco-too)
            **printer_routes.trasy(self),  # Drukarka: stan, historia i zalążki części kopii, druku i konfiguracji
            **projects_routes.trasy(self),  # Projekty i Repozytoria: odczyty projektów obu serwerów, repozytoriów GitHub i lokalnych klonów
            **connectivity_routes.trasy(self),  # Tunel SSH i Terminale: odczyty łączności (tylko odczyt)
            **platforms_routes.trasy(self),  # Platformy: lista, szczegóły platformy i usługi firmy (tylko odczyt)
            **preview_browser_routes.routes(self),  # Przeglądarka: cele podglądu, bilet, sonda i zrzut (ramka: trasa z końcówką w ścieżce)
            **cloud_routes.trasy(self),  # Chmura: OVH, Cloudflare, Hugging Face S3, magazyny sieciowe (odczyty) i pobranie obiektu
            ("POST", "/api/danaco-config/podglad"): self._config_podglad,
            ("POST", "/api/danaco-config/podglad-zasobu"): self._config_podglad_zasobu,
            ("POST", "/api/terminal/otworz"): self._terminal_otworz,
            ("POST", "/api/terminal/wyjscie"): self._terminal_wyjscie,
            ("POST", "/api/terminal/wejscie"): self._terminal_wejscie,
            ("POST", "/api/terminal/rozmiar"): self._terminal_rozmiar,
            ("POST", "/api/terminal/zamknij"): self._terminal_zamknij,
            ("POST", "/api/sesja/aktywnosc"): self._aktywnosc,
            ("POST", "/api/wewnetrzne/akcja"): self._wewnetrzna,
            ("POST", "/api/maszyny/wyniki"): self._maszyny_wyniki_przygotuj,
            ("GET", "/api/maszyny/wyniki/plik"): self._maszyny_wyniki_plik,
            **{("GET", sciezka): lambda sciezka=sciezka: self._plik_aplikacji(sciezka) for sciezka in PLIKI_APLIKACJI},
        }

    def _przez_proxy(self) -> bool:
        return any(self.headers.get(naglowek) is not None for naglowek in NAGLOWKI_PROXY)

    def _odmowa_konta_probnego(self, sciezka: str) -> bool:
        """Konto próbne (rola „dowody”) dostaje 403 poza `trasa_dla_dowodow` i zawsze przez Caddy; odmowa trafia do dziennika usługi bez klucza."""
        klucz = self._klucz_sesji()
        if klucz is None or self.usluga.uwierzytelnianie.rola_sesji(klucz) != ROLA_DOWODY:
            return False
        if not self.przez_caddy and trasa_dla_dowodow(self.command, sciezka):
            return False
        dziennik.ostrzezenie(f"konto próbne: odmowa {self.command} {sciezka}")
        self._blad("brak-dostepu", "Konto próbne (dowody) tylko odczytuje widoki; ta czynność wymaga logowania właściciela.")
        return True

    def _zapisz_uzycie_tokenu(self, kod: int) -> None:
        """Każde użycie tokenu weryfikatora (także odrzucone i z nieważnym tokenem) trafia do dziennika akcji, czyli do Historii czynności: czas, ścieżka, kod HTTP;
        bez tokenu i nagłówków. Zapis idzie PRZED wysłaniem odpowiedzi (`_wyslij`), więc klient, który dostał odpowiedź, ma już ślad w dzienniku; raz na żądanie."""
        if self._uzycie_zapisane or not (self._weryfikator is not None or self._token_niewazny or self._powod_dziennika):
            return
        self._uzycie_zapisane = True
        powod = self._powod_dziennika or ("token-niewazny" if self._token_niewazny else None)
        wynik = f"odmowa:{powod}" if powod else ("ok" if kod < 400 else f"blad:{kod}")
        identyfikator = self._weryfikator.id if self._weryfikator is not None else "nieznany"
        dziennik.akcja("info" if wynik == "ok" else "ostrzezenie", zdarzenie=ZDARZENIE_WERYFIKATORA, zrodlo=self.zrodlo()[:64], wynik=wynik,
                       komunikat=f"weryfikator {identyfikator}, {self.command} HTTP {kod}",
                       cel={"sciezka": urlsplit(self.path).path[:300], "metoda": self.command, "kod_http": kod})

    def _odrzuc_tresc_weryfikatora(self) -> None:
        """Wczytuje (do 1 MiB) i odrzuca treść odrzucanego żądania: zamknięcie połączenia z nieprzeczytanymi danymi mogłoby zerwać odpowiedź 403."""
        dlugosc = self.headers.get("Content-Length", "")
        if not self._tresc_odczytana and _liczba_ascii(dlugosc):
            self._tresc_odczytana = True
            with contextlib.suppress(OSError, ValueError):
                self.rfile.read(min(int(dlugosc), 1024 * 1024))

    def _odmowa_weryfikatora(self, sciezka: str, kod: str, komunikat: str, grant: Grant | None) -> None:
        """Odmowa dla tokenu: powód idzie do dziennika (`_zapisz_uzycie_tokenu` w `_wyslij`), odpowiedź bez nagłówków CORS."""
        self._powod_dziennika = kod
        self._odrzuc_tresc_weryfikatora()
        self._blad(kod, komunikat, cors=False)

    def _odmow_weryfikatora(self, sciezka: str) -> bool:
        """Żądanie z tokenem weryfikatora (`Authorization: Bearer dvt1.…`): True, gdy odpowiedź odmowna już poszła.

        Kolejność: 1) adres z gniazda TCP musi być 127.0.0.1 albo ::1, a połączenie bezpośrednie (przez gniazdo Caddy nigdy: tam adres pochodzi z nagłówka,
        którego wiarygodność zależy od konfiguracji Caddy); 2) token musi być ważny (skrót, odwołanie, najwyżej 30 min); 3) metoda tylko GET i HEAD;
        4) trasa z listy odczytów. Dopiero potem zwykła obsługa, z `_weryfikator` ustawionym dla filtra odpowiedzi i dziennika."""
        klucz = self._klucz_sesji()
        if not looks_like_token(klucz):
            return False
        if self.przez_caddy or not verifier_policy.source_allowed(self.client_address[0] if self.client_address else None):
            self._odmowa_weryfikatora(sciezka, verifier_policy.ERROR_LOCAL_ONLY, "Token weryfikatora działa tylko z tego samego serwera (127.0.0.1).", None)
            return True
        magazyn = getattr(self.usluga, "weryfikator", None)
        grant = magazyn.check(klucz) if magazyn is not None else None
        if grant is None:
            # Nieznany, wygasły albo odwołany token nie daje dostępu, ale nie psuje tras bez sesji (strona wysyła klucz sesji w każdym żądaniu, także w /api/zdrowie):
            # dalej jak przy każdym nieważnym kluczu (trasa z sesją kończy się 401 `sesja-wygasla`), a próba trafia do dziennika.
            self._token_niewazny = True
            return False
        self._weryfikator = grant
        if self.command == "POST" and verifier_policy.post_read_route(sciezka):
            return self._odmow_odczytu_post(sciezka, grant)
        if not verifier_policy.method_allowed(self.command):
            self._odmowa_weryfikatora(sciezka, verifier_policy.ERROR_READ_ONLY, "Token weryfikatora tylko odczytuje (GET, HEAD); ta czynność zmienia stan.", grant)
            return True
        if not verifier_policy.route_allowed(sciezka):
            self._odmowa_weryfikatora(sciezka, verifier_policy.ERROR_ROUTE_DENIED, "Token weryfikatora nie ma dostępu do tej trasy.", grant)
            return True
        return False

    def _odmow_odczytu_post(self, sciezka: str, grant: Grant) -> bool:
        """Trasa POST z listy czystych odczytów (`verifier_policy.POST_READ_ROUTES`): treść JSON jest wczytywana tu, sprawdzana (dozwolony `odczyt`, ścieżki poza katalogiem
        punktu kopii) i przekazywana obsłudze bez ponownego czytania. True, gdy odpowiedź odmowna już poszła."""
        typ = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        dlugosc = self.headers.get("Content-Length", "")
        if typ != "application/json" or not _liczba_ascii(dlugosc) or int(dlugosc) > verifier_policy.MAKS_TRESC_POST_B:
            self._odmowa_weryfikatora(sciezka, "zle-zadanie", "Żądanie musi mieć typ application/json i długość do 64 KiB.", grant)
            return True
        surowe = self.rfile.read(int(dlugosc))
        self._tresc_odczytana = True
        try:
            dane = json.loads(surowe)
        except ValueError:
            self._odmowa_weryfikatora(sciezka, "zle-zadanie", "Treść żądania nie jest poprawnym JSON.", grant)
            return True
        kod = verifier_policy.post_body_error(sciezka, dane)
        if kod is not None:
            komunikat = ("Token weryfikatora nie ma dostępu do tej ścieżki." if kod == verifier_policy.ERROR_ROUTE_DENIED
                         else "Token weryfikatora tylko odczytuje; ten odczyt nie jest dozwolony.")
            self._odmowa_weryfikatora(sciezka, kod, komunikat, grant)
            return True
        self._tresc_wstepna = surowe
        return False

    def _obsluz(self) -> None:
        sciezka = urlsplit(self.path).path
        if self._przez_proxy() and not self.przez_caddy:
            self._blad("zrodlo-niedozwolone", "Usługa diagnostyki nie przyjmuje żądań przez proxy HTTP.", cors=False)
            return
        if self.przez_caddy and sciezka == "/api/wewnetrzne/akcja":
            self._blad("zrodlo-niedozwolone", "To polecenie można wysłać tylko z drugiego serwera.", cors=False)
            return
        if self._odmow_weryfikatora(sciezka):
            return
        if self._weryfikator is None and self.command not in ("GET", "POST"):
            # HEAD, PUT, PATCH i DELETE obsługuje tylko sesja weryfikatora (odpowiedź 403 albo odczyt bez treści); dla pozostałych bez zmian.
            self._zapisz_uzycie_tokenu(int(HTTPStatus.NOT_IMPLEMENTED))
            self.send_error(HTTPStatus.NOT_IMPLEMENTED, f"Unsupported method ({self.command!r})")
            return
        try:
            self._obsluz_trase(sciezka)
        finally:
            # Zwykle zapis poszedł już w `_wyslij`; tu tylko obsługa, która nie wysłała odpowiedzi (przerwane połączenie).
            self._zapisz_uzycie_tokenu(self._kod_odpowiedzi or 0)

    def _obsluz_trase(self, sciezka: str) -> None:
        metoda = "GET" if self.command == "HEAD" else self.command
        trasy = self._trasy()
        obsluga = trasy.get((metoda, sciezka)) or printer_routes.trasa_prefiksowa(self, metoda, sciezka) or preview_browser_routes.prefix_route(self, metoda, sciezka)
        if obsluga is None:
            if any(s == sciezka for _, s in trasy):
                self._blad("zla-metoda", "Ta ścieżka nie obsługuje tej metody.")
            else:
                self._blad("nie-ma", "Nie ma takiej strony.")
            return
        if self._odmowa_konta_probnego(sciezka):
            return
        try:
            obsluga()
        except BladAkcji as blad:
            self._blad(blad.kod, blad.komunikat, **blad.dodatkowe)
        except Exception as blad:  # noqa: BLE001 — klient nie dostaje śladu stosu, a wpis w dzienniku ma typ błędu
            dziennik.blad_zrodla(f"http:{sciezka}", blad)
            self._blad("blad-wykonania", "Wystąpił nieoczekiwany błąd. Szczegóły są w dzienniku usługi.")

    def do_GET(self) -> None:
        self._obsluz()

    def do_POST(self) -> None:
        self._obsluz()

    # HEAD, PUT, PATCH i DELETE obsługuje wyłącznie sesja tokenu weryfikatora (HEAD: odczyt bez treści; pozostałe: 403 `verifier-read-only`);
    # dla innych żądań `_obsluz` zostawia dotychczasową odpowiedź 501.
    def do_HEAD(self) -> None:
        self._obsluz()

    def do_PUT(self) -> None:
        self._obsluz()

    def do_PATCH(self) -> None:
        self._obsluz()

    def do_DELETE(self) -> None:
        self._obsluz()

    def do_OPTIONS(self) -> None:
        naglowki = [] if self._przez_proxy() and not self.przez_caddy else self._naglowki_cors()
        if not naglowki:
            self._blad("zrodlo-niedozwolone", "To źródło nie ma dostępu do API.", cors=False)
            return
        try:
            self.send_response(HTTPStatus.NO_CONTENT)
            for nazwa, wartosc in NAGLOWKI_STALE + tuple(naglowki):
                self.send_header(nazwa, wartosc)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return


class SerwerHTTP(ThreadingHTTPServer):
    """Serwer na jednym adresie IPv4; adres spoza interfejsów (WireGuard przed startem) wiąże dzięki IP_FREEBIND."""

    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def __init__(self, adres: tuple[str, int], usluga: Any, przez_caddy: bool = False) -> None:
        self.usluga = usluga
        self.przez_caddy = przez_caddy
        self._limit = threading.BoundedSemaphore(MAKS_POLACZEN)
        super().__init__(adres, Obsluga)

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.SOL_IP, IP_FREEBIND, 1)
        super().server_bind()

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._limit.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            # Wątek żądania nie wystartował (np. limit zadań jednostki), więc nie zwolni miejsca: bez tego po 64 takich błędach usługa nie przyjęłaby żadnego połączenia.
            self._limit.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._limit.release()


class SerwerHTTPGniazdo(socketserver.ThreadingUnixStreamServer):
    """Wejście Caddy przez gniazdo uniksowe: łączy się tylko Caddy (gniazdo 0660, grupa Caddy), więc nagłówkowi
    X-Forwarded-For od Caddy można ufać — proces lokalny bez tej grupy nie podszyje się pod adres z internetu."""

    daemon_threads = True
    request_queue_size = 32

    def __init__(self, sciezka: Path, usluga: Any, grupa: str) -> None:
        self.usluga = usluga
        self.przez_caddy = True
        self._limit = threading.BoundedSemaphore(MAKS_POLACZEN)
        sciezka.unlink(missing_ok=True)
        super().__init__(str(sciezka), Obsluga)
        self.sciezka = sciezka
        try:
            gid = grp.getgrnam(grupa).gr_gid
        except KeyError:
            gid = None
        grupa_ustawiona = False
        if gid is not None:
            try:
                # Root albo konto usługi z CAP_CHOWN ustawia też właściciela; bez tego proces zmienia tylko grupę (wolno, gdy do niej należy).
                os.chown(sciezka, 0 if moze_zmieniac_wlasciciela() else -1, gid)
                grupa_ustawiona = True
            except OSError as blad:
                dziennik.ostrzezenie(f"Gniazdo Caddy {sciezka}: nie udało się ustawić grupy „{grupa}” ({blad}); gniazdo zostaje 0600 "
                                     "i Caddy nie ma do niego dostępu — dodaj konto usługi do grupy (SupplementaryGroups).")
        elif grupa:
            dziennik.ostrzezenie(f"Gniazdo Caddy {sciezka}: grupa „{grupa}” nie istnieje; gniazdo zostaje 0600.")
        os.chmod(sciezka, 0o660 if grupa_ustawiona else 0o600)

    def get_request(self) -> tuple[Any, Any]:
        polaczenie, _ = self.socket.accept()
        return polaczenie, ("caddy", 0)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._limit.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._limit.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._limit.release()

    def server_close(self) -> None:
        super().server_close()
        self.sciezka.unlink(missing_ok=True)
