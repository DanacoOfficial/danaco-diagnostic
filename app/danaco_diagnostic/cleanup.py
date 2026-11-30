# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Maskowanie sekretów w poleceniach procesów, zanim trafią do stanu, dziennika albo strony."""

import re
from typing import Any

MASKA = "•••"
MAKS_DLUGOSC = 200
MAKS_DLUGOSC_WEJSCIA = 4000

NAZWY_DOKLADNE = {"auth", "bearer", "authorization", "cookie", "psk", "pat", "sig"}
KONCOWKI_NAZW = ("pass", "pwd", "pw", "key", "sig", "jwt")
CZESCI_NAZW = (
    "token", "password", "passwd", "passphrase", "secret", "apikey", "credential", "privatekey", "accesskey", "signature", "hmac",
)
FLAGI_Z_WARTOSCIA_DLA_POLECEN = {
    "sshpass": {"-p"},
    "sqlcmd": {"-P"},
    "redis-cli": {"-a"},
    "curl": {"-u", "--user", "--proxy-user"},
    "wget": {"--password", "--http-password", "--ftp-password"},
    "ldappasswd": {"-w", "-a", "-s"},
    "mongo": {"-p"}, "mongosh": {"-p"}, "mongodump": {"-p"}, "mongorestore": {"-p"}, "mongoexport": {"-p"}, "mongoimport": {"-p"},
    **{polecenie: {"-w"} for polecenie in (
        "ldapsearch", "ldapmodify", "ldapadd", "ldapdelete", "ldapmodrdn", "ldapcompare", "ldapwhoami", "ldapexop",
    )},
}
# Flagi, których wartość podaje się w osobnym argumencie; doklejenie do flagi (`-Phasło`) nie jest tu hasłem (np. `openssl -key`, `-k` i `-key`).
FLAGI_Z_WARTOSCIA_W_OSOBNYM_ARGUMENCIE = {
    "zip": {"-P"},
    "unzip": {"-P"},
    "ssh-keygen": {"-N", "-P"},
    "openssl": {"-k", "-pass", "-passin", "-passout"},
}
POLECENIA_FREERDP = {"xfreerdp", "xfreerdp3", "wlfreerdp", "sdl-freerdp"}
POLECENIA_MYSQL = {
    "mysql", "mysqldump", "mysqladmin", "mysqlcheck", "mysqlimport", "mysqlshow", "mysqlslap", "mysqlbinlog", "mysql_upgrade",
    "mariadb", "mariadb-dump", "mariadb-admin", "mariadb-check", "mariadb-import", "mariadb-show", "mariadb-slap", "mariadb-binlog",
    "mariadb-upgrade", "mariabackup", "mariadb-backup",
}
# Archiwizery przyjmują hasło tylko dokleione do „-p” (bez spacji).
POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P = {"7z", "7za", "7zr", "7zz", "rar", "unrar"}
# Programy, które uruchamiają inny program z jego argumentami; hasło za nimi jest hasłem programu, nie opcją opakowania.
POLECENIA_OPAKOWUJACE = {
    "sudo", "doas", "env", "nohup", "nice", "ionice", "timeout", "stdbuf", "setsid", "time", "exec", "docker", "podman", "nsenter", "chroot",
    "systemd-run", "runuser", "flock", "strace", "ltrace", "xargs", "watch", "script", "unbuffer", "taskset", "chrt", "setpriv", "kubectl",
}
PROGRAMY_Z_HASLAMI = (
    set(FLAGI_Z_WARTOSCIA_DLA_POLECEN) | set(FLAGI_Z_WARTOSCIA_W_OSOBNYM_ARGUMENCIE) | POLECENIA_MYSQL | POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P
    | POLECENIA_FREERDP | {"htpasswd"}
)
_NAZWY_MYSQL_WZORZEC = "|".join(re.escape(n) for n in sorted(POLECENIA_MYSQL))
_NAZWY_ARCHIWIZEROW_WZORZEC = "|".join(re.escape(n) for n in sorted(POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P))
# Wartość argumentu w wolnym tekście: fragmenty w cudzysłowach i znaki poprzedzone ukośnikiem (`\ `, `\"`, `$'..\'..'`) mogą zawierać odstępy;
# niezamknięty cudzysłów obejmuje resztę wiersza.
_JEDNOSTKA_ARGUMENTU = r"""\$'(?:[^'\\]|\\.)*'|\\.|\\|"(?:[^"\\]|\\.)*"|'[^']*'|{znak}|["'][^\n]*"""
WARTOSC_ARGUMENTU = "(?:" + _JEDNOSTKA_ARGUMENTU.format(znak=r"[^\s\"'\\]") + ")+"
# Wartość bez cudzysłowu: znak poprzedzony ukośnikiem (`AAA\ BBB`) nie kończy wartości.
WARTOSC_Z_UKOSNIKAMI = r"(?:\\.|\\|[^\s\\])+"
# Jednostka argumentu bez operatorów powłoki, żeby polecenie kończyło się na `;`, `&` i `|` także bez odstępów.
_JEDNOSTKA_ARGUMENTU_BEZ_OPERATOROW = _JEDNOSTKA_ARGUMENTU.format(znak=r"[^\s\"'\\;&|]")
NAGLOWKI_SEKRETNE = re.compile(r"^(authorization|proxy-authorization|cookie|x-api-key|x-auth-token)\s*:", re.IGNORECASE)

