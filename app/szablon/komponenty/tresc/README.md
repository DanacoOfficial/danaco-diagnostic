# tresc

## Cel
Obszar treści strony, w którym rysowany jest widok.

## Kto korzysta
- Komponent bez własnego modułu JavaScript ani arkusza: kontener `<div id="widok">` (z `tresc.html`) wewnątrz `<main id="tresc">` w `index.html`; `wspolne/rysowanie-widoku.js` rysuje w nim i uzgadnia każdy widok.
- Punkty styku: klasa układu `tresc-strony` leży w `style/uklad.css` (warstwa ogólna), nie w arkuszu komponentu; komponent nie ma własnych klas z przedrostkiem.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tresc.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
