# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje zapisu modułu „Drukarka” w oknie potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`), wzór jak `releases_actions`.

`waliduj_cel` sprawdza tylko kształt celu (działa także na serwerze bez drukarki), `przygotuj` opisuje skutki bez zmian w drukarce,
`wykonaj` woła funkcje części 3, 4 i 6. Utworzenie i przywrócenie kopii trwają do ok. 10 minut: `wykonaj` uruchamia zadanie w tle
(`printer_tasks`) i zwraca jego identyfikator, a stan czyta `GET /api/printer/backups/status?id=`. Tak samo działa skanowanie
(`printer.scan.start`, grupa zadań `scan`, stan: `GET /api/printer/scan/tasks?id=`); `printer.scan.delete` przenosi jeden skan albo kilka (`names`) do kosza serwera jednym przebiegiem (nakładka `rm_kosz`; bez dostępu do kosza nic nie jest kasowane). Skanowanie i kopie konfiguracji nie idą równocześnie. Przygotowanie i wykonanie zapisuje
dziennik akcji (`actions.py`); koniec zadania w tle zapisuje tu `_audit_task`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import printer_backup, printer_config, printer_print, printer_scan, printer_settings, printer_tasks
from .log import dziennik
from .context import Kontekst
from .action_description import OpisAkcji
from .printer_ews import PrinterError
from .settings import Ustawienia
from .authentication import BladAkcji

BACKUP_CREATE = "printer.backup.create"
BACKUP_RESTORE = "printer.backup.restore"
BACKUP_DELETE = "printer.backup.delete"
BACKUP_IMPORT = "printer.backup.import"
PRINT = "printer.print"
CONFIG_APPLY = "printer.config.apply"
CONFIG_REVERT = "printer.config.revert"
PASSWORD_CHANGE = "printer.password.change"
SCAN_START = "printer.scan.start"
SCAN_DELETE = "printer.scan.delete"
AKCJE = (BACKUP_CREATE, BACKUP_RESTORE, BACKUP_DELETE, BACKUP_IMPORT, PRINT, CONFIG_APPLY, CONFIG_REVERT, PASSWORD_CHANGE, SCAN_START, SCAN_DELETE)
BACKGROUND = (BACKUP_CREATE, BACKUP_RESTORE, SCAN_START)
BACKUP_GROUP = "backup"
SCAN_GROUP = "scan"
SCAN_OPTION_FIELDS = {"color_mode", "resolution_dpi", "document_format", "source", "duplex"}
SOURCE_LABELS = {"platen": "szyba", "adf": "podajnik dokumentów"}
COLOR_LABELS = {"RGB24": "kolor", "Grayscale8": "odcienie szarości", "BlackAndWhite1": "czarno-biały"}
UPLOADS_DIR = "uploads"
IMPORT_DEFAULT_NAME = "config-backup-20261021.backup.zip"
OWNER = "danaco-official"
MAX_ACTOR = 64
MAX_PATH = 4096
MAX_CHANGES = 60
MAX_VALUE = 4000
PRESET_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")
EWS_PATH = re.compile(r"^/[A-Za-z0-9_./?=&-]{1,299}$")
FIELD_NAME = re.compile(r"^[A-Za-z0-9_.:\[\]-]{1,120}$")
ENTRY_ID = re.compile(r"^\d{8}T\d{6}-[0-9a-f]{6}$")
ERROR_CODES = {"printer_unavailable", "printer_auth", "printer_form", "printer_backup", "printer_backup_integrity", "printer_sftp", "not_implemented",
               "printer_scan", "printer_scan_busy", "printer_scan_not_found", "printer_scan_trash", "printer_scan_preview"}