WZORCE_TOKENOW = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"),
    re.compile(r"\b[Bb]earer\s+[A-Za-z0-9._~+/=-]{8,}"),
)
DANE_UWIERZYTELNIAJACE_W_ADRESIE = re.compile(r"(?<=://)[^/\s:@]*:[^/\s@]+(?=@)")
CIAG_SZESNASTKOWY = re.compile(r"(?<![0-9A-Za-z])[0-9a-fA-F]{33,}(?![0-9A-Za-z])")
CIAG_BASE64 = re.compile(
    r"(?<![A-Za-z0-9+/=_-])(?=[A-Za-z0-9+/_-]*[A-Z])(?=[A-Za-z0-9+/_-]*[a-z])(?=[A-Za-z0-9+/_-]*[0-9])"
    r"[A-Za-z0-9+/_-]{33,}={0,2}(?![A-Za-z0-9+/=_-])"
)
# W adresach znak „=” bywa zakodowany jako „%3D”, a „&” jako „%26”.
PRZYPISANIE_SEKRETU = re.compile(
    r"(?:(?<![A-Za-z0-9_.-])|(?<=%26))("
    r"[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential|signature|hmac)[A-Za-z0-9_.-]*"
    r"|(?:[A-Za-z0-9_.-]*[_.-])?(?:pass|pwd|pw|key|sig|jwt)"
    rf")(=|%3[Dd])(\"[^\"]*\"|'[^']*'|{WARTOSC_Z_UKOSNIKAMI})",
    re.IGNORECASE,
)
# Polecenia procesów innych kont bywają pisane z hasłami i kluczami w nietypowych miejscach, więc zasłania się też długie ciągi liter i cyfr,
# które wyglądają na token albo hasło: wielkie i małe litery oraz cyfry naraz (opcje, ścieżki, nazwy jednostek i nazwy pisane małymi literami zostają).
DLUGI_TOKEN = re.compile(r"(?<![\w/.:@-])(?!-)(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]{24,}(?![\w/.@-])")


# W dziennikach programy piszą sekrety też jako „nazwa: wartość” i w JSON, a nie tylko jako argumenty polecenia. Ciągi cudzysłowów i ukośników
# przed i za nazwą są ograniczone, bo bez ograniczenia każdy początek w długim ciągu cudzysłowów przeglądałby go do końca (czas kwadratowy).
WARTOSC_PO_NAZWIE_SEKRETU = re.compile(
    r"""(?:(?<![\w./-])|(?<=%26))([\\"']{0,8})(?![\w.-]*\.(?:service|timer|socket|mount|path|target)\b)("""
    r"[\w.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential|signature|hmac|haslo|hasło|sekret|klucz)[\w.-]*"
    r"|(?:[\w.-]*[_.-])?(?:pass|pwd|pw|key|sig|jwt)"
    r""")([\\"']{0,8}\]?\s*(?::|=|%3[DdAa])\s*)(\\*"[^"]*"|'[^']*'|[^\s,;}]+)""",
    re.IGNORECASE,
)

