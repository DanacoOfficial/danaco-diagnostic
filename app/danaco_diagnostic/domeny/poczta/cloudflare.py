"""Przekazywanie poczty w Cloudflare (Cloudflare Email Routing): strefy, reguły, adresy docelowe (API v4 Cloudflare, klucz dostępu w pliku 0600).

Domeny bez własnych skrzynek (np. e-kancelaria.app) przyjmują pocztę przez Cloudflare i przekazują ją pod wskazane adresy.
Klucz dostępu (API token Cloudflare) jest czytany z pliku przy każdym wywołaniu i nie trafia do odpowiedzi ani do dzienników. Klucz musi mieć
uprawnienia „Zone: Read”, „Email Routing Rules: Edit” (strefa) i „Email Routing Addresses: Edit” (konto).
"""

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, wait
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...uwierzytelnianie import BladAkcji

ADRES_API = "https://api.cloudflare.com/client/v4"
CZAS_ZAPYTANIA_S = 20
# Zapytania o jedną strefę idą równolegle w puli i mają łączny limit przeglądu, więc dostają krótszy czas niż pojedyncze polecenia.
CZAS_ZAPYTANIA_STREFY_S = 10
MAKS_STRON = 40
ROWNOLEGLE_STREFY = 6
LIMIT_PRZEGLADU_S = 45
MAKS_ODPOWIEDZ_B = 5 * 1024 * 1024
# `\Z` zamiast `$`: identyfikator z końcowym znakiem nowego wiersza trafiałby do adresu zapytania.
IDENTYFIKATOR = re.compile(r"^[0-9a-f]{32}\Z")
ADRES_EMAIL = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}\Z")
KODY_BRAKU_UPRAWNIEN = {9109, 10000, 10001}
# Metoda, ścieżka pod adresem API, treść, klucz dostępu, limit czasu w sekundach → status HTTP i odpowiedź JSON (None, gdy nie jest JSON).
TransportCloudflare = Callable[[str, str, bytes | None, str, float], tuple[int, Any]]
Transport = TransportCloudflare  # alias do fali 3 (importuje `poczta_serwerow`)
_pula_stref: ThreadPoolExecutor | None = None
_blokada_puli = threading.Lock()


def pula_stref() -> ThreadPoolExecutor:
    """Jedna pula wątków stref na proces: strefy, które nie odpowiedziały w limicie przeglądu, kończą pracę w niej w tle, a kolejne
    odświeżenia strony nie mnożą wątków ponad `ROWNOLEGLE_STREFY` (osobna pula na przegląd zostawiała po każdym odświeżeniu działające wątki)."""
    global _pula_stref
    with _blokada_puli:
        if _pula_stref is None:
            _pula_stref = ThreadPoolExecutor(max_workers=ROWNOLEGLE_STREFY, thread_name_prefix="cloudflare-strefy")
        return _pula_stref


