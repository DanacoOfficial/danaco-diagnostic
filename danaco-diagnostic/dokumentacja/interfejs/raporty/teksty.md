# Raport: redaktor tekstów — danaco-diagnostic

## Wynik

- Gałąź `danaco-diagnostic-interfejs-teksty` w worktree `/danaco/cache/konta/admin/tmp/danaco-diagnostic-interfejs/teksty`,
  commit `4fb11e8` („danaco-diagnostic: teksty alarmow, uslug, procesow i napraw prostym jezykiem”), od `main` (`5a35fca`).
- Specyfikacja tekstów strony: `/danaco/projekty/danaco-serwer-config/danaco-diagnostic/dokumentacja/interfejs/teksty-strony.md`
  (zasady tonu, słownik pojęć, zależności strony od brzmienia tekstów z Pythona, 173 pozycje zmian w `index.html`
  z numerem wiersza, propozycje tekstów dla nowych widoków). `index.html` nie był zmieniany.

## Zmiany w Pythonie (tylko teksty i ich składanie; logika bez zmian)

Około 93 komunikatów w 9 modułach:

| Moduł | Co zmieniono |
|---|---|
| `uslugi.py` | `OPISY_WYNIKU` jako opisy przyczyn (8), nowa stała `OPIS_WYNIKU_NIEZNANEGO`; uwagi usług (5): „Przyczyna: … Sprawdź jej dziennik albo uruchom ją ponownie.” |
| `alarmy.py` | alarmy dysków, limitu plików, pamięci RAM, pamięci zapasowej, zamknięć z braku pamięci, oczekiwania programów, obciążenia, usług, kontenerów, procesów, połączeń sieciowych, monitoringu, kosza i powiadomień z dziennika |
| `procesy.py` | powody (pozostawione, bezczynne po próbach, wstrzymane, czekające na dysk), blokady (zombie, stan D), skutki zakończenia, uwagi grup pamięci |
| `akcje.py` | okna i wyniki napraw: „Uruchomić ponownie…” zamiast „Zrestartować…”, etykieta stanu „zatrzymana z błędem”, powody ryzyka, szczegół „Należy do” zamiast „Grupa” |
| `maszyny.py` | powody podejrzenia zawieszenia bez słowa „strażnik”, maszyna bez sesji, odmowa usługi maszyn |
| `uwierzytelnianie.py` | wygasłe potwierdzenie, polecenie zbyt stare (z liczbą sekund), nadawca z nazwy serwera, powtórzone polecenie |
| `stan.py`, `sasiedzi.py`, `siec.py` | brak łączności z drugim serwerem, odczyt tunelu danaco-vrack |

Podciągi, po których strona rozpoznaje etykiety blokad („wątek jądra”, „pierwszy proces systemu”, „usługa
diagnostyki”, „sesja Claude”, „chronionej usługi”, „(stan D)”), prefiks „Brak połączenia z serwerem X” (składanie
alarmu o drugim serwerze) i podział skutku na pauzie „ — ” zachowano.

### Przykłady przed i po

| Przed | Po |
|---|---|
| Usługa danaco-a.service jest w stanie awarii. Usługa zakończyła się kodem błędu; od tego czasu nie działa. | Usługa danaco-a.service zatrzymała się z błędem. Przyczyna: program usługi zakończył pracę z błędem (kod wyjścia różny od 0). Od tego czasu usługa nie działa — sprawdź jej dziennik albo uruchom ją ponownie. |
| Usługa danaco-a.service zgłosiła awarię: przekroczyła limit czasu. | W ostatniej dobie usługa danaco-a.service przestała działać. Przyczyna: uruchomienie albo zatrzymanie trwało dłużej, niż pozwala limit czasu. |
| Usługa X ciągle się restartuje. | Usługa X raz po raz uruchamia się ponownie, bo kolejne starty kończą się błędem. Sprawdź jej dziennik. |
| Proces zombie setup.sh (PID 544240) istnieje od 3 dni 12 h; jego rodzic to minio. | Proces setup.sh (PID 544240) zakończył pracę, ale od 3 dni 12 h pozostaje na liście procesów (zombie), bo program nadrzędny minio nie odebrał informacji o jego końcu. Nie zajmuje pamięci; zniknie po zakończeniu programu nadrzędnego. |
| Osierocony proces node (PID 7) zajmuje 2,0 GiB i nic już na niego nie czeka. | Proces node (PID 7) został po zakończonej sesji albo usuniętym katalogu i nadal zajmuje 2,0 GiB. Nikt na niego nie czeka — można go zakończyć. |
| Na dysku / kończą się inody (zajęte 91%) — nie da się tworzyć nowych plików. | Na dysku / kończy się limit liczby plików (wykorzystano 91% i-węzłów). Po jego wyczerpaniu nie da się utworzyć nowego pliku, nawet przy wolnym miejscu — usuń zbędne drobne pliki, np. pamięci podręczne. |
| System intensywnie wymienia strony ze swapem (5500 stron na sekundę) — to oznacza zbyt mało pamięci. | Brakuje pamięci RAM: system bez przerwy przenosi dane między pamięcią a dyskiem (5500 stron na sekundę), przez co serwer zwalnia. Sprawdź, który program zajmuje najwięcej pamięci, i zakończ zbędne procesy. |
| Od rozruchu jądro zabiło 4 procesy z braku pamięci. | Od uruchomienia serwera system musiał zamknąć 4 procesy z powodu braku pamięci RAM. |
| Kontener k2 działa, ale jego kontrola zdrowia kończy się błędem. | Kontener k2 działa, ale nie przechodzi własnej kontroli działania: program w środku nie odpowiada tak, jak powinien. |
| Proces działa w kontenerze nexus-clamav-1; aplikacja w środku może przestać działać poprawnie. | Proces działa w kontenerze nexus-clamav-1 — program w środku może przestać działać poprawnie. |
| Sesja jest bezczynna od 1 h 23 min, a strażnik powinien ją zamknąć po 30 min. | Nikt nie korzysta z maszyny od 1 h 23 min, a sesja powinna zostać zamknięta automatycznie po 30 min bezczynności. Automatyczne zamykanie mogło nie zadziałać. |
| Zrestartować usługę danaco-x.service na serwerze danaco-nexus? | Uruchomić ponownie usługę danaco-x.service na serwerze danaco-nexus? |