def _indeks_hasla_htpasswd(slowa: list[str]) -> int | None:
    """Indeks hasła wśród argumentów `htpasswd`: przy `-b` jest trzecim argumentem pozycyjnym (plik, użytkownik, hasło; przy `-n` drugim).
    Opcje kończą się na pierwszym argumencie pozycyjnym albo na `--`, więc hasło zaczynające się od `-` nadal jest hasłem."""
    pozycje: list[int] = []
    z_haslem = bez_pliku = oczekuje_wartosci = koniec_opcji = False
    for indeks, slowo in enumerate(slowa):
        if oczekuje_wartosci:
            oczekuje_wartosci = False
        elif koniec_opcji:
            pozycje.append(indeks)
        elif slowo == "--":
            koniec_opcji = True
        elif slowo.startswith("-") and not slowo.startswith("--") and len(slowo) > 1:
            z_haslem = z_haslem or "b" in slowo
            bez_pliku = bez_pliku or "n" in slowo
            oczekuje_wartosci = slowo[-1] in "Cr"
        else:
            koniec_opcji = True
            pozycje.append(indeks)
    potrzebne = 2 if bez_pliku else 3
    return pozycje[potrzebne - 1] if z_haslem and len(pozycje) >= potrzebne else None


def _zaslon_haslo_htpasswd(dopasowanie: re.Match[str]) -> str:
    czesci = re.findall(rf"(?:{_JEDNOSTKA_ARGUMENTU_BEZ_OPERATOROW})+|\s+", dopasowanie.group(2))
    polozenia = [i for i, czesc in enumerate(czesci) if not czesc.isspace()]
    indeks = _indeks_hasla_htpasswd([czesci[i] for i in polozenia])
    if indeks is not None:
        czesci[polozenia[indeks]] = MASKA
    return dopasowanie.group(1) + "".join(czesci)


POLECENIE_HTPASSWD = re.compile(rf"(?<![\w.-])(htpasswd\b)((?:{_JEDNOSTKA_ARGUMENTU_BEZ_OPERATOROW}|\s)*)")


def _zaslon_flagi_programu(program: str, flaga: str, odstep: str, znak_po_fladze: str) -> tuple[re.Pattern[str], Any]:
    """Reguła zasłaniająca wartość każdego wystąpienia flagi w wierszu od nazwy programu (np. `sqlcmd -P a -P b`); `odstep` to dopuszczony
    odstęp między flagą a wartością, `znak_po_fladze` to to, co zostaje po fladze w wyniku."""
    wartosc = re.compile(rf"(?<=\s)({flaga}){odstep}{WARTOSC_ARGUMENTU}")
    wiersz_programu = re.compile(rf"(?<![\w.-])(?:{program})(?![\w-])[^\n]*")
    return wiersz_programu, lambda dopasowanie: wartosc.sub(lambda w: w.group(1) + znak_po_fladze + MASKA, dopasowanie.group(0))


