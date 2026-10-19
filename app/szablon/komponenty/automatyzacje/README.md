# automatyzacje

## Cel
Obszar serwera „Automatyzacje”: synchronizacja konfiguracji danaco-config z GitHubem na wszystkich serwerach jednym przyciskiem oraz zadania automatyczne z harmonogramem. Zakres: synchronizacja repozytorium konfiguracji danaco-config na wszystkich serwerach względem GitHuba (zatwierdzenia do wysłania i do pobrania, miejsca Code CLI do złożenia, przeszkody) z przyciskiem „Synchronizuj” (akcja `synchronizuj-konfiguracje`: wysłanie → pobranie bez scalania → złożenie miejsc, okno skutków, dziennik kroków, punkt powrotu) oraz automatyczne naprawy i synchronizacje z harmonogramem (zadania Danaco odczytane ze stanu serwera) z włączaniem, wyłączaniem i uruchomieniem teraz (istniejące akcje zadań).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Pakiet na żądanie: `obszary` (`GET /api/pakiet?nazwa=obszary`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `automatyzacje-ladowanie.js`:
    - `kluczSynchronizacji(serwer)` — Automatyzacje: ocena kafla z odczytu synchronizacji konfiguracji, ładowanie widoku z pakietu „obszary” (README).
    - `ocenaObszaruAutomatyzacje(ctx)`
    - `trescAutomatyzacjeLadowanie(ctx)`
  - `automatyzacje.js`:
    - `trescAutomatyzacje(ctx)`
<!-- koniec -->
- Punkty styku: odczyt `config-synchronizacja` (`danaco_diagnostic/synchronizacja.py`), akcje `synchronizuj-konfiguracje`, `wlacz-zadanie`, `wylacz-zadanie`, `uruchom-zadanie-teraz`; klasy `automatyzacje-`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `automatyzacje-ladowanie.js` | ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `automatyzacje.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `automatyzacje.css` | arkusz stylów obszaru | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
