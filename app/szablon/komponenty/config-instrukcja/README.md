# config-instrukcja

## Cel
Podkarta „Instrukcje” karty „Instrukcje i polityka”: treść podstawy, dopisek i bloki miejsca oraz edycja bloków wspólnych. Zakres: właściciel wpisuje treść podstawy instrukcji miejsca i dopisek, wybiera sposób i drogę podania oraz bloki wspólne miejsca, a w drugiej karcie edytuje bloki wspólne (`danaco-system-prompt-config/common`). Blok zwykły zapisuje się wprost, blok będący dowiązaniem do zasad serwera zapisuje plik docelowy (dowiązania panel nie usuwa), a blok generowany zapisuje dwa źródła i odtwarza kopię generatorem. Zmiana przechodzi podgląd (`config-podglad-zasobu`), okno potwierdzenia z jednym przyciskiem (bez wpisywania potwierdzeń) i zapis z próbą złożenia wszystkich miejsc, które czytają zmieniany plik.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescInstrukcji(raport)`
<!-- koniec -->
- Parametr `raport` to odpowiedź `GET /api/danaco-config/raport` (lista miejsc, `serwer_zapisu`).
- Dane: `GET /api/danaco-config/instrukcja?id=`, `GET /api/danaco-config/bloki`, `GET /api/danaco-config/blok?nazwa=`, `POST /api/danaco-config/podglad-zasobu` (rodzaje `instrukcja` i `blok`).
- Punkty styku: klasy z przedrostkiem `config-instrukcja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-instrukcja.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-instrukcja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
