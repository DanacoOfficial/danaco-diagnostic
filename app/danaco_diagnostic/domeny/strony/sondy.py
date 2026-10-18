"""Pojedyncze sprawdzenie celu (strona https albo port usługi pocztowej) i ocena wyniku względem oczekiwanego stanu.

Sprawdzenie łączy się z adresem z publicznego DNS (a nie z lokalnym resolwerem ani z 127.0.0.1), czyli tak, jak łączy się
klient z internetu. Strona dostaje jedno żądanie GET z nagłówkiem User-Agent z ustawień; przekierowania nie są wykonywane,
a treść jest czytana tylko wtedy, gdy cel wymaga fragmentu tekstu (najwyżej 128 KiB). Port pocztowy: połączenie, powitanie
serwera i, zależnie od protokołu, TLS albo STARTTLS z ważnym certyfikatem.
"""

import http.client
import ipaddress
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ...dns_publiczny import BladDns, Resolwer
from .cele import Cel
from ...ustawienia import Strony

MAKS_TRESC_B = 128 * 1024
# Odpowiedź doczytywana i odrzucana do końca, żeby nie zrywać połączenia; strumień bez końca przerywa ten limit albo limit czasu połączenia.
MAKS_DOCZYTANIA_B = 8 * 1024 * 1024
MAKS_LINIA_B = 4096
# Adres przekierowania trafia do tekstu alarmu i do e-maila; dłuższy niż zwykły adres jest ucinany.
MAKS_LOKALIZACJA_ZNAKOW = 300
SEKUNDY_NA_DOBE = 86400
PROTOKOLY_Z_TLS_OD_POLACZENIA = ("smtps", "imaps", "pop3s")
PROTOKOLY_SMTP = ("smtp",)
# Pożegnanie protokołu po sprawdzeniu powitania (i szyfrowania): bez niego serwer poczty zapisywał w każdym cyklu „zerwane połączenie”.
POZEGNANIA = {"smtps": b"QUIT\r\n", "imap": b"a1 LOGOUT\r\n", "imaps": b"a1 LOGOUT\r\n", "pop3": b"QUIT\r\n", "pop3s": b"QUIT\r\n", "sieve": b"LOGOUT\r\n"}
OPISY_BLEDOW = {
    "limit-czasu": "Serwer nie odpowiedział w wyznaczonym czasie ({limit} s).",
    "odmowa": "Serwer odmówił połączenia — usługa na tym porcie nie działa.",
    "polaczenie-zerwane": "Serwer zerwał połączenie w trakcie odpowiedzi.",
    "siec": "Nie udało się połączyć z serwerem (brak trasy w sieci).",
    "dns-brak": "Domena nie ma w publicznym DNS adresu serwera.",
    "tls-wygasl": "Certyfikat wygasł.",
    "tls-nazwa": "Certyfikat nie pasuje do nazwy strony.",
    "tls-zaufanie": "Certyfikat nie jest zaufany, więc przeglądarki i programy pocztowe pokażą ostrzeżenie.",
    "tls": "Nie udało się nawiązać szyfrowanego połączenia.",
    "protokol": "Serwer odpowiada w niezrozumiały sposób.",
    "powitanie": "Serwer poczty nie przedstawił się poprawnie.",
    "starttls-brak": "Serwer poczty nie oferuje szyfrowania połączenia.",
}
BLEDY_PO_STRONIE_SPRAWDZAJACEGO = {
    "dns-blad": "Nie udało się sprawdzić DNS: serwery nazw nie odpowiadają.",
    "ehlo-odrzucone": "Serwer poczty odrzucił nazwę, którą przedstawia sprawdzanie (ustawienie strony.nazwa_ehlo), więc szyfrowanie nie zostało sprawdzone.",
}
KODY_CERTYFIKATU = {10: "tls-wygasl", 62: "tls-nazwa"}


