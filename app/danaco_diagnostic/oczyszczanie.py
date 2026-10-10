"""Maskowanie sekretów w poleceniach procesów, zanim trafią do stanu, dziennika albo strony."""

import re
from typing import Any

MASKA = "•••"
MAKS_DLUGOSC = 200
MAKS_DLUGOSC_WEJSCIA = 4000

NAZWY_DOKLADNE = {"auth", "bearer", "authorization", "cookie", "psk", "pat"}
KONCOWKI_NAZW = ("pass", "pwd", "pw", "key")
CZESCI_NAZW = (
    "token", "password", "passwd", "passphrase", "secret", "apikey", "credential", "privatekey", "accesskey",
)
FLAGI_Z_WARTOSCIA_DLA_POLECEN = {
    "sshpass": {"-p"},
    "sqlcmd": {"-P"},
    "redis-cli": {"-a"},
    "curl": {"-u", "--user", "--proxy-user"},
    "wget": {"--password", "--http-password", "--ftp-password"},
    "ldappasswd": {"-w", "-a", "-s"},
    **{polecenie: {"-w"} for polecenie in (
        "ldapsearch", "ldapmodify", "ldapadd", "ldapdelete", "ldapmodrdn", "ldapcompare", "ldapwhoami", "ldapexop",
    )},
}
POLECENIA_MYSQL = {
    "mysql", "mysqldump", "mysqladmin", "mysqlcheck", "mysqlimport", "mysqlshow", "mysqlslap", "mysqlbinlog", "mysql_upgrade",
    "mariadb", "mariadb-dump", "mariadb-admin", "mariadb-check", "mariadb-import", "mariadb-show", "mariadb-slap", "mariadb-binlog",
    "mariadb-upgrade", "mariabackup", "mariadb-backup",
}
# Archiwizery przyjmują hasło tylko dokleione do „-p” (bez spacji).
POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P = {"7z", "7za", "7zr", "7zz", "rar", "unrar"}
_NAZWY_MYSQL_WZORZEC = "|".join(re.escape(n) for n in sorted(POLECENIA_MYSQL))
_NAZWY_ARCHIWIZEROW_WZORZEC = "|".join(re.escape(n) for n in sorted(POLECENIA_Z_HASLEM_DOKLEJONYM_DO_P))
# Wartość argumentu w wolnym tekście: fragmenty w cudzysłowach i znaki poprzedzone ukośnikiem (`\ `, `\"`, `$'..\'..'`) mogą zawierać odstępy;
# niezamknięty cudzysłów obejmuje resztę wiersza.
_JEDNOSTKA_ARGUMENTU = r"""\$'(?:[^'\\]|\\.)*'|\\.|\\|"(?:[^"\\]|\\.)*"|'[^']*'|{znak}|["'][^\n]*"""
WARTOSC_ARGUMENTU = "(?:" + _JEDNOSTKA_ARGUMENTU.format(znak=r"[^\s\"'\\]") + ")+"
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
    r"[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential)[A-Za-z0-9_.-]*"
    r"|(?:[A-Za-z0-9_.-]*[_.-])?(?:pass|pwd|pw|key)"
    r")(=|%3[Dd])(\"[^\"]*\"|'[^']*'|\S+)",
    re.IGNORECASE,
)
# Polecenia procesów innych kont bywają pisane z hasłami i kluczami w nietypowych miejscach, więc zasłania się też długie ciągi liter i cyfr,
# które wyglądają na token albo hasło: wielkie i małe litery oraz cyfry naraz (opcje, ścieżki, nazwy jednostek i nazwy pisane małymi literami zostają).
DLUGI_TOKEN = re.compile(r"(?<![\w/.:@-])(?!-)(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]{24,}(?![\w/.@-])")


