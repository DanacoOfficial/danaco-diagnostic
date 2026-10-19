# zaznaczanie-hurtowe

## Cel
Zaznaczanie hurtowe w tabelach i listach: pole w nagłówku, pasek akcji na zaznaczonych pozycjach, okno potwierdzenia i wykonywanie po kolei z postępem. Zakres: pole wyboru w nagłówku (wszystkie / częściowo / żadne), zakres z Shift, „Zaznacz wszystkie”, „Odwróć”, „Wyczyść”, licznik, akcje z oknem potwierdzenia (skutki, ryzyko, cofnięcie, lista objętych i pominiętych pozycji), wykonywanie po kolei z postępem i przerwaniem oraz podsumowanie z „Ponów nieudane”. Stan zaznaczenia leży w module i przeżywa odświeżanie widoku; pozycje, które zniknęły z listy po filtrach albo ze stanu serwera, wypadają z zaznaczenia.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/alarmy`, `komponenty/centrum-napraw`, `komponenty/konta`, `komponenty/kontenery`, `komponenty/procesy`,
  `komponenty/sesje-claude`, `komponenty/tabela`, `komponenty/uslugi`, `komponenty/zadania`, `komponenty/zapora`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `async wykonajNaprawe(serwer, akcja, cel, dodatki)`
  - `zaznaczanie(klucz, o)`
<!-- koniec -->
- Kształt wartości: `zaznaczanie(klucz, { etykieta, elementy, akcje })` zwraca `{ pasek(), kolumna, komorka(el), pole(el), naglowek(), wybrane(), wyczysc(), liczba() }`.
- Element pozycji: `{ id, etykieta, dostepny?, powod?, dane? }`. Akcja: `{ id, tekst, opis, niszczaca?, tytul?, pytanie?, przycisk?, ryzyko?, coSieStanie?, cofniecie?,
  dostepnaDla?(el) → true | powód, wykonaj(el) → Promise<{ ok, komunikat }>, poZakonczeniu?(wyniki), bezPotwierdzenia?, rownolegle? (1–8 naraz), podglad?(pozycje) → węzeł podglądu w oknie potwierdzenia, np. drzewo procesów }`. Akcje niszczące
  (`niszczaca: true`) zawsze idą przez okno potwierdzenia; `bezPotwierdzenia` jest tylko dla działań bez skutków na serwerze (np. eksport).
- Punkty styku: kontener `<dialog data-komponent="zaznaczanie-hurtowe" id="okno-zaznaczania">` w `index.html`; klasy z przedrostkiem `zaznaczanie-hurtowe-`; w oknie
  klasy wspólne komponentu `okno` i `przycisk`; opis kolumny `kolumny.wspolne.wybor` w `wspolne/opisy.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zaznaczanie-hurtowe.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `zaznaczanie-hurtowe.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
