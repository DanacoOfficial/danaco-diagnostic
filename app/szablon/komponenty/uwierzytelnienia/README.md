# uwierzytelnienia

## Cel
Obszar serwera „Uwierzytelnienia”: klucze dostępu i klucze SSH GitHuba ze sprawdzeniem ważności oraz stan kluczy dostępu kont modelu. Zakres: klucze dostępu (tokeny) i klucze wdrożeniowe SSH GitHuba z katalogu sekretów serwera oraz logowanie `gh` konta Danaco Official — lista z rodzajem i wynikiem sprawdzenia ważności (odczyt `tokeny-github`, nigdy wartość; wpis, który nie wygląda na klucz GitHuba, ma wynik „Nie sprawdzono”), oraz konta modelu (`GET /api/model-accounts`: stan, zużycie, pomiar akcją `model-account-check` przez okno skutków). Odnowienie klucza dostępu i przełączenie konta modelu są w widoku Konta modelu; odnowienie logowania `gh` idzie poleceniem w terminalu serwera (link wstawia polecenie bez wykonania).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/szukaj`.
- Pakiet na żądanie: `obszary` (`GET /api/pakiet?nazwa=obszary`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `uwierzytelnienia-ladowanie.js`:
    - `kluczTokenowGithub(serwer, test)` — Uwierzytelnienia: ocena kafla ze sprawdzenia kluczy GitHub, ładowanie widoku z pakietu „obszary” (README).
    - `ocenaObszaruUwierzytelnienia(ctx)`
    - `trescUwierzytelnieniaLadowanie(ctx)`
  - `uwierzytelnienia.js`:
    - `trescUwierzytelnienia(ctx)`
<!-- koniec -->
- Widok `uwierzytelnienia.js` (pakiet `obszary`) importuje `kluczTokenowGithub` z `uwierzytelnienia-ladowanie.js`; ładowanie woła `wspolne/rejestr-obszarow.js` (trasa `#/serwer/<serwer>/uwierzytelnienia`).
- Punkty styku: odczyt zarządzania `tokeny-github` (`POST /api/zarzadzanie/odczyt`, parametr `{test: true}` uruchamia sprawdzenie),
  `GET /api/model-accounts`, akcja `model-account-check` (`cel` `{}`), adres terminala z poleceniem `gh auth refresh`; klasy z przedrostkiem
  `uwierzytelnienia-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uwierzytelnienia-ladowanie.js` | klucz wpisu odczytu w pamięci strony, ocena kafla z ostatniego sprawdzenia, ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `uwierzytelnienia.js` | widok obszaru: blok GitHub (tabela kluczy, przycisk „Testuj ważność”, rady) i blok kont modelu (pakiet `obszary`) | administrator | tak |
| `uwierzytelnienia.css` | arkusz stylów obszaru: ścieżka pliku pod nazwą wpisu, rada, odsyłacz do kont modelu (w `index.html`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta; wyniki odczytów żyją tylko w pamięci otwartej strony (`wpisZarzadzania`), a plik `github-known-hosts` w katalogu stanu usługi
utrzymuje zaplecze (`domeny/zarzadzanie/tokeny_github.py`).
