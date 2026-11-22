<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# pomoc

## Cel
Widok pomocy: rozdziały jako karty strony (`page-tabs`: Wszystkie, Jak czytać tę stronę, Kolory i znaczki, Naprawy i ryzyko, Słowniczek, Klawiatura), każdy rozdział to `section`; kolory, słowniczek, stany odczytu i skróty to `fact-list`, naprawy to `data-table` (czynność, ryzyko, co robi, cofnięcie; sortowanie w adresie).
Opis skrótów powstaje z rejestru tras (dziesięć zakładek nawigacji): `g` + cyfra 1–9 albo 0 to zakładki, `g` + litera to jedna z 18 najczęstszych stron. Etykiety stanów odczytu to „bieżący odczyt” i „brak połączenia”.
Pomoc zostaje w programie głównym (nie w pakiecie na żądanie), bo ma działać także bez połączenia z usługą.

## Kto korzysta
- Moduły importujące: `common/views.js`.
- Publiczny interfejs (eksporty): `widokPomoc`, `helpShortcutTopics`, `helpShortcutPages`.
- Punkty styku: klasy z przedrostkiem `pomoc-` i `help-` należą wyłącznie do tego komponentu. Selektory testów: `data-widok="help"`, `data-karta`, `data-section="pomoc-<rozdział>"`, `data-table="pomoc-naprawy"`, `data-fact` (`topic-<cyfra>`, `page-<litera>`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `help.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `help.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
