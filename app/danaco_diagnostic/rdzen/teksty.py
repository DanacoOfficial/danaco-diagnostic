"""Teksty po polsku dla stanu i strony: liczebniki z rzeczownikiem, czas trwania, rozmiary w bajtach, zaokrąglanie."""

JEDNOSTKI_BAJTOW = (("B", 1), ("KiB", 1024), ("MiB", 1024 ** 2), ("GiB", 1024 ** 3), ("TiB", 1024 ** 4))


def liczba_z_nazwa(liczba: int, jeden: str, kilka: str, wiele: str) -> str:
    """Liczba z rzeczownikiem w poprawnej formie: „1 proces”, „3 procesy”, „5 procesów”."""
    if liczba == 1:
        forma = jeden
    elif 2 <= liczba % 10 <= 4 and not 12 <= liczba % 100 <= 14:
        forma = kilka
    else:
        forma = wiele
    return f"{liczba} {forma}"


def czas_trwania(sekundy: float) -> str:
    """Czas po polsku w skrócie, zgodnie ze stroną: „3 dni 4 godz.”, „5 min”, „40 s”."""
    sekundy = int(max(sekundy, 0))
    dni, reszta = divmod(sekundy, 86400)
    godziny, reszta = divmod(reszta, 3600)
    minuty, sekundy = divmod(reszta, 60)
    if dni:
        return f"{dni} {'dzień' if dni == 1 else 'dni'}" + (f" {godziny} godz." if godziny else "")
    if godziny:
        return f"{godziny} godz." + (f" {minuty} min" if minuty else "")
    if minuty:
        return f"{minuty} min"
    return f"{sekundy} s"


def zakoncz_zdanie(tekst: str) -> str:
    """Kropka na końcu zdania; po skrócie „godz.” druga kropka nie jest potrzebna."""
    return tekst if tekst.endswith(".") else tekst + "."


def bajty_tekst(bajty: float) -> str:
    """Rozmiar po polsku: „512 B”, „1,5 GiB” (przecinek dziesiętny); największa jednostka to TiB, więc 1 PiB to „1024,0 TiB”."""
    jednostka, mnoznik = next(((j, m) for j, m in JEDNOSTKI_BAJTOW if bajty < m * 1024), JEDNOSTKI_BAJTOW[-1])
    wartosc = bajty / mnoznik
    return f"{wartosc:.0f} B" if mnoznik == 1 else f"{wartosc:.1f}".replace(".", ",") + f" {jednostka}"


def zaokraglij(wartosc: float | None, miejsca: int = 1) -> float | None:
    return None if wartosc is None else round(wartosc, miejsca)
