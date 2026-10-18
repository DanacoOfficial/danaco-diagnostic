# uwierzytelnienia

## Cel
Obszar serwera „Uwierzytelnienia”: klucze dostępu (tokeny) i klucze wdrożeniowe SSH GitHuba z katalogu sekretów serwera oraz logowanie `gh`
konta Danaco Official — lista z rodzajem i wynikiem sprawdzenia ważności (odczyt `tokeny-github`, nigdy wartość; wpis, który nie wygląda na klucz
GitHuba, ma wynik „Nie sprawdzono”), oraz konta modelu (`GET /api/model-accounts`: stan, zużycie, pomiar akcją `model-account-check` przez okno
skutków). Odnowienie klucza dostępu i przełączenie konta modelu są w widoku Konta modelu; odnowienie logowania `gh` idzie poleceniem w terminalu
serwera (link wstawia polecenie bez wykonania).

## Kto korzysta
- Moduły importujące: `wspolne/rejestr-obszarow.js` importuje `uwierzytelnienia-ladowanie.js` (obszar `uwierzytelnienia`, trasa
  `#/serwer/<serwer>/uwierzytelnienia`); widok `uwierzytelnienia.js` jest w pakiecie na żądanie `obszary` i importuje `kluczTokenowGithub`
  z `uwierzytelnienia-ladowanie.js`.
- Publiczny interfejs (eksporty): `kluczTokenowGithub(serwer, test)`, `ocenaObszaruUwierzytelnienia(ctx)`, `trescUwierzytelnieniaLadowanie(ctx)`
  (ładowanie) i `trescUwierzytelnienia(ctx)` (pakiet `obszary`).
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
