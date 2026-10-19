"""Obsługa żądania HTTP: rozdzielenie do trasy z rejestru, zastosowanie jej deklaracji (kolejność: konto próbne → źródło strony → sesja → treść),
wysłanie odpowiedzi z nagłówkami bezpieczeństwa i CORS, mapowanie błędów (`BladAkcji` → kod i status, nieoczekiwany wyjątek →
`blad-wykonania`). Treści tras tu nie ma: trasy leżą w `http/trasy/`, wymagania w `Trasa` (`rejestr_tras.py`)."""

import contextlib
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from typing import Any

from ..rdzen.dziennik import dziennik
from .bledy import BladAkcji
from .limity import LIMIT_CZASU_POLACZENIA_S, MAKS_ODRZUCANEJ_TRESCI_B
from .rejestr_tras import Tresc, Trasa
from .trasy import sciezka_istnieje, znajdz
from .zadanie import ROLA_KONTA_PROBNEGO, Odpowiedz, Strumien, Zadanie, odpowiedz_blad

# Nagłówki każdej odpowiedzi. Odpowiedzi API nie dają się osadzać na obcych stronach (CORP `same-origin`; strona z dysku pobiera je
# przez fetch z CORS, czego CORP nie dotyczy); pliki aplikacji i pakiety edytora oraz terminala, które strona z dysku wczytuje jako
# skrypty, dostają `cross-origin`. Permissions-Policy: mikrofon tylko dla samej strony (rozmowa głosowa z asystentem), bez kamery i położenia.
NAGLOWKI_STALE = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)"),
)
# Nasłuch TCP (pętla zwrotna, tunel) odrzuca żądania z nagłówkami proxy HTTP: za proxy adres źródłowy to 127.0.0.1, więc reguły
# „tylko z localhost” przepuściłyby żądanie z internetu. Ruch z internetu przychodzi wyłącznie gniazdem Caddy (`SerwerHTTPGniazdo`),
# gdzie nagłówek `X-Forwarded-For` jest zaufany.
NAGLOWKI_PROXY = ("X-Forwarded-For", "X-Forwarded-Host", "X-Real-IP", "Forwarded", "Via")


