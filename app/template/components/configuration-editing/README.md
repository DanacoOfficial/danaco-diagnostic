<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# konfiguracja-edycja

## Cel
Edycja pliku repozytorium konfiguracji z zatwierdzeniem w historii na klockach `form` i `form-actions`: pole treści, opis zatwierdzenia (wymagany) i przełączniki „Uruchom testy katalogu” oraz „Wdróż po zapisie”; przyklejony do dołu strony pasek pokazuje licznik zmian, „Przywróć wartości” i „Zapisz”.
„Zapisz” (albo Ctrl+Enter) najpierw sprawdza zmianę w usłudze (`sprawdz`: kontrola składni, ocena ryzyka; nic nie zapisuje), a potem otwiera okno `confirm` z podglądem różnic „było → będzie” (bloki zmian z numerami wierszy), wynikiem kontroli, ryzykami i skutkami po zapisie. Zapis, testy i wdrożenie wykonuje dopiero potwierdzenie; błąd składni daje czasownik „Zapisz mimo błędu”, a ryzyko zgłoszone dopiero przy zapisie — drugie okno „Zapisz mimo ryzyka”. Przy niezaliczonych testach plik wraca do poprzedniej treści. Zmiana pliku na serwerze w trakcie edycji blokuje zapis („Wczytaj aktualną”). Ścieżka, której nie ma w repozytorium, to nowy plik.
Usunięcie pliku to pozycja menu „Więcej ▾” strony (`usunPlikAkcja`) z własnym oknem skutków.

## Kto korzysta
- Moduły importujące: `components/configuration-file`.
- Publiczny interfejs (eksporty): `edytorPliku(serwer, sciezka, plik)`, `usunPlikAkcja(serwer, sciezka, plik)`.
- Dane: `POST /api/konfiguracja/sprawdz`, `zapisz` i `usun` przez `common/configuration-data.js`; wyniki testów i wdrożenia rysuje `konfiguracja-wdrozenie`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-edycja-` należą wyłącznie do tego komponentu. Przycisk „Zastosuj” klocka `form-actions` dostaje własną obsługę (podgląd różnic w oknie) — zgłoszenie do klocka: opcja `preview` w `applyForm`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-editing.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-editing.js` | moduł ES komponentu | administrator | tak |
| `config-edit-model.js` | różnica wierszy i wiersze podglądu bez DOM (testy w node) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
