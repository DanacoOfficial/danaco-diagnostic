# symbole-ikon

## Cel
Zestaw symboli ikon SVG wstawianych odwołaniem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript ani arkusza: `<svg class="symbole">` z definicjami `<symbol id="i-…">` wstawiany do kontenera `data-komponent` w `index.html`; ikony wstawia `ikona(nazwa)` z `wspolne/drzewo-dom.js` odwołaniem `<use href="#i-nazwa">`.
- Punkty styku: klasa `symbole` (ukrycie zestawu) leży w `style/podstawa.css`; komponent nie ma własnych klas z przedrostkiem.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `symbole-ikon.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
