"""Uwierzytelnienia GitHub serwera: klucze dostępu (tokeny) i klucze wdrożeniowe z katalogu sekretów oraz logowanie `gh` konta Danaco Official
— stan i sprawdzenie ważności.

Odczyt `tokeny-github` (przez `odczyty_zarzadzania`, więc także dla innego serwera Danaco) zwraca wyłącznie: nazwę wpisu, ścieżkę pliku,
rodzaj (token klasyczny, drobnoziarnisty, aplikacji, OAuth `gh`, klucz SSH), czas zmiany pliku i — z `{"test": true}` — wynik sprawdzenia:
ważny albo nie, login konta, zakresy i datę wygaśnięcia z nagłówków GitHuba. Wartości tokenów i kluczy nie trafiają do odpowiedzi,
dziennika ani argumentów procesów: token idzie tylko w nagłówku żądania HTTPS, klucz SSH ssh czyta sam z pliku.

Do GitHuba wysyłane są wyłącznie wartości, które wyglądają na jego token (przedrostki `ghp_`, `github_pat_`, `gho_`, `ghs_`, `ghu_`) albo
stoją w zmiennej o nazwie tokenu GitHuba (`GH_TOKEN`, `GITHUB_TOKEN`, `GITHUB_PAT`, `GH_ENTERPRISE_TOKEN`). Inny sekret z tych samych plików
(np. ogólna zmienna `TOKEN=` innej usługi) dostaje wynik „nie sprawdzono” i nigdy nie opuszcza serwera. Połączenie SSH z GitHubem ufa tylko
opublikowanym kluczom jego hostów (plik `github-known-hosts` w katalogu stanu, pisany przez ten moduł).
Odnowienie tokenu robi się poza stroną (GitHub, `gh auth refresh` w terminalu), bo strona nie przechowuje sekretów GitHuba.
"""

from __future__ import annotations

import concurrent.futures
import glob
import http.client
import json
import pwd
import re
import socket
import ssl
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...kontekst import SRODOWISKO_POLECEN, Kontekst, iso
from ...pliki import zapisz_atomowo
from ...uwierzytelnianie import BladAkcji

