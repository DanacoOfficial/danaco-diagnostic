# config-historia-zasobow

## Cel
Historia zmian spoza katalogu miejsca w zakładce Danaco Config (decyzja Danaco Official o zarządzaniu wyborem z list z podglądem i historią): zatwierdzenia ze stopką `Zakres` (instrukcja, blok wspólny, narzędzia MCP, polityka serwera, nowe miejsce) oraz
zmiany instrukcji i polityki zrobione poza panelem. Przy każdej zmianie: kto, kiedy, jakie pliki, różnice na żądanie i przycisk „Cofnij…” (okno potwierdzenia z jednym przyciskiem, decyzja Danaco Official o braku wpisywania potwierdzeń).
Zmiany plików miejsc zostają w karcie „Historia zmian”.

## Kto korzysta
- Moduły importujące: `komponenty/config-zasoby`.
- Publiczny interfejs (eksporty): `trescHistoriiZasobow(raport)`.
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
