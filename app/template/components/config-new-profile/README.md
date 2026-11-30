<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-nowe-miejsce

## Cel
Okno „Nowe miejsce” w zakładce Danaco Config: założenie miejsca Code CLI z szablonu z katalogu `danaco-code-cli-config/szablony`. Właściciel wybiera szablon, podaje projekt,
nazwę miejsca, konto, serwery, sposób uruchomienia, wersję, terytorium i pamięć; usługa buduje osiem plików miejsca (plus politykę i agentów szablonu), własny plik podstawy instrukcji
oraz README katalogów, składa kandydata na próbę i zapisuje całość jednym zatwierdzeniem. Cofania ani usuwania założonego miejsca okno nie oferuje.

Szablon w układzie kont daje dwa warianty (pole `wariant`): „podprofil istniejącego konta” (`danaco-users-config/<konto>/<miejsce>/`, domyślny) albo „nowe konto”
(`danaco-users-config/<konto>/` z własnym `account.json`, bez rodzica; `profile` pozostaje identyfikatorem `projekt/miejsce`). Przełącznik `sudo` zapisuje `full` (włączony) albo
`none` (wyłączony, domyślnie); bez pola w żądaniu zostaje wartość z szablonu, a gdy jej brak — `none`.

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescNowegoMiejsca(raport)`.
- Dane: `GET /api/danaco-config/szablony`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `nowe-miejsce`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-nowe-miejsce-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-new-profile.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-new-profile.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