KATALOG_SEKRETOW = Path("/etc/danaco/secrets")
# Wpisy GitHuba z wykazu sekretów (key-indeks): pliki env interfejsu, tokeny potoku i runnerów, klucze i tokeny agentów repozytoriów.
WZORCE = (
    "api/github*.env", "servers/*github*", "servers/danaco-agent-*",
    "danaco-nexus-2.0/pipeline/secrets/github-*.token", "danaco-nexus-2.0/runners/secrets/github-*.token",
)
# Klucze SSH do serwerów (nie do GitHuba) leżą w tym samym katalogu `servers/` — sprawdzenie logowania do GitHuba dałoby fałszywy błąd.
KLUCZE_SERWEROW = frozenset({
    "admin-danaco-nexus", "admin-danaco-server", "danaco-agent-danaco-nexus", "danaco-agent-danaco-server", "admin-danaco-vm-remote",
    "danaco-agent-danaco-vm-remote", "e-kancelaria-monitor-danaco-server",
})
MAKS_WPISOW = 80
MAKS_PLIK_B = 64 * 1024
MIN_DLUGOSC_SEKRETU = 20
LIMIT_HTTP_S = 10.0
LIMIT_SSH_S = 15.0
WZOR_TOKENU = re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{20,}|ghu_[A-Za-z0-9]{20,})\b")
# Zmienne, których wartość jest tokenem GitHuba niezależnie od jej budowy; ogólna `TOKEN=` bywa sekretem innej usługi.
ZMIENNE_TOKENU_GITHUB = frozenset({"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_PAT"})
WZOR_ZMIENNEJ = re.compile(r"^\s*(?:export\s+)?(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITHUB_PAT|TOKEN)\s*=\s*['\"]?([^'\"\s#]+)", re.M)
WZOR_OAUTH_GH = re.compile(r"^\s*oauth_token:\s*['\"]?([^'\"\s]+)", re.M)
RODZAJE = {
    "ghp_": "token klasyczny", "github_pat_": "token drobnoziarnisty", "gho_": "token OAuth", "ghs_": "token aplikacji (instalacja)", "ghu_": "token użytkownika aplikacji",
}
RODZAJ_KLUCZA_SSH = "klucz SSH"
RODZAJ_OAUTH_GH = "token OAuth gh"
RODZAJ_NIEROZPOZNANY = "sekret nierozpoznany (zmienna TOKEN)"
OPIS_NIESPRAWDZONEGO = "Nie wygląda na klucz GitHub, nie sprawdzono."
NAZWA_PLIKU_ZNANYCH_HOSTOW = "github-known-hosts"
# Opublikowane klucze hostów GitHuba (dokumentacja GitHuba „SSH key fingerprints”; odciski SHA256: +DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU,
# p2QAMXNIC1TJYWeIOttrVc98/R1BUFWu3/LiyKgUfQM, uNiVztksCsDhcc0u9e8BujQXVUpKZIDTMczCvj3tD2s). Pierwsze połączenie nie przyjmuje obcego klucza hosta.
KLUCZE_HOSTOW_GITHUB = (
    "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl",
    "github.com ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBEmKSENjQEezOmxkZMy7opKgwFB9nkt5YRrYMjNuG5N87uRgg6CLrbo5wAdT/y6v0mKV0U2w0WZ2YB/++Tpockg=",
    "github.com ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQCj7ndNxQowgcQnjshcLrqPEiiphnt+VTTvDP6mHBL9j1aNUkY4Ue1gvwnGLVlOhGeYrnZaMgRK6+PKCUXaDbC7qtbW8gIkhL7aGCsOr/"
    "C56SJMy/BCZfxd1nWzAOxSDPgVsmerOBYfNqltV9/hWCqBywINIR+5dIg6JTJ72pcEpEjcYgXkE2YEFXV1JHnsKgbLWNlhScqb2UmyRkQyytRLtL+38TGxkxCflmO+5Z8CSSNY7GidjMIZ7Q4zMjA2n1nGrlTDkzwDCsw+"
    "wqFPGQA179cnfGWOWRVruj16z6XyvxvjJwbz0wQZ75XK5tKSb7FNyeIEs4TT4jk+S4dhPeAUC5y+bDYirYgM4GC7uEnztnZyaVWQ7B381AK4Qdrwt51ZqExKbQpTUNn+EjqoTwvqNj4kqx5QUCI0ThS/"
    "YkOxJCXmPUWZbhjpCg56i+2aB6CmK2JGhn57K5mj0MNdBXA4/WnwH6XoPWJzK5Nyu2zB3nAZp+S5hpQs+p1vN1/wsjk=",
)


@dataclass(frozen=True)
class Sekret:
    """Sekret rozpoznany w pliku: rodzaj do pokazania, wartość (pusta dla klucza SSH, który ssh czyta sam z pliku) i czy wolno go sprawdzić w GitHubie."""

    rodzaj: str
    wartosc: str
    sprawdzalny: bool


def _rodzaj_tokenu(token: str) -> str:
    return next((opis for przedrostek, opis in RODZAJE.items() if token.startswith(przedrostek)), "token")


def _czytaj(sciezka: Path) -> str | None:
    try:
        if not sciezka.is_file() or sciezka.stat().st_size > MAKS_PLIK_B:
            return None
        return sciezka.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _sekret(tresc: str) -> Sekret | None:
    """Sekret z treści pliku: klucz prywatny SSH, oauth_token z hosts.yml gh, zmienna z tokenem albo sam token.

    Wartość ogólnej zmiennej `TOKEN=`, która nie wygląda na token GitHuba, może być sekretem innej usługi: wpis dostaje rodzaj
    nierozpoznany bez wartości i nie jest sprawdzany (wartość nie może trafić do api.github.com)."""
    if "PRIVATE KEY-----" in tresc:
        return Sekret(RODZAJ_KLUCZA_SSH, "", True)
    if (m := WZOR_OAUTH_GH.search(tresc)) is not None:
        return Sekret(RODZAJ_OAUTH_GH, m.group(1), True)
    if (m := WZOR_ZMIENNEJ.search(tresc)) is not None and len(m.group(2)) >= MIN_DLUGOSC_SEKRETU:
        zmienna, wartosc = m.group(1), m.group(2)
        if zmienna in ZMIENNE_TOKENU_GITHUB or WZOR_TOKENU.fullmatch(wartosc):
            return Sekret(_rodzaj_tokenu(wartosc), wartosc, True)
        return Sekret(RODZAJ_NIEROZPOZNANY, "", False)
    if (m := WZOR_TOKENU.search(tresc)) is not None:
        return Sekret(_rodzaj_tokenu(m.group(1)), m.group(1), True)
    return None


