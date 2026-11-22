# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klucze SSH modelu dostępów na serwerze źródłowym: założenie pary kluczy, gdy jej nie ma, i odczyt klucza publicznego z odciskiem.

Klucz prywatny powstaje wyłącznie na serwerze, z którego łączy się jego właściciel (konto źródłowe automatu albo root dla Danaco Official),
w katalogu kluczy z modelu, z prawami właściciel:właściciel 0600; nigdy nie opuszcza serwera. Panel dostaje tylko klucz publiczny i odcisk,
które trafiają do rejestru `keys.tsv` w danaco-config. Istniejący klucz nie jest nadpisywany (ponowienie zapisu jest bezpieczne).
Polecenie idzie poza sandboxem usługi (katalog sekretów leży w /etc, tylko do odczytu dla jednostki usługi).
"""

import re
from typing import Any

from .accesses import Klucz
from .accesses_effects import KluczPubliczny
from .context import BladZrodla, Kontekst
from .outside_sandbox import ostatni_wiersz, uruchom as uruchom_poza_sandbox
from .settings import WZOR_UZYTKOWNIKA
from .authentication import BladAkcji

LIMIT_KLUCZA_S = 30.0
MAKS_KLUCZY = 40
# Katalog kluczy z modelu musi leżeć w katalogu sekretów Danaco: tylko tam klucz prywatny jest poza kopiami i poza zasięgiem kont sesji.
WZOR_KATALOGU = re.compile(r"^/etc/danaco/secrets/[a-z0-9][a-z0-9-]{0,62}\Z")
WZOR_KOMENTARZA = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}@[a-z0-9][a-z0-9-]{0,126}\Z")
WZOR_LINII = re.compile(r"^(ssh-ed25519) ([A-Za-z0-9+/=]{40,200})(?: (\S{1,190}))?\Z")
WZOR_ODCISKU = re.compile(r"^\d+ (SHA256:[A-Za-z0-9+/]{43}) ")
# Skrypt dostaje ścieżkę, komentarz i konto jako argumenty (bez składania tekstu polecenia). Brak pary: ssh-keygen z umask 077, potem właściciel
# i 0600; brak samego pliku publicznego: odtworzenie z prywatnego. Na końcu treść pliku publicznego i odcisk (dwa wiersze).
SKRYPT = r'''set -eu
f="$1"; c="$2"; o="$3"
umask 077
if [ ! -e "$f" ]; then
  ssh-keygen -q -t ed25519 -N "" -C "$c" -f "$f" >/dev/null
  chmod 0600 "$f"
elif [ ! -e "$f.pub" ]; then
  printf '%s %s\n' "$(ssh-keygen -y -f "$f" | cut -d' ' -f1-2)" "$c" > "$f.pub"
fi
chmod 0644 "$f.pub"
# Konto techniczne powstaje dopiero wdrożeniem (danaco-account create): do tego czasu klucz należy do roota, a krok kluczy wdrożenia przekaże go kontu.
if id -u "$o" >/dev/null 2>&1; then
  chown "$o:$(id -gn "$o")" "$f" "$f.pub"
else
  echo "konto $o jeszcze nie istnieje: klucz należy do roota do wdrożenia konta" >&2
fi
head -n 1 "$f.pub"
ssh-keygen -l -E sha256 -f "$f.pub"
'''


def waliduj_klucze(dane: Any) -> dict[str, Any]:
    """Cel akcji `dostepy-klucze`: katalog kluczy i lista kluczy (id, komentarz, właściciel) tego serwera."""
    if not isinstance(dane, dict) or set(dane) != {"katalog", "klucze"}:
        raise BladAkcji("zle-zadanie", "Żądanie kluczy musi podać katalog kluczy i listę kluczy.")
    if not isinstance(dane["katalog"], str) or not WZOR_KATALOGU.match(dane["katalog"]):
        raise BladAkcji("zle-zadanie", "Katalog kluczy musi leżeć w /etc/danaco/secrets.")
    klucze = dane["klucze"]
    if not isinstance(klucze, list) or not 1 <= len(klucze) <= MAKS_KLUCZY:
        raise BladAkcji("zle-zadanie", f"Lista kluczy musi mieć od 1 do {MAKS_KLUCZY} pozycji.")
    wynik = []
    for k in klucze:
        if not isinstance(k, dict) or set(k) != {"id", "komentarz", "wlasciciel"} or not all(isinstance(v, str) for v in k.values()):
            raise BladAkcji("zle-zadanie", "Każdy klucz ma pola id, komentarz i wlasciciel.")
        if not re.match(r"^[a-z0-9][a-z0-9-]{0,126}\Z", k["id"]) or not WZOR_KOMENTARZA.match(k["komentarz"]) or not WZOR_UZYTKOWNIKA.match(k["wlasciciel"]):
            raise BladAkcji("zle-zadanie", f"Niepoprawny klucz „{str(k.get('id'))[:60]}”.")
        if k["komentarz"].replace("@", "-", 1) != k["id"]:
            raise BladAkcji("zle-zadanie", f"Id klucza {k['id']} musi być komentarzem z „-” zamiast „@”.")
        wynik.append(dict(k))
    if len({k["id"] for k in wynik}) != len(wynik):
        raise BladAkcji("zle-zadanie", "Lista kluczy ma powtórzony identyfikator.")
    return {"katalog": dane["katalog"], "klucze": wynik}


def cel_dla(katalog: str, klucze: list[Klucz]) -> dict[str, Any]:
    return {"katalog": katalog, "klucze": [{"id": k.id, "komentarz": k.komentarz, "wlasciciel": k.wlasciciel} for k in klucze]}


def odczytaj_wynik(wyjscie: str, identyfikator: str) -> KluczPubliczny:
    # Wyjście łączy stdout ze stderr (uwaga o koncie, którego jeszcze nie ma), więc wiersze klucza i odcisku są szukane po postaci, nie po pozycji.
    wiersze = [w.strip() for w in wyjscie.splitlines() if w.strip()]
    linie = [w for w in wiersze if WZOR_LINII.match(w)]
    odciski = [o for o in (WZOR_ODCISKU.match(w) for w in wiersze) if o]
    if len(linie) != 1 or len(odciski) != 1:
        raise BladAkcji("blad-wykonania", f"Klucz {identyfikator}: pomocnik nie zwrócił jednego klucza publicznego z odciskiem.")
    return KluczPubliczny(linie[0], odciski[0].group(1))


def zapewnij(k: Kontekst, cel: dict[str, Any]) -> dict[str, KluczPubliczny]:
    """Zakłada brakujące pary kluczy z celu (już zwalidowanego) i zwraca klucze publiczne z odciskami."""
    wynik: dict[str, KluczPubliczny] = {}
    for klucz in cel["klucze"]:
        sciezka = f"{cel['katalog']}/{klucz['id']}"
        try:
            kod, wyjscie = uruchom_poza_sandbox(k, ["sh", "-c", SKRYPT, "danaco-dostepy-klucz", sciezka, klucz["komentarz"], klucz["wlasciciel"]], LIMIT_KLUCZA_S)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Klucz {klucz['id']}: {blad}") from blad
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się przygotować klucza {klucz['id']}: {ostatni_wiersz(wyjscie)}")
        wynik[klucz["id"]] = odczytaj_wynik(wyjscie, klucz["id"])
    return wynik


def z_odpowiedzi(dane: Any, oczekiwane: list[str]) -> dict[str, KluczPubliczny]:
    """Klucze publiczne z odpowiedzi akcji `dostepy-klucze` drugiego serwera; każdy oczekiwany musi być i mieć poprawną postać."""
    klucze = dane.get("klucze") if isinstance(dane, dict) else None
    if not isinstance(klucze, dict):
        raise BladAkcji("blad-wykonania", "Drugi serwer nie zwrócił kluczy publicznych.")
    wynik = {}
    for identyfikator in oczekiwane:
        wpis = klucze.get(identyfikator)
        if not isinstance(wpis, dict) or not isinstance(wpis.get("linia"), str) or not isinstance(wpis.get("odcisk"), str):
            raise BladAkcji("blad-wykonania", f"Drugi serwer nie zwrócił klucza {identyfikator}.")
        if not WZOR_LINII.match(wpis["linia"]) or not re.match(r"^SHA256:[A-Za-z0-9+/]{43}\Z", wpis["odcisk"]):
            raise BladAkcji("blad-wykonania", f"Drugi serwer zwrócił niepoprawny klucz {identyfikator}.")
        wynik[identyfikator] = KluczPubliczny(wpis["linia"], wpis["odcisk"])
    return wynik