def _bad(message: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", message)


def _only_keys(cel: Any, allowed: set[str], required: set[str]) -> dict[str, Any]:
    if cel is None:
        cel = {}
    if not isinstance(cel, dict) or not required <= set(cel) <= allowed:
        names = ", ".join(sorted(allowed)) or "brak"
        raise _bad(f"Niepoprawny cel akcji drukarki (dozwolone pola: {names}).")
    return cel


def _text(value: Any, name: str, maximum: int) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum or any(c in value for c in "\r\n\x00"):
        raise _bad(f"Pole {name} musi być niepustym tekstem (do {maximum} znaków).")
    return value


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja in (BACKUP_CREATE, PASSWORD_CHANGE):
        _only_keys(cel, set(), set())
        return {}
    if akcja in (BACKUP_RESTORE, BACKUP_DELETE):
        backup_id = _only_keys(cel, {"id"}, {"id"})["id"]
        if not isinstance(backup_id, str) or not printer_backup.BACKUP_ID.match(backup_id):
            raise _bad("Kopię wskazuje identyfikator w postaci RRRRMMDD-GGMMSS.")
        return {"id": backup_id}
    if akcja == BACKUP_IMPORT:
        name = _only_keys(cel, {"name"}, set()).get("name", IMPORT_DEFAULT_NAME)
        if not isinstance(name, str) or not printer_backup.IMPORT_NAME.match(name):
            raise _bad("Plik do importu wskazuje sama nazwa <nazwa>.backup.zip z katalogu sekretów drukarki.")
        return {"name": name}
    if akcja == SCAN_START:
        cel = _only_keys(cel, SCAN_OPTION_FIELDS, set())
        try:
            options = printer_scan.normalize_options(cel)
        except PrinterError as error:
            raise _bad(error.message) from error
        return {name: options[name] for name in sorted(SCAN_OPTION_FIELDS)}
    if akcja == SCAN_DELETE:
        cel = _only_keys(cel, {"name", "names"}, set())
        if ("name" in cel) == ("names" in cel):
            raise _bad("Skany wskazuje pole names (lista nazw plików) albo name (jedna nazwa).")
        names = cel["names"] if "names" in cel else [cel["name"]]
        if not isinstance(names, list) or not 0 < len(names) <= printer_scan.MAX_DELETE_NAMES:
            raise _bad(f"Skany do usunięcia to lista od 1 do {printer_scan.MAX_DELETE_NAMES} nazw plików.")
        if any(not isinstance(n, str) or not printer_scan.SCAN_NAME.match(n) for n in names):
            raise _bad("Skan wskazuje nazwa pliku w postaci scan-RRRRMMDD-GGMMSS-NNN.pdf, .jpg albo .tiff.")
        return {"names": list(dict.fromkeys(names))}
    if akcja == PRINT:
        cel = _only_keys(cel, {"file_id", "preset", "copies"}, {"file_id", "preset"})
        copies = cel.get("copies", 1)
        if isinstance(copies, bool) or not isinstance(copies, int) or not 1 <= copies <= printer_print.MAX_COPIES:
            raise _bad(f"Liczba kopii musi być liczbą od 1 do {printer_print.MAX_COPIES}.")
        preset = cel["preset"]
        if not isinstance(preset, str) or not PRESET_ID.match(preset):
            raise _bad("Nieznany wariant druku.")
        return {"file_id": _text(cel["file_id"], "file_id", MAX_PATH), "preset": preset, "copies": copies}
    if akcja == CONFIG_APPLY:
        cel = _only_keys(cel, {"path", "changes"}, {"path", "changes"})
        path, changes = cel["path"], cel["changes"]
        if not isinstance(path, str) or not EWS_PATH.match(path):
            raise _bad("Stronę EWS wskazuje ścieżka zaczynająca się od /.")
        if not isinstance(changes, dict) or not 0 < len(changes) <= MAX_CHANGES:
            raise _bad(f"Zmiany to obiekt z 1–{MAX_CHANGES} polami.")
        for name, value in changes.items():
            if not FIELD_NAME.match(name) or not (value is None or isinstance(value, str) and len(value) <= MAX_VALUE):
                raise _bad("Każda zmiana to nazwa pola formularza i wartość tekstowa albo null (odznaczenie).")
        return {"path": path, "changes": dict(changes)}
    entry_id = _only_keys(cel, {"entry_id"}, {"entry_id"})["entry_id"]
    if not isinstance(entry_id, str) or not ENTRY_ID.match(entry_id):
        raise _bad("Wpis historii wskazuje identyfikator z historii konfiguracji.")
    return {"entry_id": entry_id}


def _settings() -> printer_settings.PrinterSettings:
    try:
        return printer_settings.load()
    except printer_settings.PrinterSettingsError as error:
        raise BladAkcji("cel-niedozwolony", str(error)) from error


def _action_error(error: PrinterError) -> BladAkcji:
    code = error.code if error.code in ERROR_CODES else "printer_form"
    return BladAkcji(code, error.message, error=code)


def actor(k: Kontekst) -> str:
    """Wykonujący w dziennikach modułu: właściciel panelu i adres zlecenia (bez sekretów)."""
    source = getattr(k, "zrodlo_zadania", None)
    return f"{OWNER}@{source}"[:MAX_ACTOR] if isinstance(source, str) and source else OWNER


def upload_dir(settings: printer_settings.PrinterSettings) -> Path:
    """Katalog plików do druku (`data/printer/uploads`); strona wysyła tam pliki przez `/api/pliki/wyslij`."""
    directory = printer_settings.printer_data_path(settings, UPLOADS_DIR, "x").parent
    directory.mkdir(mode=0o750, exist_ok=True)
    return directory


def upload_path(settings: printer_settings.PrinterSettings, file_id: Any) -> str:
    """Ścieżka pliku do druku: tylko plik bezpośrednio w katalogu `uploads` (inne pliki serwera nie trafiają do drukarki)."""
    if not isinstance(file_id, str) or not file_id.startswith("/") or len(file_id) > MAX_PATH or "\x00" in file_id:
        raise printer_print.PrintRequestError("Plik do druku wskazuje pełna ścieżka z wysyłania plików.")
    path = Path(file_id)
    if ".." in path.parts or path.parent.resolve() != upload_dir(settings).resolve() or not path.name:
        raise printer_print.PrintRequestError("Drukować można tylko pliki wysłane do katalogu plików drukarki.")
    return str(path)


def _backup(backup_id: str) -> dict[str, Any]:
    entry = next((b for b in printer_backup.list_backups() if b["id"] == backup_id), None)
    if entry is None:
        raise BladAkcji("cel-zmienil-sie", f"Nie ma kopii {backup_id} w rejestrze. Odśwież listę kopii.")
    return entry


def _ensure_backup_idle(settings: printer_settings.PrinterSettings) -> None:
    busy = printer_tasks.running(settings, BACKUP_GROUP)
    if busy is not None:
        raise BladAkcji("cel-niedozwolony", f"Trwa zadanie kopii ({busy['kind']}, od {busy['started_at']}). Poczekaj na jego koniec.")


def _ensure_scan_idle(settings: printer_settings.PrinterSettings) -> None:
    busy = printer_tasks.running(settings, SCAN_GROUP)
    if busy is not None:
        raise BladAkcji("cel-niedozwolony", f"Trwa skanowanie (od {busy['started_at']}). Poczekaj na jego koniec.")


def _describe_scan(akcja: str, cel: dict[str, Any], settings: printer_settings.PrinterSettings, target: list[tuple[str, str]], ustawienia: Ustawienia) -> OpisAkcji:
    if akcja == SCAN_START:
        _ensure_scan_idle(settings)
        _ensure_backup_idle(settings)
        loading = ("Włóż dokumenty do podajnika i sprawdź, czy prowadnice dotykają kartek." if cel["source"] == "adf"
                   else "Połóż dokument na szybie skanera i zamknij pokrywę.")
        return OpisAkcji(
            "Zeskanować dokument na drukarce?",
            [loading, "Skanowanie działa w tle od kilkunastu sekund do kilku minut; w tym czasie nie da się zacząć drugiego skanu."],
            "niskie", "skaner tylko odczytuje dokument i zapisuje plik na serwerze, ustawienia drukarki się nie zmieniają.", "tak",
            "Zapisany skan można przenieść do kosza serwera z listy skanów.",
            [*target, ("Źródło", SOURCE_LABELS[cel["source"]]), ("Kolor", COLOR_LABELS[cel["color_mode"]]), ("Rozdzielczość", f"{cel['resolution_dpi']} dpi"),
             ("Format", cel["document_format"]), ("Dwustronnie", "tak" if cel["duplex"] else "nie"), ("Katalog skanów", str(settings.scans_dir)),
             ("Retencja", f"{settings.scan_retention_days} dni, najwyżej {settings.scan_quota_bytes // (1024 * 1024)} MiB")],
        )
    state = printer_scan.trash_state(getattr(ustawienia, "rm_kosz", None), getattr(ustawienia, "kosz", None), settings.scans_dir)
    if not state["available"]:
        raise BladAkcji("cel-niedozwolony", f"{state['reason']} Nic nie zostało usunięte.")
    entries = []
    for name in cel["names"]:
        try:
            entries.append(printer_scan.get_scan(name))
        except printer_scan.ScanNotFound as error:
            raise BladAkcji("cel-zmienil-sie", f"{error.message} Odśwież listę skanów.") from error
    total = sum(int(e.get("size", 0)) for e in entries)
    listed = ", ".join(e["name"] for e in entries[:3]) + (f" i {len(entries) - 3} kolejnych" if len(entries) > 3 else "")
    title = f"Przenieść skan {entries[0]['name']} do kosza?" if len(entries) == 1 else f"Przenieść {len(entries)} skanów do kosza?"
    return OpisAkcji(
        title, ["Pliki trafią do kosza serwera, a wpisy znikną z listy skanów.", "Z kosza serwera można je przywrócić, dopóki kosz nie zostanie opróżniony (zwykle w ciągu doby)."],
        "niskie", "skany zostają w koszu serwera do jego opróżnienia, a ich usunięcie nie zmienia ustawień drukarki.", "tak",
        "Plik można przywrócić z kosza serwera (Kosz), ale nie wróci on na tę listę skanów.",
        [("Liczba skanów", str(len(entries))), ("Skany", listed), ("Rozmiar", f"{total} B"), ("Kosz", str(getattr(ustawienia, "kosz", "") or "kosz serwera"))],
    )


def _describe(akcja: str, cel: dict[str, Any], settings: printer_settings.PrinterSettings, ustawienia: Ustawienia) -> OpisAkcji:
    target = [("Drukarka", f"HP za komputerem biurowym ({settings.host})")]
    if akcja in (SCAN_START, SCAN_DELETE):
        return _describe_scan(akcja, cel, settings, target, ustawienia)
    if akcja == BACKUP_CREATE:
        _ensure_backup_idle(settings)
        _ensure_scan_idle(settings)
        return OpisAkcji(
            "Utworzyć kopię konfiguracji drukarki?",
            ["Kopia działa w tle do ok. 10 minut; w tym czasie nie da się uruchomić innej operacji na kopiach."],
            "niskie", "drukarka tylko zapisuje plik kopii na udziale komputera, ustawienia się nie zmieniają.", "tak",
            "Nową kopię można usunąć z listy kopii.",
            [*target, ("Plik", f"{settings.backup_dir}/config-backup-<czas>.backup.zip"), ("Retencja", f"{printer_backup.RETENTION} najnowszych kopii")],
        )
    if akcja == BACKUP_RESTORE:
        _ensure_backup_idle(settings)
        _ensure_scan_idle(settings)
        entry = _backup(cel["id"])
        return OpisAkcji(
            f"Przywrócić konfigurację drukarki z kopii {entry['id']}?",
            ["Drukarka zastąpi całą bieżącą konfigurację ustawieniami z kopii i uruchomi się ponownie (kilka minut bez druku).",
             "Przywrócenie może zmienić hasło administratora na to z chwili kopii."],
            "wysokie", "zmienia wszystkie ustawienia drukarki naraz.", "częściowo",
            "Przed przywróceniem utwórz kopię bieżącej konfiguracji; cofnięcie to przywrócenie tej kopii.",
            [*target, ("Kopia", f"{entry['name']} ({entry.get('created_at', '?')})"), ("SHA-256", str(entry.get("sha256", ""))[:16] + "…"),
             ("Czas", "do ok. 10 minut, w tle")],
        )
    if akcja == BACKUP_DELETE:
        _ensure_backup_idle(settings)
        entry = _backup(cel["id"])
        return OpisAkcji(
            f"Usunąć kopię konfiguracji {entry['id']}?", ["Plik kopii zniknie z serwera razem z wpisem w rejestrze."],
            "srednie", "usuniętej kopii nie da się odzyskać z panelu.", "nie", "Brak: zrób nową kopię, jeśli potrzebna.",
            [("Kopia", entry["name"]), ("Utworzona", str(entry.get("created_at", "?")))],
        )
    if akcja == BACKUP_IMPORT:
        _ensure_backup_idle(settings)
        source = printer_backup.import_source(settings, cel["name"])
        return OpisAkcji(
            f"Dopisać istniejącą kopię {cel['name']} do listy kopii?",
            ["Plik źródłowy zostaje bez zmian; do katalogu kopii trafia jego kopia z sumą SHA-256."],
            "niskie", "zmienia tylko rejestr kopii na serwerze, drukarki nie dotyka.", "tak", "Dopisaną kopię można usunąć z listy kopii.",
            [("Źródło", str(source)), ("Cel", str(settings.backup_dir))],
        )
    if akcja == PRINT:
        path = upload_path(settings, cel["file_id"])
        return OpisAkcji(
            f"Wydrukować {Path(path).name}?", ["Wydruku nie da się cofnąć; zlecenie trafi od razu do drukarki."],
            "niskie", "zużywa papier i toner.", "nie", "Zlecenie można anulować tylko na panelu drukarki.",
            [*target, ("Plik", path), ("Wariant", cel["preset"]), ("Kopie", str(cel["copies"])), ("Kolor", "kolor")],
        )
    if akcja == CONFIG_APPLY:
        fields = ", ".join(sorted(cel["changes"]))
        return OpisAkcji(
            f"Zapisać zmiany na stronie {cel['path']}?",
            ["Drukarka zastosuje zmiany od razu; po zapisie moduł odczyta stronę ponownie i porówna wartości."],
            "srednie", "zmienia działanie drukarki.", "tak", "Historia konfiguracji ma przycisk „Cofnij” (wartości sprzed zmiany).",
            [*target, ("Strona", cel["path"]), ("Pola", fields[:300])],
        )
    if akcja == CONFIG_REVERT:
        entry = next((e for e in printer_config.history(printer_config.MAX_HISTORY) if e.get("id") == cel["entry_id"]), None)
        if entry is None:
            raise BladAkcji("cel-zmienil-sie", "Nie ma takiego wpisu w historii konfiguracji. Odśwież historię.")
        return OpisAkcji(
            f"Cofnąć zmianę z {entry.get('at') or entry.get('ts') or cel['entry_id']}?", ["Drukarka dostanie wartości sprzed tej zmiany."],
            "srednie", "zmienia działanie drukarki.", "tak", "Cofnięcie ma własny wpis w historii, który też można cofnąć.",
            [*target, ("Strona", str(entry.get("path", "?"))), ("Wpis", cel["entry_id"])],
        )
    return OpisAkcji(
        "Zmienić hasło administratora drukarki?",
        ["Moduł wygeneruje nowe hasło losowe, zmieni je w drukarce, sprawdzi logowanie i dopiero wtedy zapisze plik hasła.",
         "Hasło nie pojawi się na stronie ani w dziennikach."],
        "wysokie", "błąd w trakcie zostawia nowe hasło w pliku admin.password.unverified do ręcznego sprawdzenia.", "częściowo",
        "Ponowna zmiana hasła tą samą akcją.",
        [*target, ("Plik hasła", str(settings.admin_password_file))],
    )


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    del k
    settings = _settings()
    try:
        return _describe(akcja, cel, settings, ustawienia)
    except PrinterError as error:
        raise _action_error(error) from error


def _audit_task(akcja: str, serwer: str, cel: dict[str, Any], zrodlo: str | None, task: dict[str, Any]) -> None:
    ok = task["state"] == "succeeded"
    message = "Zadanie drukarki zakończone." if ok else (task.get("error") or {}).get("message", "Zadanie drukarki nieudane.")
    dziennik.akcja("uwaga" if ok else "ostrzezenie", akcja=akcja, serwer=serwer, cel={**cel, "zadanie": task["id"]}, zrodlo=zrodlo,
                   wynik="ok" if ok else f"blad:{(task.get('error') or {}).get('code', 'printer_error')}", zdarzenie="zadanie-w-tle", komunikat=message)


def _start_background(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any], settings: printer_settings.PrinterSettings) -> dict[str, Any]:
    who, source = actor(k), getattr(k, "zrodlo_zadania", None)
    if akcja == SCAN_START:
        def scan_work() -> dict[str, Any]:
            return printer_scan.scan(cel, who)
        task = printer_tasks.start(settings, akcja, SCAN_GROUP, who, cel, scan_work,
                                   on_finish=lambda final: _audit_task(akcja, ustawienia.serwer, cel, source, final))
        return {"komunikat": "Skanowanie rozpoczęte w tle; wynik pojawi się na liście skanów.", "szczegoly": {"task": task, "id": task["id"]}}
    if akcja == BACKUP_CREATE:
        def work() -> dict[str, Any]:
            return printer_backup.create_backup(who)
        message = "Kopia konfiguracji drukarki rozpoczęta w tle (do ok. 10 minut)."
    else:
        _backup(cel["id"])

        def work() -> dict[str, Any]:
            return printer_backup.restore_backup(cel["id"], who)
        message = f"Przywracanie kopii {cel['id']} rozpoczęte w tle; drukarka uruchomi się ponownie."
    task = printer_tasks.start(settings, akcja, BACKUP_GROUP, who, cel, work,
                               on_finish=lambda final: _audit_task(akcja, ustawienia.serwer, cel, source, final))
    return {"komunikat": message + " Stan pokazuje widok Kopie konfiguracji.", "szczegoly": {"task": task, "id": task["id"]}}


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    settings = _settings()
    who = actor(k)
    try:
        if akcja == SCAN_DELETE:
            result = printer_scan.trash_scans(cel["names"], who, getattr(ustawienia, "rm_kosz", None), getattr(ustawienia, "kosz", None))
            if not result["deleted"]:
                raise printer_scan.ScanError(result["failed"][0]["message"] if result["failed"] else "Żaden skan nie został przeniesiony do kosza.")
            failed = f" Nie przeniesiono: {len(result['failed'])}." if result["failed"] else ""
            return {"komunikat": f"Przeniesiono do kosza serwera: {len(result['deleted'])}.{failed}", "szczegoly": result}
        if akcja in BACKGROUND:
            # Skanowanie i operacje kopii (restart drukarki przy przywracaniu) nie idą równocześnie.
            _ensure_scan_idle(settings)
            _ensure_backup_idle(settings)
            return _start_background(k, ustawienia, akcja, cel, settings)
        if akcja == BACKUP_DELETE:
            _ensure_backup_idle(settings)
            printer_backup.delete_backup(cel["id"], who)
            return {"komunikat": f"Kopia {cel['id']} usunięta.", "szczegoly": {"id": cel["id"]}}
        if akcja == BACKUP_IMPORT:
            _ensure_backup_idle(settings)
            entry = printer_backup.import_backup(cel["name"], who)
            return {"komunikat": f"Kopia {cel['name']} dopisana do listy jako {entry['id']}.", "szczegoly": entry}
        if akcja == PRINT:
            result = printer_print.submit_print(upload_path(settings, cel["file_id"]), cel["preset"], cel["copies"], who)
            return {"komunikat": f"Zlecenie {result['job_id']} wysłane do drukarki.", "job_id": result["job_id"], "szczegoly": result}
        if akcja == CONFIG_APPLY:
            result = printer_config.apply_changes(cel["path"], cel["changes"], who)
            return {"komunikat": "Zmiany zapisane w drukarce i sprawdzone ponownym odczytem.", "szczegoly": result}
        if akcja == CONFIG_REVERT:
            result = printer_config.revert(cel["entry_id"], who)
            return {"komunikat": "Zmiana cofnięta i sprawdzona ponownym odczytem.", "szczegoly": result}
        result = printer_config.change_password(who)
        return {"komunikat": "Hasło administratora drukarki zmienione i sprawdzone.", "szczegoly": result}
    except PrinterError as error:
        raise _action_error(error) from error
