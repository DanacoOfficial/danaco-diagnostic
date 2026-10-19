# config-zasoby

## Cel
Karta „Instrukcje i polityka” na ekranie Danaco Config: powłoka z podkartami edytorów konfiguracji spoza katalogu miejsca. Zakres: powłoka z podkartami edytorów konfiguracji spoza katalogu jednego miejsca — instrukcje i bloki wspólne, narzędzia Danaco i programy, polityka serwera, nowe miejsce z szablonu, historia tych zmian i stan wysyłania zmian na inny serwer Danaco. Wybrana podkarta jest stanem widoku (bez zmiany adresu), a każdy edytor jest osobnym komponentem.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/zakladka-config`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescZasobow(raport)`
<!-- koniec -->
- Dane: raport zakładki (`GET /api/danaco-config/raport`); dane edytorów pobierają same komponenty podkart.
- Punkty styku: klasy z przedrostkiem `config-zasoby-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-zasoby.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-zasoby.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
