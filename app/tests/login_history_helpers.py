# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pomoce testów historii logowań: wycinki dziennika systemd z `tests/data/login-history`, zastępnik `journalctl`, rekordy `wtmp`/`btmp` i odczyt na próbnym drzewie
(używają go testy jednostkowe i serwer próbny przeglądarki, `login_history_browser_data.py`)."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic import login_history as lh
from danaco_diagnostic.context import BladPolecenia
from danaco_diagnostic.outside_sandbox import POLECENIE_POZA_SANDBOX

DANE = Path(__file__).resolve().parent / "data" / "login-history"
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


FAIL2BAN_STATUS = "Status\n|- Number of jail:\t1\n`- Jail list:\tsshd\n"
FAIL2BAN_SSHD = (
    "Status for the jail: sshd\n|- Filter\n|  |- Currently failed:\t2\n|  |- Total failed:\t40\n`- Actions\n   |- Currently banned:\t2\n   |- Total banned:\t9\n"
    "   `- Banned IP list:\t198.51.100.7 192.0.2.50\n"
)
UFW_STATUS = (
    "Status: active\n\n     To                         Action      From\n     --                         ------      ----\n"
    "[ 1] Anywhere                   DENY IN     198.51.100.8\n[ 2] 22/tcp                     ALLOW IN    10.77.0.0/24\n[ 3] 443/tcp                    ALLOW IN    Anywhere\n"
)


def rozpakuj_polecenie(argv: list[str]) -> list[str]:
    """Polecenie właściwe, bez opakowania w `sh -c` i `systemd-run` z `poza_sandbox.uruchom`."""
    if argv[:3] == ["sh", "-c", 'exec "$@" 2>&1'] and tuple(argv[4:4 + len(POLECENIE_POZA_SANDBOX)]) == POLECENIE_POZA_SANDBOX:
        return argv[4 + len(POLECENIE_POZA_SANDBOX):]
    return argv


def polecenie_probne(argv: list[str], czas_s: float) -> tuple[int, str]:
    """Zastępuje polecenia systemu używane przez odczyt: `journalctl`, `fail2ban-client` (więzienie sshd blokuje 198.51.100.7 i 192.0.2.50) i `ufw status numbered`
    (zapora odrzuca 198.51.100.8)."""
    wewnetrzne = rozpakuj_polecenie(argv)
    if wewnetrzne[0] == "journalctl":
        return dziennik_probny(argv, czas_s)
    if wewnetrzne == ["fail2ban-client", "status"]:
        return 0, FAIL2BAN_STATUS
    if wewnetrzne == ["fail2ban-client", "status", "sshd"]:
        return 0, FAIL2BAN_SSHD
    if wewnetrzne == ["ufw", "status", "numbered"]:
        return 0, UFW_STATUS
    raise BladPolecenia(f"Polecenie {wewnetrzne[0]} nie jest zainstalowane na tym serwerze.")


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
