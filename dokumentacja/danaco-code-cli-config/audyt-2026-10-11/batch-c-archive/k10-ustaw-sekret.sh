#!/bin/bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Podmienia wartość JEDNEJ zmiennej w JEDNYM pliku EnvironmentFile (rotacja sekretu, K-10).
# Nową wartość czyta z pliku (0600), nigdy z argumentu i nigdy nie wypisuje jej na ekran ani do dziennika.
# Zachowuje właściciela, grupę i prawa pliku; zapis atomowy (plik tymczasowy w tym samym katalogu + rename).
# Użycie (jako root): k10-ustaw-sekret.sh <plik-env> <ZMIENNA> <plik-z-nowa-wartoscia>
set -euo pipefail
[ $# -eq 3 ] || { echo "Użycie: $0 <plik-env> <ZMIENNA> <plik-z-nowa-wartoscia>" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "Wymaga roota (sudo)." >&2; exit 2; }
exec python3 -I - "$@" <<'PY'
import os, re, sys, tempfile

plik, zmienna, plik_wartosci = sys.argv[1:4]
if not re.fullmatch(r"[A-Z][A-Z0-9_]*", zmienna):
    sys.exit("Niepoprawna nazwa zmiennej.")
wartosc = open(plik_wartosci, encoding="utf-8").read().strip()
if len(wartosc) < 32 or re.search(r"[\s\"'\\$`]", wartosc):
    sys.exit("Nowa wartość: za krótka albo zawiera znaki specjalne (oczekiwane: heksadecymalne, min. 32 znaki).")
stan = os.stat(plik)
wiersze = open(plik, encoding="utf-8").read().split("\n")
wzor = re.compile(r"^(\s*(?:export\s+)?)" + re.escape(zmienna) + r"=")
trafienia = [i for i, w in enumerate(wiersze) if wzor.match(w)]
if len(trafienia) != 1:
    sys.exit(f"Zmienna {zmienna} występuje w pliku {len(trafienia)} razy (oczekiwano 1); nic nie zmieniono.")
i = trafienia[0]
przedrostek = wzor.match(wiersze[i]).group(1)
wiersze[i] = f"{przedrostek}{zmienna}={wartosc}"
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(plik), prefix=".k10-")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(wiersze))
    os.chown(tmp, stan.st_uid, stan.st_gid)
    os.chmod(tmp, stan.st_mode & 0o7777)
    os.replace(tmp, plik)
except BaseException:
    if os.path.exists(tmp):
        os.remove(tmp)
    raise
print(f"Zmieniono {zmienna} w {plik} (długość nowej wartości: {len(wartosc)}).")
PY