# Wiersz dziennika to wolny tekst (np. polecenie wypisane przez `set -x`), bez podziału na argumenty, więc sekrety
# przy flagach, w nagłówkach i w kluczach PEM rozpoznaje się wzorcami w obrębie wiersza.
WZORCE_SEKRETOW_W_TEKSCIE = (
    (re.compile(r"\b((?:proxy-)?authorization|(?:set-)?cookie|x-api-key|x-auth-token)\s*:\s*[^\"'\n]+", re.IGNORECASE), rf"\1: {MASKA}"),
    (re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----).*", re.DOTALL), rf"\1 {MASKA}"),
    (re.compile(
        r"(?<![A-Za-z0-9_])(--?(?:[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|api-?key|credential|access-key|signature)[A-Za-z0-9_.-]*"
        r"|[A-Za-z0-9_.-]*(?:pass|pwd|pw)))"
        rf"(?<!file)(?<!path)(?<!dir)\s+(?!-)(?:\"[^\"]*\"|'[^']*'|{WARTOSC_Z_UKOSNIKAMI})", re.IGNORECASE), rf"\1 {MASKA}"),
    (re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]*has(?:lo|ło)[A-Za-z0-9_.-]*)=(?:\"[^\"]*\"|'[^']*'|" + WARTOSC_Z_UKOSNIKAMI + ")", re.IGNORECASE), rf"\1={MASKA}"),
    (re.compile(
        r"(?<![A-Za-z0-9_./-])(\"{n}\"|'{n}'|{n})\s*:\s*(?:\"[^\"]*\"|'[^']*'|[^\s,}}]+)".format(
            n=r"[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|api_?key|credentials?|signature|has(?:lo|ło))"), re.IGNORECASE), rf"\1: {MASKA}"),
    (re.compile(rf"(\b(?:{_NAZWY_MYSQL_WZORZEC})\b[^\n]*?\s)-p\s*(?=[^\s-]){WARTOSC_ARGUMENTU}"), rf"\1-p{MASKA}"),
    (re.compile(rf"(\b(?:{_NAZWY_ARCHIWIZEROW_WZORZEC})\b[^\n]*?\s)-p(?=\S){WARTOSC_ARGUMENTU}"), rf"\1-p{MASKA}"),
    (re.compile(rf"(\bldap[a-z]+\b[^\n]*?\s-w)\s*{WARTOSC_ARGUMENTU}"), rf"\1 {MASKA}"),
    _zaslon_flagi_programu("sqlcmd", "-P", r"\s*", " "),
    _zaslon_flagi_programu("ldappasswd", "-[as]", r"\s*", " "),
    _zaslon_flagi_programu("zip|unzip", "-P", r"\s+", " "),
    _zaslon_flagi_programu("ssh-keygen", "-[NP]", r"\s+", " "),
    _zaslon_flagi_programu("openssl", "-(?:k|pass|passin|passout)", r"\s+", " "),
    _zaslon_flagi_programu("mongo[a-z]*", "-p", r"\s*", " "),
    _zaslon_flagi_programu("rar|unrar", "-hp", "", ""),
    _zaslon_flagi_programu("xfreerdp3?|wlfreerdp|sdl-freerdp", "/p:", "", ""),
    (POLECENIE_HTPASSWD, _zaslon_haslo_htpasswd),
    (re.compile(r"(\b[\w.]*(?:password|passwd|passphrase|secret|token)\w*\(\s*)(?:\"[^\"]*\"|'[^']*')", re.IGNORECASE), rf"\1{MASKA}"),
    # Funkcje logowania przyjmują hasło jako drugi argument pozycyjny (`login('użytkownik', 'hasło')`, np. w `python -c`).
    (re.compile(r"(\b[\w.]*(?:login|logon|signin|sign_in|authenticate|auth)\w*\(\s*(?:\"[^\"]*\"|'[^']*')\s*,\s*)(?:\"[^\"]*\"|'[^']*')", re.IGNORECASE),
     rf"\1{MASKA}"),
    (re.compile(r"(\b(?:sshpass\s+-p|redis-cli\b[^\n]*?\s-a))\s*\S+"), rf"\1 {MASKA}"),
    (re.compile(r"(\bcurl\b[^\n]*?\s(?:-u|--user|--proxy-user))\s+\S+"), rf"\1 {MASKA}"),
    (re.compile(r"(\blftp\b[^\n]*?\s-u\s+[^,\s]+),\S+"), rf"\1,{MASKA}"),
    (re.compile(r"(\bsmbclient\b[^\n]*?\s-U\s+[^%\s]+)%\S+"), rf"\1%{MASKA}"),
)


def skroc(tekst: str, maks: int) -> str:
    """Tekst skrócony do `maks` znaków (ostatni zastąpiony wielokropkiem)."""
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"


def _normalizuj(nazwa: str) -> str:
    return re.sub(r"[-_.]", "", nazwa).lower()


def _nazwa_sekretna(nazwa: str) -> bool:
    uproszczona = _normalizuj(nazwa.lstrip("-"))
    return (
        uproszczona in NAZWY_DOKLADNE
        or uproszczona.endswith(KONCOWKI_NAZW)
        or any(czesc in uproszczona for czesc in CZESCI_NAZW)
    )


def _maskuj_argument(argument: str) -> str:
    if argument.startswith("-") and "=" in argument:
        nazwa, _, _ = argument.partition("=")
        return f"{nazwa}={MASKA}" if _nazwa_sekretna(nazwa) else argument
    if "=" in argument and re.match(r"^[A-Za-z_][A-Za-z0-9_.-]*=", argument):
        nazwa, _, _ = argument.partition("=")
        return f"{nazwa}={MASKA}" if _nazwa_sekretna(nazwa) else argument
    return argument


