# config-historia-zasobow

## Cel
Podkarta „Historia” karty „Instrukcje i polityka”: zmiany instrukcji, narzędzi Danaco, polityki i nowych miejsc z różnicami i cofaniem. Zakres: zatwierdzenia ze stopką `Zakres` (instrukcja, blok wspólny, narzędzia Danaco, polityka serwera, nowe miejsce) oraz zmiany instrukcji i polityki zrobione poza panelem. Przy każdej zmianie: kto, kiedy, jakie pliki, różnice na żądanie (ten sam widok różnic co w historii miejsc i jedna uwaga o przycięciu do 64 KB) i przycisk „Cofnij…” (okno potwierdzenia z jednym przyciskiem, bez wpisywania potwierdzeń). Zmiany plików miejsc zostają w karcie „Historia zmian”.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ustawRodzajHistorii(rodzaj)`
  - `trescHistoriiZasobow(raport)`
<!-- koniec -->
- Dane: `GET /api/danaco-config/historia-zasobow`, `GET /api/danaco-config/zmiana-zasobu?commit=`, akcja `cofnij-zmiane-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-historia-zasobow-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-historia-zasobow.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-historia-zasobow.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