class OgranicznikPolaczen:
    """Zachowuje najkrótszy odstęp między początkami połączeń do tego samego adresu, także gdy sprawdzenia idą równolegle."""

    def __init__(self) -> None:
        self._blokada = threading.Lock()
        self._najwczesniej: dict[str, float] = {}

    def poczekaj(self, adres: str, odstep_s: float) -> None:
        with self._blokada:
            teraz = time.monotonic()
            termin = max(teraz, self._najwczesniej.get(adres, 0.0))
            self._najwczesniej[adres] = termin + odstep_s
        if termin > teraz:
            time.sleep(termin - teraz)


OGRANICZNIK_POCZTY = OgranicznikPolaczen()


@dataclass
class WynikSondy:
    kod: int | None = None
    czas_ms: int | None = None
    lokalizacja: str | None = None
    certyfikat_dni: int | None = None
    certyfikat_do: str | None = None
    blad: str | None = None
    adres_ip: str | None = None
    dns_adresy: list[str] = field(default_factory=list)
    dns_zgodny: bool | None = None
    tresc_znaleziona: bool | None = None
    powitanie: str | None = None


# Dawna nazwa klasy (alias do fali 3): importuje ją jeszcze test usługi (`testy/test_usluga.py`).
Wynik = WynikSondy


@dataclass
class Ocena:
    stan: str
    powody: list[str] = field(default_factory=list)

    @property
    def powod(self) -> str | None:
        return self.powody[0] if self.powody else None


def _blad_z_wyjatku(blad: BaseException) -> str:
    if isinstance(blad, ssl.SSLCertVerificationError):
        return KODY_CERTYFIKATU.get(blad.verify_code, "tls-zaufanie")
    if isinstance(blad, ssl.SSLError):
        return "tls"
    if isinstance(blad, (TimeoutError, socket.timeout)):
        return "limit-czasu"
    if isinstance(blad, ConnectionRefusedError):
        return "odmowa"
    if isinstance(blad, (ConnectionResetError, BrokenPipeError, http.client.RemoteDisconnected)):
        return "polaczenie-zerwane"
    if isinstance(blad, http.client.HTTPException):
        return "protokol"
    return "siec"


