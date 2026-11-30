# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor plików w trybie porcjowym (pliki powyżej 2 MiB, do 1 GiB): operacje na serwerze docelowym.

Operacje działają jak reszta edytora plików (`danaco-diagnostic pliki <operacja> -`, jako root, parametry JSON w pierwszym wierszu wejścia, dalsze
bajty to dane) i przetwarzają plik strumieniowo, blokami po 1 MiB; żadna z nich nie wczytuje całego pliku do pamięci:

- `edytor-duzy-stan` — rozmiar, wersja, rodzaj (z próbki początku i końca), możliwość zapisu, ochrona, kopia w koszu;
- `edytor-duzy-czytaj` — fragment pliku po zakresie bajtów, wyrównany do granicy znaku UTF-8 i wiersza (albo podgląd hex fragmentu binarnego);
- `edytor-duzy-szukaj` — pierwsze, następne albo poprzednie trafienie wzorca z przesunięciem;
- `edytor-duzy-wiersz` — przesunięcie początku wiersza o podanym numerze;
- `edytor-duzy-przygotuj` — próba złożenia pliku z oryginału i łat bez zapisu: sumy SHA-256 przed i po, różnice dla każdej łaty;
- `edytor-duzy-zapisz` — składa nowy plik z oryginału i łat do pliku tymczasowego w tym samym katalogu, `fsync`, sprawdza sumy z podglądu
  (plik zmieniony w międzyczasie to `plik-zmieniony`), zachowuje właściciela, prawa i atrybuty, odkłada poprzednią wersję do kosza (twarde
  dowiązanie oryginału przenoszone nakładką rm; bez dowiązania kopia strumieniowa) i podmienia plik atomowo (`os.replace`).

