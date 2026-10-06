# Teksty strony danaco-diagnostic — specyfikacja dla wykonawcy

Dotyczy pliku `app/szablon/index.html` (stan z gałęzi `main`, commit `5a35fca`; numery wierszy według tego stanu).
Teksty powstające w Pythonie zmieniono już na gałęzi `danaco-diagnostic-interfejs-teksty` (commit `4fb11e8`) —
strona wyświetla je bez zmian, więc tu opisano tylko teksty zapisane w samym `index.html` oraz zależności strony
od brzmienia tekstów z Pythona.

## 1. Zasady tonu

Wzór: strona firmowa danaco-group.pl — rzeczowo, pełnymi zdaniami, bez wykrzykników, bez żargonu marketingowego.
Dla narzędzia diagnostycznego oznacza to:

1. Najpierw co się dzieje i czy to problem, potem co zrobić. Przykład: „Usługa X zatrzymała się z błędem.
   Przyczyna: … Sprawdź jej dziennik albo uruchom ją ponownie.”
2. Nazwa techniczna (PID, kod wyjścia, jednostka systemd, stan D, swap, zombie) tylko jako uzupełnienie — w nawiasie,
   w dymku albo w szczegółach. Nigdy jako jedyne słowo opisu.
3. Jedno pojęcie — jedno słowo w całej stronie (słownik w rozdz. 2). Ta sama rzecz nie może się nazywać raz
   „martwy”, raz „zombie”, raz „zakończony”.
4. Krótkie zdania (do ok. 20 słów). Dymek: 1–3 zdania. Etykieta przycisku: 1–3 słowa, czasownik w trybie
   rozkazującym („Zakończ proces”, „Uruchom ponownie”, „Pokaż kolejne 20”).
5. Podmiotem jest system, usługa albo „diagnostyka” — nie „program” (na tej stronie „program” oznacza też
   monitorowane procesy, więc „program nie zgłosił…” jest dwuznaczne).
6. Bez kalek z angielskiego: nie „wykrzacza się”, „padła”, „zabił”, „restartuje się w pętli”, „pudełko”,
   „strażnik”, „rodzic”, „sierota”.
7. Liczebniki zawsze przez `ilosc()`/`mnoga()` (dziś „Widzisz wszystkie 22 pozycji” jest błędne).
8. Pisownia: „nieskonfigurowany” łącznie, „w ostatnich 10 sekundach”, „ok.” z kropką, cudzysłów „…”,
   pauza „—” ze spacjami.
9. Komunikat błędu mówi, co się stało i co użytkownik może zrobić; nigdy surowy kod (`zle-zadanie`) ani wyjątek.

## 2. Słownik pojęć (dawne → nowe)

| Dawniej | Teraz | Objaśnienie (do dymka lub słowniczka w pomocy) |
|---|---|---|
| awaria (usługi), „Awaria” | zatrzymana z błędem; plakietka „Błąd” | Usługa przestała działać, bo jej program zakończył się błędem. Przyczyna jest w opisie pod nazwą usługi. |
| Awaria (werdykt karty serwera) | Wymaga reakcji | Jest co najmniej jeden alarm krytyczny. |
| w stanie awarii / zgłosiła awarię | zatrzymała się z błędem / przestała działać | — |
| restart, zrestartować (przyciski, pytania, komunikaty) | uruchomić ponownie, ponowne uruchomienie | W nagłówku kolumny dopuszczalne „Restarty” (słowo przyjęte w polszczyźnie), ale czynność zawsze „Uruchom ponownie”. |
| restartuje się w pętli, ciągle się restartuje | raz po raz uruchamia się ponownie; plakietka kontenera „Ciągłe restarty” | Program kończy się błędem, a system lub Docker od razu uruchamia go znowu. |
| zombie, martwy proces | zakończony, nieodebrany proces (zombie); plakietka „Zakończony” | Proces już nie działa i nie zajmuje pamięci. Został po nim tylko wpis na liście procesów, bo program nadrzędny nie odebrał informacji o jego końcu. |
| rodzic, proces-rodzic | program nadrzędny | Program, który uruchomił dany proces. |
| sierota, osierocony | pozostawiony (po zakończonej sesji albo usuniętym katalogu) | Proces pracuje dalej, choć sesja, która go uruchomiła, już się zakończyła albo jego katalog usunięto. |
| wiszący | czekający na dysk | Proces od co najmniej 10 s czeka na dysk lub udział sieciowy (stan D); system nie pozwala go wtedy zakończyć. |
| zapomniany | bezczynny po próbach | Proces od wielu godzin prawie nic nie robi i wygląda na pozostałość po próbach. |
| zatrzymany (proces, stan T) | wstrzymany | Proces nic nie robi, dopóki ktoś go nie wznowi. „Zatrzymana/zatrzymany” zostaje tylko dla usług, kontenerów i maszyn. |
| swap | pamięć zapasowa na dysku (swap); w wąskich miejscach „Swap” z dymkiem | System przenosi tam rzadko używane dane, gdy brakuje pamięci RAM. |
| wymiana stron, wczytywanie ze swapu | przenoszenie danych między pamięcią a dyskiem; odczyt z pamięci zapasowej / zapis do pamięci zapasowej | — |
| OOM, „zabite z braku pamięci” | zamknięte z braku pamięci | System zamyka program, gdy kończy się pamięć RAM. |
| PSI, presja | oczekiwanie programów (na procesor, pamięć, dysk) | Jaki odsetek czasu programy musiały czekać. |
| inody, i-węzły | limit liczby plików (i-węzły) | Każdy plik zużywa jeden wpis; po wyczerpaniu wpisów nie da się utworzyć pliku mimo wolnego miejsca. |
| zdrowie kontenera, zdrowy / chory / uruchamia się | kontrola działania: przechodzi / nie przechodzi / trwa / brak | Wbudowany test, którym kontener sprawdza, czy jego program odpowiada poprawnie. |
| izolowane pudełko | odizolowane środowisko | — |
| strażnik (sesji maszyn) | automatyczne zamykanie | — |
| zgoda, prośba, token | potwierdzenie | Jednorazowe okno potwierdzenia ważne 2 minuty. |
| czysty wzorzec | czysty stan | Każda nowa maszyna startuje bez plików z poprzedniej sesji. |
| uzgodnienie (WireGuard), peer | ostatnia łączność; urządzenie w tunelu | — |
| MTU | maks. pakiet (MTU) | — |
| Dlaczego tu | Uwagi | Kolumna z powodem obecności na liście i skutkiem zakończenia. |
| Akcja (nagłówek kolumny) | Działanie | — |
| Trend (zakładka) | Wykresy | Treść widoku: „Ostatnia godzina”. |
| Motyw | Wygląd | Przełącza jasny i ciemny wygląd. |
| wersja kontraktu | wersja formatu danych | — |
| program (jako podmiot ocen: „program uznał”, „program nie zgłosił”) | diagnostyka / „Brak danych o …” | — |

