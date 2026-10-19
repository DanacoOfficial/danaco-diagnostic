"""Połączenia serwera w jednym miejscu: test → naprawa z zamkniętej listy → ponowny test.

Sprawdzane połączenia: SSH do każdego sąsiada (świeże połączenie, bez gniazda trwałego), sieć prywatna do sąsiadów
(`/api/zdrowie` ich usług), tunel WireGuard, komputer właściciela w tunelu, serwer SSH tego serwera, rozwiązywanie nazw,
GitHub przez HTTPS, Caddy oraz — na serwerze z rdzeniem — Danaco Too: API, WebSocket lokalny i publiczny (`/ws` odpowiada
wyzwaniem `auth.challenge`; test nie loguje się jako urządzenie i nie wysyła niczego poza zamknięciem połączenia).

Każde połączenie ma co najwyżej jedną naprawę z listy `NAPRAWY`. Moduł jest też modułem akcji w protokole `ModulAkcji` (`akcje/rejestr.py`, sekcja „Akcje” na końcu):
`testuj-polaczenia` to odczyt bez okna potwierdzenia, a `napraw-polaczenia` testuje, naprawia z listy i testuje ponownie. Tunel, wzorzec dostępu, sąsiadów, sondy
i restart usługi wstrzykuje `Akcje` przez `k.wspolpracownicy` (B.1 reguła 2: domena nie importuje warstwy wyżej ani innych domen). Test nie zmienia niczego
w systemie i nie zostawia wpisu w dzienniku napraw.
Wyniki nie zawierają sekretów: tylko nazwy, adresy, kody odpowiedzi i czasy.
"""

from __future__ import annotations

import base64
import concurrent.futures
import contextlib
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from ...rdzen.kontekst import SRODOWISKO_POLECEN, BladZrodla, Kontekst, iso, liczba_z_nazwa, polecenie_systemowe
from ...rdzen.opis_akcji import OpisAkcji
from ...uwierzytelnianie import BladAkcji
from ...ustawienia import Ustawienia
from .dostep_tunel import NAZWA_KOMPUTERA, PORT_SSH_KOMPUTERA, Tunel
from .sasiedzi import ssh_jako

AKCJA_TESTU = "testuj-polaczenia"
AKCJA_NAPRAWY = "napraw-polaczenia"
AKCJE = (AKCJA_TESTU, AKCJA_NAPRAWY)
ODCZYTU = (AKCJA_TESTU,)
POJEDYNCZO = (AKCJA_NAPRAWY,)
LIMIT_SSH_S = 15.0
LIMIT_HTTP_S = 5.0
LIMIT_TCP_S = 3.0
LIMIT_WS_S = 6.0
MAKS_ODPOWIEDZ_B = 64 * 1024
ADRES_RDZENIA_TOO = ("127.0.0.1", 18481)
HOST_PUBLICZNY_TOO = "too.danaco-group.pl"
JEDNOSTKA_TOO = "danaco-too.service"
JEDNOSTKI_CADDY = ("danaco-caddy.service", "caddy.service")
JEDNOSTKA_DNS = "systemd-resolved.service"
HOST_GITHUB = "github.com"
GUID_WEBSOCKET = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WZOR_ID_POLACZENIA = r"[a-z0-9][a-z0-9:._-]{0,79}"
WZOR_ID = WZOR_ID_POLACZENIA  # alias do fali 3
# Naprawy z zamkniętej listy: identyfikator → (co zrobi, ryzyko, cofnięcie).
NAPRAWY: dict[str, tuple[str, str, str]] = {
    "ssh-odnow": (
        "Zestawia połączenie SSH od nowa, a gdy sąsiad odpowiada w sieci prywatnej, prosi go o przywrócenie kluczy SSH ze swojego wzorca dostępu.",
        "niskie", "Przywrócone są tylko klucze ze wzorca tamtego serwera; obcych kluczy nic nie usuwa. Wzorzec zmienia się w obszarze Dostęp tamtego serwera.",
    ),
    "tunel-restart": (
        "Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z pozostałymi serwerami.",
        "srednie", "Restartu nie trzeba cofać; na kilka sekund przerywa ruch w tunelu (także stan sąsiadów na stronie).",
    ),
    "sshd-przywroc": (
        "Przywraca pliki ustawień serwera SSH ze wzorca dostępu (z kontrolą składni sshd -t) i przeładowuje go bez przerywania otwartych sesji.",
        "srednie", "Poprzednia treść plików wraca na miejsce przy błędzie; wzorzec zmienia się przyciskiem w obszarze Dostęp.",
    ),
    "dns-restart": (
        "Uruchamia ponownie usługę rozwiązywania nazw (systemd-resolved).", "niskie", "Restartu nie trzeba cofać.",
    ),
    "caddy-przeladuj": (
        "Przeładowuje ustawienia Caddy (bez przerywania działających połączeń).", "niskie", "Przeładowania nie trzeba cofać.",
    ),
    "too-restart": (
        "Uruchamia ponownie rdzeń Danaco Too (danaco-too.service); otwarte połączenia klientów wznowią się same.",
        "srednie", "Restartu nie trzeba cofać; trwające rozmowy z asystentem Too zostaną przerwane.",
    ),
}

