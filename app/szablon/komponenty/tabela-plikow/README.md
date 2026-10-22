# tabela-plikow

## Cel
Tabela plików i wpisów z kolumnami nazwy, daty, uprawnień, liczby i działań.

## Kto korzysta
- Komponent bez własnego modułu JavaScript. Tabele własne (uprawnienia, restore points, kosz, eksplorator) przeszły na `data-table`; z klas `tabela-plikow-*` korzystają jeszcze komórki nazw w `eksplorator/eksplorator-widok.js` i `kosz/trash-view.js` (`tabela-plikow-nazwa`, `-cel-dowiazania`, `-krytyczny`) oraz tabele `backup-restore` (część D-4). Katalog do usunięcia (`git rm`) po zamianie tych odwołań, linku w `index.html` i selektorów `.tabela-plikow-nazwa` w testach `scenariusze.cjs` i `e2e/scenariusz.cjs`.
- Punkty styku: klasy z przedrostkiem `tabela-plikow-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tabela-plikow.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