## 3. Zależności strony od tekstów z Pythona (nie psuć przy przebudowie)

1. `etykietaBlokady()` (w. 1593–1602) rozpoznaje rodzaj blokady procesu po podciągach z `procesy.ocen_zakonczenie`.
   Podciągi zachowano: „wątek jądra”, „pierwszy proces systemu”, „usługa diagnostyki”/„usługi diagnostyki”,
   „sesja claude”, „chronionej usługi”, „(stan d)”. Nowy tekst blokady procesu zakończonego zawiera „(zombie)” —
   dodaj gałąź: `if (t.includes("(zombie)")) return "Zakończony";`. Lepiej docelowo: pole `rodzaj_blokady` w API
   (do decyzji głównej sesji; dziś go nie ma).
2. `skrotSkutku()` (w. 1589) bierze część skutku przed „ — ”. Wszystkie skutki z Pythona mają teraz krótką pierwszą
   część przed pauzą: „To główny proces kontenera X”, „To główny proces usługi X”, „Proces należy do usługi X”,
   „Proces działa w kontenerze X”, „To sesja Claude Code, w której od dawna nic się nie dzieje”. W nowym układzie
   (szczegóły procesu na osobnym widoku) pełny skutek pokazuj w szczegółach, a skrót tylko w tabeli.
3. `rysujOkno` (w. 2940) odcina z `ryzyko_opis` wszystko do „—”. Format „Niskie ryzyko — powód.” bez zmian.
4. `KOMUNIKATY_BLEDOW` są zapasowe: gdy odpowiedź API ma `komunikat`, strona pokazuje komunikat serwera.
5. Alarm o drugim serwerze (`alarmy.sasiad`) dalej zaczyna się od „Brak połączenia z serwerem X”.

## 4. Pełna lista tekstów strony do zmiany

Kolumna „Miejsce” podaje wiersz `index.html` i klucz. Teksty niewymienione zostają bez zmian (lista „bez zmian”
na końcu każdej grupy). W polach z wartościami zmiennymi zachowano zapis `{zmienna}`.

### 4.1. Szkielet strony i górny pasek

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 596 `noscript` | Ta strona potrzebuje włączonego JavaScriptu, żeby pokazać stan serwerów. | Do wyświetlenia stanu serwerów potrzebny jest włączony JavaScript. |
| 3602 przycisk | Motyw | Wygląd |
| 3472 stopka | Czas pokazywany jest w strefie Europe/Warsaw, {wersje}. | Czas podano według strefy Europe/Warsaw (czas polski); {wersje}. |
| 3471 stopka | wersja kontraktu {n} | wersja formatu danych {n} |
| 3449 baner, tytuł | Dane są nieświeże | Dane są nieaktualne |
| 3449 baner, tekst | Usługa odpowiada, ale jej dane mają {wiek}. Zbieranie stanu mogło się zatrzymać. | Usługa odpowiada, ale jej dane mają już {wiek}. Zbieranie danych mogło się zatrzymać. |
| 3447 baner, tekst | Część danych może się nie wyświetlać poprawnie. Zaktualizuj stronę, otwierając ją ponownie z usługi. | Część danych może się wyświetlać niepoprawnie. Otwórz stronę ponownie z adresu usługi, żeby pobrać jej aktualną wersję. |

Bez zmian: „Przejdź do treści”, „Stan serwerów”, „Odśwież”, „Pomoc”, „Na żywo”, „Łączenie…”, „Błąd usługi”,
„Bez połączenia”, „dane z …”, „pokazuję stan zapisany o …”, „ostatnie dane z …”, „brak zapisanych danych”,
pozostałe banery (3441–3445), „Szczegóły połączenia”, „Spróbuj ponownie”, „Łączę się z usługą diagnostyki…”,
„Pobieram najnowszy stan…”, pusty stan (3478–3481), tytuł karty przeglądarki.

