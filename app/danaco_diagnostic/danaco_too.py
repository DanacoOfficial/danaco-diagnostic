# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Danaco Too w panelu: stan rdzenia i usług, wydania klientów, kolejka kont modelu, urządzenia, dziennik, akcje
i rozmowa z asystentem Too z poziomu panelu (sprzężenie panel ↔ rdzeń).

Sprzężenie bez nowych uprawnień: panel jest w rdzeniu Too zwykłym urządzeniem (typ `browser`, klucz Ed25519 panelu).
Parowanie wymaga jednorazowego kodu, który wystawia Danaco Official (zaufane urządzenie albo `danaco_too.admin pair`);
potem panel podpisuje żądania tak jak każdy klient (decyzja architektoniczna o uwierzytelnieniu urządzeń: nagłówki X-Too-*). Rdzeń sam pilnuje poziomu urządzenia,
odwołania i działań krytycznych — panel niczego nie obchodzi. Klucz prywatny panelu leży w katalogu danych usługi (0600)
i nie trafia do odpowiedzi ani dziennika. Model Too nie ma narzędzi (decyzja architektoniczna o ścieżce dostępu do modelu): w panelu proponuje, a polecenia
wykonuje człowiek istniejącymi akcjami panelu (np. restart usługi z oknem potwierdzenia).

Trasy (rejestrowane jednym wpisem `**danaco_too.trasy(self)` w server.py; wszystkie wymagają sesji panelu):
  GET  /api/danaco-too/stan        stan zbiorczy
  POST /api/danaco-too/akcja       {"akcja": "polacz"|"odlacz"|"rotacja-klucza"|"pomiar-kont", "kod"?, "nazwa"?}
  POST /api/danaco-too/rozmowa     {"tekst": "...", "rozmowa"?: "<id>"} → odpowiedź asystenta (do 120 s)
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from functools import partial
from pathlib import Path
from typing import Any

from .authentication import BladAkcji

ADRES_RDZENIA = os.environ.get("DANACO_TOO_ADRES", "http://127.0.0.1:18481")
ADRES_PUBLICZNY = "https://too.danaco-group.pl"
STAN_KONT = Path("/run/danaco-api-gateway/timeout-accounts.json")
JEDNOSTKI = ("danaco-too.service", "danaco-too-worker.service", "danaco-too-postgresql.service",
             "danaco-too-backup.timer", "danaco-too-retention.timer")
POLA_JEDNOSTKI = ("ActiveState", "SubState", "ActiveEnterTimestamp", "NRestarts", "MemoryCurrent", "Result")
LIMIT_HTTP_S = 8.0
LIMIT_ROZMOWY_S = 120.0
MAKS_TEKSTU = 4000
WIERSZE_DZIENNIKA = 40
PODSTAWA_PODPISU = "DANACO-TOO-V1"


class BladToo(Exception):
    def __init__(self, kod: str, komunikat: str) -> None:
        super().__init__(komunikat)
        self.kod, self.komunikat = kod, komunikat


# --- klucz panelu (tożsamość urządzenia w rdzeniu Too) ------------------------------------------------------------


def _plik_klucza(katalog_danych: Path) -> Path:
    return Path(katalog_danych) / "danaco-too" / "urzadzenie.json"


def _wczytaj_urzadzenie(katalog_danych: Path) -> dict[str, str] | None:
    try:
        dane = json.loads(_plik_klucza(katalog_danych).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dane if isinstance(dane, dict) and dane.get("deviceId") and dane.get("klucz") else None


def _zapisz_urzadzenie(katalog_danych: Path, dane: dict[str, str]) -> None:
    plik = _plik_klucza(katalog_danych)
    plik.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tymczasowy = plik.with_suffix(".tmp")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as f:
        json.dump(dane, f)
    os.replace(tymczasowy, plik)


def _klucz_prywatny(b64: str):  # noqa: ANN202 - typ z cryptography ładowany leniwie
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(b64))


