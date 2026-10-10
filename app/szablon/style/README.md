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

## Sprzątanie
Nic nie przyrasta.
