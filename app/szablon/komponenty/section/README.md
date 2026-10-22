# section

## Cel
Sekcja strony (etap B4): tytuł, podtytuł, akcje po prawej, zwijanie (tytuł jest przyciskiem z `aria-expanded`), własny zasób (`Resource` → stany z klocka `resource-state`) i własny wskaźnik świeżości z ⟳.
Zastępuje `blok` i ręcznie pisane nagłówki `k-h2` / `k-tytul-karty`; stary `blok` współistnieje do przebudowy widoków (etap C).

## Kto korzysta
- Widok przykładowy `komponenty/view-examples` (karta „Sekcja”).
- Publiczny interfejs (eksporty): `section(options, ...treść)`; opcje: `key` (wymagany), `title`, `subtitle`, `level` (`h2` / `h3`), `actions`, `collapsible`, `collapsed`, `open` + `onToggle` (rozwinięcie sterowane z zewnątrz, np. z adresu), `resource`, `render`, `resourceOptions`, `freshness`, `refresh`.
- Zależności: `resource-state`, `freshness` (parametry `key` i `action` wskaźnika), `wspolne/resource-model.js`.
- Punkty styku: klasy z przedrostkiem `section-` należą wyłącznie do tego komponentu; selektory testów: `data-section`, `data-zwinieta`, `data-akcja` (`section-toggle`, `section-refresh`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `section.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `section.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