# W dziennikach programy piszą sekrety też jako „nazwa: wartość” i w JSON, a nie tylko jako argumenty polecenia.
WARTOSC_PO_NAZWIE_SEKRETU = re.compile(
    r"""(?:(?<![\w./-])|(?<=%26))([\\"']*)(?![\w.-]*\.(?:service|timer|socket|mount|path|target)\b)("""
    r"[\w.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential|haslo|hasło|sekret|klucz)[\w.-]*"
    r"|(?:[\w.-]*[_.-])?(?:pass|pwd|pw|key)"
    r""")([\\"']*\]?\s*(?::|=|%3[DdAa])\s*)(\\*"[^"]*"|'[^']*'|[^\s,;}]+)""",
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


# Wiersz dziennika to wolny tekst (np. polecenie wypisane przez `set -x`), bez podziału na argumenty, więc sekrety
# przy flagach, w nagłówkach i w kluczach PEM rozpoznaje się wzorcami w obrębie wiersza.
WZORCE_SEKRETOW_W_TEKSCIE = (
    (re.compile(r"\b((?:proxy-)?authorization|(?:set-)?cookie|x-api-key|x-auth-token)\s*:\s*[^\"'\n]+", re.IGNORECASE), rf"\1: {MASKA}"),
    (re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----).*", re.DOTALL), rf"\1 {MASKA}"),
    (re.compile(
        r"(?<![A-Za-z0-9_])(--?(?:[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|api-?key|credential|access-key)[A-Za-z0-9_.-]*"
        r"|[A-Za-z0-9_.-]*(?:pass|pwd|pw)))"
        r"(?<!file)(?<!path)(?<!dir)\s+(?!-)(?:\"[^\"]*\"|'[^']*'|\S+)", re.IGNORECASE), rf"\1 {MASKA}"),
    (re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]*has(?:lo|ło)[A-Za-z0-9_.-]*)=(?:\"[^\"]*\"|'[^']*'|\S+)", re.IGNORECASE), rf"\1={MASKA}"),
    (re.compile(
        r"(?<![A-Za-z0-9_./-])(\"{n}\"|'{n}'|{n})\s*:\s*(?:\"[^\"]*\"|'[^']*'|[^\s,}}]+)".format(
            n=r"[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|api_?key|credentials?|has(?:lo|ło))"), re.IGNORECASE), rf"\1: {MASKA}"),
    (re.compile(rf"(\b(?:{_NAZWY_MYSQL_WZORZEC})\b[^\n]*?\s)-p\s*(?=[^\s-]){WARTOSC_ARGUMENTU}"), rf"\1-p{MASKA}"),
    (re.compile(rf"(\b(?:{_NAZWY_ARCHIWIZEROW_WZORZEC})\b[^\n]*?\s)-p(?=\S){WARTOSC_ARGUMENTU}"), rf"\1-p{MASKA}"),
    (re.compile(rf"(\bldap[a-z]+\b[^\n]*?\s-w)\s*{WARTOSC_ARGUMENTU}"), rf"\1 {MASKA}"),
    (re.compile(rf"(\bsqlcmd\b[^\n]*?\s-P)\s*{WARTOSC_ARGUMENTU}"), rf"\1 {MASKA}"),
    (POLECENIE_HTPASSWD, _zaslon_haslo_htpasswd),
    (re.compile(r"(\b[\w.]*(?:password|passwd|passphrase|secret|token)\w*\(\s*)(?:\"[^\"]*\"|'[^']*')", re.IGNORECASE), rf"\1{MASKA}"),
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


def _maskuj_pozostale(tekst: str) -> str:
    tekst = DANE_UWIERZYTELNIAJACE_W_ADRESIE.sub(MASKA, tekst)
    tekst = PRZYPISANIE_SEKRETU.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASKA}", tekst)
    for wzorzec in WZORCE_TOKENOW:
        tekst = wzorzec.sub(MASKA, tekst)
    tekst = CIAG_SZESNASTKOWY.sub(MASKA, tekst)
    return CIAG_BASE64.sub(MASKA, tekst)


def oczysc_polecenie(argv: list[str], maks: int = MAKS_DLUGOSC) -> str:
    """Polecenie procesu do pokazania: sekrety zamaskowane, białe znaki zwinięte, najwyżej `maks` znaków (domyślnie 200)."""
    if not argv:
        return ""
    nazwa_programu = argv[0].rsplit("/", 1)[-1]
    if nazwa_programu == "htpasswd":
        indeks = _indeks_hasla_htpasswd(argv[1:])
        if indeks is not None:
            argv = [*argv[: indeks + 1], MASKA, *argv[indeks + 2 :]]
    flagi_z_wartoscia = FLAGI_Z_WARTOSCIA_DLA_POLECEN.get(nazwa_programu, set())
    wynik: list[str] = []
    maskuj_nastepny = False
    po_samym_p = False
    for argument in argv:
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
        if nazwa_programu == "sshpass" and wynik and not argument.startswith("-"):
            flagi_z_wartoscia = set()  # dalej jest polecenie uruchamiane przez sshpass z jego własnymi opcjami
        doklejona = next((f for f in flagi_z_wartoscia if len(f) == 2 and argument.startswith(f) and len(argument) > 2), None)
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