NAZWY_NAPRAW = {
    "ssh-odnow": "Połącz od nowa, przywróć klucze", "tunel-restart": "Restart tunelu", "sshd-przywroc": "Przywróć ustawienia SSH",
    "dns-restart": "Restart DNS", "caddy-przeladuj": "Przeładuj Caddy", "too-restart": "Restart rdzenia Too",
}


@dataclass
class WynikPolaczenia:
    id: str
    grupa: str
    nazwa: str
    cel: str
    stan: str = "ok"
    wynik: str = ""
    czas_ms: float | None = None
    naprawa: str | None = None
    rada: str | None = None

    def jako_slownik(self) -> dict[str, Any]:
        opis = NAPRAWY.get(self.naprawa) if self.naprawa else None
        return {
            "id": self.id, "grupa": self.grupa, "nazwa": self.nazwa, "cel": self.cel, "stan": self.stan, "wynik": self.wynik,
            "czas_ms": None if self.czas_ms is None else round(self.czas_ms, 1),
            "naprawa": None if opis is None else {"id": self.naprawa, "nazwa": NAZWY_NAPRAW[self.naprawa], "opis": opis[0], "ryzyko": opis[1]},
            "rada": self.rada,
        }


def _ms(poczatek: float) -> float:
    return (time.monotonic() - poczatek) * 1000


Wynik = WynikPolaczenia  # alias do fali 3


def sprawdz_port(host: str, port: int, limit_s: float = LIMIT_TCP_S) -> tuple[bool, str]:
    try:
        with socket.create_connection((host, port), limit_s):
            return True, "port odpowiada"
    except OSError as blad:
        return False, _opis_bledu_sieci(blad)


def _opis_bledu_sieci(blad: BaseException) -> str:
    if isinstance(blad, socket.timeout | TimeoutError):
        return "brak odpowiedzi w wyznaczonym czasie"
    if isinstance(blad, ConnectionRefusedError):
        return "połączenie odrzucone (nic nie słucha na porcie)"
    if isinstance(blad, socket.gaierror):
        return "nie udało się rozwiązać nazwy"
    if isinstance(blad, ssl.SSLError):
        return "błąd TLS: " + (blad.reason or blad.__class__.__name__)
    return (getattr(blad, "strerror", None) or str(blad) or blad.__class__.__name__)[:200]


def pobierz_http(adres: str, sciezka: str, limit_s: float = LIMIT_HTTP_S) -> tuple[int | None, Any, str]:
    """Kod odpowiedzi, treść JSON (albo None) i opis; bez proxy i bez przekierowań."""
    czesci = urlsplit(adres)
    klasa = http.client.HTTPSConnection if czesci.scheme == "https" else http.client.HTTPConnection
    polaczenie = klasa(czesci.hostname or "", czesci.port, timeout=limit_s)
    try:
        polaczenie.request("GET", sciezka, headers={"Accept": "application/json", "User-Agent": "danaco-diagnostic"})
        odpowiedz = polaczenie.getresponse()
        tresc = odpowiedz.read(MAKS_ODPOWIEDZ_B)
    except (OSError, http.client.HTTPException) as blad:
        return None, None, _opis_bledu_sieci(blad)
    finally:
        polaczenie.close()
    try:
        dane = json.loads(tresc) if tresc else None
    except ValueError:
        dane = None
    return odpowiedz.status, dane, f"HTTP {odpowiedz.status}"