### 4.2. Dymki `OPISY` (w. 1084–1374)

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 1086 `polaczenie.ladowanie` | Strona sprawdza, czy usługa diagnostyki odpowiada. Do tego czasu widzisz dane zapisane w pliku. | Strona sprawdza, czy usługa diagnostyki odpowiada. Do tego czasu pokazuje dane zapisane w pliku. |
| 1096 `przyciski.pokazWszystkie` | Rozwija tabelę do wszystkich pozycji. Nic nie zmienia na serwerach. | (nowy klucz `pokazWiecej`) Pokazuje kolejne pozycje listy. Niczego nie zmienia na serwerach. |
| 1097 `przyciski.zwinListe` | Zwija tabelę do najważniejszych pozycji. Nic nie zmienia na serwerach. | Wraca do krótkiej listy najważniejszych pozycji. Niczego nie zmienia na serwerach. |
| 1101 `przyciski.anuluj` | Rezygnujesz: nic się nie stanie, a hasło nie zostanie wysłane. | Zamyka okno bez wykonania naprawy. Hasło nie zostanie wysłane. |
| 1102 `przyciski.przygotujPonownie` | Prosi usługę o nową, jednorazową zgodę na tę samą naprawę. Sama zgoda niczego nie zmienia: naprawa ruszy dopiero po wpisaniu hasła i potwierdzeniu. | Otwiera potwierdzenie tej samej naprawy od nowa. Samo otwarcie niczego nie zmienia — naprawa ruszy dopiero po wpisaniu hasła i zatwierdzeniu. |
| 1105 `karta.ostatniaGodzina` | Ostatnia godzina serwera: każdy słupek to jedna minuta. Wysokość pokazuje zajęcie procesora. Kolor szary oznacza spokój, pomarańczowy i czerwony oznaczają, że programy musiały czekać na procesor, pamięć lub dysk. Strzałkami w lewo i w prawo możesz przeglądać minuty. | Ostatnia godzina serwera: każdy słupek to jedna minuta, a jego wysokość to zajęcie procesora. Szary słupek oznacza spokojną minutę, pomarańczowy i czerwony — że programy musiały czekać na procesor, pamięć albo dysk. Strzałkami w lewo i w prawo przeglądasz kolejne minuty. |
| 1108 `karta.swap` | Jaka część swapu, czyli zapasowej pamięci na dysku, jest zajęta. | Jaka część pamięci zapasowej na dysku (swap) jest zajęta. System przenosi tam rzadko używane dane, gdy brakuje pamięci RAM. |
| 1112 `sekcje.alarmy` | Lista problemów, które program wykrył na tym serwerze. Krytyczne wymagają reakcji od razu, ostrzeżenia — uwagi w ciągu dnia. | Problemy wykryte na tym serwerze. Krytyczne wymagają reakcji od razu, ostrzeżenia — sprawdzenia w ciągu dnia, a informacje nie wymagają działania. |
| 1114 `sekcje.zasoby` | Procesor, pamięć operacyjna (RAM) i swap: czy serwerowi starcza mocy i pamięci. | Procesor, pamięć operacyjna (RAM) i pamięć zapasowa na dysku (swap): czy serwerowi wystarcza mocy i pamięci. |
| 1116 `sekcje.dyski` | Zajętość dysków i liczba plików, które jeszcze się zmieszczą. Pełny dysk zatrzymuje programy, które muszą zapisywać dane. | Zajętość dysków i wykorzystanie limitu liczby plików. Na pełnym dysku programy nie mogą zapisywać danych. |
| 1118 `sekcje.kontenery` | Kontenery Docker to programy uruchomione w izolowanych pudełkach. Tu widać, które działają, czy są zdrowe i od kiedy. | Kontenery Docker to programy uruchomione w odizolowanym środowisku, oddzielone od reszty systemu. Tu widać, które działają, czy przechodzą kontrolę działania i od kiedy. |
| 1119 `sekcje.procesy` | Procesy to uruchomione programy. Tu wypisano te, które sprawiają problemy: martwe (zombie), osierocone, wiszące, zapomniane i zatrzymane. | Procesy to uruchomione programy. Tu są te, które wymagają uwagi: zakończone, ale nieodebrane (zombie), pozostawione po sesjach, czekające na dysk, bezczynne po próbach i wstrzymane. |
| 1122 `sekcje.sesje` | Sesje Claude Code to otwarte rozmowy z asystentem programistycznym oraz agenci Nexusa. Każda zajmuje pamięć, a zapomniane można zamknąć. | Sesje Claude Code to otwarte rozmowy z asystentem programistycznym oraz agenci Nexusa. Każda zajmuje pamięć, a nieużywane można zamknąć. |
| 1134 `zasoby.ramPodreczna` | Pamięć podręczna: system trzyma w niej ostatnio używane pliki, żeby działały szybciej. Oddaje ją programom od razu, gdy ich potrzebują, więc to nie jest „zajęta” pamięć w złym sensie. | Pamięć podręczna: system trzyma w niej ostatnio używane pliki, żeby działały szybciej. Oddaje ją programom od razu, gdy jej potrzebują, więc nie jest to pamięć zajęta na stałe. |
| 1136 `zasoby.swapZajety` | Swap to zapasowa pamięć na dysku. System przenosi tam rzadko używane dane, gdy brakuje RAM. Zajęty swap sam w sobie nie jest problemem. Problemem jest ciągłe przenoszenie danych w obie strony. | Pamięć zapasowa na dysku (swap): system przenosi tam rzadko używane dane, gdy brakuje pamięci RAM. Zajęta pamięć zapasowa sama w sobie nie jest problemem. Problemem jest ciągłe przenoszenie danych w obie strony — wtedy serwer zwalnia. |
| 1137 `zasoby.wymianaWe` | Ile danych na sekundę system wczytuje ze swapu z powrotem do pamięci. Wartości bliskie zera oznaczają spokój. Jedna strona pamięci to 4 KiB. | Ile danych na sekundę system wczytuje z pamięci zapasowej z powrotem do RAM. Wartości bliskie zera oznaczają spokój. Jedna strona pamięci to 4 KiB. |
| 1138 `zasoby.wymianaWy` | Ile danych na sekundę system zapisuje do swapu, bo brakuje pamięci RAM. Wartości bliskie zera oznaczają spokój. Jedna strona pamięci to 4 KiB. | Ile danych na sekundę system zapisuje do pamięci zapasowej, bo brakuje pamięci RAM. Wartości bliskie zera oznaczają spokój. Jedna strona pamięci to 4 KiB. |
| 1148 `kolumny.grupy.uwaga` | Podpowiedź programu, czy ta pamięć wygląda na zajętą niepotrzebnie, np. przez zapomniane procesy prób albo bardzo starą sesję. | Ocena diagnostyki: czy ta pamięć wygląda na zajętą niepotrzebnie, np. przez procesy pozostawione po próbach albo dawno nieużywaną sesję. |
| 1158 `kolumny.procesy.powod` | Dlaczego program umieścił proces na tej liście oraz co się stanie po jego zakończeniu. | Dlaczego proces jest na tej liście i co się stanie po jego zakończeniu. |
| 1159 `kolumny.procesy.akcja` | Przycisk kończy ten jeden proces. Każde zakończenie wymaga hasła i potwierdzenia, a procesy krytyczne są chronione. | Przycisk kończy ten jeden proces. Każde zakończenie wymaga hasła i potwierdzenia, a procesy ważne dla systemu są chronione. |
| 1160 `kolumny.procesy.swap` | Ile danych procesu system przeniósł na dysk (do swapu). Pod spodem ilość pamięci RAM, którą proces zajmuje. | Ile danych procesu system przeniósł do pamięci zapasowej na dysku (swap). Pod spodem ilość pamięci RAM, którą proces zajmuje. |
| 1163 `kolumny.zombie.pid` | Numer identyfikacyjny martwego procesu. | Numer zakończonego procesu w systemie (PID). |
| 1164 `kolumny.zombie.proces` | Nazwa martwego procesu. Nie zajmuje pamięci ani procesora, został po nim tylko wpis w tabeli procesów. | Nazwa procesu, który już zakończył pracę. Nie zajmuje pamięci ani procesora — został po nim tylko wpis na liście procesów. |
| 1165 `kolumny.zombie.od` | Od kiedy proces jest martwy. | Od kiedy zakończony proces czeka na odebranie przez program nadrzędny. |
| 1166 `kolumny.zombie.rodzic` | Program, który uruchomił martwy proces i powinien był odebrać informację o jego zakończeniu. Tylko zakończenie rodzica usuwa martwy wpis. | Program nadrzędny: uruchomił ten proces i powinien był odebrać informację o jego zakończeniu. Wpis zniknie dopiero po zakończeniu programu nadrzędnego. |
| 1167 `kolumny.zombie.pamiec` | Ile pamięci zajmuje rodzic. | Ile pamięci zajmuje program nadrzędny. |
| 1168 `kolumny.zombie.powod` | Co się stanie po zakończeniu rodzica. | Co się stanie po zakończeniu programu nadrzędnego. |
| 1169 `kolumny.zombie.akcja` | Przycisk kończy rodzica martwego procesu. To jedyny sposób na usunięcie martwego wpisu. Uważaj: rodzic bywa programem ważnej usługi lub kontenera. | Przycisk kończy program nadrzędny. Tylko tak można usunąć wpis zakończonego procesu. Uwaga: program nadrzędny bywa częścią ważnej usługi albo kontenera. |
| 1177 `kolumny.dyski.pliki` | Jaka część wpisów o plikach (tak zwanych i-węzłów) jest zajęta. Gdy wpisy się skończą, nie da się tworzyć nowych plików, nawet jeśli jest wolne miejsce. | Jaka część limitu liczby plików na dysku jest wykorzystana (i-węzły). Gdy limit się wyczerpie, nie da się utworzyć nowego pliku, nawet przy wolnym miejscu. |
| 1181 `kolumny.uslugi.stan` | Czy usługa działa. Awaria oznacza, że zatrzymała się z błędem i warto sprawdzić przyczynę. | Czy usługa działa. „Błąd” oznacza, że usługa zatrzymała się z powodu błędu — przyczynę podaje opis pod nazwą usługi. |
| 1184 `kolumny.uslugi.restarty` | Ile razy system sam uruchamiał usługę ponownie po awarii. Wysoka liczba oznacza, że usługa ciągle się wykrzacza. | Ile razy system sam uruchomił usługę ponownie po błędzie. Duża liczba oznacza, że usługa wielokrotnie przestaje działać — sprawdź jej dziennik. |
| 1185 `kolumny.uslugi.akcja` | Przycisk restartuje usługę: zatrzymuje ją i uruchamia od nowa. Wymaga hasła. Usługi chronione, np. SSH, systemd i Docker, nie mają tego przycisku. | Przycisk uruchamia usługę ponownie: zatrzymuje ją i uruchamia od nowa. Wymaga hasła. Usługi chronione, np. SSH, systemd i Docker, nie mają tego przycisku. |
| 1188 `kolumny.kontenery.nazwa` | Nazwa kontenera Docker, czyli programu uruchomionego w izolowanym pudełku. | Nazwa kontenera Docker, czyli programu uruchomionego w odizolowanym środowisku. |
| 1190 `kolumny.kontenery.stan` | Czy kontener działa, jest zatrzymany, restartuje się w pętli albo wstrzymany. | Czy kontener działa, jest zatrzymany, raz po raz uruchamia się od nowa albo jest wstrzymany. |
| 1191 `kolumny.kontenery.zdrowie` | Wynik wbudowanej kontroli zdrowia. Zdrowy: kontrola przechodzi. Chory: nie przechodzi. Uruchamia się: pierwsze sprawdzanie jeszcze trwa. Pusta wartość: kontener nie ma takiej kontroli. | Wynik wbudowanej kontroli działania kontenera. „Przechodzi”: program w środku odpowiada poprawnie. „Nie przechodzi”: nie odpowiada tak, jak powinien. „Trwa”: pierwsze sprawdzenie jeszcze trwa. „Brak”: kontener nie ma takiej kontroli. |
| 1203 `kolumny.maszyny.zawieszenie` | Czy program podejrzewa, że maszyna przestała odpowiadać: działa, ale nie reaguje na polecenia. | Czy diagnostyka podejrzewa, że maszyna się zawiesiła albo została porzucona. Powód jest pod spodem. |
| 1211 `kolumny.interfejsy.mtu` | Największy pakiet danych, jaki przechodzi przez połączenie. Dla sieci vRack wartość 9000 jest zamierzona. | Największy pakiet danych, jaki przechodzi przez połączenie (MTU). Dla sieci vRack wartość 9000 jest zamierzona. |
| 1255 `stany.usluga.awaria` | Usługa zatrzymała się z błędem. Warto sprawdzić przyczynę. Restart często pomaga, ale jeśli awaria wraca, problem leży głębiej. | Usługa zatrzymała się z powodu błędu. Przyczynę podaje opis pod nazwą usługi. Ponowne uruchomienie często pomaga; jeśli błąd wraca, sprawdź dziennik usługi. |
| 1262 `stany.kontener.restartuje` | Kontener ciągle uruchamia się od nowa, bo kończy pracę z błędem. To zwykle awaria. | Kontener raz po raz uruchamia się od nowa, bo jego program kończy pracę z błędem. Sprawdź dziennik kontenera. |
| 1264 `stany.kontener.inny` | Kontener jest w stanie, którego program nie rozpoznaje. | Kontener jest w stanie, którego diagnostyka nie rozpoznaje. |
| 1267 `stany.zdrowie.zdrowy` | Wbudowana kontrola zdrowia kontenera przechodzi. | Kontrola działania kontenera przechodzi: program w środku odpowiada poprawnie. |
| 1268 `stany.zdrowie.chory` | Wbudowana kontrola zdrowia kontenera nie przechodzi: program w środku nie odpowiada tak, jak powinien. | Kontrola działania kontenera nie przechodzi: program w środku nie odpowiada tak, jak powinien. Sprawdź dziennik kontenera. |
| 1269 `stany.zdrowie.uruchamia` | Kontener dopiero startuje, a kontrola zdrowia jeszcze trwa. | Kontener dopiero startuje, a pierwsza kontrola działania jeszcze trwa. |
| 1270 `stany.zdrowie.brak` | Ten kontener nie ma wbudowanej kontroli zdrowia, więc wiadomo tylko tyle, że działa. | Ten kontener nie ma wbudowanej kontroli działania, więc wiadomo tylko tyle, że jest uruchomiony. |
| 1276 `stany.maszyna.inny` | Maszyna jest w stanie przejściowym albo takim, którego program nie rozpoznaje. | Maszyna jest w stanie przejściowym albo takim, którego diagnostyka nie rozpoznaje. |
| 1282 `stany.proces.Z` | Martwy (zombie): już nie działa, został tylko wpis w tabeli procesów. | Zakończony, nieodebrany (zombie): proces już nie działa, został po nim tylko wpis na liście procesów. |
| 1283 `stany.proces.T` | Zatrzymany: wstrzymany sygnałem, nic nie robi, dopóki ktoś go nie wznowi. | Wstrzymany: proces nic nie robi, dopóki ktoś go nie wznowi (stan T). |
| 1281 `stany.proces.D` | Czeka na dysk lub sieć w sposób, którego system nie pozwala przerwać. | Czeka na dysk lub udział sieciowy (stan D). Dopóki czeka, system nie pozwala go przerwać. |
| 1287 `stany.alarm.krytyczny` | Poziom krytyczny: coś nie działa albo grozi awarią. Wymaga reakcji od razu. | Poziom krytyczny: coś nie działa albo zaraz może przestać działać. Wymaga reakcji od razu. |
| 1296 `stany.alarmCzas` | Od kiedy program widzi ten problem. | Od kiedy diagnostyka widzi ten problem. |
| 1300 `stany.rodzajGrupy.kontener` | Kontener Docker: program uruchomiony w izolowanym pudełku. | Kontener Docker: program uruchomiony w odizolowanym środowisku. |
| 1328 `stany.sprawdzenie.inny` | Wynik sprawdzenia w formie, której program nie rozpoznaje. | Wynik sprawdzenia w formie, której strona nie rozpoznaje. |
| 1342 `procesy.zombie` | Proces martwy (zombie) już nie działa, nie zajmuje pamięci ani procesora. Został tylko wpis w tabeli procesów, bo program-rodzic nie odebrał informacji o jego zakończeniu. Jedyny sposób na usunięcie wpisu to zakończenie rodzica, dlatego przycisk dotyczy rodzica, a nie martwego procesu. Uwaga: rodzic bywa programem usługi albo kontenera, więc jego zakończenie może je zatrzymać. | Proces zakończony, ale nieodebrany (zombie), już nie działa i nie zajmuje pamięci ani procesora. Został po nim tylko wpis na liście procesów, bo program nadrzędny nie odebrał informacji o jego końcu. Wpis zniknie dopiero po zakończeniu programu nadrzędnego, dlatego przycisk dotyczy programu nadrzędnego. Uwaga: bywa on częścią usługi albo kontenera, więc jego zakończenie może je zatrzymać. |
| 1343 `procesy.sieroty` | Proces osierocony pracuje dalej, mimo że to, z czego wystartował, już nie istnieje: usunięto jego katalog roboczy albo skończyła się sesja, która go uruchomiła. Zwykle można go bezpiecznie zakończyć. | Proces pozostawiony pracuje dalej, choć sesja, która go uruchomiła, już się zakończyła albo jego katalog roboczy usunięto. Nikt na niego nie czeka, więc zwykle można go bezpiecznie zakończyć. |
| 1344 `procesy.wiszace` | Proces wiszący od co najmniej 10 sekund czeka na dysk lub sieć w stanie, którego system nie pozwala przerwać. Nie da się go zakończyć z tej strony. Jeśli trwa godzinami, zwykle winny jest dysk lub sieć. | Proces czekający na dysk od co najmniej 10 sekund czeka na dysk albo udział sieciowy (stan D), a system nie pozwala tego przerwać. Nie da się go zakończyć z tej strony. Jeśli trwa to długo, sprawdź dysk albo połączenie sieciowe. |
| 1345 `procesy.zapomniane` | Zapomniany proces działa od wielu godzin, prawie nie używa procesora i wygląda na pozostałość po próbach, np. serwer testowy. Zwykle można go zakończyć, ale najpierw upewnij się, że nikt z niego nie korzysta. | Proces bezczynny po próbach działa od wielu godzin, prawie nie używa procesora i wygląda na pozostałość po próbach, np. serwer testowy. Zwykle można go zakończyć — najpierw upewnij się, że nikt z niego nie korzysta. |
| 1346 `procesy.zatrzymane` | Proces zatrzymany został wstrzymany sygnałem i nic nie robi, dopóki ktoś go nie wznowi. Zwykle to pozostałość po przerwanej pracy w terminalu. | Proces wstrzymany nic nie robi, dopóki ktoś go nie wznowi. Zwykle to pozostałość po przerwanej pracy w terminalu. |
| 1349 `procesy.swap` | Procesy, które mają największą część danych przeniesioną na dysk (do swapu). Duża wartość zwykle oznacza dane dawno nieużywane, np. uśpioną sesję. Zakończenie takiego procesu zwolni swap. | Procesy, których dane system w największej części przeniósł do pamięci zapasowej na dysku (swap). Duża wartość zwykle oznacza dane dawno nieużywane, np. uśpioną sesję. Zakończenie takiego procesu zwolni to miejsce. |
| 1369 `wykresy.pamiec` | Procent pamięci RAM zajęty przez programy w ostatniej godzinie. Linia płaska oznacza stały poziom, rosnąca może oznaczać wyciek pamięci w którymś programie. | Procent pamięci RAM zajęty przez programy w ostatniej godzinie. Płaska linia oznacza stały poziom. Linia stale rosnąca może oznaczać, że któryś program zajmuje coraz więcej pamięci i jej nie oddaje (wyciek pamięci). |
| 1370 `wykresy.swap` | Ile swapu, czyli zapasowej pamięci na dysku, było zajęte w ostatniej godzinie. | Ile pamięci zapasowej na dysku (swap) było zajęte w ostatniej godzinie. |