def _wyglada_na_sciezke(ciag: str) -> bool:
    """Ciąg z ukośnikami, w którym któryś człon jest zwykłym słowem pisanym małymi literami (`/home/Admin/projects/Nexus2`), to ścieżka, nie base64."""
    return "/" in ciag and any(re.fullmatch(r"[a-z][a-z0-9_-]{2,}", czlon) for czlon in ciag.split("/"))


def _maskuj_pozostale(tekst: str) -> str:
    tekst = DANE_UWIERZYTELNIAJACE_W_ADRESIE.sub(MASKA, tekst)
    tekst = PRZYPISANIE_SEKRETU.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASKA}", tekst)
    for wzorzec in WZORCE_TOKENOW:
        tekst = wzorzec.sub(MASKA, tekst)
    tekst = CIAG_SZESNASTKOWY.sub(MASKA, tekst)
    return CIAG_BASE64.sub(lambda m: m.group(0) if _wyglada_na_sciezke(m.group(0)) else MASKA, tekst)


def _nazwa_programu(argument: str) -> str:
    return argument.rsplit("/", 1)[-1]


def _indeks_programu_z_haslami(argv: list[str]) -> int:
    """Indeks argumentu, od którego zaczyna się polecenie programu rozpoznawanego po flagach z hasłem: zero albo pierwszy taki program
    za opakowaniami (`sudo`, `docker exec`, `env`). Bez tego `sudo mysql -p 'a b'` nie miałoby programu, którego flagi trzeba zasłonić."""
    if _nazwa_programu(argv[0]) not in POLECENIA_OPAKOWUJACE:
        return 0
    return next((i for i in range(1, len(argv)) if _nazwa_programu(argv[i]) in PROGRAMY_Z_HASLAMI), 0)


def _maskuj_argumenty(nazwa_programu: str, argumenty: list[str]) -> list[str]:
    """Argumenty jednego polecenia z zasłoniętymi hasłami; granice argumentów są znane, więc hasło z odstępami znika w całości."""
    flagi_doklejalne = FLAGI_Z_WARTOSCIA_DLA_POLECEN.get(nazwa_programu, set())
    flagi_z_wartoscia = flagi_doklejalne | FLAGI_Z_WARTOSCIA_W_OSOBNYM_ARGUMENCIE.get(nazwa_programu, set())
    wynik: list[str] = []
    maskuj_nastepny = False
    po_samym_p = False
    for argument in argumenty:
        if maskuj_nastepny:
            wynik.append(MASKA)
            maskuj_nastepny = False
            continue
        # Samo „-p” w poleceniach MySQL zwykle oznacza pytanie o hasło, ale wpisana po nim wartość bywa hasłem, więc argument po samym „-p” jest zasłaniany, o ile nie jest opcją.
        if po_samym_p:
            po_samym_p = False
            if not argument.startswith("-"):
                wynik.append(MASKA)
                continue
        if nazwa_programu in POLECENIA_MYSQL and argument == "-p":
            wynik.append(argument)
            po_samym_p = True
            continue
        if (nazwa_programu in POLECENIA_MYSQL or nazwa_programu in POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P) and re.match(r"^-p.+", argument):
            wynik.append(f"-p{MASKA}")
            continue
        if nazwa_programu in POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P and re.match(r"^-hp.+", argument):
            wynik.append(f"-hp{MASKA}")
            continue
        if nazwa_programu in POLECENIA_FREERDP and re.match(r"^/p:.+", argument):
            wynik.append(f"/p:{MASKA}")
            continue
        if nazwa_programu == "sshpass" and wynik and not argument.startswith("-"):
            flagi_doklejalne = flagi_z_wartoscia = set()  # dalej jest polecenie uruchamiane przez sshpass z jego własnymi opcjami
        doklejona = next((f for f in flagi_doklejalne if len(f) == 2 and argument.startswith(f) and len(argument) > 2), None)
        if doklejona:
            wynik.append(f"{doklejona}{MASKA}")
            continue
        if argument.startswith("-") and argument.partition("=")[0] in flagi_z_wartoscia and "=" in argument:
            wynik.append(f"{argument.partition('=')[0]}={MASKA}")
            continue
        if NAGLOWKI_SEKRETNE.match(argument):
            wynik.append(f"{argument.split(':', 1)[0]}: {MASKA}")
            continue
        if argument.startswith("-") and "=" not in argument and (
            _nazwa_sekretna(argument) or argument in flagi_z_wartoscia
        ):
            wynik.append(argument)
            maskuj_nastepny = True
            continue
        wynik.append(_maskuj_argument(argument))
    return wynik