def _odczytaj(gniazdo: socket.socket, ile: int, bufor: bytes) -> bytes:
    """Dopełnia `bufor` do co najmniej `ile` bajtów z gniazda. Puste `recv` (serwer zamknął połączenie, np. po uciętej ramce) to
    `ConnectionResetError`, a nie pętla bez końca na 100 % procesora; łączny limit bajtów chroni przed zalaniem."""
    while len(bufor) < ile:
        if len(bufor) > MAKS_ODPOWIEDZ_B:
            raise ValueError("pierwsza wiadomość jest za duża")
        kawalek = gniazdo.recv(4096)
        if not kawalek:
            raise ConnectionResetError("połączenie zamknięte przed pierwszą wiadomością")
        bufor += kawalek
    return bufor


def uzgodnij_websocket(host: str, port: int, sciezka: str, tls: bool, limit_s: float = LIMIT_WS_S) -> tuple[bool, str]:
    """Uzgodnienie WebSocket (101 i poprawny Sec-WebSocket-Accept) i typ pierwszej wiadomości serwera; potem ramka zamknięcia."""
    try:
        gniazdo: socket.socket = socket.create_connection((host, port), limit_s)
    except OSError as blad:
        return False, _opis_bledu_sieci(blad)
    try:
        if tls:
            gniazdo = ssl.create_default_context().wrap_socket(gniazdo, server_hostname=host)
        gniazdo.settimeout(limit_s)
        klucz = base64.b64encode(os.urandom(16)).decode("ascii")
        gniazdo.sendall((
            f"GET {sciezka} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {klucz}\r\nSec-WebSocket-Version: 13\r\nOrigin: https://{HOST_PUBLICZNY_TOO}\r\n\r\n"
        ).encode("ascii"))
        bufor = b""
        while b"\r\n\r\n" not in bufor and len(bufor) < MAKS_ODPOWIEDZ_B:
            kawalek = gniazdo.recv(4096)
            if not kawalek:
                break
            bufor += kawalek
        naglowki, _, reszta = bufor.partition(b"\r\n\r\n")
        pierwszy = naglowki.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in pierwszy + " ":
            return False, f"serwer nie przełączył się na WebSocket ({pierwszy or 'brak odpowiedzi'})"
        oczekiwany = base64.b64encode(hashlib.sha1((klucz + GUID_WEBSOCKET).encode("ascii")).digest())
        if oczekiwany not in naglowki:
            return False, "niepoprawne potwierdzenie uzgodnienia WebSocket"
        reszta = _odczytaj(gniazdo, 2, reszta)
        dlugosc, przesuniecie = reszta[1] & 127, 2
        if dlugosc == 127:
            # Długość w 8 bajtach (ramki od 64 KiB) — pierwsza wiadomość serwera Too to krótkie wyzwanie, więc taka ramka to na pewno nie ono.
            return False, "pierwsza wiadomość jest za duża"
        if dlugosc == 126:
            reszta = _odczytaj(gniazdo, 4, reszta)
            dlugosc, przesuniecie = int.from_bytes(reszta[2:4], "big"), 4
        if dlugosc > MAKS_ODPOWIEDZ_B:
            return False, "pierwsza wiadomość jest za duża"
        reszta = _odczytaj(gniazdo, przesuniecie + dlugosc, reszta)
        try:
            rodzaj = json.loads(reszta[przesuniecie:przesuniecie + dlugosc]).get("type")
        except (ValueError, AttributeError):
            rodzaj = None
        with contextlib.suppress(OSError):
            gniazdo.sendall(b"\x88\x80" + os.urandom(4))
        if rodzaj != "auth.challenge":
            return False, f"pierwsza wiadomość to nie wyzwanie uwierzytelnienia ({rodzaj or 'nieczytelna'})"
        return True, "uzgodnienie 101 i wyzwanie uwierzytelnienia"
    except ValueError as blad:
        return False, str(blad)
    except (OSError, ssl.SSLError) as blad:
        return False, _opis_bledu_sieci(blad)
    finally:
        gniazdo.close()