Bez zmian: `polaczenie.zywo/brak/blad`, `przyciski.odswiez/motyw/pomoc/ponow/szukaj/filtr/zamknij`,
`karta.procesor/pamiec/dysk`, `sekcje.naprawy/pamiec/uslugi/maszyny/siec/kosz/trend`, `zasoby.procesorWartosc/
obciazenie/oczekiwanie*/ramDostepna/ramProgramy/ramWolna/oom`, `kolumny.grupy` (poza `uwaga`), `kolumny.procesy`
(poza `powod`, `akcja`, `swap`), `kolumny.dyski` (poza `pliki`), `kolumny.uslugi.jednostka/od/pamiec`,
`kolumny.kontenery.obraz/od/pamiec/kod`, `kolumny.maszyny` (poza `zawieszenie`), `kolumny.peery`, `kolumny.sasiedzi`,
`kolumny.monitoring`, `kolumny.sesje`, `kolumny.katalogiSesji`, `stany.usluga` (poza `awaria`), pozostałe
`stany.*`, `ryzyko.*`, `procesy.najwieksze/cpu`, `kosz.*`, `maszynyStrefa.*`, `naprawyRodzaje.*`,
`wykresy.procesor/obciazenie/oczekiwanie`.

### 4.3. Listy, tabele i „Pokaż więcej”

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 1555 przycisk | Pokaż wszystkie ({n}) | Pokaż kolejne {k} — oraz drugi przycisk „Pokaż wszystkie ({n})” |
| 1555 przycisk | Pokaż mniej | Zwiń listę |
| 1556 stan listy | Widzisz wszystkie {n} pozycji. / Widzisz {x} z {n} pozycji. | Widoczne: {x} z {n} — liczebnik przez `mnoga()`: „Widoczna 1 pozycja”, „Widoczne 3 z 8 pozycji”, „Widoczne wszystkie 22 pozycje” |
| 1835, 1993, 1997 pusta tabela | Program nie zgłosił procesów. | Brak danych o procesach. |
| 1976 | Program nie zgłosił żadnych grup pamięci. | Brak danych o grupach pamięci. |
| 2034 | Program nie zgłosił żadnych dysków. | Brak danych o dyskach. |
| 2110 | Program nie zgłosił usług. | Brak danych o usługach. |
| 2350 | Program nie zgłosił interfejsów. | Brak danych o połączeniach sieciowych. |
| 1926 nagłówek | Dlaczego tu | Uwagi |
| 1927, 2108, 2217, 2303, 2459 nagłówek | Akcja | Działanie |
| 1919 nagłówek | PID | (kolumnę usunąć; „PID {n}” jako drugi wiersz w komórce „Proces”, pełny opis w szczegółach procesu) |
| 1932, 1974 nagłówek | Swap | Na dysku (swap) |
| 1973 nagłówek | Uwaga | Ocena |
| 2032 nagłówek | Pliki | Limit plików |
| 2162 nagłówek | Zdrowie | Kontrola działania |
| 2216 nagłówek | Martwy proces / Martwy od / Rodzic / Pamięć rodzica | Zakończony proces / Czeka od / Program nadrzędny / Pamięć programu nadrzędnego |
| 2303 nagłówek | Reakcja | Czy odpowiada |
| 2349 nagłówek | MTU | Maks. pakiet (MTU) |

