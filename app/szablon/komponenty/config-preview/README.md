# config-preview

## Cel
Podgląd zmiany w pakiecie Danaco Config (edytory instrukcji, narzędzi MCP, polityki serwera, zmiennych, podagentów, nowego miejsca i formularz zmiany miejsca): ryzyko z powodem, tabela „było → będzie”, różnice złożonych plików, kontroler podglądu liczonego samego po zmianie pola (`stanPodgladu`, `synchronizujPodglad`, `pewnyPodglad`) oraz blok z przyciskiem „Zapisz zmianę…” (`blokPodgladuZasobu`, stan odczytu przez `resource-state`). Kod jest osobnym modułem, żeby nie trafił do programu głównego; pakiet narzędzi ma własną kopię w `config-tools-preview` (pakiety nie dzielą modułów bez wciągania ich do programu głównego).

## Kto korzysta
- Moduły importujące: `config-edycja`, `config-instrukcja`, `config-mcp`, `config-podagenci`, `config-polityka`, `config-nowe-miejsce`, `config-zmienne-danaco` (wszystkie w pakiecie `config`). Arkusz klas `config-podglad-zasobu-*` jest w komponencie `config-podglad-zasobu`.
- Publiczny interfejs (eksporty): `stanPodgladu`, `wyczyscPodglad`, `synchronizujPodglad`, `pewnyPodglad`, `blokPodgladuZasobu`.
- Dane: odpowiedź podglądu `POST /api/danaco-config/podglad` i `podglad-zasobu` przekazana przez wołającego (`pobierz`).
- Punkty styku: wołający podaje `pobierz(zmienione)` zwracające `{ ok, dane }` albo `{ ok: false, blad, kod }`; zapis przez most `potwierdzAkcje` z `config-podglad-zasobu`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-preview.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Stan podglądów jest w pamięci strony i znika z odświeżeniem.