def _pliki(katalog: Path, dom_wlasciciela: Path | None) -> list[Path]:
    wynik: list[Path] = []
    for wzorzec in WZORCE:
        for sciezka in sorted(glob.glob(str(katalog / wzorzec))):
            p = Path(sciezka)
            if p.name in KLUCZE_SERWEROW or "diagnostic" in p.name:
                continue
            if p.is_dir():
                wynik += sorted(x for x in p.iterdir() if x.is_file() and not x.name.endswith(".pub"))[:10]
            elif p.is_file():
                wynik.append(p)
    if dom_wlasciciela is not None:
        wynik.append(dom_wlasciciela / ".config" / "gh" / "hosts.yml")
    return list(dict.fromkeys(wynik))[:MAKS_WPISOW]


def _naglowki(odpowiedz: http.client.HTTPResponse) -> dict[str, str]:
    return {k.lower(): v for k, v in odpowiedz.getheaders()}


def sprawdz_token(token: str) -> dict[str, Any]:
    """GET /rate_limit (działa dla każdego ważnego tokenu, także aplikacji), potem /user dla loginu; token tylko w nagłówku."""
    def zadanie(sciezka: str) -> tuple[int, dict[str, str], Any]:
        polaczenie = http.client.HTTPSConnection("api.github.com", timeout=LIMIT_HTTP_S, context=ssl.create_default_context())
        try:
            polaczenie.request("GET", sciezka, headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "danaco-diagnostic"})
            odp = polaczenie.getresponse()
            tresc = odp.read(MAKS_PLIK_B)
            try:
                dane = json.loads(tresc)
            except ValueError:
                dane = None
            return odp.status, _naglowki(odp), dane
        finally:
            polaczenie.close()
    try:
        kod, naglowki, _ = zadanie("/rate_limit")
    except (OSError, http.client.HTTPException, socket.timeout) as blad:
        return {"stan": "blad", "opis": f"GitHub nie odpowiada: {blad.__class__.__name__}"}
    if kod == 401:
        return {"stan": "niewazny", "opis": "GitHub odrzucił klucz dostępu (401): wygasł albo został unieważniony."}
    if kod != 200:
        return {"stan": "blad", "opis": f"GitHub zwrócił HTTP {kod}."}
    wynik: dict[str, Any] = {
        "stan": "wazny", "opis": "Klucz dostępu ważny.", "zakresy": naglowki.get("x-oauth-scopes") or None,
        "wygasa": naglowki.get("github-authentication-token-expiration") or None,
        "limit_pozostalo": naglowki.get("x-ratelimit-remaining"),
    }
    try:
        kod_u, _, dane = zadanie("/user")
        if kod_u == 200 and isinstance(dane, dict):
            wynik["login"] = dane.get("login")
    except (OSError, http.client.HTTPException, socket.timeout):
        pass
    return wynik


def plik_znanych_hostow(katalog_stanu: Path) -> Path:
    """Plik known_hosts z opublikowanymi kluczami hostów GitHuba w katalogu stanu usługi; zapisywany atomowo tylko, gdy treść się różni."""
    plik = katalog_stanu / NAZWA_PLIKU_ZNANYCH_HOSTOW
    tresc = "".join(klucz + "\n" for klucz in KLUCZE_HOSTOW_GITHUB)
    try:
        if plik.read_text(encoding="utf-8") == tresc:
            return plik
    except OSError:
        pass
    zapisz_atomowo(plik, tresc)
    return plik