Bez zmian: pozostałe nagłówki kolumn, „Brak pozycji.”, pola wyszukiwania i filtry („Wszystkie”, „Problemy”,
„Działające”, „Zakończone”), „Na tym serwerze nie ma kontenerów.”, „Żadna usługa nie pasuje do filtra.” itd.

### 4.4. Alarmy, karty serwerów, nawigacja

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 1665 | Brak alarmów. Program nie widzi żadnego problemu na tym serwerze. | Brak alarmów. Diagnostyka nie widzi żadnego problemu na tym serwerze. |
| 2640 werdykt karty | Awaria | Wymaga reakcji |
| 2679 dymek mini-miernika | Ten serwer nie ma swapu, czyli zapasowej pamięci na dysku. | Ten serwer nie ma pamięci zapasowej na dysku (swap). |
| 2607 tytuł sekcji | Kto trzyma pamięć | Kto zajmuje pamięć |
| 2616 skrót sekcji | Trend | Wykresy |
| 2725 dymek nagłówka sekcji | {opis} Kliknij, żeby zwinąć lub rozwinąć sekcję. | (przy przejściu na widoki) {opis} Otwiera widok „{tytuł}”. |
| 2737 dymek łącza nawigacji | Przewija stronę do sekcji „{tytuł}”. Przy sekcji jest znacznik: coś w niej wymaga uwagi. | Otwiera widok „{tytuł}”. Znacznik przy nazwie oznacza, że coś w nim wymaga uwagi. |
| 2756 | Dane tego serwera są sprzed {wiek}. Usługa na nim mogła przestać zbierać stan. | Dane tego serwera pochodzą sprzed {wiek}. Usługa diagnostyki na nim mogła przestać zbierać dane. |

