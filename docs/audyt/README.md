# /danaco-server/danaco-projects/danaco-diagnostic/docs/audyt — pliki audytu orkiestracji

## Cel
Pliki audytu, planu naprawczego i postępu agentów orkiestracji napraw danaco-diagnostic z 11.10.2026 (kopie końcowe; robocze wersje leżą w drzewach gałęzi, w `docs/audyt/`).

## Kto korzysta
Weryfikator (etapy B1 i C), wykonawca etapu B2, koordynator (raport końcowy), właściciel.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | E5 | tak |
| `e1.md` | audyt E1: alarmy, zasoby, procesy, sesje, usługi, zadania, kontenery, maszyny, kopie, aktualizacje | E1 | tak |
| `e2.md` | audyt E2: eksplorator, edytor, kosz, uprawnienia, terminal, dostęp, konta, zapora, logowanie, poczta | E2 | tak |
| `e3.md` | audyt E3: Caddy, strony, odwiedziny, asystent, repozytorium konfiguracji | E3 | tak |
| `e4.md` | audyt E4: rdzeń, akcje, szkielet interfejsu, Danaco Config, narzędzie wydań | E4 | tak |
| `e5.md` | integracja E5: scalenia, decyzje, zmiany plików wspólnych, sprawdzenie całości na obu serwerach, pomiar strony | E5 | tak |
| `e6-c2.md` | domknięcie wstrzymań (etap C2): N-02, N-05, N-08, wdrożenie w repozytorium konfiguracji, pomiar strony | E6 | tak |
| `e6.md` | debugowanie przez czytanie (B2): ustalenia, poprawki, wynik jedynego przebiegu testów, wstrzymania | E6 | tak |

## Sprzątanie
Pliki mają wartość dowodową do zamknięcia wydania; po wydaniu można je przenieść do kosza po decyzji właściciela.