def sprawdz_klucz(sciezka: Path, katalog_stanu: Path) -> dict[str, Any]:
    """`ssh -T git@github.com` z tym kluczem, ufając wyłącznie opublikowanym kluczom hostów GitHuba (`StrictHostKeyChecking=yes`);
    GitHub odpowiada „successfully authenticated” (kod 1) dla klucza wdrożeniowego i konta."""
    try:
        znane = plik_znanych_hostow(katalog_stanu)
    except OSError as blad:
        return {"stan": "blad", "opis": f"Nie udało się zapisać kluczy hostów GitHuba: {blad.strerror or blad}"}
    polecenie = ["ssh", "-i", str(sciezka), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
                 "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={znane}", "-F", "/dev/null", "-T", "git@github.com"]
    try:
        wynik = subprocess.run(polecenie, capture_output=True, timeout=LIMIT_SSH_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        return {"stan": "blad", "opis": "GitHub nie odpowiedział na czas (SSH)."}
    except OSError as blad:
        return {"stan": "blad", "opis": f"Nie udało się uruchomić ssh: {blad.strerror or blad}"}
    tekst = wynik.stderr.decode("utf-8", "replace")
    if "successfully authenticated" in tekst:
        m = re.search(r"Hi ([^!]+)!", tekst)
        return {"stan": "wazny", "opis": "Klucz przyjęty przez GitHub.", "login": m.group(1) if m else None}
    if "Permission denied" in tekst:
        return {"stan": "niewazny", "opis": "GitHub odrzucił klucz (Permission denied): klucz usunięty z repozytorium albo konta."}
    if "Host key verification failed" in tekst:
        return {"stan": "blad", "opis": "Serwer po drugiej stronie podał inny klucz hosta niż opublikowany przez GitHub — połączenie przerwane bez wysłania klucza."}
    return {"stan": "blad", "opis": (next((w.strip() for w in tekst.splitlines() if w.strip()), "") or f"kod {wynik.returncode}")[:200]}


# Dawne nazwy z przedrostkiem `test_` (myliły się z testami) — aliasy do fali 3.
test_tokenu = sprawdz_token
test_klucza = sprawdz_klucz


def _dom_wlasciciela() -> Path | None:
    try:
        return Path(pwd.getpwnam("danaco-official").pw_dir)
    except KeyError:
        return None


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None, katalog: Path = KATALOG_SEKRETOW, dom_wlasciciela: Path | None = None) -> dict[str, Any]:
    parametry = parametry or {}
    if set(parametry) - {"test"} or not isinstance(parametry.get("test", False), bool):
        raise BladAkcji("zle-zadanie", "Odczyt kluczy dostępu GitHub przyjmuje tylko parametr test (prawda albo fałsz).")
    test = parametry.get("test", False)
    wpisy: list[tuple[dict[str, Any], Sekret, Path]] = []
    for sciezka in _pliki(katalog, dom_wlasciciela if dom_wlasciciela is not None else _dom_wlasciciela()):
        tresc = _czytaj(sciezka)
        sekret = _sekret(tresc) if tresc is not None else None
        if sekret is None:
            continue
        try:
            zmieniono = iso(sciezka.stat().st_mtime)
        except OSError:
            zmieniono = None
        nazwa = sciezka.parent.name + "/" + sciezka.name if sciezka.parent != katalog / "api" and sciezka.parent.name != "secrets" else sciezka.name
        wpisy.append(({"nazwa": nazwa, "sciezka": str(sciezka), "rodzaj": sekret.rodzaj, "zmieniono": zmieniono, "test": None}, sekret, sciezka))

    def sprawdz(wpis: tuple[dict[str, Any], Sekret, Path]) -> dict[str, Any]:
        opis, sekret, sciezka = wpis
        if not test:
            return opis
        if not sekret.sprawdzalny:
            opis["test"] = {"stan": "nieznany", "opis": OPIS_NIESPRAWDZONEGO}
        elif sekret.rodzaj == RODZAJ_KLUCZA_SSH:
            opis["test"] = sprawdz_klucz(sciezka, k.ustawienia.katalog_stanu)
        else:
            opis["test"] = sprawdz_token(sekret.wartosc)
        return opis
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pula:
        lista = list(pula.map(sprawdz, wpisy))
    return {"serwer": k.ustawienia.serwer, "sprawdzono": iso(time.time()) if test else None, "tokeny": lista,
            "podsumowanie": {"razem": len(lista), "wazne": sum(1 for w in lista if (w["test"] or {}).get("stan") == "wazny"),
                             "niewazne": sum(1 for w in lista if (w["test"] or {}).get("stan") == "niewazny")}}


def bez_sekretow(tekst: str) -> bool:
    """Do testów: czy w tekście nie ma niczego, co wygląda na token GitHuba albo klucz prywatny."""
    return WZOR_TOKENU.search(tekst) is None and "PRIVATE KEY" not in tekst