Bez zmian: `ETYKIETY_ALARMOW`, `OBSZARY_ALARMOW`, „trwa …”, „Dotyczy: …”, „Brak łączności”, „Wymaga uwagi”,
„Wszystko w porządku”, „Nie ma żadnych alarmów.”, „brak danych: …”, opis systemu w karcie, „Ostatni znany stan z …”,
„Szczegóły serwera …”, „Pomiar z …”, podpis wstęgi.

### 4.5. Zasoby (procesor, pamięć, pamięć zapasowa)

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 1727 `ZDANIA_OCZEKIWANIA.pamiec.uwaga` | Programy zaczynają czekać na pamięć: system szuka wolnych stron. | Programy zaczynają czekać na pamięć: system szuka wolnego miejsca w RAM. |
| 1786, 1814 tytuł kafelka | Swap | Pamięć zapasowa (swap) |
| 1799 | Ten serwer nie ma swapu. | Ten serwer nie ma pamięci zapasowej na dysku (swap). |
| 1802 | System aktywnie przenosi dane między pamięcią a dyskiem. To spowalnia serwer: brakuje pamięci RAM. | System bez przerwy przenosi dane między pamięcią a dyskiem, przez co serwer zwalnia. Brakuje pamięci RAM. |
| 1805 | Swap jest mocno zajęty, ale system teraz prawie z niego nie korzysta. To nie awaria, lecz ślad tego, że kiedyś brakowało pamięci RAM. | Pamięć zapasowa jest mocno zajęta, ale system teraz prawie z niej nie korzysta. To nie bieżący problem, tylko ślad wcześniejszego braku pamięci RAM. |
| 1807 | Swap jest częściowo zajęty, ale system teraz z niego nie korzysta. To nie szkodzi. | Pamięć zapasowa jest częściowo zajęta, ale system teraz z niej nie korzysta. To nie szkodzi. |
| 1809 | Swap jest pusty. | Pamięć zapasowa jest pusta. |
| 1816 etykieta dostępna miernika | Swap zajęty w {p} | Pamięć zapasowa zajęta w {p} |
| 1819 | Wczytywanie ze swapu | Odczyt z pamięci zapasowej |
| 1820 | Zapis do swapu | Zapis do pamięci zapasowej |
| 1821 | Zamknięte z braku pamięci | Programy zamknięte z braku pamięci |
| 1831 podsumowanie | Są problemy z zasobami | Procesor lub pamięć wymagają reakcji |
| 2594 wykres | Swap zajęty / „swap zajęty” | Pamięć zapasowa (swap) / „zajęta pamięć zapasowa” |

Bez zmian: oceny procesora i pamięci RAM (1712, 1766), „zajęty”, „dostępne z …”, legenda „Programy / Podręczna /
Wolna”, „Wątki procesora”, „Obciążenie 1 / 5 / 15 min”, „Oczekiwanie na procesor”, „Oczekiwanie programów”,
„Nic nie czeka”, „Czekają na …”, pozostałe zdania oczekiwania, tytuły i opisy pozostałych wykresów.

### 4.6. Pamięć i procesy

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 1847 | Proces działa w kontenerze {k}. Jego zakończenie może zatrzymać kontener albo zepsuć jego pracę. | Proces działa w kontenerze {k}. Jego zakończenie może zatrzymać kontener albo zakłócić jego pracę. |
| 1848 | Proces należy do usługi {u}. Jej praca może się załamać. | Proces należy do usługi {u}. Po jego zakończeniu usługa może przestać działać poprawnie. |
| 1849 | Program uznał ten proces za zbędny: {powod}. | Diagnostyka uznała ten proces za zbędny: {powod} |
| 1854 | rodzica martwego procesu: {nazwa} (PID {pid}) | program nadrzędny zakończonego procesu: {nazwa} (PID {pid}) |
| 1865 | Program chroni ten proces przed zakończeniem z tej strony. | Tego procesu nie można zakończyć z tej strony. |
| 1869 przycisk | Zakończ rodzica | Zakończ nadrzędny |
| 1870 etykieta dostępna | Zakończ rodzica martwego procesu: {nazwa}, PID {pid} | Zakończ program nadrzędny: {nazwa}, PID {pid} |
| 1879 plakietka | Zatrzymany / Martwy | Wstrzymany / Zakończony |
| 1890 dymek | Dlaczego program umieścił proces na tej liście: {powod} | Dlaczego proces jest na tej liście: {powod} |
| 1966 dymek | Program nie widzi nic niepokojącego w tej grupie: jej pamięć wygląda na potrzebną. | Diagnostyka nie widzi nic niepokojącego w tej grupie: jej pamięć wygląda na potrzebną. |
| 1984 podsumowanie | …, {n} grupa wygląda / grupy wyglądają / grup wygląda na niepotrzebnie zajmującą pamięć | …, {n} grupa / grupy / grup do sprawdzenia |
| 1992 | Każdy proces ma własny przycisk zakończenia. Procesy krytyczne systemu są chronione i mają wyjaśnienie zamiast przycisku. | Każdy proces można zakończyć osobnym przyciskiem. Procesy ważne dla systemu są chronione — zamiast przycisku mają wyjaśnienie. |
| 1995 | Kto trzyma swap | Kto zajmuje pamięć zapasową (swap) |
| 1996 | razem {b} danych procesów leży na dysku | razem {b} danych procesów przeniesionych na dysk |
| 2183 dymek | Tyle procesów tego rodzaju program znalazł na serwerze. / Program nie znalazł procesów tego rodzaju. | Tyle procesów tego rodzaju jest na serwerze. / Na serwerze nie ma procesów tego rodzaju. |
| 2204 plakietka | Martwy | Zakończony |
| 2205 dymek | Proces jest martwy od {data}. | Proces czeka na odebranie od {data}. |
| 2208 | Rodzic nie odebrał informacji o zakończeniu procesu. | Program nadrzędny nie odebrał informacji o zakończeniu procesu. |
| 2209 | Program chroni rodzica tego procesu przed zakończeniem. | Programu nadrzędnego nie można zakończyć z tej strony. |
| 2214 etykieta tabeli | Martwe procesy (zombie) | Zakończone, nieodebrane procesy (zombie) |
| 2223–2227 podsumowanie | martwy/martwe/martwych; osierocony/…; wiszący/…; zapomniany/…; zatrzymany/… | nieodebrany/nieodebrane/nieodebranych; pozostawiony/pozostawione/pozostawionych; czekający na dysk/czekające na dysk/czekających na dysk; bezczynny/bezczynne/bezczynnych; wstrzymany/wstrzymane/wstrzymanych |
| 2235 tytuł / pusty | Martwe (zombie) / Brak martwych procesów. | Zakończone, nieodebrane (zombie) / Brak takich procesów. |
| 2236 tytuł / pusty / etykieta | Osierocone / Brak osieroconych procesów. / Procesy osierocone | Pozostawione po sesjach / Brak pozostawionych procesów. / Procesy pozostawione po sesjach |
| 2237 | Wiszące / Brak wiszących procesów. / Procesy wiszące | Czekające na dysk / Brak procesów czekających na dysk. / Procesy czekające na dysk |
| 2238 | Zapomniane / Brak zapomnianych procesów. / Procesy zapomniane | Bezczynne po próbach / Brak bezczynnych procesów po próbach. / Procesy bezczynne po próbach |
| 2239 | Zatrzymane / Brak zatrzymanych procesów. / Procesy zatrzymane | Wstrzymane / Brak wstrzymanych procesów. / Procesy wstrzymane |
| 1593–1602 `etykietaBlokady` | (brak gałęzi dla procesu zakończonego — wynik „Chroniony”) | dodać: tekst z „(zombie)” → „Zakończony”; pozostałe etykiety bez zmian |

