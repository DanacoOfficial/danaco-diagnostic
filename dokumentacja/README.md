# dokumentacja

## Cel
Dokumentacja programu `danaco-diagnostic` w dokumentach tematycznych: obsługa strony, zarządzanie serwerem, kontrakt API, akcje, ustawienia, instalacja i wydania, zaplecze Danaco Config,
asystent, terminal, odwiedziny, poczta, bezpieczeństwo, architektura i rejestr decyzji właściciela. Dokumenty opisują stan bieżący programu; materiał historyczny jest oznaczony
(`dziennik-rozbudowy.md`, `zamkniecie-zaleglosci-2026-10.md`, katalog `danaco-code-cli-config/`). Punkt wejścia z krótkim opisem każdego dokumentu: [README.md](../README.md) w katalogu głównym repozytorium.

## Kto korzysta
Właściciel (obsługa i decyzje), kolejni agenci pracujący nad programem (kontrakt, architektura, zasady) i testy zgodności `app/testy/dokumentacja/` (odsyłacze, tabele z kontraktu, wykazy README).
Tabele tras, kodów błędów, akcji, podpoleceń, pól ustawień, jednostek systemd i narzędzi w dokumentach powstają z plików kontraktu: `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `obsluga-strony.md` | obsługa strony ekran po ekranie: logowanie, pulpit, naprawy i ryzyko, historia napraw, sesje Claude, usługi, zlecenia, wydania, koszty, konta modelu, dostępy, słowniczek nazw | administrator | tak |
| `zarzadzanie-serwerem.md` | zarządzanie serwerem: konta, zapora i Fail2ban, dzienniki, kontenery, maszyny wirtualne, witryny Caddy, procesy, dyski, uwierzytelnienia | administrator | tak |
| `poczta.md` | zakładka „Poczta”: serwer pocztowy Stalwart, konta, domeny, skrzynki, przekazywanie w Cloudflare | administrator | tak |
| `odwiedziny.md` | statystyki odwiedzin: zbieranie z dzienników Caddy, klasyfikacja ruchu, źródła, baza | administrator | tak |
| `kontrole-i-powiadomienia.md` | kontrole aplikacji (`data/kontrole/`), alarmy, powiadomienia push i pomiar czasu na stronie witryn | administrator | tak |
| `terminal.md` | terminal w przeglądarce: transport, uruchamianie, limity, dziennik, samouczek | administrator | tak |
| `asystent.md` | asystent AI: pytanie, konto i uprawnienia, Code CLI z miejsca asystenta, mowa, załączniki, zerwane połączenie | administrator | tak |
| `danaco-config.md` | zaplecze zakładki Danaco Config: miejsca Code CLI, uruchomienia, zgodność, wersje, zapis konfiguracji, wdrożenie na inny serwer Danaco | administrator | tak |
| `code-cli-panel-kontrakt.md` | umowa między modułami pozycji Code CLI w zakładce Danaco Config: katalog opcji, pliki miejsca, nazewnictwo | administrator | tak |
| `ekran-dostepy.md` | ekran „Dostępy”: pola wyboru, model `dostepy.json`, klucze wynikające z modelu, skutki w danaco-config, zapis i wdrożenie, sprawy do decyzji | administrator | tak |
| `kontrakt-api.md` | kontrakt zewnętrzny: usługa i pliki, stan serwera, wykaz tras HTTP, kody błędów, podpolecenia programu, repozytorium konfiguracji | administrator | tak |
| `akcje.md` | wykaz 85 akcji według domen, przepływ wykonania, reguły najważniejszych akcji, hasło i logowanie, pliki i kosz, kopie, aktualizacje, alarmy | administrator | tak |
| `ustawienia.md` | pola pliku `ustawienia.json`: sekcje, pola wycofane, znaczenie pól | administrator | tak |
| `instalacja-i-wydania.md` | wydania i instalator, samokontrola, zależności opcjonalne, jednostki systemd, nadzór watchdog, narzędzia | administrator | tak |
| `bezpieczenstwo.md` | zasady bezpieczeństwa, nagłówki odpowiedzi, znane ryzyka i warianty naprawy | administrator | tak |
| `rozwiazywanie-problemow.md` | objawy i pierwsze kroki diagnozy | administrator | tak |
| `architektura.md` | warstwy i zależności, domeny, zasady kodu, język i nazwy, instrukcje „jak dodać domenę, trasę, akcję, podpolecenie, komponent, pole ustawień” | administrator | tak |
| `decyzje-wlasciciela.md` | rejestr decyzji właściciela i decyzji przyjętych domyślnie (D-01…D-61, D-101…) z datą, skutkiem i miejscem w kodzie | administrator | tak |
| `zaleglosci.md` | zadłużenie po naprawie z 18.10.2026 i zestawienie zaległości z 14.10.2026 (dawny `docs/zaleglosci.md`; w archiwum `docs/` nie zostaje odsyłacz) | administrator | tak |
| `zamkniecie-zaleglosci-2026-10.md` | materiał historyczny: diagnozy i dowody zamknięcia zaległości Z01–Z43 (pamięć usługi, pomiar `/_o.js`, push na telefon, poczta wysyłkowa, instrukcje) | administrator | tak |
| `dziennik-rozbudowy.md` | materiał historyczny, zamrożony: plan, stan i dziennik rozbudowy z 06.10–12.10.2026 (dawny `rozbudowa.md`) | administrator | tak |
| `danaco-code-cli-config/` | materiał historyczny i dane Code CLI: podział pracy na dwa serwery, pakiety, źródła wykazu, raporty audytu z 11.10.2026 (opis w `danaco-code-cli-config/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Dawne raporty budowy, weryfikacji i zrzuty ekranu usunięto z katalogu 07.10.2026 (są w historii gita). Dokument historyczny przenosi się poleceniem `git mv`,
a nie kasuje; nowy dokument tematyczny dostaje wiersz w tym wykazie i w mapie dokumentów w [README.md](../README.md) w katalogu głównym.
