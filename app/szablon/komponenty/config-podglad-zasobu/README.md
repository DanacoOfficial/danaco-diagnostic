# config-podglad-zasobu

## Cel
Wspólny podgląd zmiany spoza katalogu miejsca w edytorach Danaco Config (instrukcja, blok wspólny, narzędzia MCP, polityka serwera, nowe miejsce): poziom ryzyka z powodem,
tabela „było → będzie”, uwagi usługi, różnice złożonych plików każdego dotkniętego miejsca, instrukcja po złożeniu oraz przycisk „Zapisz zmianę…”, który otwiera okno
potwierdzenia (`okno-naprawy`, akcja `zapisz-zasob-konfiguracji`). Okno ma tylko przycisk, bez wpisywania potwierdzeń (D-48).

Etap C2: moduł jest też mostem do klocków — `zasobZWpisu`/`stanOdczytu` (wpis pamięci odczytów → `Resource` dla `resource-state`), `potwierdzAkcje`/`wykonajCzynnosc`/`potwierdzSerie` (akcje usługi dwufazowo przez `confirm`; akcje z hasłem przechodzą do dawnego okna akcji), kontroler podglądu liczonego samym (`stanPodgladu`, `synchronizujPodglad`, `pewnyPodglad`) i `blokPodgladuZasobu`. Jest w programie głównym, bo używają go oba pakiety (narzędzia i config).

## Kto korzysta
- Moduły importujące: `komponenty/config-instrukcja`, `config-mcp`, `config-polityka`, `config-nowe-miejsce`.
- Publiczny interfejs (eksporty): `blokPodgladuZasobu(stan, opcje)`; `stan` = `{podglad, trwa, blad, wygasaO}`, `opcje` = `{serwerZapisu, poSukcesie, tytul, klucz}`.
- Dane: odpowiedź `POST /api/danaco-config/podglad-zasobu` (`propozycja`, `rodzaj`, `zakres`, `roznice`, `ryzyko`, `uwagi`, `roznice_zlozone`, `podglad_instrukcji`, `wdrozenie_probne`).
- Punkty styku: klasy z przedrostkiem `config-podglad-zasobu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-podglad-zasobu.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-podglad-zasobu.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
