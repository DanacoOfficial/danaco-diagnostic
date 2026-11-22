<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# zaznaczanie-hurtowe

## Cel
Wspólny mechanizm zaznaczania hurtowego i pasek akcji na zaznaczonych pozycjach dla każdej tabeli i listy panelu: pole wyboru w nagłówku (wszystkie / częściowo /
żadne), zakres z Shift, „Zaznacz wszystkie”, „Odwróć”, „Wyczyść”, licznik, akcje z oknem potwierdzenia (skutki, ryzyko, cofnięcie, lista objętych i pominiętych
pozycji), wykonywanie po kolei z postępem i przerwaniem oraz podsumowanie z „Ponów nieudane”. Stan zaznaczenia leży w module i przeżywa odświeżanie widoku;
pozycje, które zniknęły z listy po filtrach albo ze stanu serwera, wypadają z zaznaczenia.

## Kto korzysta
- Moduły importujące: widoki list (procesy, usługi, sesje Claude, kontenery, zadania, alarmy, dzienniki, konta, kopie, kosz, pliki, Danaco Config).
- Publiczny interfejs (eksporty): `zaznaczanie(klucz, { etykieta, elementy, akcje })` → `{ pasek(), kolumna, komorka(el), pole(el), naglowek(), wybrane(), wyczysc(), liczba() }`;
  `wykonajNaprawe(serwer, akcja, cel)` (przygotuj → wykonaj z zamkniętej listy napraw, wpis w dzienniku akcji); `akcjaNaprawy(o)`.
- Element pozycji: `{ id, etykieta, dostepny?, powod?, dane? }`. Akcja: `{ id, tekst, opis, niszczaca?, tytul?, pytanie?, przycisk?, ryzyko?, coSieStanie?, cofniecie?,
  dostepnaDla?(el) → true | powód, wykonaj(el) → Promise<{ ok, komunikat }>, poZakonczeniu?(wyniki), bezPotwierdzenia?, rownolegle? (1–8 naraz), podglad?(pozycje) → węzeł podglądu w oknie potwierdzenia, np. drzewo procesów }`. Akcje niszczące
  (`niszczaca: true`) zawsze idą przez okno potwierdzenia; `bezPotwierdzenia` jest tylko dla działań bez skutków na serwerze (np. eksport).
- Punkty styku: kontener `<dialog data-komponent="bulk-selection" id="okno-zaznaczania">` w `index.html`; klasy z przedrostkiem `zaznaczanie-hurtowe-`; w oknie
  klasy wspólne komponentu `okno` i `przycisk`; opis kolumny `kolumny.wspolne.wybor` w `common/descriptions.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `bulk-selection.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `bulk-selection.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