def _certyfikat(gniazdo: ssl.SSLSocket, teraz: float) -> tuple[int | None, str | None]:
    certyfikat = gniazdo.getpeercert()
    koniec = certyfikat.get("notAfter") if certyfikat else None
    if not isinstance(koniec, str):
        return None, None
    znacznik = ssl.cert_time_to_seconds(koniec)
    return int((znacznik - teraz) // SEKUNDY_NA_DOBE), datetime.fromtimestamp(znacznik, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _zgodnosc_dns(adresy: list[str], adresy_v6: list[str], cel: Cel, ust: Strony) -> bool | None:
    """Czy rekordy A (i AAAA, gdy znamy własne adresy IPv6) wskazują serwer, który obsługuje cel, albo dopuszczoną sieć."""
    oczekiwane = set(cel.adresy_oczekiwane)
    if not oczekiwane:
        return None
    sieci = [ipaddress.ip_network(s) for s in ust.dopuszczone_sieci_dns]
    oczekiwane_v6 = {a for a in oczekiwane if ":" in a}

    def dozwolony(adres: str, wzorzec: set[str]) -> bool:
        return adres in wzorzec or any(ipaddress.ip_address(adres) in siec for siec in sieci)

    zgodne = all(dozwolony(a, oczekiwane - oczekiwane_v6) for a in adresy)
    if oczekiwane_v6:
        zgodne = zgodne and all(dozwolony(a, oczekiwane_v6) for a in adresy_v6)
    return zgodne


def _rozwiaz(cel: Cel, resolwer: Resolwer, ust: Strony, wynik: WynikSondy) -> str | None:
    """Adres IPv4 do połączenia (zgodny z oczekiwanym, gdy jest) i wypełnione pola DNS wyniku; None, gdy nie ma adresu."""
    try:
        adresy = [str(a) for a in resolwer.rozwiaz(cel.host, "A")]
        adresy_v6 = [str(a) for a in resolwer.rozwiaz(cel.host, "AAAA")] if any(":" in a for a in cel.adresy_oczekiwane) else []
    except BladDns:
        wynik.blad = "dns-blad"
        return None
    wynik.dns_adresy = adresy + adresy_v6
    if not adresy:
        wynik.blad = "dns-brak"
        return None
    wynik.dns_zgodny = _zgodnosc_dns(adresy, adresy_v6, cel, ust)
    wynik.adres_ip = next((a for a in adresy if a in cel.adresy_oczekiwane), adresy[0])
    return wynik.adres_ip


def _kontekst_tls() -> ssl.SSLContext:
    kontekst = ssl.create_default_context()
    kontekst.minimum_version = ssl.TLSVersion.TLSv1_2
    return kontekst


class _PolaczenieHttps(http.client.HTTPSConnection):
    """Połączenie z podanym adresem IP przy zachowaniu nazwy hosta w SNI, w weryfikacji certyfikatu i w nagłówku Host."""

    def __init__(self, host: str, adres_ip: str, port: int, limit_s: float) -> None:
        super().__init__(host, port, timeout=limit_s, context=_kontekst_tls())
        self._adres_ip = adres_ip

    def connect(self) -> None:
        gniazdo = socket.create_connection((self._adres_ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(gniazdo, server_hostname=self.host)


def _sprawdz_https(cel: Cel, adres_ip: str, ust: Strony, wynik: WynikSondy) -> None:
    poczatek = time.monotonic()
    polaczenie = _PolaczenieHttps(cel.host, adres_ip, cel.port or 443, ust.limit_czasu_s)
    try:
        polaczenie.request("GET", cel.sciezka, headers={"User-Agent": ust.agent, "Accept": "*/*", "Accept-Encoding": "identity", "Connection": "close"})
        # Certyfikat czytamy przed odpowiedzią: przy odpowiedzi bez treści biblioteka zamyka połączenie jeszcze w getresponse().
        if polaczenie.sock is not None:
            wynik.certyfikat_dni, wynik.certyfikat_do = _certyfikat(polaczenie.sock, time.time())
        odpowiedz = polaczenie.getresponse()
        wynik.czas_ms = int((time.monotonic() - poczatek) * 1000)
        wynik.kod = odpowiedz.status
        lokalizacja = odpowiedz.getheader("Location")
        wynik.lokalizacja = lokalizacja[:MAKS_LOKALIZACJA_ZNAKOW] if lokalizacja else None
        # Odpowiedź czytana do końca (szukany tekst tylko w pierwszych MAKS_TRESC_B, resztę odrzucamy, najwyżej MAKS_DOCZYTANIA_B):
        # zamknięcie połączenia przed końcem odpowiedzi serwer zapisuje jako zerwanie („connection reset by peer”, „broken pipe”),
        # co przy stronach większych niż 128 KB (np. strona diagnostyki) zaśmiecałoby dzienniki Caddy wpisem o zerwaniu w każdym cyklu.
        tresc = odpowiedz.read(MAKS_TRESC_B)
        if cel.tresc:
            wynik.tresc_znaleziona = cel.tresc in tresc.decode("utf-8", errors="replace")
        doczytane = len(tresc)
        while doczytane < MAKS_DOCZYTANIA_B:
            kawalek = odpowiedz.read(64 * 1024)
            if not kawalek:
                break
            doczytane += len(kawalek)
    except (OSError, http.client.HTTPException) as blad:
        wynik.blad = _blad_z_wyjatku(blad)
    finally:
        polaczenie.close()


class _Czytnik:
    def __init__(self, gniazdo: socket.socket) -> None:
        self.gniazdo = gniazdo
        self.bufor = b""

    def linia(self) -> str:
        while b"\n" not in self.bufor:
            if len(self.bufor) > MAKS_LINIA_B:
                raise http.client.HTTPException("zbyt długa linia")
            czesc = self.gniazdo.recv(1024)
            if not czesc:
                raise ConnectionResetError("serwer zamknął połączenie")
            self.bufor += czesc
        linia, _, self.bufor = self.bufor.partition(b"\n")
        return linia.decode("utf-8", errors="replace").rstrip("\r")


def _powitanie_poprawne(protokol: str, linia: str) -> bool:
    oczekiwane = {"smtp": "220", "smtps": "220", "imaps": "* OK", "imap": "* OK", "pop3s": "+OK", "pop3": "+OK", "sieve": '"IMPLEMENTATION"'}.get(protokol)
    return oczekiwane is None or linia.startswith(oczekiwane) or (protokol == "sieve" and linia.startswith("OK"))


def _odpowiedz_wieloliniowa(czytnik: _Czytnik) -> list[str]:
    linie = [czytnik.linia()]
    while len(linie[-1]) > 3 and linie[-1][3] == "-":
        linie.append(czytnik.linia())
    return linie


def _sprawdz_poczte(cel: Cel, adres_ip: str, ust: Strony, wynik: WynikSondy, ehlo: str) -> None:
    protokol = cel.protokol or "tcp"
    gniazdo: socket.socket | None = None
    OGRANICZNIK_POCZTY.poczekaj(adres_ip, ust.odstep_poczty_s)
    poczatek = time.monotonic()
    try:
        gniazdo = socket.create_connection((adres_ip, cel.port or 0), ust.limit_czasu_s)
        gniazdo.settimeout(ust.limit_czasu_s)
        if protokol in PROTOKOLY_Z_TLS_OD_POLACZENIA:
            gniazdo = _kontekst_tls().wrap_socket(gniazdo, server_hostname=cel.host)
            wynik.certyfikat_dni, wynik.certyfikat_do = _certyfikat(gniazdo, time.time())
        czytnik = _Czytnik(gniazdo)
        if protokol != "tcp":
            wynik.powitanie = czytnik.linia()[:120]
            wynik.czas_ms = int((time.monotonic() - poczatek) * 1000)
            if not _powitanie_poprawne(protokol, wynik.powitanie):
                wynik.blad = "powitanie"
                return
        else:
            wynik.czas_ms = int((time.monotonic() - poczatek) * 1000)
        if protokol in PROTOKOLY_SMTP:
            gniazdo.sendall(f"EHLO {ehlo}\r\n".encode("ascii", errors="replace"))
            mozliwosci = _odpowiedz_wieloliniowa(czytnik)
            if mozliwosci[0].startswith("5"):
                wynik.blad = "ehlo-odrzucone"
                return
            if any(m[4:].upper().startswith("STARTTLS") for m in mozliwosci):
                gniazdo.sendall(b"STARTTLS\r\n")
                if not czytnik.linia().startswith("220"):
                    wynik.blad = "starttls-brak"
                    return
                gniazdo = _kontekst_tls().wrap_socket(gniazdo, server_hostname=cel.host)
                wynik.certyfikat_dni, wynik.certyfikat_do = _certyfikat(gniazdo, time.time())
            else:
                wynik.blad = "starttls-brak"
                return
            gniazdo.sendall(b"QUIT\r\n")
        elif protokol in POZEGNANIA:
            gniazdo.sendall(POZEGNANIA[protokol])
    except (OSError, http.client.HTTPException) as blad:
        wynik.blad = _blad_z_wyjatku(blad)
    finally:
        if gniazdo is not None:
            gniazdo.close()


def sprawdz(cel: Cel, resolwer: Resolwer, ust: Strony, ehlo: str) -> WynikSondy:
    """Jedno sprawdzenie celu; błędy sieci trafiają do `wynik.blad`, a nie jako wyjątki. `ehlo` to nazwa podawana serwerom poczty
    (Stalwart odrzuca nazwy bez kropki)."""
    wynik = WynikSondy()
    adres_ip = _rozwiaz(cel, resolwer, ust, wynik)
    if adres_ip is None:
        return wynik
    if cel.typ == "https":
        _sprawdz_https(cel, adres_ip, ust, wynik)
    else:
        _sprawdz_poczte(cel, adres_ip, ust, wynik, ehlo)
    return wynik


def _bez_koncowego_ukosnika(adres: str) -> str:
    return adres.rstrip("/")


def _opis_kodow(kody: tuple[int, ...]) -> str:
    return " albo ".join(str(k) for k in kody)


def _problemy_https(cel: Cel, wynik: WynikSondy, ust: Strony) -> list[str]:
    problemy: list[str] = []
    kod = wynik.kod or 0
    if kod not in cel.kody:
        if cel.kody == (401,) and 200 <= kod < 300:
            problemy.append("Strona, która powinna być zabezpieczona hasłem, otwiera się bez hasła.")
        else:
            problemy.append(f"Strona odpowiada kodem {kod}, a powinna {_opis_kodow(cel.kody)}.")
    elif cel.przekierowanie and _bez_koncowego_ukosnika(wynik.lokalizacja or "") != _bez_koncowego_ukosnika(cel.przekierowanie):
        problemy.append(f"Strona przekierowuje na {wynik.lokalizacja or 'nieznany adres'}, a powinna na {cel.przekierowanie}.")
    if cel.tresc and wynik.tresc_znaleziona is False:
        problemy.append("W odpowiedzi strony brakuje oczekiwanego tekstu.")
    return problemy


def ocen(cel: Cel, wynik: WynikSondy, ust: Strony) -> Ocena:
    """Stan celu: `ok`, `uwaga` (działa, ale coś wymaga uwagi), `blad` (nie działa dla klientów) albo `nieznany` (nie dało się sprawdzić)."""
    if wynik.blad in BLEDY_PO_STRONIE_SPRAWDZAJACEGO:
        return Ocena("nieznany", [BLEDY_PO_STRONIE_SPRAWDZAJACEGO[wynik.blad]])
    if wynik.blad:
        opis = OPISY_BLEDOW.get(wynik.blad, "Nie udało się połączyć.").format(limit=f"{ust.limit_czasu_s:g}")
        if wynik.blad == "starttls-brak" and cel.port == 25:
            return Ocena("uwaga", [opis])
        if wynik.blad in ("tls-nazwa", "tls-zaufanie", "tls") and cel.typ == "poczta" and cel.port == 25:
            return Ocena("uwaga", [opis])
        return Ocena("blad", [cel.uwaga, opis] if cel.uwaga else [opis])
    if cel.typ == "https" and (wynik.kod or 0) >= 500:
        return Ocena("blad", [f"Strona zwraca błąd serwera (kod {wynik.kod})."])
    problemy = _problemy_https(cel, wynik, ust) if cel.typ == "https" else []
    if wynik.certyfikat_dni is not None and wynik.certyfikat_dni < ust.certyfikat_dni_ostrzezenie:
        problemy.append("Certyfikat wygasł." if wynik.certyfikat_dni < 0 else f"Certyfikat wygasa za {wynik.certyfikat_dni} dni.")
    if wynik.czas_ms is not None and wynik.czas_ms > ust.wolna_odpowiedz_ms:
        sekundy = f"{wynik.czas_ms / 1000:.1f}".replace(".", ",")
        problemy.append(f"Odpowiedź trwa bardzo długo ({sekundy} s).")
    if wynik.dns_zgodny is False:
        problemy.append(f"Domena wskazuje na adres {', '.join(wynik.dns_adresy)}, a nie na serwer, który ją obsługuje.")
    if cel.uwaga and cel.rodzaj == "domena":
        problemy.append(cel.uwaga)
    return Ocena("uwaga" if problemy else "ok", problemy)
