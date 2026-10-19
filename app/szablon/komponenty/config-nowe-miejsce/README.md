# config-nowe-miejsce

## Cel
Okno „Nowe miejsce” w zakładce Danaco Config: założenie miejsca Code CLI z szablonu z katalogu `danaco-code-cli-config/szablony`. Właściciel wybiera szablon, podaje projekt,
nazwę miejsca, konto, serwery, wersję, terytorium i pamięć; usługa buduje osiem plików miejsca (plus politykę i agentów szablonu), własny plik podstawy instrukcji
oraz README katalogów, składa kandydata na próbę i zapisuje całość jednym zatwierdzeniem. Cofania ani usuwania założonego miejsca okno nie oferuje (usuwanie plików wymaga osobnej zgody właściciela).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescNowegoMiejsca(raport)`
<!-- koniec -->
- Dane: `GET /api/danaco-config/szablony`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `nowe-miejsce`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-nowe-miejsce-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-nowe-miejsce.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-nowe-miejsce.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