def oczysc_polecenie(argv: list[str], maks: int = MAKS_DLUGOSC) -> str:
    """Polecenie procesu do pokazania: sekrety zamaskowane, białe znaki zwinięte, najwyżej `maks` znaków (domyślnie 200)."""
    if not argv:
        return ""
    poczatek = _indeks_programu_z_haslami(argv)
    nazwa_programu = _nazwa_programu(argv[poczatek])
    polecenie = argv[poczatek:]
    if nazwa_programu == "htpasswd":
        indeks = _indeks_hasla_htpasswd(polecenie[1:])
        if indeks is not None:
            polecenie = [*polecenie[: indeks + 1], MASKA, *polecenie[indeks + 2 :]]
    wynik = [*_maskuj_argumenty("", argv[:poczatek]), *_maskuj_argumenty(nazwa_programu, polecenie)]
    tekst = " ".join(wynik)[:MAKS_DLUGOSC_WEJSCIA]
    tekst = re.sub(r"\s+", " ", "".join(znak if znak.isprintable() else " " for znak in tekst)).strip()
    # Wartości wpisane w jednym argumencie (np. całe polecenie w `sh -c`) przechodzą przez te same wzorce co teksty strony, żeby lista
    # procesów, strona procesu i okno potwierdzenia pokazywały polecenie zasłonięte tak samo.
    tekst = DLUGI_TOKEN.sub(MASKA, maskuj_tekst(tekst))
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"


def oczysc_tekst(tekst: str, maks: int = MAKS_DLUGOSC) -> str:
    """Wiersz dziennika do pokazania: znaki sterujące zamienione na spacje, sekrety zasłonięte, najwyżej `maks` znaków."""
    tekst = "".join(znak if znak.isprintable() else " " for znak in tekst[:MAKS_DLUGOSC_WEJSCIA])
    tekst = re.sub(r"\s+", " ", tekst).strip()
    for wzorzec, zamiana in WZORCE_SEKRETOW_W_TEKSCIE:
        tekst = wzorzec.sub(zamiana, tekst)
    tekst = _maskuj_pozostale(tekst)
    tekst = WARTOSC_PO_NAZWIE_SEKRETU.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{MASKA}", tekst)
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"


KLUCZ_PRYWATNY = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.DOTALL)


def maskuj_tekst(tekst: str) -> str:
    """Zasłania sekrety w dłuższym tekście (widok strony, plik stanu), zachowując podział na wiersze i długość; klucz prywatny znika w całości."""
    tekst = KLUCZ_PRYWATNY.sub(MASKA, tekst)
    wiersze = []
    for wiersz in tekst.split("\n"):
        for wzorzec, zamiana in WZORCE_SEKRETOW_W_TEKSCIE:
            if not wzorzec.flags & re.DOTALL:
                wiersz = wzorzec.sub(zamiana, wiersz)
        wiersz = _maskuj_pozostale(wiersz)
        wiersze.append(WARTOSC_PO_NAZWIE_SEKRETU.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{MASKA}", wiersz))
    return "\n".join(wiersze)


CZESCI_NAZW_POLSKICH = ("haslo", "hasło", "sekret", "klucz")


def maskuj_json(wartosc: Any) -> Any:
    """Zasłania sekrety w strukturze JSON (plik stanu dla asystenta) tak, że wynik zostaje poprawnym JSON-em: wartości tekstowe pod nazwami
    sekretów znikają w całości, pozostałe teksty przechodzą przez `maskuj_tekst`."""
    if isinstance(wartosc, dict):
        return {nazwa: MASKA if isinstance(dalej, str) and (_nazwa_sekretna(nazwa) or any(c in nazwa.lower() for c in CZESCI_NAZW_POLSKICH)) else maskuj_json(dalej)
                for nazwa, dalej in wartosc.items()}
    if isinstance(wartosc, list):
        return [maskuj_json(element) for element in wartosc]
    return maskuj_tekst(wartosc) if isinstance(wartosc, str) else wartosc