def transport_http(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float = CZAS_ZAPYTANIA_S) -> tuple[int, Any]:
    zadanie = urllib.request.Request(ADRES_API + sciezka, data=tresc, method=metoda, headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(zadanie, timeout=czas_s) as odpowiedz:
            status, surowe = odpowiedz.status, odpowiedz.read(MAKS_ODPOWIEDZ_B)
    except urllib.error.HTTPError as blad:
        with blad:
            status, surowe = blad.code, blad.read(MAKS_ODPOWIEDZ_B)
    try:
        return status, json.loads(surowe)
    except ValueError:
        return status, None


def _regula_widok(r: dict[str, Any]) -> dict[str, Any]:
    dopasowanie = next(iter(r.get("matchers") or []), {}) or {}
    akcja = next(iter(r.get("actions") or []), {}) or {}
    return {
        "id": r.get("id"), "nazwa": r.get("name") or "", "wlaczona": r.get("enabled") is not False,
        "adres": dopasowanie.get("value") if dopasowanie.get("type") == "literal" else None,
        "dopasowanie": dopasowanie.get("type"), "akcja": akcja.get("type"), "cele": [str(c) for c in akcja.get("value") or []],
    }


class CloudflarePoczta:
    def __init__(self, plik_tokenu: Path, transport: TransportCloudflare = transport_http) -> None:
        self._plik_tokenu = plik_tokenu
        self._transport = transport

    def _token(self) -> str:
        try:
            token = self._plik_tokenu.read_text(encoding="utf-8").strip()
        except OSError:
            token = ""
        if not token:
            raise BladAkcji("cloudflare-brak-tokenu", f"Brak klucza dostępu do Cloudflare dla poczty. Wpisz klucz w pliku {self._plik_tokenu} (prawa 0600).")
        return token

    def _wywolaj(self, metoda: str, sciezka: str, cialo: dict[str, Any] | None = None, czas_s: float = CZAS_ZAPYTANIA_S) -> Any:
        try:
            status, dane = self._transport(metoda, sciezka, json.dumps(cialo).encode() if cialo is not None else None, self._token(), czas_s)
        except (OSError, urllib.error.URLError) as blad:
            raise BladAkcji("cloudflare-niedostepny", "Cloudflare nie odpowiada. Spróbuj za chwilę.") from blad
        bledy = dane.get("errors") if isinstance(dane, dict) else None
        if isinstance(dane, dict) and dane.get("success") is True:
            return dane
        kody = {b.get("code") for b in bledy or [] if isinstance(b, dict)}
        if status in (401, 403) or kody & KODY_BRAKU_UPRAWNIEN:
            raise BladAkcji("cloudflare-odmowa", "Klucz dostępu do Cloudflare nie ma uprawnień do przekazywania poczty (Cloudflare Email Routing) dla tej strefy albo konta.")
        opis = next((str(b.get("message")) for b in bledy or [] if isinstance(b, dict) and b.get("message")), f"kod {status}")
        raise BladAkcji("cloudflare-blad", "Cloudflare odrzucił polecenie: " + opis[:200])

    def _strony(self, sciezka: str, czas_s: float = CZAS_ZAPYTANIA_S) -> list[Any]:
        """Wszystkie strony wyników (po 50); wyniki ponad limit stron to błąd, nie ciche obcięcie listy."""
        wynik: list[Any] = []
        for strona in range(1, MAKS_STRON + 1):
            dane = self._wywolaj("GET", f"{sciezka}{'&' if '?' in sciezka else '?'}per_page=50&page={strona}", czas_s=czas_s)
            wynik += dane.get("result") or []
            if strona >= int((dane.get("result_info") or {}).get("total_pages") or 1):
                return wynik
        raise BladAkcji("cloudflare-blad", f"Cloudflare zwraca więcej niż {MAKS_STRON * 50} wyników; lista nie zmieści się na stronie.")

    def _strefa(self, z: dict[str, Any]) -> dict[str, Any]:
        wpis: dict[str, Any] = {"id": z["id"], "nazwa": z["name"], "konto_id": (z.get("account") or {}).get("id"), "routing": None, "reguly": [], "catch_all": None, "blad": None}
        czas = CZAS_ZAPYTANIA_STREFY_S
        try:
            try:
                ustawienia = self._wywolaj("GET", f"/zones/{z['id']}/email/routing", czas_s=czas).get("result") or {}
                wpis["routing"] = {"wlaczony": bool(ustawienia.get("enabled")), "stan": ustawienia.get("status")}
            except BladAkcji as blad:
                if blad.kod != "cloudflare-odmowa":
                    raise  # klucz dostępu bez odczytu ustawień nadal pokazuje reguły; stan przekazywania jest wtedy nieznany
            wpis["reguly"] = [_regula_widok(r) for r in self._strony(f"/zones/{z['id']}/email/routing/rules", czas) if next(iter(r.get("matchers") or []), {}).get("type") != "all"]
            wszystko = self._wywolaj("GET", f"/zones/{z['id']}/email/routing/rules/catch_all", czas_s=czas).get("result")
            wpis["catch_all"] = _regula_widok(wszystko) if isinstance(wszystko, dict) else None
        except BladAkcji as blad:
            wpis["blad"] = blad.komunikat
        return wpis

    def przeglad(self) -> dict[str, Any]:
        """Strefy odpytywane równolegle (wspólna pula procesu) z łącznym limitem czasu; strefa bez odpowiedzi w limicie dostaje komunikat,
        a jej zapytania kończą się w tle (każde ma własny limit `CZAS_ZAPYTANIA_STREFY_S`), nie blokując kolejnego odświeżenia."""
        lista = self._strony("/zones")
        pula = pula_stref()
        zadania = {pula.submit(self._strefa, z): z for z in lista}
        gotowe, niegotowe = wait(zadania, timeout=LIMIT_PRZEGLADU_S)
        for zadanie in niegotowe:
            zadanie.cancel()  # strefy, które jeszcze nie ruszyły; rozpoczęte dokończą pracę w puli
        strefy = [f.result() for f in gotowe]
        for f in niegotowe:
            z = zadania[f]
            strefy.append({"id": z["id"], "nazwa": z["name"], "konto_id": (z.get("account") or {}).get("id"), "routing": None, "reguly": [], "catch_all": None,
                           "blad": "Cloudflare nie odpowiedział na czas. Odśwież stronę."})
        konta = list(dict.fromkeys(s["konto_id"] for s in strefy if s["konto_id"]))
        adresy: list[dict[str, Any]] = []
        blad_adresow = None
        for konto in konta:
            try:
                adresy += [{"id": a["id"], "email": a["email"], "zweryfikowany": bool(a.get("verified")), "utworzono": a.get("created"), "konto_id": konto}
                           for a in self._strony(f"/accounts/{konto}/email/routing/addresses")]
            except BladAkcji as blad:
                blad_adresow = blad.komunikat
        return {"strefy": sorted(strefy, key=lambda s: s["nazwa"]), "adresy": adresy, "blad_adresow": blad_adresow}

    @staticmethod
    def _id(wartosc: Any, pole: str) -> str:
        if not isinstance(wartosc, str) or not IDENTYFIKATOR.match(wartosc):
            raise BladAkcji("dane-niepoprawne", f"Pole „{pole}” ma niepoprawny identyfikator.")
        return wartosc

    def regula_dodaj(self, strefa_id: Any, adres: Any, cele: Any, nazwa: Any) -> dict[str, Any]:
        strefa = self._id(strefa_id, "strefa_id")
        if not isinstance(adres, str) or not ADRES_EMAIL.match(adres.strip()):
            raise BladAkcji("adres-niepoprawny", "Adres, z którego poczta ma być przekazywana, jest niepoprawny.")
        if not isinstance(cele, list) or not 1 <= len(cele) <= 5 or not all(isinstance(c, str) and ADRES_EMAIL.match(c.strip()) for c in cele):
            raise BladAkcji("adres-niepoprawny", "Podaj od 1 do 5 poprawnych adresów docelowych.")
        domena = self._wywolaj("GET", f"/zones/{strefa}").get("result", {}).get("name", "")
        adres = adres.strip().lower()
        if not adres.endswith("@" + str(domena).lower()):
            raise BladAkcji("adres-niepoprawny", f"Adres musi należeć do domeny {domena}.")
        etykieta = nazwa.strip()[:100] if isinstance(nazwa, str) and nazwa.strip() else "Przekazywanie " + adres
        wynik = self._wywolaj("POST", f"/zones/{strefa}/email/routing/rules", {
            "name": etykieta, "enabled": True, "matchers": [{"type": "literal", "field": "to", "value": adres}],
            "actions": [{"type": "forward", "value": [c.strip().lower() for c in cele]}],
        }).get("result")
        if not isinstance(wynik, dict) or not wynik.get("id"):
            raise BladAkcji("cloudflare-blad", "Cloudflare nie potwierdził utworzenia reguły. Odśwież listę i sprawdź, czy reguła powstała.")
        return {"regula": _regula_widok(wynik), "domena": domena}

    def regula_usun(self, strefa_id: Any, regula_id: Any) -> dict[str, Any]:
        strefa, regula = self._id(strefa_id, "strefa_id"), self._id(regula_id, "regula_id")
        wynik = self._wywolaj("DELETE", f"/zones/{strefa}/email/routing/rules/{regula}").get("result") or {}
        return {"regula": _regula_widok(wynik) if isinstance(wynik, dict) else {"id": regula}}

    def adres_dodaj(self, konto_id: Any, email: Any) -> dict[str, Any]:
        konto = self._id(konto_id, "konto_id")
        if not isinstance(email, str) or not ADRES_EMAIL.match(email.strip()):
            raise BladAkcji("adres-niepoprawny", "Adres docelowy jest niepoprawny.")
        wynik = self._wywolaj("POST", f"/accounts/{konto}/email/routing/addresses", {"email": email.strip().lower()}).get("result") or {}
        return {"id": wynik.get("id"), "email": wynik.get("email"), "zweryfikowany": bool(wynik.get("verified"))}

    def adres_usun(self, konto_id: Any, adres_id: Any) -> dict[str, Any]:
        konto, adres = self._id(konto_id, "konto_id"), self._id(adres_id, "adres_id")
        wynik = self._wywolaj("DELETE", f"/accounts/{konto}/email/routing/addresses/{adres}").get("result") or {}
        return {"id": adres, "email": wynik.get("email") if isinstance(wynik, dict) else None}
