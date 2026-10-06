# dokumentacja/interfejs — nowy interfejs danaco-diagnostic

## Cel
Materiały orkiestracji `wf_fe063899-dac`: projekt i teksty nowej strony diagnostyki w wyglądzie danaco-group.pl, raporty agentów i zrzuty ekranu. Kod jest w `/danaco/projekty/danaco-serwer-config/danaco-diagnostic`.

## Kto korzysta
Właściciel i kolejni agenci pracujący nad stroną danaco-diagnostic.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `projekt-interfejsu.md` | projekt: układ, podstrony, kolory, kroje, zasady tabel | agent projektant | tak |
| `teksty-strony.md` | słownik tekstów strony | agent redaktor | tak |
| `raporty/` | raporty agentów: `teksty.md`, `budowa.md`, `weryfikacja.md` | agenci orkiestracji | tak |
| `zasoby/` | podgląd logo i znaku użytych na stronie (pliki osadzane są w `app/szablon/zasoby/`) | agent projektant | tak |
| `zrzuty/` | zrzuty strony: scenariusze testowe (`<widok>-<szerokość>-<motyw>.png`), weryfikacja (`weryfikacja-*`), prawdziwa strona po wdrożeniu (`wdrozenie-*`) | agenci, agent sesji | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Zrzuty (`zrzuty/`) są poza gitem (`dokumentacja/.gitignore`), zostają tylko na dysku.
