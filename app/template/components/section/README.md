<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# section

## Cel
Sekcja strony: tytuł, podtytuł, akcje po prawej, zwijanie (tytuł jest przyciskiem z `aria-expanded`), własny zasób (`Resource` → stany z klocka `resource-state`) i własny wskaźnik świeżości z ⟳.
Zastępuje `blok` i ręcznie pisane nagłówki `k-h2` / `k-tytul-karty`; stary `blok` współistnieje do przebudowy widoków na klocki.

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Sekcja”).
- Publiczny interfejs (eksporty): `section(options, ...treść)`; opcje: `key` (wymagany), `title`, `subtitle`, `level` (`h2` / `h3`), `actions`, `collapsible`, `collapsed`, `open` + `onToggle` (rozwinięcie sterowane z zewnątrz, np. z adresu), `resource`, `render`, `resourceOptions`, `freshness`, `refresh`, `reference`.
- Wskaźnik świeżości: „odczyt sprzed N s” i ⟳ są w nagłówku strony. Sekcja z `resource` i `reference` (zasób albo opis świeżości, z którego pochodzi wskaźnik strony, albo `"page"` — odczyt stanu serwerów) pokazuje własny wskaźnik i ⟳ tylko wtedy, gdy jej odczyt różni się od odczytu strony o więcej niż 60 s albo się nie udał; treść i stany zasobu rysuje `resourceView` bez zmian. Bez `reference` sekcja zachowuje się jak dotąd (własny wskaźnik zawsze). Reguła bez DOM: `showOwnFreshness`, `referenceTime` w `common/freshness-model.js`; zgodna z `printerSection`: `printerSection({ resource, reference, … })` ↔ `section({ resource, reference, … })`.
- Zależności: `resource-state`, `freshness` (parametry `key` i `action` wskaźnika), `common/resource-model.js`.
- Punkty styku: klasy z przedrostkiem `section-` należą wyłącznie do tego komponentu; selektory testów: `data-section`, `data-zwinieta`, `data-akcja` (`section-toggle`, `section-refresh`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `section.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `section.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