def sprawdz_ssh(konto: str, alias: str, limit_s: float = LIMIT_SSH_S) -> tuple[bool, str]:
    """Świeże połączenie SSH (bez gniazda trwałego) z poleceniem `true`; pierwszy wiersz błędu klienta ssh jako opis."""
    polecenie = ssh_jako(konto, alias, "true", opcje=("-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ConnectTimeout=8"))
    try:
        wynik = subprocess.run(polecenie, capture_output=True, timeout=limit_s, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        return False, "brak odpowiedzi w wyznaczonym czasie"
    except OSError as blad:
        return False, _opis_bledu_sieci(blad)
    if wynik.returncode == 0:
        return True, "zalogowano kluczem"
    tekst = next((w.strip() for w in wynik.stderr.decode("utf-8", "replace").splitlines() if w.strip()), "")
    if "Permission denied" in tekst:
        return False, "odmowa logowania kluczem (Permission denied)"
    if "Host key verification failed" in tekst or "REMOTE HOST IDENTIFICATION" in tekst:
        return False, "klucz hosta sąsiada się nie zgadza"
    return False, (tekst or f"kod wyjścia {wynik.returncode}")[:200]


def rozwiaz_nazwe(nazwa: str = HOST_GITHUB) -> tuple[bool, str]:
    try:
        adresy = {a[4][0] for a in socket.getaddrinfo(nazwa, 443, type=socket.SOCK_STREAM)}
    except OSError as blad:
        return False, _opis_bledu_sieci(blad)
    return bool(adresy), f"{nazwa} → {len(adresy)} adr."


# Dawne nazwy sond — aliasy do fali 3.
tcp = sprawdz_port
http_get = pobierz_http
websocket = uzgodnij_websocket
ssh = sprawdz_ssh
dns = rozwiaz_nazwe


@dataclass
class Sondy:
    """Funkcje sprawdzające (do podmiany w testach)."""

    sprawdz_port: Callable[[str, int], tuple[bool, str]] = sprawdz_port
    pobierz_http: Callable[[str, str], tuple[int | None, Any, str]] = pobierz_http
    uzgodnij_websocket: Callable[[str, int, str, bool], tuple[bool, str]] = uzgodnij_websocket
    sprawdz_ssh: Callable[[str, str], tuple[bool, str]] = sprawdz_ssh
    rozwiaz_nazwe: Callable[[], tuple[bool, str]] = rozwiaz_nazwe
    wykonawca: Callable[[list[str], float], tuple[int, str]] = polecenie_systemowe
    tunel: Tunel | None = None
    jednostki: dict[str, str] = field(default_factory=dict)


def _stan_jednostki(sondy: Sondy, jednostka: str) -> tuple[str, str]:
    """(LoadState, ActiveState) jednostki; pamiętane w obrębie jednego testu."""
    if jednostka not in sondy.jednostki:
        kod, tekst = sondy.wykonawca(["systemctl", "show", "--no-pager", "-p", "LoadState,ActiveState", jednostka], 10.0)
        pola = dict(w.split("=", 1) for w in tekst.splitlines() if "=" in w) if kod == 0 else {}
        sondy.jednostki[jednostka] = pola.get("LoadState", "") + "|" + pola.get("ActiveState", "")
    ladowanie, _, aktywnosc = sondy.jednostki[jednostka].partition("|")
    return ladowanie, aktywnosc


def _jednostka_caddy(sondy: Sondy) -> str | None:
    return next((j for j in JEDNOSTKI_CADDY if _stan_jednostki(sondy, j)[0] == "loaded"), None)


def _zmierz(wynik: WynikPolaczenia, test: Callable[[], tuple[bool, str]], naprawa: str | None = None, rada: str | None = None, poziom_bledu: str = "blad") -> WynikPolaczenia:
    poczatek = time.monotonic()
    try:
        ok, opis = test()
    except Exception as blad:  # noqa: BLE001 — jeden zepsuty test nie może zatrzymać pozostałych
        ok, opis = False, f"błąd testu: {blad.__class__.__name__}"
    wynik.czas_ms, wynik.wynik = _ms(poczatek), opis
    if not ok:
        wynik.stan, wynik.naprawa, wynik.rada = poziom_bledu, naprawa, rada
    return wynik


def _test_sieci_prywatnej(adresy: tuple[str, ...], serwer: str, sondy: Sondy) -> tuple[bool, str]:
    if not adresy:
        return False, "brak adresu w sieci prywatnej w ustawieniach"
    opisy = []
    for adres in adresy:
        kod, dane, opis = sondy.pobierz_http(adres, "/api/zdrowie")
        if kod == 200 and isinstance(dane, dict) and dane.get("serwer") == serwer:
            return True, f"usługa odpowiada ({urlsplit(adres).hostname}, wersja {dane.get('wersja_programu') or '?'})"
        opisy.append(f"{urlsplit(adres).hostname}: {opis}")
    return False, "; ".join(opisy)


def _test_tunelu(tunel: Tunel) -> tuple[bool, str]:
    stan = tunel.stan()
    if not stan.get("skonfigurowany"):
        return True, "tunel nie jest używany na tym serwerze"
    return stan.get("poziom") == "ok", str(stan.get("tekst") or "")


def _test_komputera(tunel: Tunel, sondy: Sondy) -> tuple[bool, str]:
    adres = tunel.adres_peera(NAZWA_KOMPUTERA)
    if adres is None:
        return True, "komputer nie jest w ustawieniach tunelu"
    ok, opis = sondy.sprawdz_port(adres, PORT_SSH_KOMPUTERA)
    return ok, f"{adres}:{PORT_SSH_KOMPUTERA} — {opis}"


def _test_jednostki_i_portu(sondy: Sondy, jednostka: str, host: str, port: int) -> tuple[bool, str]:
    _, aktywnosc = _stan_jednostki(sondy, jednostka)
    if aktywnosc != "active":
        return False, f"usługa {jednostka}: {aktywnosc or 'nieznany stan'}"
    ok, opis = sondy.sprawdz_port(host, port)
    return ok, f"usługa działa, port {port}: {opis}"


def _test_api_too(sondy: Sondy) -> tuple[bool, str]:
    kod, dane, opis = sondy.pobierz_http(f"http://{ADRES_RDZENIA_TOO[0]}:{ADRES_RDZENIA_TOO[1]}", "/api/zdrowie")
    if kod == 200 and isinstance(dane, dict):
        return True, f"rdzeń odpowiada (wersja {dane.get('version') or '?'})"
    return False, opis


def _test_github(sondy: Sondy) -> tuple[bool, str]:
    kod, _, opis = sondy.pobierz_http("https://api.github.com", "/")
    return kod is not None and kod < 500, ("api.github.com: " + opis) if kod is not None else opis


def testuj(ustawienia: Ustawienia, sondy: Sondy | None = None, tylko: str | None = None) -> list[dict[str, Any]]:
    """Wyniki testów wszystkich połączeń tego serwera (albo jednego: `tylko`), w stałej kolejności; testy idą równolegle."""
    sondy = sondy or Sondy()
    tunel = sondy.tunel or Tunel(ustawienia, sondy.wykonawca)
    zadania: list[tuple[str, Callable[[], WynikPolaczenia]]] = []
    for s in ustawienia.sasiedzi:
        if s.wylaczony:
            continue
        if s.ssh:
            zadania.append((f"ssh:{s.serwer}", lambda s=s: _zmierz(
                WynikPolaczenia(f"ssh:{s.serwer}", "Serwery", f"SSH do serwera {s.serwer}", f"{s.ssh_konto}@{s.ssh}"), lambda: sondy.sprawdz_ssh(s.ssh_konto, s.ssh or ""),
                "ssh-odnow", "Gdy naprawa nie pomoże: sprawdź obszar Dostęp na serwerze " + s.serwer + " (klucze i ustawienia SSH).")))
        zadania.append((f"siec:{s.serwer}", lambda s=s: _zmierz(
            WynikPolaczenia(f"siec:{s.serwer}", "Serwery", f"Sieć prywatna do serwera {s.serwer}", ", ".join(urlsplit(a).hostname or a for a in s.adresy) or "—"),
            lambda: _test_sieci_prywatnej(s.adresy, s.serwer, sondy), "tunel-restart" if tunel.interfejs else None,
            "Gdy tunel działa, a usługa nie odpowiada: sprawdź usługę danaco-diagnostic na serwerze " + s.serwer + ".")))
    if tunel.interfejs:
        zadania.append(("tunel", lambda: _zmierz(WynikPolaczenia("tunel", "Tunele", f"Tunel {tunel.interfejs}", "WireGuard"), lambda: _test_tunelu(tunel), "tunel-restart")))
        if tunel.adres_peera(NAZWA_KOMPUTERA):
            zadania.append(("komputer", lambda: _zmierz(
                WynikPolaczenia("komputer", "Tunele", "Komputer właściciela", "SSH w tunelu"), lambda: _test_komputera(tunel, sondy), None,
                "Komputer sam nawiązuje połączenie: sprawdź, czy jest włączony i ma uruchomiony WireGuard.", "uwaga")))
    zadania.append(("sshd", lambda: _zmierz(
        WynikPolaczenia("sshd", "Usługi sieciowe", "Serwer SSH tego serwera", "port 22"), lambda: sondy.sprawdz_port("127.0.0.1", 22), "sshd-przywroc",
        "Gdy przywrócenie się nie uda: obszar Dostęp › Ustawienia SSH.")))
    zadania.append(("dns", lambda: _zmierz(WynikPolaczenia("dns", "Usługi sieciowe", "Rozwiązywanie nazw", HOST_GITHUB), sondy.rozwiaz_nazwe, "dns-restart")))
    zadania.append(("github", lambda: _zmierz(
        WynikPolaczenia("github", "Usługi sieciowe", "GitHub (HTTPS)", "api.github.com:443"), lambda: _test_github(sondy), None,
        "Połączenie wychodzące do GitHuba nie działa: sprawdź DNS i zaporę (ruch wychodzący 443).", "uwaga")))
    caddy = _jednostka_caddy(sondy)
    if caddy:
        zadania.append(("caddy", lambda: _zmierz(
            WynikPolaczenia("caddy", "Usługi sieciowe", "Serwer HTTPS (Caddy)", f"{caddy}, port 443"), lambda: _test_jednostki_i_portu(sondy, caddy, "127.0.0.1", 443), "caddy-przeladuj")))
    if _stan_jednostki(sondy, JEDNOSTKA_TOO)[0] == "loaded":
        host, port = ADRES_RDZENIA_TOO
        zadania.append(("too-api", lambda: _zmierz(WynikPolaczenia("too-api", "Danaco Too", "Rdzeń Danaco Too (API)", f"{host}:{port}/api/zdrowie"), lambda: _test_api_too(sondy), "too-restart")))
        zadania.append(("too-ws", lambda: _zmierz(
            WynikPolaczenia("too-ws", "Danaco Too", "WebSocket Too (lokalny)", f"ws://{host}:{port}/ws"), lambda: sondy.uzgodnij_websocket(host, port, "/ws", False), "too-restart")))
        zadania.append(("too-wss", lambda: _zmierz(
            WynikPolaczenia("too-wss", "Danaco Too", "WebSocket Too (publiczny)", f"wss://{HOST_PUBLICZNY_TOO}/ws"), lambda: sondy.uzgodnij_websocket(HOST_PUBLICZNY_TOO, 443, "/ws", True),
            "caddy-przeladuj" if caddy else None, "Gdy lokalny WebSocket działa, a publiczny nie: sprawdź witrynę too.danaco-group.pl w obszarze Witryny i DNS w Cloudflare.")))
    if tylko is not None:
        zadania = [z for z in zadania if z[0] == tylko]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(8, len(zadania)))) as pula:
        wyniki = list(pula.map(lambda z: z[1](), zadania))
    return [w.jako_slownik() for w in wyniki]


