# config-podglad-zasobu

## Cel
Wspólny podgląd zmiany spoza katalogu miejsca w edytorach Danaco Config (instrukcja, blok wspólny, narzędzia MCP, polityka serwera, nowe miejsce): poziom ryzyka z powodem,
tabela „było → będzie”, uwagi usługi, różnice złożonych plików każdego dotkniętego miejsca, instrukcja po złożeniu oraz przycisk „Zapisz zmianę…”, który otwiera okno
potwierdzenia (`okno-naprawy`, akcja `zapisz-zasob-konfiguracji`). Okno ma tylko przycisk, bez wpisywania potwierdzeń (D-48).

## Kto korzysta
- Moduły importujące: `components/config-system-prompt`, `config-mcp`, `config-polityka`, `config-nowe-miejsce`.
- Publiczny interfejs (eksporty): `blokPodgladuZasobu(stan, opcje)`; `stan` = `{podglad, trwa, blad, wygasaO}`, `opcje` = `{serwerZapisu, poSukcesie, tytul, klucz}`.
- Dane: odpowiedź `POST /api/danaco-config/podglad-zasobu` (`propozycja`, `rodzaj`, `zakres`, `roznice`, `ryzyko`, `uwagi`, `roznice_zlozone`, `podglad_instrukcji`, `wdrozenie_probne`).
- Punkty styku: klasy z przedrostkiem `config-podglad-zasobu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-resource-preview.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-resource-preview.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
