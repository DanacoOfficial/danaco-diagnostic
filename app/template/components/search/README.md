<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# szukaj

## Cel
Wyszukiwanie i paleta poleceń: lupa w nagłówku, skrót „/” i Ctrl+K (Cmd+K) otwierają okno z polem. Indeks powstaje w przeglądarce z danych już załadowanych (strony stałe, serwery × obszary,
karty Danaco Config, miejsca z raportu Config) oraz poleceń: odświeżenie stanu, test połączeń, naprawa połączeń, synchronizacja konfiguracji, test tokenów GitHub (dla każdego serwera)
i okno skrótów. Wynik to adres trasy albo polecenie; polecenia zmieniające serwer otwierają zwykłe okno skutków akcji (przygotuj → potwierdź → wykonaj). Trafia wpis zawierający
wszystkie wpisane słowa (bez rozróżniania wielkości liter i polskich znaków). Skróty: „?” — okno skrótów (`#okno-skrotow`, lista z rejestru tras), „g” i cyfra 1–9, 0 — zakładki (Pulpit 1, Serwery 2,
Utrzymanie 3, Pliki 4, Witryny 5, Statystyka 6, Biuro 7, Agenci 8, Konfiguracja 9, Ustawienia 0), „g” i litera — najczęstsze strony (p Pulpit, o Poczta, b Drukarka, z Zlecenia, w Wydania, h Pomoc, f Profil;
strony bieżącego serwera: a Alarmy, u Usługi, r Procesy, d Dyski, l Eksplorator, t Terminal, n Naprawy); pozostałe strony — paleta i okno „?”.

## Kto korzysta
- Moduły importujące: `components/header/header.js` (`przygotujSzukanie`).
- Publiczny interfejs (eksporty): `przygotujSzukanie`, `otworzSzukanie`, `otworzSkroty`, `indeksSzukania`, `szukaj`.
- Punkty styku: kontenery `<dialog data-komponent="search" id="okno-szukaj">` i `<dialog id="okno-skrotow">` w `index.html`, przycisk `#przycisk-szukaj` w `header.html`; klasy z przedrostkiem `szukaj-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `search.css` | arkusz stylów komponentu | administrator | tak |
| `search.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
