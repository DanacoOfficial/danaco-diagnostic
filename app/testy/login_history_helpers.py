"""Pomoce testów historii logowań: wycinki dziennika systemd z `testy/dane/login-history`, zastępnik `journalctl`, rekordy `wtmp`/`btmp` i odczyt na próbnym drzewie
(używają go testy jednostkowe i serwer próbny przeglądarki, `login_history_browser_data.py`)."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic import login_history as lh

DANE = Path(__file__).resolve().parent / "dane" / "login-history"
TERAZ = datetime(2026, 10, 21, 12, 0, 0, tzinfo=timezone.utc)
TERAZ_UNIX = TERAZ.timestamp()
PLIKI_PO_IDENTYFIKATORZE = {
    "sshd": "journal-ssh.jsonl", "sshd-session": "journal-ssh.jsonl", "sshd-auth": "journal-ssh.jsonl", "sudo": "journal-sudo.jsonl",
    "su": "journal-su.jsonl", "su-l": "journal-su.jsonl", "login": "journal-login.jsonl", "danaco-diagnostic": "journal-diagnostic.jsonl",
}


def dziennik_probny(argv: list[str], czas_s: float) -> tuple[int, str]:
    """Zastępuje `journalctl`: wybiera wycinek po identyfikatorach, stosuje okno czasu, wzorzec `-g`, kolejność `-r` i limit `-n`; brak trafień to kod 1 jak w prawdziwym programie."""
    identyfikatory = [argv[i + 1] for i, a in enumerate(argv) if a == "-t"]
    plik = PLIKI_PO_IDENTYFIKATORZE[identyfikatory[0]]
    od = datetime.strptime(argv[argv.index("--since") + 1], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc).timestamp()
    do = datetime.strptime(argv[argv.index("--until") + 1], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc).timestamp()
    wzor = re.compile(argv[argv.index("-g") + 1])
    wiersze = [json.loads(w) for w in (DANE / plik).read_text(encoding="utf-8").splitlines()]
    wybrane = [w for w in wiersze if w["SYSLOG_IDENTIFIER"] in identyfikatory and od <= int(w["__REALTIME_TIMESTAMP"]) / 1e6 <= do and wzor.search(w["MESSAGE"])]
    wybrane.sort(key=lambda w: int(w["__REALTIME_TIMESTAMP"]), reverse=True)
    wybrane = wybrane[:int(argv[argv.index("-n") + 1])]
    return (0, "\n".join(json.dumps(w, ensure_ascii=False) for w in wybrane) + "\n") if wybrane else (1, "")


def wpis_utmp(typ: int, linia: str, uzytkownik: str, temu_s: float, host: str = "", adres: bytes = b"\0" * 16) -> bytes:
    """Rekord pliku wtmp/btmp (384 bajty) jak zapisuje go jądro i login."""
    return lh.RAMKA_UTMP.pack(typ, 100, linia.encode(), b"", uzytkownik.encode(), host.encode(), 0, 0, 0, int(TERAZ_UNIX - temu_s), 0, adres, b"")


def zapisz_pliki_konsoli(korzen: Path) -> None:
    """Logowania do konsoli w `wtmp` i `btmp`: pi (to samo co w dzienniku), kiosk (tylko w plikach) i sesja SSH, której plik nie liczy."""
    katalog = korzen / "var" / "log"
    katalog.mkdir(parents=True, exist_ok=True)
    G = 3600
    (katalog / "wtmp").write_bytes(b"".join([
        wpis_utmp(7, "tty1", "pi", 2 * G - 1), wpis_utmp(7, "pts/0", "admin", G, host="203.0.113.10"), wpis_utmp(7, "tty2", "kiosk", 9 * G), wpis_utmp(8, "tty1", "", G),
    ]))
    (katalog / "btmp").write_bytes(b"".join([wpis_utmp(6, "tty1", "pi", 7 * G + 2), wpis_utmp(6, "tty2", "kiosk", 8 * G)]))
