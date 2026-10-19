# config-publikacja

## Cel
Podkarta „Wysyłanie na inny serwer” karty „Instrukcje i polityka”: stan wysyłania zmian konfiguracji do GitHuba i na inny serwer Danaco oraz powody blokady. Zakres: czy publikacja jest włączona w ustawieniach usługi, czy skonfigurowano poświadczenia do wysyłania, ile zatwierdzeń kopia konfiguracji ma przed GitHubem i za nim oraz czy czekają niewysłane zatwierdzenia spoza panelu. Powody blokady są zapisane zwykłym językiem, bez poleceń do terminala. Na serwerze zapisu jest przycisk wysłania zmian (okno potwierdzenia z jednym przyciskiem, bez wpisywania potwierdzeń).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescPublikacji()`
<!-- koniec -->
- Dane: `GET /api/danaco-config/publikacja` (stan obu serwerów), akcja `opublikuj-konfiguracje` (`kontekstPublikacji`).
- Punkty styku: klasy z przedrostkiem `config-publikacja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-publikacja.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-publikacja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
