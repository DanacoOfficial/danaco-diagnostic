# narzedzia/dokumentacja

## Cel
Narzędzia do dokumentacji repozytorium (nieinstalowane na serwerach, nieużywane przez program): podział dawnego `README.md` korzenia
na dokumenty tematyczne w `dokumentacja/` (projekt architektury, rozdz. E.2), kontrola, że podział nie zgubił treści, oraz tabele w dokumentach
generowane z plików kontraktu `app/testy/kontraktowe/kontrakt/*.json` (trasy, kody błędów, podpolecenia, akcje, pola ustawień, jednostki, narzędzia).

## Kto korzysta
Testy `app/testy/dokumentacja/` (ładują skrypty po ścieżce pliku) i agent, który sprawdza albo powtarza podział. Skrypty uruchamia się
z korzenia repozytorium systemowym `/usr/bin/python3`, bez zależności spoza biblioteki standardowej.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis i mapa „nagłówek dawnego README → dokument” (tabela niżej, czytana przez `podziel_readme.py`) | administrator | tak |
| `tabela_tras.py` | wstawia tabele z plików kontraktu między znaczniki `<!-- generowane: NAZWA -->` … `<!-- koniec -->` w `kontrakt-api.md` (trasy, kody błędów, podpolecenia), `akcje.md`, `ustawienia.md` i `instalacja-i-wydania.md` (jednostki, narzędzia); `--sprawdz` porównuje dokumenty z wynikiem generatora (kod 1 przy różnicy), `--zapisz` je odświeża, `--wypisz NAZWA` pokazuje jeden blok | administrator | tak |
| `opisy-kontraktu.json` | zdania dla czytelnika, których kontrakt nie zawiera: tytuł i opis każdej grupy tras, domena i opis każdej akcji, opisy podpoleceń narzędzia wydań i opcji instalatora; każda pozycja kontraktu musi mieć opis, a opis bez pozycji w kontrakcie jest błędem | administrator | tak |
| `podziel_readme.py` | dzieli README po nagłówkach według mapy; `--skrot` liczy skrót treści pliku, `--sprawdz` porównuje podział dawnego README z gita ze skrótem zapisanym w `app/testy/dokumentacja/readme-przed-podzialem.sha256`, `--wykonaj` zapisuje dokumenty, `--roznice` wypisuje wiersze dawnego README bez odpowiednika w dzisiejszych dokumentach | administrator | tak |

## Mapa nagłówków dawnego README
Dawne README (zatwierdzenie `391ca31`) miało 39 nagłówków. Każdy ma jeden wiersz: ścieżka nagłówka (tytuły nadrzędnych nagłówków od drugiego
poziomu, rozdzielone znakiem „›”), dokument docelowy i poziom nagłówka w dokumencie. Pierwszy nagłówek dokumentu jest jego tytułem (poziom 1).
Skrót treści (suma wierszy bez nagłówków i pustych, po zwinięciu białych znaków) nie zależy od kolejności ani od poziomów nagłówków.

<!-- mapa-naglowkow: poczatek -->
| Nagłówek dawnego README | Dokument | Poziom |
|---|---|---|
| danaco-diagnostic — diagnostyka serwerów Danaco | README.md | 1 |
| Cel | README.md | 2 |
| Kto korzysta | README.md | 2 |
| Wykaz | README.md | 2 |
| Sprzątanie | README.md | 2 |
| Obsługa strony | dokumentacja/obsluga-strony.md | 1 |
| Obsługa strony › Co widać na stronie | dokumentacja/obsluga-strony.md | 2 |
| Obsługa strony › Naprawy: ryzyko i cofnięcie | dokumentacja/obsluga-strony.md | 2 |
| Obsługa strony › Historia napraw (obszar „Naprawy”, Pulpit) | dokumentacja/obsluga-strony.md | 2 |
| Obsługa strony › Sesje Claude (obszar „Sesje Claude”) | dokumentacja/obsluga-strony.md | 2 |
| Obsługa strony › Opis usług i porządek procesów (powiązanie z sesjami) | dokumentacja/obsluga-strony.md | 2 |
| Obsługa strony › Zarządzanie usługami | dokumentacja/obsluga-strony.md | 2 |
| Obsługa strony › Zarządzanie serwerem | dokumentacja/zarzadzanie-serwerem.md | 1 |
| Obsługa strony › Zarządzanie serwerem › Konta | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Zapora | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Dzienniki | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Kontenery | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Maszyny wirtualne | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Witryny | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Procesy: pełna lista na żądanie | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Obsługa strony › Zarządzanie serwerem › Dyski | dokumentacja/zarzadzanie-serwerem.md | 2 |
| Kontrole aplikacji i powiadomienia push | dokumentacja/kontrole-i-powiadomienia.md | 1 |
| Poczta | dokumentacja/poczta.md | 1 |
| Pomiar czasu na stronie witryn | dokumentacja/kontrole-i-powiadomienia.md | 2 |
| Instalacja i aktualizacja | dokumentacja/instalacja-i-wydania.md | 1 |
| Stan i API | dokumentacja/kontrakt-api.md | 1 |
| Stan i API › Usługa i pliki | dokumentacja/kontrakt-api.md | 2 |
| Stan i API › Ustawienia (`ustawienia.json`) | dokumentacja/ustawienia.md | 1 |
| Stan i API › Stan serwera | dokumentacja/kontrakt-api.md | 2 |
| Stan i API › API HTTP | dokumentacja/kontrakt-api.md | 2 |
| Stan i API › Akcje (zamknięta lista) | dokumentacja/akcje.md | 1 |
| Stan i API › Odwiedziny | dokumentacja/odwiedziny.md | 1 |
| Stan i API › Repozytorium konfiguracji (`/<serwer>/danaco-config`) | dokumentacja/kontrakt-api.md | 2 |
| Stan i API › Kody błędów | dokumentacja/kontrakt-api.md | 2 |
| Danaco Config (zaplecze zakładki) | dokumentacja/danaco-config.md | 1 |
| Asystent AI | dokumentacja/asystent.md | 1 |
| Terminal w przeglądarce | dokumentacja/terminal.md | 1 |
| Bezpieczeństwo i ryzyka | dokumentacja/bezpieczenstwo.md | 1 |
| Rozwiązywanie problemów | dokumentacja/rozwiazywanie-problemow.md | 1 |
<!-- mapa-naglowkow: koniec -->

Nagłówki dawnego README, które zostały w `README.md`, to Cel, Kto korzysta, Wykaz i Sprzątanie; reszta treści przeszła do 14 dokumentów
w `dokumentacja/`. Dokumenty, które nie powstały z dawnego README (`decyzje-wlasciciela.md`, `architektura.md`, `dziennik-rozbudowy.md`,
`zaleglosci.md`), nie mają wierszy w mapie.

## Sprzątanie
Nic nie jest tworzone poza dokumentami z podziału zapisywanymi świadomie opcją `--wykonaj` (istniejących dokumentów skrypt nie nadpisuje).
