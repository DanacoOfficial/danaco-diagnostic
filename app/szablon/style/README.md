# style

## Cel
Warstwy ogólne arkusza stylów: motyw, podstawa i układ. Zmienia się je tylko wtedy, gdy zmiana dotyczy całego programu, nigdy pod jeden panel.
Wszystkie reguły poza kilkoma celowo niezwarstwionymi leżą w warstwie `aplikacja`, dzięki czemu atrybut `hidden` i ograniczony ruch wygrywają
bez `!important`.

## Kto korzysta
`index.html` dołącza arkusze w kolejności: motyw, podstawa, układ, komponenty.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `motyw.css` | zmienne motywu: kolory, kroje, odstępy, promienie, cienie i ruch | administrator | tak |
| `podstawa.css` | krój pisma osadzony w stronie, normalizacja elementów, klasy użytkowe, atrybut hidden i ograniczony ruch | administrator | tak |
| `uklad.css` | opakowanie strony, układy dwukolumnowe, przejścia między stronami i progi szerokości | administrator | tak |

## Reguły ogólne
- **Etykiety** (nagłówki kolumn i grup, etykiety pól, okruszki): rozmiar i rozstrzelenie liter to zmienne motywu `--rozmiar-etykiety` (0,75 rem, czyli 12 px — decyzja D-37)
  i `--odstep-etykiety` (0,12 em). W znacznikach etykietę daje klasa `k-etykieta`; w arkuszu komponentu, który nie może jej użyć (`th`, `legend`, `::before`), piszemy
  `font: 600 var(--rozmiar-etykiety)/<wysokość wiersza> var(--kroj-etykiety); letter-spacing: var(--odstep-etykiety); text-transform: uppercase;`. Własnego literału rozmiaru etykiety
  nie wpisujemy (test `testy/jednostkowe/interfejs/test_kaskada_klas.py` liczy je i nie pozwala im przybywać).
- **Nadtytuł i wstęp**: klasy `k-nadtytul` i `k-wstep`; dawne `k-kicker` i `k-lead` działają jako alias do fali 3, aż wszyscy konsumenci przejdą na nowe nazwy.
- **Tylko dla czytnika ekranu**: klasa `tylko-czytnik` (jedna reguła w `podstawa.css`). Własną kopię wzorca ma tylko `stan-polaczenia.css` — tekst plakietki znika tam wizualnie wyłącznie
  w zakresie szerokości nagłówka (zapytanie o kontener), więc nie może dostać klasy bezwarunkowej.
- **Atrybut `hidden`**: jedna reguła `[hidden] { display: none }` stoi poza warstwą `aplikacja` w `podstawa.css`, więc wygrywa z `display` komponentu bez `!important`; komponent jej nie powtarza.
- **Fokus klawiatury**: globalne `:focus-visible` w `podstawa.css` daje obrys 2 px w kolorze `--fokus`; reguła komponentu zmienia tylko `outline-offset` albo kolor obramowania.
- **Kolejność kaskady**: gdy dwie klasy z różnych arkuszy stoją na jednym elemencie i ustawiają tę samą właściwość, wygrywa późniejszy arkusz. Zamierzone pary (najwyżej 14) wylicza i pilnuje
  `test_kaskada_klas.py` z listą `kaskada-pary.json`; wygodniej rozstrzygnąć parę regułą o obu klasach (`.dziennik-zadania.blok-polecenia`) albo zmienną (`--obszary-odstep-gorny`).
- **Warstwy ogólne nie znają komponentów**: `uklad.css` opisuje tylko siatki (`uklad-obszaru`, `siatka-szczegolow`, `dwie-kolumny`); panel obszarów przyklejony obok treści opisuje klasa
  `obszary-przyklejone` w `obszary.css`, a pomoc używa tego samego układu `uklad-obszaru`.

## Sprzątanie
Nic nie przyrasta.
