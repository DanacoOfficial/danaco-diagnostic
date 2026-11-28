<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# miernik

## Cel
Miernik poziomu z progami: pasek wypełnienia w kolorze stanu.

## Kto korzysta
- Moduły importujące: `components/disks/disks.js`, `components/visits/visits.js`, `components/memory/memory.js`, `components/dashboard/dashboard.js`.
- Publiczny interfejs (eksporty): `miernik`, `poziomMiernika`.
- Punkty styku: klasy z przedrostkiem `miernik-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `gauge.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `gauge.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