def podsumowanie(wyniki: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "razem": len(wyniki), "dziala": sum(1 for w in wyniki if w["stan"] == "ok"),
        "nie_dziala": sum(1 for w in wyniki if w["stan"] != "ok"),
        "do_naprawy": sum(1 for w in wyniki if w["stan"] != "ok" and w["naprawa"]),
    }


def opis_wyniku(w: dict[str, Any]) -> str:
    stan = "działa" if w["stan"] == "ok" else "nie działa"
    czas = f", {round(w['czas_ms'])} ms" if isinstance(w.get("czas_ms"), int | float) else ""
    return f"{w['nazwa']}: {stan} ({w['wynik']}{czas})"


# --- Akcje: moduł w protokole `ModulAkcji` (`akcje/rejestr.py`) -----------------------------------------------------------------------------------------


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    """Cel pusty (wszystkie połączenia) albo `{"polaczenie": <identyfikator>}` (jedno); obie akcje przyjmują ten sam kształt."""
    if cel in ({}, None):
        return {}
    if not isinstance(cel, dict) or set(cel) != {"polaczenie"} or not isinstance(cel["polaczenie"], str) or not re.fullmatch(WZOR_ID_POLACZENIA, cel["polaczenie"]):
        raise BladAkcji("zle-zadanie", "Połączenie trzeba wskazać identyfikatorem (polaczenie) albo nie podawać go wcale (wszystkie).")
    return {"polaczenie": cel["polaczenie"]}


