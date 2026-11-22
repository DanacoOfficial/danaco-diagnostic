<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# confirm-adapter

## Cel
Adapter potwierdzeń: łączy widoki Danaco Config i narzędzi (Zlecenia, Wydania, Koszty, Konta modelu, Dostępy) z klockami widoków. `zasobZWpisu`/`stanOdczytu` zamieniają wpis pamięci odczytów na `Resource` dla `resource-state`, a `potwierdzAkcje` prowadzi czynność usługi dwufazowo (przygotuj → okno `confirm` z ryzykiem, odwracalnością i faktami z odpowiedzi usługi → wykonaj), z kolejnymi krokami wskazanymi przez usługę (np. wdrożenie na drugim serwerze). Czynność z hasłem (odpowiedź usługi `wymaga_hasla`) pokazuje w oknie `confirm` pole hasła (`password: true`); hasło trafia tylko do `wykonajPrzygotowana(kontekst, przygotowana, haslo)` i do `POST /api/akcje/wykonaj`. Kod lub token z pola `sekret` kontekstu znika po zamknięciu okna. `wykonajCzynnosc` wykonuje czynność bez własnego okna — dla formularzy, których potwierdzenie pokazuje `form-actions`. `przygotujCzynnosc` i `wykonajPrzygotowana` pozwalają złożyć serię (zlecenia, `config-orders`).
Moduł jest w programie głównym, bo używają go trzy pakiety (narzędzia, hooki, config). Podgląd zmiany jest osobno: `config-podglad-zasobu`.

## Kto korzysta
- Moduły importujące: widoki w pakietach `narzedzia`, `hooki` i `config` (m.in. `config-orders`, `config-releases`, `config-costs`, `config-accounts`, `config-dostepy`, `config-hooks`, `config-wersje`, `config-zmiany`, `config-edycja`, `zakladka-config`) oraz `config-podglad-zasobu`.
- Publiczny interfejs (eksporty): `zasobZWpisu(wpis, ponow)`, `stanOdczytu(wpis, ponow, co, klucz)`, `potwierdzAkcje(kontekst)`, `wykonajCzynnosc(kontekst)`, `przygotujCzynnosc(kontekst)`, `wykonajPrzygotowana(kontekst, przygotowana, haslo)`; kontekst czynności to ten sam obiekt co w `common/config-actions.js` i `config-resources-actions.js` (`serwer`, `akcja`, `cel`, `tytul`, `przycisk`, `ryzyko`, `fakty`, `dalej`, `poSukcesie`).
- Dane: `POST /api/akcje/przygotuj` i `POST /api/akcje/wykonaj`.
- Punkty styku: brak własnych klas; arkusz nie jest potrzebny.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `confirm-adapter.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