## Testy

- Zmienione testy (zamierzona zmiana brzmienia, nie logiki): `test_alarmy.py` (dysk, pamięć zapasowa i zamknięcia,
  przenoszenie danych, usługi, monitoring, kosz, dwa testy powiadomień), `test_uslugi.py` (uwagi usług),
  `test_akcje.py` (etykieta „Należy do”, pytanie i wynik ponownego uruchomienia, błąd startu, odpowiedź próbna drugiego
  serwera), `test_maszyny.py` (powody podejrzenia), `test_procesy.py` (skutek procesu w kontenerze, powód bezczynnego),
  `test_trend_i_stanu.py` (powód braku łączności). Stan próbny strony `app/testy/stan_probny.py` przepisany na nowe
  brzmienie, żeby test przeglądarkowy pokazywał teksty takie jak na produkcji.
- `python3 -m unittest discover -s app/testy -t app`: 276 testów, OK (2 pominięte: przeglądarkowy bez zmiennej
  włączającej oraz `test_wireguard` wymagający roota).
- `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py`: OK (scenariusze Playwright na obecnym `index.html`
  ze zmienionym stanem próbnym).
- Po testach nie zostały procesy prób (sprawdzone `ps`).

## Rejestr decyzji

1. Nowa stała `OPIS_WYNIKU_NIEZNANEGO` w `uslugi.py` zamiast powielonego tekstu domyślnego w `uslugi.py` i `alarmy.py`.
   Odwracalne.
2. „restart” zastąpiono „ponownym uruchomieniem” w pytaniach, wynikach i błędach napraw — zgodnie z istniejącym
   przyciskiem „Uruchom ponownie”. Słowo „restart” dopuszczono w nagłówku kolumny. Odwracalne.
3. Nazwy techniczne (zombie, stan D, stan T, swap, kod wyjścia, watchdog, i-węzły) zostały tylko w nawiasach.
4. Treści dla administratora (polecenie `sprawdz` w `sprawdzenie.py`, dziennik systemowy, komunikaty walidacji API
   w `serwer.py`, `README.md`) bez zmian — nie są pokazywane na stronie albo są przeznaczone dla administratora.
   Żadnej decyzji nieodwracalnej nie podjęto.

## Obserwacje poza zakresem (dla wykonawcy strony i głównej sesji)

1. Pomoc strony (w. 3202) pokazuje dla „Zatrzymaj maszynę” ryzyko „wysokie”, a usługa i strona oceniają je jako
   średnie (niskie dla zawieszonej maszyny) — w specyfikacji poprawione.
2. Pomoc mówi tylko o blokadzie 5 prób z adresu na 15 minut; usługa blokuje też wszystkie naprawy na godzinę po
   10 błędach w ciągu godziny — w specyfikacji dopisane.
3. `tabelaZLimitem` (w. 1556) pisze „Widzisz wszystkie 22 pozycji” — zła forma liczebnika; podsumowanie pamięci
   (w. 1984) daje „2 grupy wyglądają na niepotrzebnie zajmującą pamięć”. Oba poprawione w specyfikacji.
4. Rozpoznawanie rodzaju blokady procesu po podciągach tekstu jest kruche; trwalsze byłoby pole `rodzaj_blokady`
   w API (zmiana kontraktu — do decyzji głównej sesji).
5. Scenariusz przeglądarkowy szuka przycisku po tekście „Zakończ rodzica” (`scenariusze.cjs`, w. 209); po zmianie
   na „Zakończ nadrzędny” wykonawca musi zmienić także ten scenariusz.
6. Docstring modułu `alarmy.py` i nazwy kluczy (`awaria`, `sieroty`, `zombie`) zostały — to identyfikatory kontraktu,
   nie teksty dla użytkownika.

## Rekomendowany następny krok

Wykonawca przebudowujący `index.html` scala gałąź `danaco-diagnostic-interfejs-teksty` (zmienia tylko Pythona i testy,
więc nie koliduje ze zmianami szablonu) i wprowadza teksty strony według `teksty-strony.md`, rozdz. 4,
z uwzględnieniem zależności z rozdz. 3.