def _nowy_klucz() -> tuple[str, str]:
    """(prywatny Base64, publiczny Base64) — surowe 32 bajty Ed25519."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
    k = Ed25519PrivateKey.generate()
    prywatny = k.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    publiczny = k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return base64.b64encode(prywatny).decode(), base64.b64encode(publiczny).decode()


def tekst_podpisu(metoda: str, cel: str, cialo: bytes, czas: int, nonce: str, urzadzenie: str) -> bytes:
    """Tekst podpisu żądania — ten sam układ co `danaco_too.auth.tekst_zadania` w rdzeniu (decyzja architektoniczna o uwierzytelnieniu urządzeń)."""
    return "\n".join([PODSTAWA_PODPISU, metoda.upper(), cel, hashlib.sha256(cialo).hexdigest(), str(czas), nonce, urzadzenie]).encode()


def naglowki_podpisu(klucz_b64: str, metoda: str, cel: str, cialo: bytes, urzadzenie: str) -> dict[str, str]:
    czas, nonce = int(time.time()), secrets.token_urlsafe(24)
    podpis = _klucz_prywatny(klucz_b64).sign(tekst_podpisu(metoda, cel, cialo, czas, nonce, urzadzenie))
    return {"X-Too-Device": urzadzenie, "X-Too-Timestamp": str(czas), "X-Too-Nonce": nonce,
            "X-Too-Signature": base64.b64encode(podpis).decode()}


# --- HTTP do rdzenia -----------------------------------------------------------------------------------------------


def _zadanie(metoda: str, cel: str, dane: dict[str, Any] | None = None, *, urzadzenie: dict[str, str] | None = None,
             podpis_rejestracji: tuple[str, str] | None = None, limit_s: float = LIMIT_HTTP_S) -> tuple[int, Any]:
    cialo = json.dumps(dane, separators=(",", ":")).encode() if dane is not None else b""
    naglowki = {"Accept": "application/json"}
    if dane is not None:
        naglowki["Content-Type"] = "application/json"
    if urzadzenie is not None:
        naglowki.update(naglowki_podpisu(urzadzenie["klucz"], metoda, cel, cialo, urzadzenie["deviceId"]))
    elif podpis_rejestracji is not None:
        naglowki.update(naglowki_podpisu(podpis_rejestracji[0], metoda, cel, cialo, "register"))
    zad = urllib.request.Request(ADRES_RDZENIA + cel, data=cialo if dane is not None else None, method=metoda, headers=naglowki)
    try:
        with urllib.request.urlopen(zad, timeout=limit_s) as odp:
            tresc = odp.read()
            return odp.status, json.loads(tresc) if tresc else None
    except urllib.error.HTTPError as blad:
        try:
            return blad.code, json.loads(blad.read() or b"null")
        except ValueError:
            return blad.code, None
    except (OSError, ValueError) as blad:
        raise BladToo("rdzen-niedostepny", f"Rdzeń Danaco Too nie odpowiada ({type(blad).__name__}).") from None


def _blad_rdzenia(status: int, dane: Any, domyslny: str) -> BladToo:
    kod = dane.get("code") if isinstance(dane, dict) else None
    tekst = dane.get("message") if isinstance(dane, dict) else None
    return BladToo(str(kod or f"http-{status}"), str(tekst or domyslny))


# --- odczyty -------------------------------------------------------------------------------------------------------


def _jednostki() -> list[dict[str, Any]]:
    wynik = []
    for jednostka in JEDNOSTKI:
        try:
            p = subprocess.run(["systemctl", "show", "--timestamp=unix", "-p", ",".join(POLA_JEDNOSTKI), jednostka],
                               capture_output=True, text=True, timeout=10, check=False)
            pola = dict(w.split("=", 1) for w in p.stdout.splitlines() if "=" in w)
        except (OSError, subprocess.TimeoutExpired):
            pola = {}
        od = pola.get("ActiveEnterTimestamp", "")
        pamiec = pola.get("MemoryCurrent", "")
        wynik.append({
            "jednostka": jednostka, "stan": pola.get("ActiveState", "nieznany"), "podstan": pola.get("SubState", ""),
            "od": int(od[1:]) if od.startswith("@") and od[1:].isdigit() else None,
            "restarty": int(pola["NRestarts"]) if pola.get("NRestarts", "").isdigit() else None,
            "pamiec_b": int(pamiec) if pamiec.isdigit() else None, "wynik": pola.get("Result", ""),
        })
    return wynik


def _dziennik() -> list[str]:
    try:
        p = subprocess.run(["journalctl", "-u", "danaco-too.service", "-u", "danaco-too-worker.service", "-n", str(WIERSZE_DZIENNIKA),
                            "--no-pager", "-o", "short-iso", "-q"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    # wiersze rdzenia są JSON bez treści rozmów i bez sekretów (redakcja w rdzeniu); przycięte do 300 znaków
    return [w[:300] for w in p.stdout.splitlines() if w.strip()][-WIERSZE_DZIENNIKA:]


def _wydania() -> dict[str, Any]:
    try:
        with urllib.request.urlopen(ADRES_PUBLICZNY + "/releases/latest.json", timeout=LIMIT_HTTP_S) as odp:
            dane = json.loads(odp.read())
    except (OSError, ValueError) as blad:
        return {"dostepne": False, "powod": f"Manifest wydań niedostępny ({type(blad).__name__})."}
    pliki = [{"nazwa": p.get("nazwa"), "plik": p.get("plik"), "rozmiar": p.get("rozmiar"), "sha256": p.get("sha256"),
              "podpisany": p.get("signed"), "adres": f"{ADRES_PUBLICZNY}/releases/{p.get('plik')}"} for p in dane.get("pliki", [])]
    return {"dostepne": True, "wersja": dane.get("wersja"), "data": dane.get("data"), "pliki": pliki,
            "strona": ADRES_PUBLICZNY + "/pobierz/"}


def _konta_pomiar() -> dict[str, Any]:
    """Kolejka kont z pomiaru limitów w bramie API (`timeout-accounts`) (bez sekretów) — gdy rdzeń nie jest połączony, to jedyne źródło."""
    try:
        dane = json.loads(STAN_KONT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"dostepne": False}
    konta = [{"account": n, "state": w.get("state"), "util5h": w.get("util_5h"), "util7d": w.get("util_7d"), "resetAt": w.get("reset")}
             for n, w in sorted((dane.get("accounts") or {}).items()) if isinstance(w, dict)]
    return {"dostepne": True, "measuredAt": dane.get("updated_at"), "queue": konta,
            "available": sum(1 for k in konta if k["state"] == "ok")}


def stan(katalog_danych: Path) -> dict[str, Any]:
    wynik: dict[str, Any] = {"jednostki": _jednostki(), "wydania": _wydania(), "dziennik": _dziennik(), "konta_pomiar": _konta_pomiar()}
    try:
        status, zdrowie = _zadanie("GET", "/api/zdrowie")
        wynik["zdrowie"] = {"ok": status == 200 and isinstance(zdrowie, dict) and zdrowie.get("status") == "ok", **(zdrowie or {})}
    except BladToo as blad:
        wynik["zdrowie"] = {"ok": False, "powod": blad.komunikat}
    urz = _wczytaj_urzadzenie(katalog_danych)
    wynik["polaczenie"] = {"polaczony": urz is not None, "deviceId": urz["deviceId"] if urz else None,
                           "nazwa": urz.get("nazwa") if urz else None, "od": urz.get("od") if urz else None}
    if urz is not None and wynik["zdrowie"].get("ok"):
        try:
            s1, migawka = _zadanie("GET", "/api/stan", urzadzenie=urz)
            s2, urzadzenia = _zadanie("GET", "/api/urzadzenia", urzadzenie=urz)
            if s1 == 200 and isinstance(migawka, dict):
                wynik["rdzen"] = migawka
            if s2 == 200 and isinstance(urzadzenia, dict):
                wynik["urzadzenia"] = [{k: u.get(k) for k in ("id", "name", "type", "level", "createdAt", "lastSeenAt", "revokedAt")}
                                       for u in urzadzenia.get("items", [])]
            if s1 in (401, 403):
                wynik["polaczenie"]["blad"] = _blad_rdzenia(s1, migawka, "Rdzeń odrzucił klucz panelu.").komunikat
        except BladToo as blad:
            wynik["polaczenie"]["blad"] = blad.komunikat
    return wynik


# --- akcje ---------------------------------------------------------------------------------------------------------


def polacz(katalog_danych: Path, kod: str, nazwa: str) -> dict[str, Any]:
    czysty = "".join(z for z in str(kod).upper() if z.isalnum())
    if len(czysty) != 10:
        raise BladToo("kod-niepoprawny", "Kod parowania ma 10 znaków: litery i cyfry.")
    nazwa = (str(nazwa).strip() or "Panel Danaco Diagnostic")[:60]
    prywatny, publiczny = _nowy_klucz()
    dane = {"pairingCode": czysty, "deviceName": nazwa, "deviceType": "browser", "publicKey": publiczny}
    status, odp = _zadanie("POST", "/api/urzadzenia/rejestracja", dane, podpis_rejestracji=(prywatny, publiczny))
    if status != 201 or not isinstance(odp, dict) or not odp.get("deviceId"):
        raise _blad_rdzenia(status, odp, "Rdzeń nie przyjął kodu parowania.")
    _zapisz_urzadzenie(katalog_danych, {"deviceId": odp["deviceId"], "klucz": prywatny, "nazwa": nazwa, "od": int(time.time()),
                                         "poziom": odp.get("level", "")})
    return {"deviceId": odp["deviceId"], "poziom": odp.get("level")}


def odlacz(katalog_danych: Path) -> dict[str, Any]:
    urz = _wczytaj_urzadzenie(katalog_danych)
    if urz is None:
        return {"odlaczono": False}
    odwolano = False
    try:
        status, _ = _zadanie("POST", f"/api/urzadzenia/{urz['deviceId']}/odwolaj", {}, urzadzenie=urz)
        odwolano = status in (200, 204)
    except BladToo:
        pass
    _plik_klucza(katalog_danych).unlink(missing_ok=True)
    return {"odlaczono": True, "odwolano_w_rdzeniu": odwolano}


def rotacja_klucza(katalog_danych: Path) -> dict[str, Any]:
    """Wymiana klucza panelu w rdzeniu (POST /api/urzadzenia/klucz z dowodem posiadania nowego klucza)."""
    urz = _wczytaj_urzadzenie(katalog_danych)
    if urz is None:
        raise BladToo("niepolaczony", "Panel nie jest połączony z Danaco Too.")
    prywatny, publiczny = _nowy_klucz()
    dowod = _klucz_prywatny(prywatny).sign(f"DANACO-TOO-KEY-V1\n{urz['deviceId']}\n{publiczny}".encode())
    status, odp = _zadanie("POST", "/api/urzadzenia/klucz", {"newPublicKey": publiczny, "proof": base64.b64encode(dowod).decode()}, urzadzenie=urz)
    if status != 200:
        raise _blad_rdzenia(status, odp, "Rdzeń nie przyjął nowego klucza.")
    _zapisz_urzadzenie(katalog_danych, {**urz, "klucz": prywatny, "klucz_od": int(time.time())})
    return {"wymieniono": True}


def pomiar_kont() -> dict[str, Any]:
    """Natychmiastowy pomiar kont modelu w bramie API (pomocnik `danaco-official-accounts check` → `danaco-api-gateway timeout-accounts probe`)."""
    try:
        p = subprocess.run(["/usr/bin/sudo", "-n", "/usr/local/sbin/danaco-official-accounts", "check"], capture_output=True, text=True, timeout=75, check=False)
    except (OSError, subprocess.TimeoutExpired) as blad:
        raise BladToo("pomiar-nieudany", f"Nie udało się uruchomić pomiaru kont ({type(blad).__name__}).") from None
    if p.returncode != 0:
        raise BladToo("pomiar-nieudany", "Usługa panelu nie może uruchomić pomiaru kont przez bramę API (brak uprawnienia albo brama nie odpowiada). Brama mierzy konta także sama.")
    return {"uruchomiono": True}


def rozmowa(katalog_danych: Path, tekst: str, rozmowa_id: str | None) -> dict[str, Any]:
    """Wiadomość do asystenta Too z panelu i jego odpowiedź (czytana ze strumienia SSE rdzenia do `chat.end`)."""
    urz = _wczytaj_urzadzenie(katalog_danych)
    if urz is None:
        raise BladToo("niepolaczony", "Najpierw połącz panel z Danaco Too kodem parowania.")
    tekst = str(tekst or "").strip()
    if not tekst:
        raise BladToo("pusta-wiadomosc", "Wpisz treść wiadomości.")
    if len(tekst) > MAKS_TEKSTU:
        raise BladToo("za-dluga-wiadomosc", f"Wiadomość może mieć najwyżej {MAKS_TEKSTU} znaków.")
    if not rozmowa_id:
        status, odp = _zadanie("POST", "/api/rozmowy", {"title": "Panel diagnostic: " + tekst[:60]}, urzadzenie=urz)
        if status not in (200, 201) or not isinstance(odp, dict):
            raise _blad_rdzenia(status, odp, "Nie udało się założyć rozmowy.")
        rozmowa_id = str(odp.get("conversationId"))
    status, migawka = _zadanie("GET", "/api/stan", urzadzenie=urz)
    ostatni = int(migawka.get("lastSeq", 0)) if status == 200 and isinstance(migawka, dict) else 0
    status, odp = _zadanie("POST", f"/api/rozmowy/{rozmowa_id}/wiadomosci", {"text": tekst, "clientId": f"panel-{uuid.uuid4().hex[:12]}"}, urzadzenie=urz)
    if status not in (200, 201, 202):
        raise _blad_rdzenia(status, odp, "Rdzeń nie przyjął wiadomości.")
    fragmenty, powod, blad = _czytaj_strumien(urz, rozmowa_id, ostatni)
    return {"rozmowa": rozmowa_id, "odpowiedz": "".join(fragmenty), "powod": powod, "blad": blad}


def _czytaj_strumien(urz: dict[str, str], rozmowa_id: str, od_seq: int) -> tuple[list[str], str, str | None]:
    cel = f"/api/zdarzenia?last_event_id={od_seq}"
    zad = urllib.request.Request(ADRES_RDZENIA + cel, headers={"Accept": "text/event-stream", **naglowki_podpisu(urz["klucz"], "GET", cel, b"", urz["deviceId"])})
    fragmenty: list[str] = []
    koniec = time.monotonic() + LIMIT_ROZMOWY_S
    try:
        with urllib.request.urlopen(zad, timeout=LIMIT_ROZMOWY_S) as strumien:
            for wiersz in strumien:
                if time.monotonic() > koniec:
                    return fragmenty, "timeout", "Asystent nie odpowiedział w ciągu 120 s."
                if not wiersz.startswith(b"data:"):
                    continue
                try:
                    koperta = json.loads(wiersz[5:].strip())
                except ValueError:
                    continue
                ladunek = koperta.get("payload") or {}
                if ladunek.get("conversationId") not in (None, rozmowa_id):
                    continue
                if koperta.get("type") == "chat.chunk" and ladunek.get("conversationId") == rozmowa_id:
                    fragmenty.append(str(ladunek.get("text", "")))
                elif koperta.get("type") == "chat.end" and ladunek.get("conversationId") == rozmowa_id:
                    return fragmenty, str(ladunek.get("reason", "complete")), None
                elif koperta.get("type") == "error" and ladunek.get("code") and koperta.get("conversationId", rozmowa_id) == rozmowa_id:
                    return fragmenty, "failed", str(ladunek.get("message") or ladunek.get("code"))
    except (OSError, ValueError) as blad:
        return fragmenty, "failed", f"Strumień odpowiedzi przerwany ({type(blad).__name__})."
    return fragmenty, "failed", "Strumień odpowiedzi zakończył się bez końca odpowiedzi."


# --- trasy panelu --------------------------------------------------------------------------------------------------


def _obsluz(handler: Any, rodzaj: str) -> None:
    handler._wymagaj_sesji(aktywnosc=rodzaj != "stan")
    katalog = Path(handler.usluga.ustawienia.katalog_danych)
    try:
        if rodzaj == "stan":
            handler._json({"ok": True, **stan(katalog)})
            return
        zadanie = handler._tresc_json()
        if rodzaj == "rozmowa":
            wynik = rozmowa(katalog, zadanie.get("tekst", ""), zadanie.get("rozmowa"))
        else:
            akcja = zadanie.get("akcja")
            if akcja == "polacz":
                wynik = polacz(katalog, zadanie.get("kod", ""), zadanie.get("nazwa", ""))
            elif akcja == "odlacz":
                wynik = odlacz(katalog)
            elif akcja == "rotacja-klucza":
                wynik = rotacja_klucza(katalog)
            elif akcja == "pomiar-kont":
                wynik = pomiar_kont()
            else:
                raise BladToo("akcja-nieznana", "Nieznane działanie Danaco Too.")
    except BladToo as blad:
        raise BladAkcji(blad.kod, blad.komunikat) from blad
    handler._json({"ok": True, **wynik})


def trasy(handler: Any) -> dict[tuple[str, str], Any]:
    """Trasy Danaco Too do rejestru tras usługi (jeden wpis w server.py)."""
    return {
        ("GET", "/api/danaco-too/stan"): partial(_obsluz, handler, "stan"),
        ("POST", "/api/danaco-too/akcja"): partial(_obsluz, handler, "akcja"),
        ("POST", "/api/danaco-too/rozmowa"): partial(_obsluz, handler, "rozmowa"),
    }
