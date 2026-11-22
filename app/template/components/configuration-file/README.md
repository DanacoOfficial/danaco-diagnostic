<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# konfiguracja-plik

## Cel
Jeden plik repozytorium konfiguracji w pięciu kartach w adresie (`?karta=`, `?rewizja=`): **Treść** (bieżąca albo z wybranej rewizji; fakty, ryzyka, miejsce pliku na serwerze), **Różnice** (niezatwierdzone zmiany albo zmiana zatwierdzenia na zielono i czerwono; „Cały plik”), **Historia**, **Wdrożenie** (plan, testy i wdrożenie katalogu pliku) i **Edycja**. Karty rysuje szkielet strony (`fileTabs` daje opis `page-tabs`), a ten komponent treść jednej karty w sekcjach ze stanami `Resource`. Akcje pliku w szkielecie (`fileActions`): „Edytuj” i „Usuń plik…”.

## Kto korzysta
- Moduły importujące: `components/configuration-repository`.
- Publiczny interfejs (eksporty): `panelPliku(t, ctx)`, `fileTabs(t)`, `fileActions(t)`, `fileCard(t)`, `isNewFile(t)`, `FILE_CARDS`.
- Dane: `POST /api/konfiguracja/plik`, `roznica`, `zmiana` i `pliki` przez `common/configuration-data.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-plik-` należą wyłącznie do tego komponentu; karty Historia, Wdrożenie i Edycja rysują `konfiguracja-historia`, `konfiguracja-wdrozenie` i `konfiguracja-edycja`, różnice — `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-file.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-file.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
