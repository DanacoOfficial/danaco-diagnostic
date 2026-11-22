<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# dokumentacja — stan rozbudowy danaco-diagnostic

## Cel
Plan, stan i dziennik rozbudowy programu (`rozbudowa.md`): z niego następna sesja wie, co jest zrobione i od czego
zacząć. Opis działania programu jest w `README.md` w katalogu głównym repozytorium.

## Kto korzysta
Właściciel i kolejni agenci pracujący nad danaco-diagnostic.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `rozbudowa.md` | plan i stan rozbudowy, dziennik zmian, punkt wznowienia przerwanej sesji | agent sesji | tak |
| `zamkniecie-zaleglosci-2026-10.md` | diagnozy i dowody zamknięcia zaległości Z01–Z43 fazy F-B1 (pamięć usługi, pomiar `/_o.js`, push na telefon, poczta wysyłkowa, instrukcje) | agent sesji | tak |
| `danaco-code-cli-config/` | pełna konfiguracja Code CLI: podział pracy na dwa serwery, pakiety, źródła wykazu | admin | tak |
| `code-cli-panel-kontrakt.md` | kontrakt gałęzi `funkcja-silnik-panel`: pozycje Code CLI w zakładce Danaco Config (katalog `opcje/code-cli.json`, 8 plików miejsca, podział pracy agentów) | admin (sesja e12d41a6) | tak |
| `ekran-dostepy.md` | projekt ekranu „Dostępy” (gałąź `funkcja-konfiguracja-dostepow`): pola wyboru, model `access.json`, klucze wynikające z modelu, skutki w danaco-config, zapis i wdrożenie, sprawy do decyzji | agent sesji (16.10.2026) | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Dawne raporty budowy, weryfikacji i zrzuty ekranu usunięto 07.10.2026
(raporty są w historii gita).
