<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# pamiec

## Cel
Obszar „Pamięć”: wykorzystanie pamięci i wymiany, procesy zajmujące pamięć.

## Kto korzysta
- Moduły importujące: `components/dashboard/dashboard.js`, `components/area-page/area-page.js`, `components/server-page/server-page.js`, `components/details/details.js`, `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ocenaPamieci`, `ocenaSwapu`, `grupyPamieci`, `ocenaObszaruPamiec`, `PODWIDOKI_PAMIECI_NAZWY`, `trescPamiec`.
- Punkty styku: klasy z przedrostkiem `pamiec-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `memory.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `memory.js` | moduł ES komponentu | administrator | tak |
| `memory-view.js` | widok page „Pamięć” (pakiet „obszary”): grupy, największe procesy, swap | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
