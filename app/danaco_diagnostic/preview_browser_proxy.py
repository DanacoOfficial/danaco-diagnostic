"""Przeglądarka: wewnętrzne proxy podglądu (osadzenie strony produkcji albo przedsionka w ramce Diagnostic).

To nie jest otwarte proxy. Zasady, które pilnuje ten moduł (każda ma test w `testy/test_preview_browser_proxy.py`):

- Cel wyznacza bilet podpisany HMAC kluczem procesu (wystawiany tylko administratorowi, ważny 30 minut, związany z jednym hostem). Host musi
  być na liście dozwolonych (domeny z konfiguracji Caddy obu serwerów), sprawdzanej przy wystawieniu biletu i przy każdym żądaniu.
- SSRF: każdy host jest rozwiązywany DNS-em, a połączenie idzie wyłącznie na adres z tej odpowiedzi (bez ponownego rozwiązywania); adresy
  niepubliczne (pętla zwrotna, sieci prywatne, link-local, metadane chmury, multicast) są odrzucane. Przekierowań proxy nie śledzi:
  przekierowanie wraca do przeglądarki jako nowe żądanie przez proxy, więc przechodzi tę samą kontrolę.
- Tylko GET i HEAD, tylko https (port 443), limit czasu 15 s i rozmiaru 12 MiB (3 MiB dla HTML i CSS, które są przepisywane).
- Basic-auth dokładany po stronie serwera wyłącznie dla witryn, których Caddy używa poświadczenia znanego backendowi (`previews`); wartość
  nigdy nie trafia do odpowiedzi, dziennika ani komunikatów błędów. Ciasteczek Diagnostic proxy nie czyta ani nie przekazuje dalej;
  ciasteczek serwera docelowego nie zapisuje (`Set-Cookie` jest usuwany).
- Nagłówki blokujące ramkę (`X-Frame-Options`, `frame-ancestors` w `Content-Security-Policy`) są usuwane WYŁĄCZNIE w odpowiedzi proxy.
  Odpowiedź dostaje `Content-Security-Policy: sandbox …` bez `allow-same-origin`: strona z podglądu ma nieprzejrzystą domenę, więc nie sięgnie do
  sesji ani pamięci Diagnostic, także po otwarciu adresu proxy w osobnej karcie.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from typing import Any
from urllib.parse import quote, urlsplit

PREFIKS_RAMKI = "/api/przegladarka/ramka/"
SCIEZKA_WEWNETRZNA = "__dpb/"
PARAMETR_ODSWIEZENIA = "_dpb"
WAZNOSC_BILETU_S = 1800
WAZNOSC_BILETU_ZRZUTU_S = 240
LIMIT_POLACZENIA_S = 5.0
LIMIT_CALKOWITY_S = 15.0
LIMIT_ROZMIARU_B = 12 * 1024 * 1024
LIMIT_ROZMIARU_PRZEPISYWANEGO_B = 3 * 1024 * 1024
MAKS_ROWNOLEGLYCH = 12
MAKS_DLUGOSC_CELU = 2048
KLIENT = "DanacoDiagnostic-Przegladarka/1"
CSP_PIASKOWNICY = "sandbox allow-scripts allow-forms allow-popups"
TYPY_PRZEPISYWANE = ("text/html", "application/xhtml+xml")
TYP_CSS = "text/css"
# Nagłówki odpowiedzi serwera docelowego przekazywane przeglądarce (reszta jest odrzucana); `Location` i `Content-Security-Policy` przechodzą przez obróbkę.
NAGLOWKI_PRZEKAZYWANE = ("content-type", "content-language", "last-modified", "content-encoding")
# Nagłówki, których usunięcie widać w sondzie (dowód, że proxy zdjęło blokadę ramki, a nie że serwer jej nie wysłał).
NAGLOWKI_BLOKUJACE_RAMKE = ("x-frame-options", "content-security-policy")
WZOR_BILETU = re.compile(r"^[A-Za-z0-9_-]{20,400}\.[A-Za-z0-9_-]{43}$")
WZOR_ZNAKOW_STERUJACYCH = re.compile(r"[\x00-\x20\x7f]")
WZOR_ATRYBUTU_URL = re.compile(r"""(?P<przed>\b(?:href|src|action|formaction|poster|background|data-src|data-href|longdesc|cite)\s*=\s*)(?P<q>["'])(?P<wartosc>[^"'<>]*?)(?P=q)""", re.IGNORECASE)
WZOR_SRCSET = re.compile(r"""(?P<przed>\bsrcset\s*=\s*)(?P<q>["'])(?P<wartosc>[^"'<>]*?)(?P=q)""", re.IGNORECASE)
WZOR_BASE = re.compile(r"<base\b[^>]*>", re.IGNORECASE)
WZOR_ODSWIEZANIA = re.compile(r"""(<meta\b[^>]*http-equiv\s*=\s*["']?refresh["']?[^>]*content\s*=\s*["'][^"']*?url\s*=\s*)([^"']+)(["'])""", re.IGNORECASE)
WZOR_CSS_URL = re.compile(r"""url\(\s*(?P<q>["']?)(?P<wartosc>[^)"']+)(?P=q)\s*\)""", re.IGNORECASE)
WZOR_CSS_IMPORT = re.compile(r"""(@import\s+)(?P<q>["'])(?P<wartosc>[^"']+)(?P=q)""", re.IGNORECASE)
WZOR_CHARSET = re.compile(r"charset\s*=\s*[\"']?([A-Za-z0-9_.:-]+)", re.IGNORECASE)
WZOR_HEAD = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
WZOR_DOKUMENTU = re.compile(r"<html\b[^>]*>|<!doctype[^>]*>", re.IGNORECASE)


class BladProxy(Exception):
    """Odmowa albo błąd proxy: `kod` jak w kontrakcie API (`serwer.STATUSY_BLEDOW`), `komunikat` po polsku bez sekretów."""

    def __init__(self, kod: str, komunikat: str, status: int = 400) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat
        self.status = status


# --- bilety --------------------------------------------------------------------------------------------------------

def _b64(dane: bytes) -> str:
    return base64.urlsafe_b64encode(dane).decode("ascii").rstrip("=")


def _b64_dekoduj(tekst: str) -> bytes:
    return base64.urlsafe_b64decode(tekst + "=" * (-len(tekst) % 4))


def wystaw_bilet(klucz: bytes, host: str, teraz: float, wazny_s: int = WAZNOSC_BILETU_S) -> tuple[str, float]:
    """Bilet `<ładunek>.<podpis>`: host, termin ważności i losowy znacznik; podpis HMAC-SHA256 kluczem procesu."""
    wygasa = teraz + wazny_s
    ladunek = _b64(json.dumps({"h": host, "e": int(wygasa)}, separators=(",", ":")).encode("utf-8"))
    return ladunek + "." + _b64(hmac.new(klucz, ladunek.encode("ascii"), hashlib.sha256).digest()), wygasa


def sprawdz_bilet(klucz: bytes, bilet: str, teraz: float) -> str:
    """Host z ważnego biletu; zły format, podpis albo termin kończą się odmową bez ujawniania powodu."""
    odmowa = BladProxy("bilet-niewazny", "Bilet podglądu wygasł albo jest niepoprawny. Odśwież podgląd.", 410)
    if not isinstance(bilet, str) or not WZOR_BILETU.match(bilet):
        raise odmowa
    ladunek, _, podpis = bilet.partition(".")
    oczekiwany = _b64(hmac.new(klucz, ladunek.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(oczekiwany, podpis):
        raise odmowa
    try:
        dane = json.loads(_b64_dekoduj(ladunek))
        host, wygasa = dane["h"], int(dane["e"])
    except (ValueError, KeyError, TypeError):
        raise odmowa from None
    if not isinstance(host, str) or wygasa < teraz:
        raise odmowa
    return host


# --- kontrola adresów (SSRF) ----------------------------------------------------------------------------------------

def adres_publiczny(ip: str) -> bool:
    """Czy adres jest publicznie routowalny: odrzuca pętlę zwrotną, sieci prywatne i współdzielone, link-local (też metadane chmury 169.254.169.254),
    multicast, nieokreślone i zarezerwowane; adresy IPv4 odwzorowane w IPv6 są oceniane jako IPv4."""
    try:
        adres = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(adres, ipaddress.IPv6Address) and adres.ipv4_mapped is not None:
        adres = adres.ipv4_mapped
    return adres.is_global and not (adres.is_multicast or adres.is_unspecified or adres.is_loopback or adres.is_link_local or adres.is_private or adres.is_reserved)


def rozwiaz_host(host: str, rozwiaz: Callable[..., list] = socket.getaddrinfo, dopusc_niepubliczne: bool = False) -> list[str]:
    """Adresy IP hosta (najpierw IPv4); każdy musi być publiczny, inaczej odmowa — jeden adres wewnętrzny w odpowiedzi DNS wystarcza do odrzucenia."""
    try:
        wpisy = rozwiaz(host, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise BladProxy("serwer-niedostepny", "Nie udało się rozwiązać nazwy hosta podglądu.", 502) from None
    adresy = sorted({w[4][0] for w in wpisy}, key=lambda a: (":" in a, a))
    if not adresy:
        raise BladProxy("serwer-niedostepny", "Host podglądu nie ma adresu IP.", 502)
    if not dopusc_niepubliczne and not all(adres_publiczny(a) for a in adresy):
        raise BladProxy("cel-niedozwolony", "Nazwa hosta wskazuje adres spoza internetu publicznego; proxy podglądu go nie obsługuje.", 409)
    return adresy


class _PolaczenieHttps(http.client.HTTPSConnection):
    """Połączenie TLS z adresem IP z już sprawdzonej odpowiedzi DNS, ale z nazwą hosta w SNI, weryfikacji certyfikatu i nagłówku Host (bez drugiego rozwiązywania nazw)."""

    def __init__(self, host: str, ip: str, limit_s: float) -> None:
        super().__init__(host, 443, timeout=limit_s, context=ssl.create_default_context())
        self._ip = ip

    def connect(self) -> None:
        surowe = socket.create_connection((self._ip, 443), timeout=self.timeout)
        self.sock = self._context.wrap_socket(surowe, server_hostname=self.host)


def polacz_https(host: str, ip: str, limit_s: float) -> http.client.HTTPSConnection:
    return _PolaczenieHttps(host, ip, limit_s)


# --- obróbka odpowiedzi ---------------------------------------------------------------------------------------------

def prefiks_biletu(bilet: str) -> str:
    return f"{PREFIKS_RAMKI}{bilet}/"


def przepisz_url(wartosc: str, host: str, prefiks: str) -> str:
    """Adres z treści strony → adres przez proxy, gdy wskazuje ten sam host (od korzenia, protokół-względny albo bezwzględny); inne zostają bez zmian."""
    tekst = wartosc.strip()
    if tekst.startswith("//"):
        czesci = urlsplit("https:" + tekst)
        if (czesci.hostname or "").lower() != host:
            return wartosc
        return prefiks + (czesci.path or "/").lstrip("/") + (("?" + czesci.query) if czesci.query else "") + (("#" + czesci.fragment) if czesci.fragment else "")
    if tekst.startswith("/"):
        return prefiks + tekst[1:]
    m = re.match(r"^https?://([^/?#:]+)(?::\d+)?(/[^?#]*)?(\?[^#]*)?(#.*)?$", tekst, re.IGNORECASE)
    if m and m.group(1).lower() == host:
        return prefiks + (m.group(2) or "/").lstrip("/") + (m.group(3) or "") + (m.group(4) or "")
    return wartosc


def przepisz_css(tekst: str, host: str, prefiks: str) -> str:
    def zamien_url(m: re.Match) -> str:
        return f"url({m.group('q')}{przepisz_url(m.group('wartosc'), host, prefiks)}{m.group('q')})"

    def zamien_import(m: re.Match) -> str:
        return f"{m.group(1)}{m.group('q')}{przepisz_url(m.group('wartosc'), host, prefiks)}{m.group('q')}"

    return WZOR_CSS_IMPORT.sub(zamien_import, WZOR_CSS_URL.sub(zamien_url, tekst))


def _przepisz_srcset(m: re.Match, host: str, prefiks: str) -> str:
    kandydaci = []
    for pozycja in m.group("wartosc").split(","):
        czesci = pozycja.strip().split(None, 1)
        if czesci:
            czesci[0] = przepisz_url(czesci[0], host, prefiks)
            kandydaci.append(" ".join(czesci))
    return f"{m.group('przed')}{m.group('q')}{', '.join(kandydaci)}{m.group('q')}"


def skrypt_synchronizacji(prefiks: str) -> str:
    """Skrypt wstrzykiwany do stron HTML (osobny plik `__dpb/sync.js`, bo CSP strony może blokować skrypty w treści): zgłasza oknu nadrzędnemu gotowość,
    przewinięcie (jako ułamek) i bieżący adres (ścieżkę na hoście), a na polecenie ustawia przewinięcie. Rozmawia tylko z oknem nadrzędnym."""
    return (
        "(function(){var p=window.parent;if(!p||p===window)return;var P=" + json.dumps(prefiks) + ",ign=false;"
        "function max(){var d=document.documentElement,b=document.body;return Math.max(d.scrollHeight,b?b.scrollHeight:0)-window.innerHeight;}"
        "function ad(){var s=location.pathname;if(s.indexOf(P)===0)s=s.slice(P.length-1);return s+location.search;}"
        "function wy(t,x){x.danacoPrzegladarka=1;x.typ=t;try{p.postMessage(x,'*');}catch(e){}}"
        "window.addEventListener('scroll',function(){if(ign)return;var m=max();wy('przewin',{ulamek:m>0?window.scrollY/m:0});},{passive:true});"
        "window.addEventListener('message',function(e){var d=e.data;if(e.source!==p||!d||d.danacoPrzegladarka!==1||d.typ!=='ustaw')return;"
        "ign=true;window.scrollTo(0,Math.round(max()*Math.min(1,Math.max(0,Number(d.ulamek)||0))));setTimeout(function(){ign=false;},80);});"
        "wy('gotowy',{adres:ad(),tytul:String(document.title||'').slice(0,200)});})();\n"
    )


def przepisz_html(tekst: str, host: str, prefiks: str) -> str:
    """HTML strony przez proxy: adresy od korzenia i bezwzględne na ten sam host wskazują proxy, `<base>` i odświeżenie meta też; do `<head>` trafia skrypt synchronizacji."""
    def zamien(m: re.Match) -> str:
        return f"{m.group('przed')}{m.group('q')}{escape(przepisz_url(m.group('wartosc').replace('&amp;', '&'), host, prefiks), quote=False)}{m.group('q')}"

    wynik = WZOR_ATRYBUTU_URL.sub(zamien, tekst)
    wynik = WZOR_SRCSET.sub(lambda m: _przepisz_srcset(m, host, prefiks), wynik)
    wynik = WZOR_ODSWIEZANIA.sub(lambda m: m.group(1) + przepisz_url(m.group(2), host, prefiks) + m.group(3), wynik)
    wynik = WZOR_CSS_URL.sub(lambda m: f"url({m.group('q')}{przepisz_url(m.group('wartosc'), host, prefiks)}{m.group('q')})", wynik)
    wynik = WZOR_CSS_IMPORT.sub(lambda m: f"{m.group(1)}{m.group('q')}{przepisz_url(m.group('wartosc'), host, prefiks)}{m.group('q')}", wynik)
    wstawka = f'<script src="{prefiks}{SCIEZKA_WEWNETRZNA}sync.js"></script>'
    glowa = WZOR_HEAD.search(wynik)
    if glowa:
        return wynik[:glowa.end()] + wstawka + wynik[glowa.end():]
    dokument = WZOR_DOKUMENTU.search(wynik)
    return (wynik[:dokument.end()] + wstawka + wynik[dokument.end():]) if dokument else wstawka + wynik


def oczysc_csp(naglowek: str) -> str:
    """Polityka treści serwera docelowego bez `frame-ancestors` (blokuje ramkę), `sandbox` (zastępuje ją polityka proxy), `report-uri` i `report-to`."""
    dyrektywy = [d.strip() for d in naglowek.split(";") if d.strip()]
    return "; ".join(d for d in dyrektywy if d.split(None, 1)[0].lower() not in ("frame-ancestors", "sandbox", "report-uri", "report-to"))


def przepisz_location(lokalizacja: str, host: str, prefiks: str, bilet_dla_hosta: Callable[[str], str | None]) -> str | None:
    """Nowe `Location`: ten sam host → przez proxy; inny host z listy → przez proxy z jego biletem; inny → None (odmowa)."""
    tekst = lokalizacja.strip()
    if WZOR_ZNAKOW_STERUJACYCH.search(tekst):
        return None
    if tekst.startswith("//") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", tekst):
        czesci = urlsplit("https:" + tekst if tekst.startswith("//") else tekst)
        if czesci.scheme not in ("http", "https") or not czesci.hostname:
            return None
        cel = czesci.hostname.lower()
        sciezka = (czesci.path or "/").lstrip("/") + (("?" + czesci.query) if czesci.query else "") + (("#" + czesci.fragment) if czesci.fragment else "")
        if cel == host:
            return prefiks + sciezka
        bilet = bilet_dla_hosta(cel)
        return None if bilet is None else prefiks_biletu(bilet) + sciezka
    if tekst.startswith("/"):
        return prefiks + tekst[1:]
    return tekst  # względny: przeglądarka rozwiąże go względem adresu proxy


def strona_bledu(status: int, tytul: str, opis: str) -> bytes:
    return (f'<!doctype html><html lang="pl"><head><meta charset="utf-8"><title>{escape(tytul)}</title>'
            '<style>body{font:16px/1.5 system-ui,sans-serif;margin:2rem;color:#1d2733;max-width:40rem}h1{font-size:1.25rem}code{background:#eef2f6;padding:0 .25rem}</style></head>'
            f"<body><h1>{escape(tytul)}</h1><p>{escape(opis)}</p><p><code>HTTP {status}</code></p></body></html>").encode("utf-8")


# --- pobranie ----------------------------------------------------------------------------------------------------

@dataclass
class Odpowiedz:
    status: int
    typ: str
    tresc: bytes
    naglowki: list[tuple[str, str]] = field(default_factory=list)
    czas_ms: int = 0
    rozmiar_b: int = 0
    usuniete_naglowki: list[str] = field(default_factory=list)
    przekierowanie: str | None = None
    uwierzytelnienie_uzyte: bool = False
    lokalizacja: str | None = None
    przekierowanie_zablokowane: bool = False


def _dekoduj_tresc(tresc: bytes, kodowanie: str, limit: int) -> bytes:
    if kodowanie in ("", "identity"):
        return tresc
    if kodowanie not in ("gzip", "x-gzip", "deflate"):
        raise BladProxy("za-duzy", "Serwer docelowy użył kodowania treści, którego proxy nie obsługuje.", 502)
    dekoder = zlib.decompressobj(zlib.MAX_WBITS | 32 if kodowanie != "deflate" else zlib.MAX_WBITS)
    try:
        wynik = dekoder.decompress(tresc, limit + 1)
    except zlib.error:
        raise BladProxy("blad-systemu", "Odpowiedź serwera docelowego jest uszkodzona (kodowanie treści).", 502) from None
    if len(wynik) > limit:
        raise BladProxy("za-duzy", "Odpowiedź serwera docelowego jest zbyt duża.", 502)
    return wynik


def _kodowanie_tekstu(typ: str, poczatek: bytes) -> str:
    m = WZOR_CHARSET.search(typ) or WZOR_CHARSET.search(poczatek[:2048].decode("latin-1"))
    nazwa = (m.group(1) if m else "utf-8").lower()
    try:
        "".encode(nazwa)
    except LookupError:
        return "utf-8"
    return nazwa


class Proxy:
    """Pobranie strony z hosta z listy dozwolonych i przygotowanie odpowiedzi do osadzenia w ramce.

    `hosty`: wywołanie zwracające słownik host → opis witryny (atrybuty `poswiadczenie`, `uwierzytelnienie`); `poswiadczenia`: nazwa → (login, hasło)
    albo None; `rozwiaz` i `polacz` podmieniają testy (siatka, połączenie)."""

    def __init__(self, hosty: Callable[[], dict[str, Any]], poswiadczenia: Callable[[str], tuple[str, str] | None], klucz: bytes,
                 rozwiaz: Callable[..., list] = socket.getaddrinfo, polacz: Callable[[str, str, float], Any] = polacz_https,
                 zegar: Callable[[], float] = time.time, dopusc_niepubliczne: bool = False) -> None:
        self._hosty = hosty
        self._poswiadczenia = poswiadczenia
        self._klucz = klucz
        self._rozwiaz = rozwiaz
        self._polacz = polacz
        self._zegar = zegar
        self._dopusc_niepubliczne = dopusc_niepubliczne
        self._limit = threading.BoundedSemaphore(MAKS_ROWNOLEGLYCH)

    # bilety
    def witryna(self, host: str) -> Any:
        wpis = self._hosty().get(host.lower())
        if wpis is None:
            raise BladProxy("cel-niedozwolony", "Ten adres nie jest na liście dozwolonych adresów Danaco (konfiguracja Caddy).", 409)
        return wpis

    def wystaw(self, host: str, wazny_s: int = WAZNOSC_BILETU_S) -> tuple[str, float]:
        self.witryna(host)
        return wystaw_bilet(self._klucz, host.lower(), self._zegar(), wazny_s)

    def pobierz_adres(self, host: str, sciezka: str, metoda: str = "GET") -> Odpowiedz:
        """Pobranie bez udziału przeglądarki (sonda: kod odpowiedzi i czas): krótki bilet własny, te same kontrole co w ramce."""
        bilet, _ = self.wystaw(host, 60)
        return self.pobierz(bilet, sciezka, metoda)

    def host_z_biletu(self, bilet: str) -> str:
        host = sprawdz_bilet(self._klucz, bilet, self._zegar())
        self.witryna(host)
        return host

    # pobranie
    def pobierz(self, bilet: str, sciezka: str, metoda: str = "GET", naglowki_klienta: dict[str, str] | None = None) -> Odpowiedz:
        """Odpowiedź serwera docelowego dla ścieżki z zapytaniem (`/a/b?c=d`) w formie gotowej do wysłania przeglądarce."""
        if metoda not in ("GET", "HEAD"):
            raise BladProxy("zla-metoda", "Podgląd przez proxy obsługuje tylko odczyt (GET i HEAD).", 405)
        host = self.host_z_biletu(bilet)
        wpis = self.witryna(host)
        cel = self._cel(sciezka)
        if not self._limit.acquire(blocking=False):
            raise BladProxy("terminal-limit", "Zbyt wiele równoległych pobrań podglądu. Spróbuj za chwilę.", 429)
        try:
            return self._pobierz(bilet, host, wpis, cel, metoda, naglowki_klienta or {})
        finally:
            self._limit.release()

    @staticmethod
    def _cel(sciezka: str) -> str:
        if not sciezka.startswith("/") or len(sciezka) > MAKS_DLUGOSC_CELU or WZOR_ZNAKOW_STERUJACYCH.search(sciezka) or "\\" in sciezka:
            raise BladProxy("sciezka-niepoprawna", "Ścieżka strony jest niepoprawna.", 400)
        sciezka_bez, _, zapytanie = sciezka.partition("?")
        pozostale = "&".join(p for p in zapytanie.split("&") if p and p.split("=", 1)[0] != PARAMETR_ODSWIEZENIA)
        return sciezka_bez + (("?" + pozostale) if pozostale else "")

    def _naglowki_zadania(self, wpis: Any, klient: dict[str, str]) -> tuple[dict[str, str], bool]:
        naglowki = {"User-Agent": KLIENT, "Accept": klient.get("Accept", "*/*")[:200], "Accept-Encoding": "identity", "Connection": "close"}
        jezyk = klient.get("Accept-Language")
        if jezyk:
            naglowki["Accept-Language"] = jezyk[:100]
        uzyte = False
        if getattr(wpis, "uwierzytelnienie", "brak") != "brak" and getattr(wpis, "poswiadczenie", None):
            dane = self._poswiadczenia(wpis.poswiadczenie)
            if dane is not None:
                naglowki["Authorization"] = "Basic " + base64.b64encode(f"{dane[0]}:{dane[1]}".encode("utf-8")).decode("ascii")
                uzyte = True
        return naglowki, uzyte

    def _pobierz(self, bilet: str, host: str, wpis: Any, cel: str, metoda: str, klient: dict[str, str]) -> Odpowiedz:
        adresy = rozwiaz_host(host, self._rozwiaz, self._dopusc_niepubliczne)
        naglowki, uzyte = self._naglowki_zadania(wpis, klient)
        poczatek = time.monotonic()
        ostatni_blad = "brak połączenia"
        for ip in adresy[:3]:
            polaczenie = self._polacz(host, ip, LIMIT_POLACZENIA_S)
            try:
                polaczenie.request(metoda, cel, headers=naglowki)
                odp = polaczenie.getresponse()
                return self._opracuj(bilet, host, odp, metoda, poczatek, uzyte)
            except BladProxy:
                raise
            except (OSError, http.client.HTTPException, ssl.SSLError) as blad:
                ostatni_blad = type(blad).__name__
                continue
            finally:
                polaczenie.close()
        raise BladProxy("serwer-niedostepny", f"Nie udało się pobrać strony z hosta podglądu ({ostatni_blad}).", 502)

    def _czytaj(self, odp: Any, poczatek: float, limit: int) -> bytes:
        kawalki, suma = [], 0
        while True:
            if time.monotonic() - poczatek > LIMIT_CALKOWITY_S:
                raise BladProxy("limit-czasu", "Pobranie strony przekroczyło limit czasu.", 504)
            kawalek = odp.read(64 * 1024)
            if not kawalek:
                return b"".join(kawalki)
            suma += len(kawalek)
            if suma > limit:
                raise BladProxy("za-duzy", "Odpowiedź serwera docelowego jest zbyt duża.", 502)
            kawalki.append(kawalek)

    def _opracuj(self, bilet: str, host: str, odp: Any, metoda: str, poczatek: float, uzyte: bool) -> Odpowiedz:
        naglowki_zrodlowe = {k.lower(): v for k, v in odp.getheaders()}
        typ = naglowki_zrodlowe.get("content-type", "application/octet-stream")
        typ_bazowy = typ.split(";")[0].strip().lower()
        przepisywany = typ_bazowy in TYPY_PRZEPISYWANE or typ_bazowy == TYP_CSS
        kodowanie = naglowki_zrodlowe.get("content-encoding", "").strip().lower()
        surowa = b"" if metoda == "HEAD" else self._czytaj(odp, poczatek, LIMIT_ROZMIARU_PRZEPISYWANEGO_B if przepisywany else LIMIT_ROZMIARU_B)
        wynik_naglowki: list[tuple[str, str]] = []
        usuniete = [n for n in NAGLOWKI_BLOKUJACE_RAMKE if n in naglowki_zrodlowe and n != "content-security-policy"]
        csp = naglowki_zrodlowe.get("content-security-policy")
        if csp is not None and "frame-ancestors" in csp.lower():
            usuniete.append("content-security-policy: frame-ancestors")
        tresc = surowa
        if kodowanie and (przepisywany or kodowanie in ("gzip", "x-gzip", "deflate")) and surowa:
            tresc = _dekoduj_tresc(surowa, kodowanie, LIMIT_ROZMIARU_PRZEPISYWANEGO_B if przepisywany else LIMIT_ROZMIARU_B)
            kodowanie = ""
        prefiks = prefiks_biletu(bilet)
        if przepisywany and tresc:
            kodowanie_tekstu = _kodowanie_tekstu(typ, tresc)
            try:
                tekst = tresc.decode(kodowanie_tekstu)
            except (UnicodeDecodeError, LookupError):
                kodowanie_tekstu, tekst = "latin-1", tresc.decode("latin-1")
            tekst = przepisz_css(tekst, host, prefiks) if typ_bazowy == TYP_CSS else przepisz_html(tekst, host, prefiks)
            tresc = tekst.encode(kodowanie_tekstu, errors="replace")
        for nazwa in NAGLOWKI_PRZEKAZYWANE:
            wartosc = naglowki_zrodlowe.get(nazwa)
            # Kodowanie treści zostaje tylko wtedy, gdy proxy nie rozpakowało treści (typy bez przepisywania, np. pliki br).
            if wartosc is None or (nazwa == "content-encoding" and not kodowanie):
                continue
            wynik_naglowki.append((nazwa, wartosc))
        przekierowanie, zablokowane = None, False
        lokalizacja = naglowki_zrodlowe.get("location")
        if lokalizacja is not None and 300 <= odp.status < 400:
            przekierowanie = przepisz_location(lokalizacja, host, prefiks, self._bilet_dla_hosta)
            zablokowane = przekierowanie is None
            if not zablokowane:
                wynik_naglowki.append(("location", przekierowanie))
        if csp is not None:
            oczyszczona = oczysc_csp(csp)
            if oczyszczona:
                wynik_naglowki.append(("content-security-policy", oczyszczona))
        return Odpowiedz(odp.status, typ, tresc, wynik_naglowki, int((time.monotonic() - poczatek) * 1000), len(surowa), usuniete, przekierowanie, uzyte,
                         (lokalizacja[:500] if lokalizacja else None), zablokowane)

    def _bilet_dla_hosta(self, host: str) -> str | None:
        try:
            return self.wystaw(host)[0]
        except BladProxy:
            return None


def naglowki_odpowiedzi_dla_przegladarki(odp: Odpowiedz) -> list[tuple[str, str]]:
    """Nagłówki wysyłane przeglądarce: przekazane z serwera docelowego (po obróbce) oraz stałe nagłówki proxy (piaskownica, brak odsyłacza i pamięci podręcznej)."""
    wynik = [("-".join(c.capitalize() for c in n.split("-")), w) for n, w in odp.naglowki if n not in ("content-type", "content-length")]
    wynik += [
        ("Content-Security-Policy", CSP_PIASKOWNICY), ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
        ("Access-Control-Allow-Origin", "*"), ("Access-Control-Expose-Headers", "X-Frame-Options, Content-Security-Policy"), ("Cross-Origin-Resource-Policy", "cross-origin"),
    ]
    return wynik


def zakoduj_sciezke_zapytania(sciezka: str) -> str:
    """Ścieżka z zapytaniem w adresie ramki: znaki spoza ASCII i niedozwolone w ścieżce są kodowane procentowo, istniejące kody zostają."""
    return quote(sciezka, safe="/%?&=+:@!$'()*,;~-._#[]")