class Obsluga(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    timeout = LIMIT_CZASU_POLACZENIA_S
    server_version = "danaco-diagnostic"
    sys_version = ""
    _zadanie: Zadanie

    def log_message(self, *_: Any) -> None:
        return

    def log_error(self, *_: Any) -> None:
        return

    # --- odpowiedzi ----------------------------------------------------------------------------

    def _naglowki(self, odpowiedz: Odpowiedz, dlugosc: int | None) -> None:
        """Status i nagłówki: stałe (poza nadpisanymi przez trasę), CORS dla dozwolonych źródeł i dodatkowe nagłówki trasy."""
        self.send_response(odpowiedz.status)
        self.send_header("Content-Type", odpowiedz.typ)
        if dlugosc is not None:
            self.send_header("Content-Length", str(dlugosc))
        self.send_header("Connection", "close")
        nadpisane = {nazwa.lower() for nazwa, _ in odpowiedz.naglowki}
        for nazwa, wartosc in NAGLOWKI_STALE:
            if nazwa.lower() not in nadpisane:
                self.send_header(nazwa, wartosc)
        for nazwa, wartosc in (self._zadanie.naglowki_cors() if odpowiedz.cors else []) + odpowiedz.naglowki:
            self.send_header(nazwa, wartosc)
        self.end_headers()

    def _wyslij(self, odpowiedz: Odpowiedz) -> None:
        try:
            if isinstance(odpowiedz.tresc, Strumien):
                self._wyslij_strumien(odpowiedz, odpowiedz.tresc)
            else:
                self._naglowki(odpowiedz, len(odpowiedz.tresc))
                self.wfile.write(odpowiedz.tresc)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return

    def _wyslij_strumien(self, odpowiedz: Odpowiedz, strumien: Strumien) -> None:
        """Nagłówki, potem kawałki strumienia (bajty pliku albo zdarzenia); zakończenie strumienia wykonuje się zawsze, także po zerwaniu połączenia."""
        try:
            self._naglowki(odpowiedz, strumien.dlugosc)
            for kawalek in strumien.kawalki:
                if isinstance(kawalek, bytes):
                    self.wfile.write(kawalek)
                else:
                    self._zdarzenie_strumienia(kawalek)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception as blad:  # noqa: BLE001 — nagłówki poszły już do strony, więc błąd trafia do niej jako ostatnie zdarzenie strumienia
            dziennik.blad_zrodla(f"http:{self._zadanie.sciezka}", blad)
            if strumien.zdarzenie_bledu is not None:
                with contextlib.suppress(OSError):
                    self._zdarzenie_strumienia(strumien.zdarzenie_bledu)
        finally:
            if strumien.zakoncz is not None:
                strumien.zakoncz()

    def _zdarzenie_strumienia(self, zdarzenie: dict[str, Any] | None) -> None:
        """Jedno zdarzenie `text/event-stream`; `None` to sygnał życia (komentarz), który podtrzymuje połączenie."""
        if zdarzenie is None:
            self.wfile.write(b": zycie\n\n")
        else:
            self.wfile.write(b"data: " + json.dumps(zdarzenie, ensure_ascii=False).encode("utf-8") + b"\n\n")
        self.wfile.flush()

    def _blad(self, kod: str, komunikat: str, cors: bool = True, **dodatkowe: Any) -> None:
        self._wyslij(odpowiedz_blad(kod, komunikat, cors, **dodatkowe))

    # --- rozdzielanie żądania ------------------------------------------------------------------

    def _przez_proxy(self) -> bool:
        return any(self.headers.get(naglowek) is not None for naglowek in NAGLOWKI_PROXY)

    def _odmowa_konta_probnego(self, z: Zadanie, trasa: Trasa) -> bool:
        """Konto próbne (rola „dowody”) dostaje 403 poza trasami z deklaracją `dowody` i zawsze przez Caddy; odmowa trafia do dziennika usługi bez klucza."""
        klucz = z.klucz_sesji
        if klucz is None or z.usluga.uwierzytelnianie.rola_sesji(klucz) != ROLA_KONTA_PROBNEGO:
            return False
        if not z.przez_caddy and trasa.dowody:
            return False
        dziennik.ostrzezenie(f"konto próbne: odmowa {z.metoda} {z.sciezka}")
        self._blad("brak-dostepu", "Konto próbne (dowody) tylko odczytuje widoki; ta czynność wymaga logowania właściciela.")
        return True

    @staticmethod
    def _zastosuj_deklaracje(z: Zadanie, trasa: Trasa) -> None:
        """Wymagania trasy w kolejności: adresy sąsiadów → źródło strony → sesja → treść JSON (sesja przed treścią: klient bez sesji nie zajmuje pamięci)."""
        if trasa.tylko_z_sasiada:
            z.tylko_sasiedzi(trasa.odmowa_sasiada)
        if trasa.zrodlo_strony:
            z.sprawdz_zrodlo()
        if trasa.sesja.sprawdza:
            z.zalogowany = z.sprawdz_sesje(trasa.sesja.przedluza)
            if not z.zalogowany and not trasa.sesja.opcjonalna:
                raise BladAkcji("sesja-wygasla", "Zaloguj się na stronie diagnostyki.")
        if trasa.tresc is Tresc.JSON:
            z.json()

    def _porzuc_nieprzeczytana_tresc(self, z: Zadanie) -> None:
        """Po odpowiedzi wysłanej przed odczytem treści żądania (odmowa sesji, źródła, limitu): czyta i porzuca treść — do
        `MAKS_ODRZUCANEJ_TRESCI_B` — żeby klient odebrał odpowiedź, a nie zerwanie połączenia przy dalszym wysyłaniu. Treść nie jest
        buforowana w pamięci; zerwanie albo przekroczenie czasu po stronie klienta kończy porzucanie bez wpisu w dzienniku."""
        dlugosc = z.dlugosc_tresci()
        if z.tresc_odczytana or z.metoda != "POST" or dlugosc is None:
            return
        z.tresc_odczytana = True
        do_odczytu = min(dlugosc, MAKS_ODRZUCANEJ_TRESCI_B)
        with contextlib.suppress(OSError):
            while do_odczytu > 0:
                kawalek = self.rfile.read(min(do_odczytu, 65536))
                if not kawalek:
                    break
                do_odczytu -= len(kawalek)

    def _obsluz(self) -> None:
        """Rozdziela żądanie do trasy; po odpowiedzi wysłanej przed odczytem treści (odmowa) porzuca nieprzeczytaną treść."""
        self._zadanie = z = Zadanie(self)
        try:
            self._rozdziel(z)
        finally:
            self._porzuc_nieprzeczytana_tresc(z)

    def _rozdziel(self, z: Zadanie) -> None:
        if self._przez_proxy() and not z.przez_caddy:
            self._blad("zrodlo-niedozwolone", "Usługa diagnostyki nie przyjmuje żądań przez proxy HTTP.", cors=False)
            return
        trasa = znajdz(z.metoda, z.sciezka)
        if trasa is None:
            if sciezka_istnieje(z.sciezka):
                self._blad("zla-metoda", "Ta ścieżka nie obsługuje tej metody.")
            else:
                self._blad("nie-ma", "Nie ma takiej strony.")
            return
        if trasa.tylko_z_sasiada and z.przez_caddy:
            self._blad("zrodlo-niedozwolone", trasa.odmowa_sasiada, cors=False)
            return
        if self._odmowa_konta_probnego(z, trasa):
            return
        z.zdarzenie, z.maks_tresci_b = trasa.zdarzenie, trasa.maks_tresci_b
        try:
            self._zastosuj_deklaracje(z, trasa)
            odpowiedz = trasa.obsluga(z)
        except BladAkcji as blad:
            odpowiedz = odpowiedz_blad(blad.kod, blad.komunikat, **blad.dodatkowe)
        except Exception as blad:  # noqa: BLE001 — klient nie dostaje śladu stosu, a wpis w dzienniku ma typ błędu
            dziennik.blad_zrodla(f"http:{z.sciezka}", blad)
            odpowiedz = odpowiedz_blad("blad-wykonania", "Wystąpił nieoczekiwany błąd. Szczegóły są w dzienniku usługi.")
        self._wyslij(odpowiedz)

    def do_GET(self) -> None:
        self._obsluz()

    def do_POST(self) -> None:
        self._obsluz()

    def do_OPTIONS(self) -> None:
        self._zadanie = z = Zadanie(self)
        naglowki = [] if self._przez_proxy() and not z.przez_caddy else z.naglowki_cors()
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