Bez zmian: „Najbardziej obciążają procesor”, „Grupy programów”, „Największe procesy”, „Nic podejrzanego”,
„Pełne polecenie: …”, „Co się stanie po zakończeniu procesu: …”, „RAM …”, „swap …” (drugi wiersz komórki),
„Proces działa od …”, `ETYKIETY_RODZAJU_GRUPY`, „Zakończ”, „nieznany”, „Wszystkie {n} procesy działają, jak powinny”.

### 4.7. Dyski, usługi, kontenery

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 2061 `STANY_USLUG.awaria` | Awaria | Błąd |
| 2065 | …Po restarcie usługa powinna wrócić do pracy; jeśli nie wystartuje, zobaczysz ją tu jako awarię. Ryzyko: {r}. Wymaga hasła. | …Po ponownym uruchomieniu usługa powinna wrócić do pracy; jeśli nie wystartuje, zobaczysz przy niej stan „Błąd”. Ryzyko: {r}. Wymaga hasła. |
| 2068 | Usługa i tak nie działa poprawnie, więc jej restart niczego nie psuje. | Usługa i tak nie działa poprawnie, więc ponowne uruchomienie niczego nie zepsuje. |
| 2100 dymek | Program nie pozwala restartować tej usługi z tej strony: należy do usług chronionych (np. SSH, systemd, Docker) albo nie ma jej na liście usług dozwolonych. | Tej usługi nie można uruchomić ponownie z tej strony: jest chroniona (np. SSH, systemd, Docker) albo nie ma jej na liście usług dozwolonych. |
| 2114 podsumowanie | …, {n} w awarii | …, {n} z błędem |
| 2117 dymek filtra | Pokazuje usługi, które nie działają albo często restartowały się same. | Pokazuje usługi, które nie działają albo często same uruchamiały się ponownie. |
| 2125 `STANY_KONTENEROW.restartuje` | Restartuje się | Ciągłe restarty |
| 2127 `ZDROWIE_KONTENEROW` | Zdrowy / Chory / Uruchamia się | Przechodzi / Nie przechodzi / Trwa |
| 2151 | restartów: {n} | ponownych startów: {n} |
| 2172 dymek filtra | Pokazuje kontenery chore, restartujące się w pętli albo zakończone z błędem. | Pokazuje kontenery, które nie przechodzą kontroli działania, ciągle uruchamiają się od nowa albo zatrzymały się z błędem. |

Bez zmian: „Najbardziej zapełniony: …”, „wolne z …”, „Działa”, „Zatrzymana”, „Uruchamia się”, „Zatrzymuje się”,
„Uruchom ponownie”, „Chroniona”, „Wstrzymany”, „Inny stan”, „brak kontroli”, „projekt …”, „Pełna nazwa obrazu: …”,
opisy kodu wyjścia, „Brak danych o kontenerach”, podsumowanie kontenerów.

### 4.8. Maszyny, sieć, sesje, kosz

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 2315 | …bo każda następna sesja startuje od czystego wzorca. Pobierz wyniki pracy przed zatrzymaniem… | …bo każda następna sesja startuje od czystego stanu. Pobierz wyniki pracy przed zatrzymaniem… |
| 2332 `STAN_INT.brak` | Brak | Nie istnieje |
| 2372 | Nie skonfigurowany | Nieskonfigurowany |
| 2389 droga | Brak drogi | Brak połączenia |
| 2397 dymek | Łączność z drugim serwerem. Dzięki niej każda wersja strony pokazuje oba serwery, a naprawy na drugim serwerze mogą być przekazywane. | Łączność z drugim serwerem. Dzięki niej strona pokazuje oba serwery, a naprawy można wykonywać także na drugim serwerze. |

Bez zmian: pozostałe teksty maszyn (2247–2319), sieci, sesji i kosza.

