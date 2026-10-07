"""Maskowanie sekretów w poleceniach procesów, zanim trafią do stanu, dziennika albo strony."""

import re

MASKA = "•••"
MAKS_DLUGOSC = 200
MAKS_DLUGOSC_WEJSCIA = 4000

NAZWY_DOKLADNE = {"auth", "bearer", "authorization", "cookie", "psk", "pat"}
KONCOWKI_NAZW = ("pass", "pwd", "key")
CZESCI_NAZW = (
    "token", "password", "passwd", "passphrase", "secret", "apikey", "credential", "privatekey", "accesskey",
)
FLAGI_Z_WARTOSCIA_DLA_POLECEN = {
    "sshpass": {"-p"},
    "redis-cli": {"-a"},
    "curl": {"-u", "--user", "--proxy-user"},
    "wget": {"--password", "--http-password", "--ftp-password"},
}
POLECENIA_MYSQL = {"mysql", "mysqldump", "mysqladmin", "mariadb", "mariadb-dump", "mariadb-admin"}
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
DANE_UWIERZYTELNIAJACE_W_ADRESIE = re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")
CIAG_SZESNASTKOWY = re.compile(r"(?<![0-9A-Za-z])[0-9a-fA-F]{33,}(?![0-9A-Za-z])")
CIAG_BASE64 = re.compile(
    r"(?<![A-Za-z0-9+/=_-])(?=[A-Za-z0-9+/_-]*[A-Z])(?=[A-Za-z0-9+/_-]*[a-z])(?=[A-Za-z0-9+/_-]*[0-9])"
    r"[A-Za-z0-9+/_-]{33,}={0,2}(?![A-Za-z0-9+/=_-])"
)
PRZYPISANIE_SEKRETU = re.compile(
    r"(?<![A-Za-z0-9_.-])("
    r"[A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential)[A-Za-z0-9_.-]*"
    r"|(?:[A-Za-z0-9_.-]*[_.-])?(?:pass|pwd|key)"
    r")=(\"[^\"]*\"|'[^']*'|\S+)",
    re.IGNORECASE,
)


# W dziennikach programy piszą sekrety też jako „nazwa: wartość” i w JSON, a nie tylko jako argumenty polecenia.
WARTOSC_PO_NAZWIE_SEKRETU = re.compile(
    r"""(?<![\w.-])(["']?)("""
    r"[\w.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential|haslo|hasło|sekret|klucz)[\w.-]*"
    r"|(?:[\w.-]*[_.-])?(?:pass|pwd|key)"
    r""")\1(\s*[:=]\s*)("[^"]*"|'[^']*'|[^\s,;}]+)""",
    re.IGNORECASE,
)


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
    tekst = PRZYPISANIE_SEKRETU.sub(lambda m: f"{m.group(1)}={MASKA}", tekst)
    for wzorzec in WZORCE_TOKENOW:
        tekst = wzorzec.sub(MASKA, tekst)
    tekst = CIAG_SZESNASTKOWY.sub(MASKA, tekst)
    return CIAG_BASE64.sub(MASKA, tekst)


def oczysc_polecenie(argv: list[str], maks: int = MAKS_DLUGOSC) -> str:
    """Polecenie procesu do pokazania: sekrety zamaskowane, białe znaki zwinięte, najwyżej `maks` znaków (domyślnie 200)."""
    if not argv:
        return ""
    nazwa_programu = argv[0].rsplit("/", 1)[-1]
    flagi_z_wartoscia = FLAGI_Z_WARTOSCIA_DLA_POLECEN.get(nazwa_programu, set())
    wynik: list[str] = []
    maskuj_nastepny = False
    for argument in argv:
        if maskuj_nastepny:
            wynik.append(MASKA)
            maskuj_nastepny = False
            continue
        if nazwa_programu in POLECENIA_MYSQL and re.match(r"^-p.+", argument):
            wynik.append(f"-p{MASKA}")
            continue
        if nazwa_programu == "sshpass" and wynik and not argument.startswith("-"):
            flagi_z_wartoscia = set()  # dalej jest polecenie uruchamiane przez sshpass z jego własnymi opcjami
        doklejona = next((f for f in flagi_z_wartoscia if len(f) == 2 and argument.startswith(f) and len(argument) > 2), None)
        if doklejona:
            wynik.append(f"{doklejona}{MASKA}")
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
    tekst = _maskuj_pozostale(tekst)
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"


def oczysc_wiersz_dziennika(wiersz: str, maks: int = MAKS_DLUGOSC) -> str:
    """Wiersz dziennika usługi do pokazania: jak polecenie, a dodatkowo wartości po nazwach sekretów („haslo: x”, `"token": "x"`)."""
    tekst = oczysc_polecenie(wiersz.split(), MAKS_DLUGOSC_WEJSCIA)
    tekst = WARTOSC_PO_NAZWIE_SEKRETU.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(1)}{m.group(3)}{MASKA}", tekst)
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"