Łata to `{przesuniecie, dlugosc_starego, dlugosc_nowego}`: zakres starych bajtów zastępowany nową treścią, którą dostarczają dalsze bajty wejścia
(po kolei, `dlugosc_nowego` bajtów na łatę). Zakres stary musi być poprawnym tekstem UTF-8 bez bajtu zerowego i zaczynać się oraz kończyć na granicy znaku.
"""

import codecs
import contextlib
import errno
import hashlib
import os
import re
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from . import explorer, file_editor
from .explorer import BladPliku, ZasadyKosza
from .trash_entries import w_koszu, zasady_z_koszami, znajdz_korzenie

OPERATIONS = ("edytor-duzy-stan", "edytor-duzy-czytaj", "edytor-duzy-szukaj", "edytor-duzy-wiersz", "edytor-duzy-przygotuj", "edytor-duzy-zapisz")
MAX_FILE_B = 1024 ** 3
THRESHOLD_B = explorer.MAKS_TEKST_B
BLOCK_B = 1024 * 1024
WINDOW_DEFAULT_B = 512 * 1024
WINDOW_MAX_B = 1024 * 1024
WINDOW_MIN_B = 4096
HEX_WINDOW_B = 16 * 1024
HEX_ROW_B = 16
SAMPLE_B = 64 * 1024
LINE_BACK_B = 64 * 1024
MAX_PATCHES = 200
MAX_PATCH_PREVIEW_B = 4 * 1024 * 1024
MAX_PREVIEW_TOTAL_B = 16 * 1024 * 1024
MAX_PREVIEW_PATCHES = 20
MAX_PREVIEW_LINES = 600
MAX_PATTERN_CHARS = 200
SEARCH_LIMIT_S = 25.0
LINE_LIMIT_S = 60.0
SPARE_B = 1024 * 1024
BACKUP_COPY_ERRNOS = frozenset({errno.EXDEV, errno.EPERM, errno.EMLINK, errno.ENOTSUP, errno.EACCES, errno.ENOSYS, errno.EINVAL})
OPEN_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC


# --- parametry -----------------------------------------------------------------------------------------------------

def _int(parameters: dict[str, Any], name: str, default: int | None, low: int, high: int) -> int:
    value = parameters.get(name, default)
    if value is None and default is None:
        raise BladPliku("dane-niepoprawne", f"Brakuje parametru „{name}”.")
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise BladPliku("dane-niepoprawne", f"Niepoprawny parametr „{name}”.")
    return value


def _optional_int(parameters: dict[str, Any], name: str, low: int, high: int) -> int | None:
    return None if parameters.get(name) is None else _int(parameters, name, None, low, high)


def _version(parameters: dict[str, Any]) -> str | None:
    version = parameters.get("zmieniono_ns")
    if version is not None and not (isinstance(version, str) and file_editor.WZOR_WERSJI.match(version)):
        raise BladPliku("dane-niepoprawne", "Niepoprawna wersja pliku.")
    return version


def _open(path: str, expected_version: str | None = None) -> tuple[BinaryIO, os.stat_result]:
    """Plik zwykły otwarty do odczytu; wersja z żądania (jeśli podana) musi zgadzać się z plikiem na dysku."""
    explorer._plik_zwykly(path)
    file, st = explorer.otworz_zwykly(path)
    if expected_version is not None and explorer.wersja_pliku(st) != expected_version:
        file.close()
        raise BladPliku("plik-zmieniony", "Plik zmienił się na serwerze po otwarciu. Otwórz go ponownie.")
    return file, st


def _read(fd: int, offset: int, length: int) -> bytes:
    """Dokładnie `length` bajtów od `offset` (krócej tylko na końcu pliku)."""
    if length <= 0:
        return b""
    parts: list[bytes] = []
    while length > 0:
        block = os.pread(fd, length, offset)
        if not block:
            break
        parts.append(block)
        offset += len(block)
        length -= len(block)
    return parts[0] if len(parts) == 1 else b"".join(parts)


def _is_continuation(byte: int) -> bool:
    return (byte & 0xC0) == 0x80


# --- granice znaków i wierszy ----------------------------------------------------------------------------------------

def align_forward(fd: int, position: int, size: int) -> int:
    """Pierwsza granica znaku UTF-8 nie wcześniej niż `position` (najwyżej 3 bajty dalej)."""
    position = min(max(position, 0), size)
    if position == 0 or position >= size:
        return position
    head = os.pread(fd, 3, position)
    moved = 0
    while moved < len(head) and _is_continuation(head[moved]):
        moved += 1
    return position + moved


def align_backward(fd: int, position: int, size: int) -> int:
    """Pierwsza granica znaku UTF-8 nie później niż `position` (najwyżej 3 bajty wcześniej)."""
    position = min(max(position, 0), size)
    for _ in range(3):
        if position <= 0 or position >= size:
            break
        byte = os.pread(fd, 1, position)
        if not byte or not _is_continuation(byte[0]):
            break
        position -= 1
    return position


def _line_start_before(fd: int, position: int) -> int | None:
    """Początek wiersza, w którym leży `position` (bajt po ostatnim `\\n` przed nim), szukany najwyżej `LINE_BACK_B` bajtów wstecz; None, gdy brak."""
    if position <= 0:
        return 0
    start = max(0, position - LINE_BACK_B)
    block = _read(fd, start, position - start)
    index = block.rfind(b"\n")
    if index >= 0:
        return start + index + 1
    return 0 if start == 0 else None


# --- klasyfikacja i podgląd hex -----------------------------------------------------------------------------------------

def classify(data: bytes, *, partial_start: bool = False, partial_end: bool = False) -> str:
    """`text`, `binary` (bajt zerowy) albo `not-utf8`. Początek i koniec próbki mogą przecinać znak, gdy próbka jest wycinkiem pliku."""
    if b"\x00" in data:
        return "binary"
    if partial_start:
        skip = 0
        while skip < min(3, len(data)) and _is_continuation(data[skip]):
            skip += 1
        data = data[skip:]
    try:
        codecs.getincrementaldecoder("utf-8")().decode(data, final=not partial_end)
    except UnicodeDecodeError:
        return "not-utf8"
    return "text"


def hex_rows(data: bytes, offset: int) -> list[dict[str, Any]]:
    wiersze = []
    for i in range(0, len(data), HEX_ROW_B):
        czesc = data[i:i + HEX_ROW_B]
        wiersze.append({"przesuniecie": offset + i, "hex": " ".join(f"{b:02x}" for b in czesc),
                        "ascii": "".join(chr(b) if 32 <= b < 127 else "." for b in czesc)})
    return wiersze


# --- stan ---------------------------------------------------------------------------------------------------------------

def _hard_links_and_critical(path: str, real: str, st: os.stat_result) -> tuple[str | None, str | None]:
    critical = explorer.rodzaj_pliku_krytycznego(real) or explorer.rodzaj_pliku_krytycznego(path)
    return critical, ("hard-links" if st.st_nlink > 1 else None)


def state(parameters: dict[str, Any], zasady: ZasadyKosza, main_trash: Path | None) -> dict[str, Any]:
    """Rozmiar, wersja, rodzaj, możliwość zapisu w trybie porcjowym, ochrona hasłem i możliwość odłożenia poprzedniej wersji do kosza."""
    path = explorer.sciezka(parameters.get("sciezka"))
    base = file_editor.stan({"sciezka": path, "chronione": parameters.get("chronione")}, main_trash)
    if not base["istnieje"]:
        raise BladPliku("nie-ma", f"Nie ma {path}.")
    file, st = explorer.otworz_zwykly(path)
    with file:
        size = st.st_size
        fd = file.fileno()
        head = _read(fd, 0, min(SAMPLE_B, size))
        kind = classify(head, partial_end=size > len(head))
        if kind == "text" and size > 2 * SAMPLE_B:
            tail_start = size - SAMPLE_B
            kind = classify(_read(fd, tail_start, SAMPLE_B), partial_start=True)
    real = os.path.realpath(path)
    critical, links = _hard_links_and_critical(path, real, st)
    write = dict(base["zapis"])
    if write["mozliwy"]:
        if size > MAX_FILE_B:
            write = {"mozliwy": False, "powod": "too-large", "opis": "Plik ma ponad 1 GiB, więc edytor pokazuje go tylko do odczytu."}
        elif critical is not None:
            write = {"mozliwy": False, "powod": "critical-file",
                     "opis": "Plik wpływa na działanie serwera. Plików krytycznych nie edytuje się w trybie dużych plików."}
        elif links is not None:
            write = {"mozliwy": False, "powod": links,
                     "opis": "Plik ma kilka twardych dowiązań, więc nie da się go zapisać atomowo bez zerwania pozostałych nazw."}
    copy_possible = bool(zasady.rozpoznane and zasady.program is not None and os.access(zasady.program, os.X_OK) and zasady.do_kosza(real))
    return {
        "sciezka": path, "istnieje": True, "zmieniono_ns": base["zmieniono_ns"], "rozmiar": size, "rodzaj": kind, "zapis": write, "ochrona": base["ochrona"],
        "kopia_mozliwa": copy_possible, "krytyczny": critical, "limit_b": MAX_FILE_B, "okno_domyslne_b": WINDOW_DEFAULT_B, "okno_maks_b": WINDOW_MAX_B,
    }


# --- odczyt fragmentu -------------------------------------------------------------------------------------------------

def _count_newlines(fd: int, end: int, deadline: float) -> int:
    count = 0
    position = 0
    while position < end:
        if time.monotonic() > deadline:
            raise BladPliku("limit-czasu", "Liczenie wierszy trwa zbyt długo. Przejdź do fragmentu przez przesunięcie.")
        block = os.pread(fd, min(BLOCK_B, end - position), position)
        if not block:
            break
        count += block.count(b"\n")
        position += len(block)
    return count


def read_window(parameters: dict[str, Any]) -> dict[str, Any]:
    """Fragment pliku. `przod` (domyślnie): od `przesuniecie`; `tyl`: kończący się na `przesuniecie`. Wynik zawiera dokładny zakres bajtów."""
    path = explorer.sciezka(parameters.get("sciezka"))
    direction = parameters.get("kierunek", "przod")
    align = parameters.get("wyrownaj", "wiersz")
    if direction not in ("przod", "tyl") or align not in ("wiersz", "znak"):
        raise BladPliku("dane-niepoprawne", "Niepoprawny kierunek albo sposób wyrównania.")
    length = _int(parameters, "dlugosc", WINDOW_DEFAULT_B, WINDOW_MIN_B, WINDOW_MAX_B)
    position = _int(parameters, "przesuniecie", None, 0, 2 ** 62)
    file, st = _open(path, _version(parameters))
    with file:
        size, fd = st.st_size, file.fileno()
        position = min(position, size)
        if direction == "przod":
            start, end, hard_end = _forward_range(fd, size, position, length, align, _optional_int(parameters, "koniec_maks", 0, 2 ** 62),
                                                  _optional_int(parameters, "od_min", 0, 2 ** 62))
            raw = _read(fd, start, min(size, end + 3) - start)
            end = _fit_end(raw, start, end, size, length, hard_end, align == "wiersz")
        else:
            start, end = _backward_range(fd, size, position, length, align, _optional_int(parameters, "od_min", 0, 2 ** 62))
            raw = _read(fd, start, end - start)
        data = raw[:end - start]
        kind = classify(data)
        rows = None
        text = None
        if kind == "text":
            text = data.decode("utf-8")
        else:
            if direction == "przod":
                end = start + min(len(data), HEX_WINDOW_B)
                data = data[:end - start]
            else:
                shown = max(start, end - HEX_WINDOW_B)
                data, start = data[shown - start:], shown
            rows = hex_rows(data, start)
        line = _count_newlines(fd, start, time.monotonic() + LINE_LIMIT_S) + 1 if parameters.get("licz_wiersze") is True else None
        return {
            "sciezka": path, "rozmiar": size, "zmieniono_ns": explorer.wersja_pliku(st), "przesuniecie": start, "dlugosc": end - start, "poczatek": start == 0,
            "koniec": end >= size, "rodzaj": kind, "tresc": text, "hex": rows, "wiersze_w_oknie": data.count(b"\n"), "wiersz_poczatku": line,
        }


def _forward_range(fd: int, size: int, position: int, length: int, align: str, max_end: int | None, min_start: int | None = None) -> tuple[int, int, int]:
    start = position
    if align == "wiersz" and 0 < position < size:
        line_start = _line_start_before(fd, position)
        start = line_start if line_start is not None else align_forward(fd, position, size)
    else:
        start = align_forward(fd, position, size)
    if min_start is not None and start < min_start:
        start = min(min_start, size)
    hard_end = size if max_end is None else min(size, max_end)
    return start, max(start, min(hard_end, start + length)), hard_end


def _fit_end(raw: bytes, start: int, end: int, size: int, length: int, hard_end: int, by_line: bool) -> int:
    """Koniec fragmentu cofnięty do granicy znaku i (gdy fragment jest wystarczająco długi) do końca wiersza; `raw` zawiera do 3 bajtów za `end`."""
    relative = end - start
    for _ in range(3):
        if relative > 0 and relative < len(raw) and _is_continuation(raw[relative]):
            relative -= 1
    if by_line and end < hard_end and relative > 0 and raw[relative - 1:relative] != b"\n":
        index = raw.rfind(b"\n", 0, relative)
        if index >= 0 and index + 1 >= length // 4:
            relative = index + 1
    return start + relative


def _backward_range(fd: int, size: int, end: int, length: int, align: str, min_start: int | None) -> tuple[int, int]:
    end = align_backward(fd, end, size)
    floor = min(min_start or 0, end)
    start = max(floor, end - length)
    if start > floor:
        start = align_forward(fd, start, size)
        if align == "wiersz":
            raw = _read(fd, start, end - start)
            index = raw.find(b"\n")
            if index >= 0 and (end - (start + index + 1)) >= length // 4:
                start += index + 1
    return start, end


# --- szukanie ------------------------------------------------------------------------------------------------------------

def _variants(char: str, case_sensitive: bool) -> list[bytes]:
    forms = {char}
    if not case_sensitive:
        for candidate in (char.lower(), char.upper(), char.casefold()):
            if len(candidate) == 1:
                forms.add(candidate)
    return sorted(c.encode("utf-8") for c in forms)


def compile_pattern(pattern: str, case_sensitive: bool, *, lookahead: bool = False) -> re.Pattern[bytes]:
    """Wzorzec bajtowy dla literału: każdy znak jako alternatywa jego wariantów wielkości liter zapisanych w UTF-8."""
    parts = []
    for char in pattern:
        forms = _variants(char, case_sensitive)
        parts.append(re.escape(forms[0]) if len(forms) == 1 else b"(?:" + b"|".join(re.escape(f) for f in forms) + b")")
    body = b"".join(parts)
    return re.compile(b"(?=(" + body + b"))" if lookahead else body, re.DOTALL)


def search(parameters: dict[str, Any]) -> dict[str, Any]:
    path = explorer.sciezka(parameters.get("sciezka"))
    pattern = parameters.get("wzor")
    if not isinstance(pattern, str) or not pattern or len(pattern) > MAX_PATTERN_CHARS or "\x00" in pattern:
        raise BladPliku("dane-niepoprawne", f"Wpisz tekst do znalezienia (do {MAX_PATTERN_CHARS} znaków).")
    try:
        pattern.encode("utf-8")
    except UnicodeEncodeError as blad:
        raise BladPliku("dane-niepoprawne", "Wzorzec zawiera znaki, których nie da się zapisać w UTF-8.") from blad
    direction = parameters.get("kierunek", "przod")
    if direction not in ("przod", "tyl"):
        raise BladPliku("dane-niepoprawne", "Niepoprawny kierunek szukania.")
    case_sensitive = parameters.get("wielkosc_liter") is True
    file, st = _open(path, _version(parameters))
    with file:
        size, fd = st.st_size, file.fileno()
        origin = min(_int(parameters, "od", 0, 0, 2 ** 62), size)
        overlap = 4 * len(pattern) + 8
        deadline = time.monotonic() + SEARCH_LIMIT_S
        found = _search_forward(fd, size, origin, overlap, compile_pattern(pattern, case_sensitive), deadline) if direction == "przod" \
            else _search_backward(fd, size, origin, overlap, compile_pattern(pattern, case_sensitive, lookahead=True), deadline)
    result = {"sciezka": path, "rozmiar": size, "zmieniono_ns": explorer.wersja_pliku(st), "znaleziono": False, "przesuniecie": None, "dlugosc_b": None,
              "przerwane": False, "nastepne_od": None}
    result.update(found)
    return result


def _search_forward(fd: int, size: int, origin: int, overlap: int, rx: re.Pattern[bytes], deadline: float) -> dict[str, Any]:
    position = origin
    while position < size:
        if time.monotonic() > deadline:
            return {"przerwane": True, "nastepne_od": position}
        buffer = os.pread(fd, BLOCK_B + overlap, position)
        match = rx.search(buffer)
        # Dopasowanie zaczynające się w zakładce mogłoby być obcięte (krótsze niż w pliku), więc poza końcem pliku liczą się tylko początki przed zakładką.
        if match and (match.start() < BLOCK_B or len(buffer) < BLOCK_B + overlap):
            return {"znaleziono": True, "przesuniecie": position + match.start(), "dlugosc_b": match.end() - match.start()}
        if not buffer:
            break
        position += BLOCK_B
    return {}


def _search_backward(fd: int, size: int, origin: int, overlap: int, rx: re.Pattern[bytes], deadline: float) -> dict[str, Any]:
    limit = origin
    while limit > 0:
        if time.monotonic() > deadline:
            return {"przerwane": True, "nastepne_od": limit}
        low = max(0, limit - BLOCK_B)
        buffer = _read(fd, low, min(size, limit + overlap) - low)
        last = None
        for match in rx.finditer(buffer):
            if match.start() >= limit - low:
                break
            last = match
        if last is not None:
            return {"znaleziono": True, "przesuniecie": low + last.start(), "dlugosc_b": last.end(1) - last.start(1)}
        limit = low
    return {}


def line_offset(parameters: dict[str, Any]) -> dict[str, Any]:
    """Przesunięcie początku wiersza o numerze `numer` (od 1); gdy plik ma mniej wierszy: `znaleziono: false` i liczba wierszy."""
    path = explorer.sciezka(parameters.get("sciezka"))
    number = _int(parameters, "numer", None, 1, 2 ** 53)
    file, st = _open(path, _version(parameters))
    with file:
        size, fd = st.st_size, file.fileno()
        deadline = time.monotonic() + LINE_LIMIT_S
        result: dict[str, Any] = {"sciezka": path, "rozmiar": size, "zmieniono_ns": explorer.wersja_pliku(st), "numer": number, "znaleziono": False,
                                  "przesuniecie": None, "razem_wierszy": None}
        if number == 1:
            result.update(znaleziono=True, przesuniecie=0)
            return result
        seen, position, last_byte = 0, 0, b""
        while position < size:
            if time.monotonic() > deadline:
                raise BladPliku("limit-czasu", "Przejście do wiersza trwa zbyt długo. Przejdź do fragmentu przez przesunięcie.")
            block = os.pread(fd, BLOCK_B, position)
            if not block:
                break
            count = block.count(b"\n")
            if seen + count >= number - 1:
                index = -1
                for _ in range(number - 1 - seen):
                    index = block.find(b"\n", index + 1)
                if position + index + 1 < size:
                    result.update(znaleziono=True, przesuniecie=position + index + 1)
                    return result
            seen += count
            position += len(block)
            last_byte = block[-1:]
        result["razem_wierszy"] = seen + (0 if not size or last_byte == b"\n" else 1)
        return result


# --- łaty ----------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Patch:
    offset: int
    old_len: int
    new_len: int


def parse_patches(raw: Any, size: int) -> list[Patch]:
    """Łaty rosnąco i bez nakładania, wewnątrz pliku; rozmiar wyniku i suma nowej treści nie przekraczają 1 GiB."""
    if not isinstance(raw, list) or not raw or len(raw) > MAX_PATCHES:
        raise BladPliku("dane-niepoprawne", f"Lista zmian musi mieć od 1 do {MAX_PATCHES} pozycji.")
    patches: list[Patch] = []
    previous_end, previous_offset = 0, -1
    for item in raw:
        if not isinstance(item, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawna zmiana na liście.")
        offset = _int(item, "przesuniecie", None, 0, MAX_FILE_B * 2)
        old_len = _int(item, "dlugosc_starego", None, 0, MAX_FILE_B * 2)
        new_len = _int(item, "dlugosc_nowego", None, 0, MAX_FILE_B * 2)
        if offset + old_len > size or offset < previous_end or offset <= previous_offset or (old_len == 0 and new_len == 0):
            raise BladPliku("dane-niepoprawne", "Zmiany nakładają się, wychodzą poza plik albo niczego nie zmieniają.")
        patches.append(Patch(offset, old_len, new_len))
        previous_end, previous_offset = offset + old_len, offset
    new_total = sum(p.new_len for p in patches)
    result_size = size - sum(p.old_len for p in patches) + new_total
    if new_total > MAX_FILE_B or result_size > MAX_FILE_B:
        raise BladPliku("za-duzy", "Po zapisie plik przekroczyłby 1 GiB, który edytor może zapisać.")
    return patches


def _check_boundaries(fd: int, size: int, patches: list[Patch]) -> None:
    for patch in patches:
        for position in (patch.offset, patch.offset + patch.old_len):
            if position < size:
                byte = os.pread(fd, 1, position)
                if byte and _is_continuation(byte[0]):
                    raise BladPliku("not-utf8", "Zmieniany fragment zaczyna się albo kończy w środku znaku. Otwórz plik ponownie.")


def _short_diff(diff: dict[str, Any]) -> dict[str, Any]:
    """Różnice jednej łaty ucięte do `MAX_PREVIEW_LINES` wierszy (liczniki zostają pełne), żeby odpowiedź podglądu miała ograniczony rozmiar."""
    lines = diff["tekst"].split("\n")
    if len(lines) > MAX_PREVIEW_LINES:
        diff = {**diff, "tekst": "\n".join(lines[:MAX_PREVIEW_LINES]), "przyciete": True}
    return diff


@dataclass
class Assembly:
    sum_before: str
    sum_after: str
    size_after: int
    previews: list[dict[str, Any]]
    unchanged: bool


def assemble(fd: int, size: int, patches: list[Patch], new_data: BinaryIO, sink: Callable[[bytes], None] | None, *, previews: bool) -> Assembly:
    """Jeden przebieg: oryginał i nowa treść łat składają się na wynik przekazywany do `sink` (None = tylko sumy). Liczy SHA-256 oryginału i wyniku."""
    _check_boundaries(fd, size, patches)
    hash_before, hash_after = hashlib.sha256(), hashlib.sha256()
    written = 0
    position = 0
    preview_budget = MAX_PREVIEW_TOTAL_B
    diffs_made = 0
    result_previews: list[dict[str, Any]] = []
    unchanged = True

    def emit(block: bytes) -> None:
        nonlocal written
        hash_after.update(block)
        written += len(block)
        if sink is not None:
            sink(block)

    def copy(start: int, end: int) -> None:
        while start < end:
            block = os.pread(fd, min(BLOCK_B, end - start), start)
            if not block:
                raise BladPliku("plik-zmieniony", "Plik skrócił się w trakcie operacji. Otwórz go ponownie.")
            hash_before.update(block)
            emit(block)
            start += len(block)

    for index, patch in enumerate(patches):
        copy(position, patch.offset)
        keep_old = (previews and diffs_made < MAX_PREVIEW_PATCHES and patch.old_len <= MAX_PATCH_PREVIEW_B and patch.new_len <= MAX_PATCH_PREVIEW_B
                    and patch.old_len + patch.new_len <= preview_budget)
        old_parts: list[bytes] | None = [] if keep_old else None
        old_hash, new_hash = hashlib.sha256(), hashlib.sha256()
        decoder = codecs.getincrementaldecoder("utf-8")()
        offset, remaining = patch.offset, patch.old_len
        while remaining > 0:
            block = os.pread(fd, min(BLOCK_B, remaining), offset)
            if not block:
                raise BladPliku("plik-zmieniony", "Plik skrócił się w trakcie operacji. Otwórz go ponownie.")
            try:
                if b"\x00" in block:
                    raise UnicodeDecodeError("utf-8", b"", 0, 1, "bajt zerowy")
                decoder.decode(block)
            except UnicodeDecodeError as blad:
                raise BladPliku("not-utf8", "Zmieniany fragment nie jest tekstem UTF-8 (binarny albo w innym kodowaniu), więc nie można go edytować.") from blad
            hash_before.update(block)
            old_hash.update(block)
            if old_parts is not None:
                old_parts.append(block)
            offset += len(block)
            remaining -= len(block)
        try:
            decoder.decode(b"", final=True)
        except UnicodeDecodeError as blad:
            raise BladPliku("not-utf8", "Zmieniany fragment kończy się w środku znaku. Otwórz plik ponownie.") from blad
        new_parts: list[bytes] | None = [] if keep_old else None
        new_decoder = codecs.getincrementaldecoder("utf-8")()
        remaining = patch.new_len
        while remaining > 0:
            block = new_data.read(min(BLOCK_B, remaining))
            if not block:
                raise BladPliku("przerwane", "Przesyłanie zmian zostało przerwane.")
            try:
                if b"\x00" in block:
                    raise UnicodeDecodeError("utf-8", b"", 0, 1, "bajt zerowy")
                new_decoder.decode(block)
            except UnicodeDecodeError as blad:
                raise BladPliku("dane-niepoprawne", "Nowa treść nie jest poprawnym tekstem UTF-8 (bez bajtu zerowego).") from blad
            new_hash.update(block)
            if new_parts is not None:
                new_parts.append(block)
            emit(block)
            remaining -= len(block)
        try:
            new_decoder.decode(b"", final=True)
        except UnicodeDecodeError as blad:
            raise BladPliku("dane-niepoprawne", "Nowa treść nie jest poprawnym tekstem UTF-8.") from blad
        changed = patch.old_len != patch.new_len or old_hash.digest() != new_hash.digest()
        unchanged = unchanged and not changed
        entry: dict[str, Any] = {"indeks": index, "przesuniecie": patch.offset, "dlugosc_starego": patch.old_len, "dlugosc_nowego": patch.new_len,
                                 "zmieniona": changed, "roznice": None}
        if previews:
            if old_parts is not None and new_parts is not None:
                preview_budget -= patch.old_len + patch.new_len
                diffs_made += 1
                entry["roznice"] = _short_diff(file_editor.roznice(b"".join(old_parts).decode("utf-8"), b"".join(new_parts).decode("utf-8")))
            else:
                entry["pominieta"] = True
            result_previews.append(entry)
        position = patch.offset + patch.old_len
    copy(position, size)
    if new_data.read(1):
        raise BladPliku("dane-niepoprawne", "Dane zmian są dłuższe, niż zadeklarowano.")
    return Assembly(hash_before.hexdigest(), hash_after.hexdigest(), written, result_previews, unchanged)


def prepare(parameters: dict[str, Any], new_data: BinaryIO, zasady: ZasadyKosza, main_trash: Path | None) -> dict[str, Any]:
    """Podgląd zapisu bez zmiany czegokolwiek na dysku: konflikt wersji, sumy przed i po, różnice łat, możliwość zapisu."""
    path = explorer.sciezka(parameters.get("sciezka"))
    expected = _version(parameters)
    if expected is None:
        raise BladPliku("dane-niepoprawne", "Brakuje wersji pliku.")
    info = state({"sciezka": path, "chronione": parameters.get("chronione")}, zasady, main_trash)
    file, st = explorer.otworz_zwykly(path)
    with file:
        patches = parse_patches(parameters.get("lata"), st.st_size)
        result = {**info, "konflikt": explorer.wersja_pliku(st) != expected, "rozmiar_przed": st.st_size}
        if result["konflikt"]:
            # Wejście jest czytane do końca, żeby nadawca nie dostał zerwanego potoku zamiast odpowiedzi.
            while new_data.read(BLOCK_B):
                pass
            return {**result, "suma_przed": None, "suma_po": None, "rozmiar_po": None, "lata": [], "bez_zmian": False}
        assembly = assemble(file.fileno(), st.st_size, patches, new_data, None, previews=True)
    return {**result, "suma_przed": assembly.sum_before, "suma_po": assembly.sum_after, "rozmiar_po": assembly.size_after, "lata": assembly.previews,
            "bez_zmian": assembly.unchanged}


def _copy_stream(source_fd: int, name: str, st: os.stat_result, directory: explorer.Katalog) -> None:
    """Kopia poprzedniej wersji bez twardego dowiązania: strumieniowo, z właścicielem i prawami oryginału (nigdy szerszymi)."""
    target = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory.fd)
    try:
        with os.fdopen(target, "wb") as out:
            position = 0
            while position < st.st_size:
                block = os.pread(source_fd, min(BLOCK_B, st.st_size - position), position)
                if not block:
                    break
                out.write(block)
                position += len(block)
            out.flush()
            os.fchown(out.fileno(), st.st_uid, st.st_gid)
            os.fchmod(out.fileno(), stat.S_IMODE(st.st_mode))
            os.fsync(out.fileno())
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(name, dir_fd=directory.fd)
        raise


def _hash_file(fd: int, size: int) -> str:
    digest = hashlib.sha256()
    position = 0
    while position < size:
        block = os.pread(fd, min(BLOCK_B, size - position), position)
        if not block:
            break
        digest.update(block)
        position += len(block)
    return digest.hexdigest()


def _sum_param(parameters: dict[str, Any], name: str) -> str:
    value = parameters.get(name)
    if not (isinstance(value, str) and file_editor.WZOR_SUMY.match(value)):
        raise BladPliku("dane-niepoprawne", "Niepoprawna suma kontrolna.")
    return value


def save(parameters: dict[str, Any], new_data: BinaryIO, zasady: ZasadyKosza, main_trash: Path | None,
         clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> dict[str, Any]:
    """Składa nowy plik i podmienia nim oryginał. Nic nie zostaje na dysku po błędzie (plik tymczasowy jest usuwany)."""
    path = explorer.sciezka(parameters.get("sciezka"))
    expected = _version(parameters)
    if expected is None:
        raise BladPliku("dane-niepoprawne", "Brakuje wersji pliku.")
    expected_before, expected_after = _sum_param(parameters, "suma_przed"), _sum_param(parameters, "suma_po")
    without_copy = parameters.get("bez_kopii") is True
    roots = znajdz_korzenie(main_trash)
    real = os.path.realpath(path)
    if w_koszu(path, roots) or w_koszu(real, roots):
        raise BladPliku("kosz-tylko-odczyt", explorer.KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU)
    zasady = zasady_z_koszami(zasady, roots)
    with contextlib.ExitStack() as stack:
        directory = explorer._katalog_lub_brak(stack, os.path.dirname(real))
        name = os.path.basename(real)
        try:
            source_fd = os.open(name, OPEN_FLAGS, dir_fd=directory.fd)
        except FileNotFoundError as blad:
            raise BladPliku("plik-zmieniony", f"{path} został w międzyczasie usunięty.") from blad
        except OSError as blad:
            if blad.errno in (errno.ELOOP, errno.ENXIO):
                raise BladPliku("plik-zmieniony", f"Ścieżka {path} zmieniła się w trakcie operacji. Spróbuj jeszcze raz.") from blad
            raise explorer._odmowa_systemu(blad, path) from blad
        stack.callback(os.close, source_fd)
        st = os.fstat(source_fd)
        if not stat.S_ISREG(st.st_mode):
            raise BladPliku("nie-plik", f"{path} nie jest zwykłym plikiem.")
        if explorer.wersja_pliku(st) != expected:
            raise BladPliku("plik-zmieniony", "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.")
        permission = file_editor.mozliwosc_zapisu(path, st, False)
        if not permission["mozliwy"]:
            raise BladPliku("brak-dostepu", permission["opis"] or "Tego pliku nie można zapisać.")
        critical, links = _hard_links_and_critical(path, real, st)
        if critical is not None:
            raise BladPliku("file-critical", "Plik wpływa na działanie serwera. Plików krytycznych nie edytuje się w trybie dużych plików.")
        if links is not None:
            raise BladPliku("hard-links", "Plik ma kilka twardych dowiązań, więc nie da się go zapisać atomowo bez zerwania pozostałych nazw.")
        explorer.odmow_kosza(directory, os.stat(name, dir_fd=directory.fd, follow_symlinks=False), zasady)
        patches = parse_patches(parameters.get("lata"), st.st_size)
        out_size = st.st_size - sum(p.old_len for p in patches) + sum(p.new_len for p in patches)
        free = os.statvfs(directory.fd)
        if free.f_bavail * free.f_frsize < out_size + SPARE_B:
            raise BladPliku("brak-miejsca", "Na dysku nie ma dość wolnego miejsca na nową wersję pliku.")
        temp_name = explorer.nazwa_tymczasowa(name, "danaco-zapis-duzy")
        temp_fd = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory.fd)
        try:
            with os.fdopen(temp_fd, "wb", buffering=BLOCK_B) as temp:
                assembly = assemble(source_fd, st.st_size, patches, new_data, temp.write, previews=False)
                if assembly.sum_before != expected_before:
                    raise BladPliku("plik-zmieniony", "Zawartość pliku różni się od tej, którą pokazał podgląd. Otwórz plik ponownie.")
                if assembly.sum_after != expected_after:
                    raise BladPliku("token-niewazny", "Złożona treść różni się od tej, którą pokazał podgląd. Sprawdź zmiany jeszcze raz.")
                temp.flush()
                os.fchown(temp.fileno(), st.st_uid, st.st_gid)
                explorer._kopiuj_atrybuty_rozszerzone(directory.dostep(name), temp.fileno(), st)
                os.fchmod(temp.fileno(), stat.S_IMODE(st.st_mode))
                os.fsync(temp.fileno())
            now = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
            if not os.path.samestat(now, st) or explorer.wersja_pliku(now) != expected:
                raise BladPliku("plik-zmieniony", "Plik zmienił się w trakcie zapisu. Otwórz go ponownie, żeby nie nadpisać zmian.")
            copy = _backup(directory, name, source_fd, st, zasady, clock(), without_copy, path, assembly.sum_before)
            os.replace(temp_name, name, src_dir_fd=directory.fd, dst_dir_fd=directory.fd)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temp_name, dir_fd=directory.fd)
            raise
        verify_fd = os.open(name, OPEN_FLAGS, dir_fd=directory.fd)
        try:
            written = os.fstat(verify_fd)
            saved_sum = _hash_file(verify_fd, written.st_size)
        finally:
            os.close(verify_fd)
    return {
        "sciezka": path, "zmieniono_ns": explorer.wersja_pliku(written), "rozmiar": written.st_size, "suma": saved_sum, "suma_oczekiwana": assembly.sum_after,
        "suma_zgodna": saved_sum == assembly.sum_after, "suma_przed": assembly.sum_before, "kopia": copy, "kopia_pominieta": copy is None, "nowy": False,
        "lata": len(patches), "zmieniono_b": sum(p.new_len for p in patches),
    }


def _backup(directory: explorer.Katalog, name: str, source_fd: int, st: os.stat_result, zasady: ZasadyKosza, now: datetime, without_copy: bool, path: str,
            sum_before: str) -> dict[str, Any] | None:
    def create(copy_name: str) -> None:
        try:
            os.link(name, copy_name, src_dir_fd=directory.fd, dst_dir_fd=directory.fd, follow_symlinks=False)
        except OSError as blad:
            if blad.errno not in BACKUP_COPY_ERRNOS:
                raise
            _copy_stream(source_fd, copy_name, st, directory)

    return file_editor._kopia_do_kosza(directory, name, b"", st, zasady, now, without_copy, path, utworz=create, suma=sum_before)


def wykonawca(dalej: Callable[..., dict[str, Any] | None], main_trash: Path | None) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji trybu porcjowego; pozostałe operacje idą do `dalej`."""

    def execute(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja not in OPERATIONS:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        if operacja == "edytor-duzy-stan":
            return state(parametry, zasady, main_trash)
        if operacja == "edytor-duzy-czytaj":
            return read_window(parametry)
        if operacja == "edytor-duzy-szukaj":
            return search(parametry)
        if operacja == "edytor-duzy-wiersz":
            return line_offset(parametry)
        if operacja == "edytor-duzy-przygotuj":
            return prepare(parametry, wejscie, zasady, main_trash)
        return save(parametry, wejscie, zasady, main_trash)

    return execute