### 4.9. Okno naprawy

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 2791 fakt | Rodzic martwego procesu | Program nadrzędny zakończonego procesu |
| 2799 | Martwy proces zniknie z listy dopiero wtedy, gdy zakończy się jego rodzic, czyli proces {nazwa} (PID {pid}). | Zakończony proces zniknie z listy dopiero wtedy, gdy zakończy się jego program nadrzędny: {nazwa} (PID {pid}). |
| 2803 tytuł | Zakończyć rodzica martwego procesu? | Zakończyć program nadrzędny? |
| 2814 tytuł | Zrestartować usługę? | Uruchomić ponownie usługę? |
| 2815 fakt | Samoczynne restarty | Samoczynne ponowne uruchomienia |
| 2818 | Restartu nie da się wycofać, ale zwykle nie ma takiej potrzeby: po restarcie usługa wraca do normalnej pracy. Dane zapisane na dysku zostają, a niezapisane dane w pamięci usługi przepadają. | Ponownego uruchomienia nie da się wycofać, ale zwykle nie ma takiej potrzeby: usługa wraca do normalnej pracy. Dane zapisane na dysku zostają, a niezapisane dane w pamięci usługi przepadają. |
| 2828 | …Każda następna sesja startuje od czystego wzorca. | …Każda następna sesja startuje od czystego stanu. |
| 2855 | Serwer zrestartuje się po 15 sekundach od potwierdzenia. | Serwer uruchomi się ponownie 15 sekund po potwierdzeniu. |
| 2871 `token-niewazny` | Czas na potwierdzenie minął albo ta prośba została już użyta. Przygotuj naprawę jeszcze raz. | Czas na potwierdzenie minął albo to potwierdzenie zostało już użyte. Otwórz naprawę jeszcze raz. |
| 2873 `cel-niedozwolony` | Program nie pozwala wykonać tej czynności na tym celu. | Tej naprawy nie można wykonać dla wybranej pozycji. |
| 2874 `cel-zmienil-sie` | Od przygotowania naprawy stan serwera się zmienił i ta pozycja nie spełnia już warunków. Odśwież stronę i sprawdź listę. | Od otwarcia okna stan serwera się zmienił i ta pozycja nie spełnia już warunków. Odśwież stronę i sprawdź listę. |
| 2912 `ETYKIETY_SZCZEGOLOW.za_s` | Restart za | Ponowne uruchomienie za |
| 2916 `NAZWY_STANOW_SYSTEMD.failed` | awaria | zatrzymana z błędem |
| 2995 przycisk | Przygotuj ponownie | Spróbuj ponownie |
| 3028 odliczanie | Potwierdź w ciągu {m:ss}. Potem prośba wygasa dla bezpieczeństwa. | Potwierdź w ciągu {m:ss}. Potem okno wygaśnie ze względów bezpieczeństwa. |

Bez zmian: pozostałe `KOMUNIKATY_BLEDOW`, „Naprawa wykonana”, „Naprawa się nie udała”, „Czas na potwierdzenie minął”,
„Naprawy są zablokowane”, „Przygotowuję naprawę i sprawdzam, czy jest dozwolona…”, „Co się stanie”, „Ryzyko”,
„Czy można cofnąć”, „Potwierdzenie dodatkowe”, „Hasło właściciela” z podpowiedzią, „Anuluj”, „Wykonuję naprawę…”,
„Nie zamykaj tego okna…”, „Wpis o tej naprawie trafił do dziennika…”, „Zamknij”, „Odblokowanie około …”,
komunikaty utraty połączenia (3043, 3049, 3111), „Wpisz hasło właściciela.”, konteksty zwalniania pamięci
i restartu serwera poza 2855.

### 4.10. Okno pomocy (w. 3178–3223)

| Miejsce | Dotychczas | Nowe |
|---|---|---|
| 3189 próbka | Stan neutralny: nic złego i nic dobrego, np. wyłączona maszyna. | Stan neutralny, bez oceny, np. wyłączona maszyna. |
| 3197 | …Po pięciu błędnych próbach z jednego adresu naprawy blokują się na 15 minut. Każda naprawa trafia do dziennika. | …Po pięciu błędnych próbach z jednego adresu naprawy blokują się na 15 minut, a po dziesięciu błędnych próbach w ciągu godziny — dla wszystkich na godzinę. Każda naprawa trafia do dziennika. |
| 3199 | Nie da się cofnąć. Ryzyko zależy od procesu: niskie dla zbędnych, średnie dla zwykłych, wysokie dla procesów usług i kontenerów. | Nie da się cofnąć. Ryzyko zależy od procesu: niskie dla zbędnych, średnie dla zwykłych, wysokie dla głównych procesów usług, kontenerów i maszyn. |
| 3202 | „Zatrzymaj maszynę”, plakietka ryzyka „wysokie”; Nie da się cofnąć; ryzyko spada, gdy maszyna się zawiesiła. | Plakietka „średnie” (tak ocenia usługa: średnie, a niskie dla zawieszonej maszyny); tekst: Nie da się cofnąć. Ryzyko jest niskie, gdy maszyna się zawiesiła. |
| 3210 | Martwy proces (zombie) | Proces zakończony, nieodebrany (zombie) |
| 3211 | Proces osierocony | Proces pozostawiony po sesji |
| 3212 | Proces wiszący | Proces czekający na dysk |
| 3213 | Proces zapomniany | Proces bezczynny po próbach |
| 3215 | Swap | Pamięć zapasowa (swap) |
| nowe hasła słowniczka | — | „Proces wstrzymany” → `OPISY.procesy.zatrzymane`; „Program nadrzędny” → Program, który uruchomił dany proces i odbiera informację o jego zakończeniu.; „Kontrola działania kontenera” → `OPISY.kolumny.kontenery.zdrowie`; „Limit liczby plików (i-węzły)” → `OPISY.kolumny.dyski.pliki`; „Obciążenie” → `OPISY.zasoby.obciazenie`; „Oczekiwanie programów” → Jaki odsetek czasu programy musiały czekać na procesor, pamięć albo dysk. To najlepszy wskaźnik tego, czy serwer naprawdę zwalnia. |

Bez zmian: „Jak czytać tę stronę”, „Co tu widzisz”, „Na żywo albo z pliku”, „Kolory i znaczki”, „Podpowiedzi”,
pozostałe hasła napraw, „Poziomy ryzyka”, „Proces”, „Pamięć podręczna”, „Usługa”, „Kontener”, „Maszyna wirtualna”,
„vRack OVH i tunel danaco-vrack”, „GiB, MiB”, „Skróty klawiszowe”.

## 5. Teksty dla nowych elementów (przejścia, widoki szczegółów)

Propozycje spójne ze słownikiem, do użycia przy przebudowie:

| Element | Tekst |
|---|---|
| Ścieżka powrotu (okruszki) | Pulpit › danaco-nexus › Pamięć › Proces node (PID 1234) |
| Przycisk powrotu | Wróć do pulpitu / Wróć do listy |
| Kafel serwera na pulpicie, przycisk | Otwórz serwer |
| Wejście w obszar | Szczegóły — {obszar} |
| Wejście w proces / usługę / kontener | Szczegóły procesu / Szczegóły usługi / Szczegóły kontenera |
| Nagłówki w szczegółach procesu | Co to za proces · Dlaczego jest na liście · Co się stanie po zakończeniu · Ryzyko · Polecenie uruchomienia |
| Nagłówki w szczegółach usługi | Stan · Przyczyna zatrzymania · Od kiedy · Pamięć · Ponowne uruchomienia · Opis usługi |
| Lista stopniowana | Pokaż kolejne 20 · Pokaż wszystkie ({n}) · Zwiń listę · Widoczne 20 z 40 pozycji |
| Pusty widok szczegółów (pozycja zniknęła) | Tej pozycji już nie ma na serwerze — mogła się zakończyć po ostatnim odświeżeniu. Wróć do listy. |