def odpowiedz_testu(ustawienia: Ustawienia, sondy: Sondy, tylko: str | None = None) -> dict[str, Any]:
    """Odpowiedź testu połączeń tego serwera (wszystkich albo jednego): wyniki, podsumowanie i chwila sprawdzenia."""
    wyniki = testuj(ustawienia, sondy, tylko)
    return {"serwer": ustawienia.serwer, "sprawdzono": iso(time.time()), "polaczenia": wyniki, "podsumowanie": podsumowanie(wyniki)}


def _plan_naprawy(ustawienia: Ustawienia, sondy: Sondy, cel: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(wszystkie wyniki, do naprawy, bez automatycznej naprawy) z testu wykonanego teraz."""
    wyniki = testuj(ustawienia, sondy, cel.get("polaczenie"))
    if cel.get("polaczenie") and not wyniki:
        raise BladAkcji("cel-zmienil-sie", f"Na serwerze {ustawienia.serwer} nie ma połączenia {cel['polaczenie']}. Odśwież listę połączeń.")
    zle = [w for w in wyniki if w["stan"] != "ok"]
    return wyniki, [w for w in zle if w["naprawa"]], [w for w in zle if not w["naprawa"]]


def _przygotuj_naprawe(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    _, do_naprawy, bez_naprawy = _plan_naprawy(ustawienia, k.wspolpracownicy.sondy_polaczen(), cel)
    if not do_naprawy:
        if bez_naprawy:
            rady = " ".join(f"{w['nazwa']}: {w['rada'] or w['wynik']}" for w in bez_naprawy)
            raise BladAkcji("cel-niedozwolony", f"Niedziałające połączenia nie mają automatycznej naprawy. {rady}")
        raise BladAkcji("cel-niedozwolony", "Wszystkie sprawdzone połączenia działają — nie ma czego naprawiać.")
    naprawy = list(dict.fromkeys(w["naprawa"]["id"] for w in do_naprawy))
    ryzyka = [NAPRAWY[n][1] for n in naprawy]
    ryzyko = "srednie" if "srednie" in ryzyka else "niskie"
    ostrzezenia = [NAPRAWY[n][0] for n in naprawy]
    ostrzezenia.append("Po każdej naprawie połączenie jest sprawdzane ponownie; wynik i dziennik kroków pokażą się po wykonaniu.")
    if bez_naprawy:
        ostrzezenia.append("Bez automatycznej naprawy (zostają do decyzji): " + ", ".join(w["nazwa"] for w in bez_naprawy) + ".")
    szczegoly = [(w["nazwa"], f"{w['wynik']} → {w['naprawa']['opis']}") for w in do_naprawy]
    liczba = liczba_z_nazwa(len(do_naprawy), "połączenie", "połączenia", "połączeń")
    return OpisAkcji(
        f"Naprawić {liczba} na serwerze {ustawienia.serwer}?", ostrzezenia, ryzyko,
        "restart tunelu albo usługi przerywa na kilka sekund jej połączenia." if ryzyko == "srednie" else "naprawy nie przerywają pracy usług.",
        "", " ".join(dict.fromkeys(NAPRAWY[n][2] for n in naprawy)), szczegoly,
    )


def _wykonaj_jedna_naprawe(k: Kontekst, naprawa: str, wynik: dict[str, Any]) -> str:
    wsp = k.wspolpracownicy
    if naprawa == "ssh-odnow":
        serwer = wynik["id"].split(":", 1)[1]
        wsp.sasiedzi.rozlacz(serwer)
        try:
            komunikat = wsp.przywroc_klucze_zdalnie(serwer)
        except BladAkcji as blad:
            return f"Połączenie SSH z {serwer} zestawione od nowa; przywrócenie kluczy na {serwer} nie udało się: {blad.komunikat}"
        return f"Połączenie SSH z {serwer} zestawione od nowa; serwer {serwer}: {komunikat}"
    if naprawa == "tunel-restart":
        return " ".join(wsp.dostep.uruchom_tunel_ponownie())
    if naprawa == "sshd-przywroc":
        wiersze = wsp.dostep.przywroc_sshd()
        return " ".join(wiersze) if wiersze else "Ustawienia SSH zgadzają się ze wzorcem; nie było czego przywracać."
    if naprawa in ("dns-restart", "too-restart"):
        return wsp.restartuj_usluge(k, JEDNOSTKA_DNS if naprawa == "dns-restart" else JEDNOSTKA_TOO)
    if naprawa == "caddy-przeladuj":
        jednostka = _jednostka_caddy(Sondy(wykonawca=k.wykonawca))
        if jednostka is None:
            raise BladAkcji("blad-wykonania", "Na tym serwerze nie ma usługi Caddy.")
        kod, tekst = k.uruchom(["systemctl", "reload", jednostka], 60.0)
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Przeładowanie {jednostka} nie powiodło się: {tekst.strip()[:200] or f'kod {kod}'}.")
        return f"Ustawienia {jednostka} przeładowane."
    raise BladAkcji("akcja-nieznana", f"Nieznana naprawa połączenia: {naprawa}.")


def _napraw(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    wsp = k.wspolpracownicy
    wyniki, do_naprawy, _ = _plan_naprawy(ustawienia, wsp.sondy_polaczen(), cel)
    dziennik_krokow = [f"Test: {opis_wyniku(w)}" for w in wyniki if w["stan"] != "ok"]
    if not do_naprawy:
        return {"komunikat": "Połączenia działają albo nie mają automatycznej naprawy — nic nie zmieniono.", "wiersze": dziennik_krokow,
                "szczegoly": {"naprawione": 0, "bez_poprawy": 0}}
    wykonane: dict[str, str] = {}
    for w in do_naprawy:
        naprawa = w["naprawa"]["id"]
        klucz = naprawa + ("|" + w["id"] if naprawa == "ssh-odnow" else "")
        if klucz in wykonane:
            continue
        try:
            wykonane[klucz] = _wykonaj_jedna_naprawe(k, naprawa, w)
        except (BladAkcji, BladZrodla) as blad:
            wykonane[klucz] = "nie udało się: " + (blad.komunikat if isinstance(blad, BladAkcji) else str(blad))
        dziennik_krokow.append(f"Naprawa ({w['naprawa']['nazwa'].lower()}): {wykonane[klucz]}")
    naprawione, nadal = [], []
    for w in do_naprawy:
        po = None
        for proba in range(3):
            if proba:
                wsp.spij(2.0)
            po = testuj(ustawienia, wsp.sondy_polaczen(), w["id"])
            if po and po[0]["stan"] == "ok":
                break
        wynik_po = po[0] if po else {**w, "wynik": "połączenia nie ma już na liście"}
        dziennik_krokow.append(f"Ponowny test: {opis_wyniku(wynik_po)}")
        (naprawione if wynik_po["stan"] == "ok" else nadal).append(w["nazwa"])
    if nadal:
        komunikat = f"Naprawiono {len(naprawione)} z {len(do_naprawy)}; nadal nie działa: {', '.join(nadal)}."
    else:
        komunikat = "Naprawiono " + liczba_z_nazwa(len(naprawione), "połączenie", "połączenia", "połączeń") + "; ponowny test przeszedł."
    return {"komunikat": komunikat, "wiersze": dziennik_krokow, "szczegoly": {"naprawione": len(naprawione), "bez_poprawy": len(nadal)}}


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja in ODCZYTU:
        raise BladAkcji("zle-zadanie", "To czynność tylko do odczytu: nie wymaga potwierdzenia.")
    return _przygotuj_naprawe(k, ustawienia, cel)


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja == AKCJA_TESTU:
        return {"komunikat": "Sprawdzono połączenia.", "szczegoly": odpowiedz_testu(ustawienia, k.wspolpracownicy.sondy_polaczen(), cel.get("polaczenie"))}
    return _napraw(k, ustawienia, cel)
