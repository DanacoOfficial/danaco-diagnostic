"""Usługa diagnostyczna serwerów Danaco: stan serwera, API HTTP, logowanie, naprawy i pliki.

Podpakiety: `rdzen/` (warstwa 0), `ustawienia/` (1), `wspolne/` (2); moduły w korzeniu pakietu to domeny, zbieracze, akcje, HTTP
i usługa przenoszone etapami do podpakietów (plan `docs/audyt-2026-10-18/P0-projekt-architektury.md`, rozdz. C), a pliki-aliasy
w korzeniu wskazują nowe miejsca modułów już przeniesionych. Wersję kontraktu, nazwę usługi i wersję programu liczy
`rdzen/wersja.py`; instalator i narzędzie wydań czytają je z tego miejsca.
"""

from .rdzen.wersja import NAZWA_USLUGI, WERSJA_KONTRAKTU, wersja_programu

__all__ = ["NAZWA_USLUGI", "WERSJA_KONTRAKTU", "wersja_programu"]
