# config-podglad-zasobu

## Cel
Most widoków Danaco Config i narzędzi do klocków widoków (etap C2): `zasobZWpisu`/`stanOdczytu` zamieniają wpis pamięci odczytów na `Resource` dla `resource-state`, a `potwierdzAkcje` prowadzi czynność usługi dwufazowo (przygotuj → okno `confirm` z ryzykiem, odwracalnością i faktami z odpowiedzi usługi → wykonaj), z kolejnymi krokami wskazanymi przez usługę (np. wdrożenie na drugim serwerze). Czynności z hasłem (`haslo: true` albo odpowiedź `wymaga_hasla`) przechodzą do dawnego okna akcji, bo `confirm` nie ma pola hasła (zgłoszenie do klocka `confirm`). `wykonajCzynnosc` wykonuje czynność bez własnego okna — dla formularzy, których potwierdzenie pokazuje `form-actions`. `przygotujCzynnosc` i `wykonajPrzygotowana` pozwalają złożyć serię (zlecenia, `config-orders`).
Moduł jest w programie głównym, bo używają go trzy pakiety (narzędzia, hooki, config). Podgląd zmiany jest poza nim: `config-preview` (pakiet config) i `config-tools-preview` (pakiet narzędzi).

## Kto korzysta
- Moduły importujące: widoki w pakietach `narzedzia`, `hooki` i `config` (m.in. `config-orders`, `config-releases`, `config-costs`, `config-accounts`, `config-dostepy`, `config-hooks`, `config-wersje`, `config-zmiany`, `config-edycja`, `zakladka-config`).
- Publiczny interfejs (eksporty): `zasobZWpisu(wpis, ponow)`, `stanOdczytu(wpis, ponow, co, klucz)`, `potwierdzAkcje(kontekst)`, `wykonajCzynnosc(kontekst)`, `przygotujCzynnosc(kontekst)`, `wykonajPrzygotowana(kontekst, przygotowana)`; kontekst czynności to ten sam obiekt co w `wspolne/config-akcje.js` i `config-zasoby-akcje.js` (`serwer`, `akcja`, `cel`, `tytul`, `przycisk`, `ryzyko`, `fakty`, `dalej`, `poSukcesie`).
- Dane: `POST /api/akcje/przygotuj` i `POST /api/akcje/wykonaj`.
- Punkty styku: klasy `config-podglad-zasobu-*` (arkusz tego komponentu) rysuje `config-preview` i `config-tools-preview`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-podglad-zasobu.css` | arkusz stylów podglądu zmiany (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-podglad-zasobu.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
