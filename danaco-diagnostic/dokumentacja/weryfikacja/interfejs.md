# Weryfikacja — obszar interfejs

| Pole | Wartość |
|---|---|
| Data | 04.10.2026, ok. 08:40–09:25 UTC |
| Gałąź | `diagnostyka-dokonczenie-interfejs` (worktree `/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/interfejs`) |
| Sprawdzony commit wykonawcy | `8110878` (raport: `dokumentacja/budowa/interfejs.md`) |
| Commity weryfikatora | `a93fb4d` (poprawki strony i testu w przeglądarce), `4f82ef4` (etykieta procesu wiszącego) |
| Wynik | obszar gotowy do scalenia i wdrożenia; jedna usterka istotna poza obszarem (U8, `maszyny.py`) do naprawy przez agenta końcowego |

## 1. Werdykt

Kod strony z `8110878` działał, ale deklaracje wykonawcy nie były w całości prawdziwe. Najważniejsza: „fokus komórki
pokazuje dymek z pełnym powodem blokady procesu krytycznego” — nie pokazywał, co widać nawet na zrzucie samego
wykonawcy. Ponadto test w przeglądarce nie był pomijany przy braku Chromium i zostawiał proces w systemie. Wszystkie
usterki w obszarze naprawione na tej samej gałęzi i sprawdzone (testy, przeglądarka, żywa instancja). Pełny zestaw:
219 OK (2 pominięte), test w przeglądarce: 64 sprawdzenia OK.

## 2. Usterki

| Nr | Waga | Usterka | Dowód | Stan |
|---|---|---|---|---|
| U1 | istotna | Powód ochrony procesu krytycznego i opisy wszystkich wskaźników w komórkach tabel (plakietki stanów, „Brak danych”, „Chroniona”, „Nic do zatrzymania”, pełne polecenie) niedostępne z klawiatury: fokus komórki pokazywał tylko opis kolumny („Przycisk kończy ten jeden proces…”). Narusza wymaganie nr 1 (wyjaśnienie dla krytycznych) i nr 2 (opis dostępny z klawiatury); deklaracja wykonawcy była fałszywa. | Zrzut wykonawcy `dowody/interfejs/proces-krytyczny-blokada.png` (fokus na „Sesja Claude”, dymek z opisem kolumny). Żywa instancja: 179 opisów w komórkach nieosiągalnych z klawiatury (26 blokad, 48 plakietek, 50 „Brak danych”, 29 pełnych poleceń, 20 swap/RAM, 6 innych); dymek po fokusie: „Przycisk kończy ten jeden proces…”. | naprawiona (`a93fb4d`): `opisKomorki()` w `tabela()` dołącza opisy wnętrza do opisu komórki. Po naprawie 0 nieosiągalnych (206 komórek), dymek zaczyna się od powodu blokady. |
| U2 | istotna | Test `test_strona_przegladarka.py` nie był pomijany przy braku przeglądarki: `chromium.launch()` stało po starcie serwera próbnego i poza `try`, więc serwer próbny zostawał w systemie, a `subprocess.run(capture_output=True)` czekał na potok trzymany przez ten proces do limitu 900 s. | Pusty `PLAYWRIGHT_BROWSERS_PATH`: `node scenariusze.cjs` → kod 1 „Executable doesn't exist…”, pozostawiony `node stub-api.cjs 18991` z nasłuchem 127.0.0.1:18991. Test Pythona: zawieszony (przerwany po 30 s, kod 124), pozostawiony `node stub-api.cjs 40317`. Oba procesy zakończyłem. | naprawiona (`a93fb4d`): przeglądarka startuje przed serwerem próbnym, jej brak daje kod 3 i `skipTest`; scenariusze w osobnej sesji, grupa procesów kończona po teście (także po przekroczeniu czasu), wyjście do pliku; gotowość serwera próbnego przez odpytywanie zamiast stałych 700 ms. |
| U3 | drobna | Sześć przycisków bez opisu (wymaganie nr 2: „każdy przycisk”): „Zamknij” w fazach sukces/błąd/wygaśnięcie/blokada okna naprawy, „Przygotuj ponownie”, „Zamknij” w pomocy. Zatwierdzony test sprawdzał tylko `#panel` i `#gora`. | Nowe sprawdzenie na szablonie z `8110878`: „błąd: Zamknij \| wygaśnięcie: Zamknij \| wygaśnięcie: Przygotuj ponownie \| sukces: Zamknij \| blokada: Zamknij” oraz „Zamknij” w pomocy. | naprawiona (`a93fb4d`): opisy dodane; sprawdzenie wszystkich faz okna i okna pomocy w scenariuszach. |
| U4 | drobna | Surowa angielska nazwa stanu systemd w wyniku restartu usługi: „Stan szczegółowy: running”. Zatwierdzony test przepuszczał (sprawdzał tylko „active”). | Żywa instancja, restart jednostki próbnej: „Stan po restarcie działa Stan szczegółowy running”. | naprawiona (`a93fb4d`): słownik stanów po polsku, nieznane wartości pomijane („Stan szczegółowy: pracuje”); test zaostrzony. |
| U5 | drobna | Dymek pola potwierdzenia zasłaniał etykietę i pole „Hasło właściciela” w oknie restartu serwera (klik w zasłonięte pole trafiał w dymek). | Zrzut wykonawcy `dowody/interfejs/okno-restart-serwera.png`. Nowe sprawdzenie (element na środku pola hasła ≠ pole) na starym szablonie: BŁĄD. | naprawiona (`a93fb4d`): pola formularza bez dymków — pełne zdania są w widocznych podpowiedziach (podpowiedź hasła uzupełniona o „nie trafia do dziennika”). |
| U6 | drobna | Martwy kod: `app.trwaAkcja` (nigdy `true`, martwy warunek w `otworzOknoAkcji`), `app.jasnoscZapisana` (nieużywane), `app.ostatniaProba` (zapisywane, nigdy czytane). | Wyszukanie odczytów pól w szablonie: 0 odczytów. | naprawiona (`a93fb4d`): usunięte. |
| U7 | drobna | Proces wiszący (stan D) w kontrakcie nie ma akcji, a stan próbny dawał mu „Zakończ”; po scaleniu z `zbieranie-systemu` (`4cb252b`, nowa blokada „…(stan D)…”) komórka pokazałaby ogólne „Chroniony”. | Kontrakt rozdz. 4.4 („wiszące … bez akcji”); `git diff 12c79c4..diagnostyka-dokonczenie-zbieranie-systemu -- procesy.py`. | naprawiona (`4f82ef4`): etykieta „Czeka na dysk”, stan próbny zgodny z kontraktem, sprawdzenie w scenariuszu. |
| U8 | istotna (poza obszarem) | Kafelek danaco-server stale „Wymaga uwagi — brak danych: maszyny wirtualne”: `maszyny.zbierz()` dla serwera bez stref zwraca `{"dostepne": false, …}`, a w kontrakcie `dostepne: false` znaczy awarię źródła. Strona interpretuje to zgodnie z kontraktem; stan próbny powielał błędny kształt. | Żywy stan danaco-server: `maszyny = {'dostepne': False, 'powod': 'Ten serwer nie obsługuje maszyn wirtualnych (brak stref środowisk).', 'strefy': []}`; kafelek „Wymaga uwagi 2 ostrzeżenia, brak danych: maszyny wirtualne” (`dowody/interfejs/weryfikacja/pierwszy-ekran-1366-jasny.png`). | w obszarze: stan próbny w kształcie kontraktu i sprawdzenie „Wszystko w porządku” (`a93fb4d`); przyczyna w `app/diagnostyka/maszyny.py` **nienaprawiona** (obszar zbieranie-uslug) — patrz rozdz. 5. |

Usterki spoza obszaru (drobne, nienaprawione, opisane w rozdz. 5): O1 `akcje.py` — w oknie potwierdzenia „Stan: dziala”
(identyfikator bez polskich znaków) i „W tym stanie od … UTC”; O2 `procesy.py` — „Proces działa w kontener
nexus-clamav-1” (błąd gramatyczny).

## 3. Poprawki (pliki obszaru)

- `app/szablon/index.html`: `opisKomorki()`; opisy przycisków okien; `NAZWY_STANOW_SYSTEMD` i pomijanie nieznanych
  wartości w szczegółach wyniku; pola hasła i potwierdzenia bez dymków; etykieta „Czeka na dysk”; usunięte martwe pola.
- `app/testy/przegladarka/scenariusze.cjs`: przeglądarka przed serwerem próbnym, kod 3 przy braku przeglądarki,
  odpytywanie gotowości; nowe sprawdzenia (powód blokady z klawiatury, opisy wskaźników w komórkach, przyciski okien we
  wszystkich fazach i w pomocy, okno każdej z sześciu napraw z ryzykiem w kolorze i odwracalnością, pole hasła
  niezasłonięte, etykieta procesu wiszącego, werdykt serwera bez stref).
- `app/testy/test_strona_przegladarka.py`: pominięcie przy kodzie 3, własna sesja i sprzątanie grupy procesów,
  wyjście do pliku zamiast potoku.
- `app/testy/stan_probny.py`: maszyny drugiego serwera i proces wiszący w kształcie kontraktu.

`strona.py` i `test_strona.py` sprawdzone, bez zmian (osadzanie z `<` itd., U+2028/2029, NaN, polityka treści ze
skrótami, odrzucanie niepoprawnych adresów, zapis atomowy 0644).

## 4. Sprawdzenia

| Co | Wynik |
|---|---|
| `git diff 12c79c4..8110878` | 2 pliki (scenariusz axe, wskazanie `AXE_CORE`); axe faktycznie działa (nie jest pomijany) |
| Pełny zestaw testów | 219 OK, 2 pominięte (przed i po poprawkach) |
| Test w przeglądarce (z Chromium) | przed: 50/50 OK; po: 64/64 OK, ok. 30 s; procesy node/Chromium 24 przed i 24 po, 0 serwerów próbnych |
| Zęby nowych sprawdzeń | nowe scenariusze na szablonie z `8110878`: dokładnie 6 oczekiwanych BŁĄD (U1×2, U3×2, U4, U5) |
| Bez przeglądarki | `skipped` w 0,2 s, 0 pozostawionych procesów; sprzątanie grupy przy przekroczeniu czasu sprawdzone osobno |
| Żywa instancja | własna, root, `127.0.0.1:18984`, hasło próbne (moduł ze wzorca poprzednika, skrót w pliku 0600), `uslugi_restart` zawężone do `danaco-proba-interfejs-*`, sąsiad danaco-server tylko do odczytu (SSH, bo `wg-danaco` nie istnieje) |
| API i strona z usługi | `/api/zdrowie`, `/api/stan` 200; `GET /` z `frame-ancestors 'none'`, `no-store`, `nosniff`, `no-referrer`; `index.html` odświeżany co 60 s |
| Sekrety w `index.html` | 0 trafień wzorców tokenów (`ghp_`, `xox*-`, `AKIA`, `sk-ant-`, `Bearer`, `CLAUDE_CODE_OAUTH_TOKEN`, `DANACO_MCP_TOKEN`), 0 ciągów hex/base64 > 32 znaków, 2 maski `•••` |
| 400/820/1366 px × jasny/ciemny (dane żywe) | bez poziomego przewijania, axe-core 0 naruszeń, 0 błędów skryptu; widok danaco-server 0 naruszeń |
| Dwa serwery | przełączenie na danaco-server: 13 sekcji z żywymi danymi |
| Akcje wykonane na własnych celach | zakończ proces (sierota `sleep` z `<img onerror>` w poleceniu): złe hasło → odmowa i nowy token, hasło próbne → zakończony; zakończ rodzica martwego procesu (własny rodzic `python3`) → zombie znika; restart jednostki `danaco-proba-interfejs-weryfikacja.service` → nowe `InvocationID`, „Stan po restarcie: działa” |
| Okna bez wykonania | zwolnienie pamięci (ryzyko niskie, odwracalność), restart serwera (pole nazwy, ryzyko wysokie na czerwono, zła nazwa odrzucona w oknie bez żądania), zatrzymanie maszyny (na serwerze próbnym — na żywo żadna maszyna nie działa) |
| Dziennik | wpisy `journalctl -t danaco-diagnostyka` (przygotuj, hasło, wykonanie; złe hasło jako `odmowa:zle-haslo`, bez wartości) i `logs/akcje-2026-10.jsonl` |
| Utrata połączenia | po zatrzymaniu instancji baner po 10 s, 0 aktywnych przycisków; po ponownym starcie „Spróbuj ponownie” → „Na żywo” |
| Serwer bez napraw (`akcje_mozliwe=false`) | 26 przycisków wyłączonych, widoczny powód „Naprawy wymagają połączenia z serwerem danaco-nexus.”, kliknięcie → wyjaśnienie, okno się nie otwiera |
| Znaczniki w danych (XSS) | opis jednostki i polecenie procesu z `<img onerror>` wyświetlone dosłownie, `window.__xss` niezdefiniowane, 0 obrazów |
| „10 sekund” | na 1366 px werdykt obu serwerów i liczba ostrzeżeń na pierwszym ekranie, lista alarmów od ok. 506 px; na 400 px oba kafelki w pierwszych ok. 800 px |
| Pozostałości | instancje, jednostka próbna, cele, serwery próbne i przeglądarki zakończone; porty 18984, 18991–18993 wolne; brak procesów z katalogiem roboczym w katalogach prób |

Dowody (stan po poprawkach): `dokumentacja/dowody/interfejs/weryfikacja/` — 21 zrzutów: `pierwszy-ekran-*` i
`cala-strona-*` (400/820/1366, jasny/ciemny), `drugi-serwer-danaco-server-1366.png`, `proces-krytyczny-fokus-klawiatury.png`,
`okno-zakoncz-proces-sierota.png`, `okno-zakoncz-proces-wykonane.png`, `okno-restart-uslugi*.png`,
`okno-zwolnij-pamiec.png`, `okno-restart-serwera-zla-nazwa.png`, `okno-zatrzymaj-maszyne-probne.png`,
`utrata-polaczenia-na-zywo.png`, `serwer-bez-napraw.png`. Stan przed poprawkami pokazują zrzuty wykonawcy
`dowody/interfejs/proces-krytyczny-blokada.png` i `okno-restart-serwera.png`.

Sprzątanie: usunąłem pliki próbne obszaru z `$TMPDIR` (moje i wykonawcy: `diagnostyka-proby/interfejs` z kluczem i
skrótem próbnym roota, `scen/`, `zrzuty/`, `stan-zywy.json`). Wykonawca nie zostawił procesów ani jednostek.

## 5. Dla agenta końcowego

1. Scalenie: `diagnostyka-dokonczenie-interfejs` = `4f82ef4`. Próba `git merge-tree` z gałęziami `zbieranie-uslug`,
   `usluga-i-akcje`, `zbieranie-systemu` (stan z ok. 09:20 UTC): bez konfliktów.
2. **U8 — do naprawy przed wdrożeniem** (`app/diagnostyka/maszyny.py`, obszar zbieranie-uslug): serwer bez stref ma
   zwracać sekcję dostępną z pustą listą, np. w `zbierz()`:
   `if k.ustawienia.srodowiska_kod is None: return {"dostepne": True, "powod": None, "strefy": []}`
   (stała `BRAK_STREF` zostaje dla `akcje.py`); poprawić test `test_maszyny.py`, jeśli sprawdza stary kształt. Strona
   pokaże wtedy „Na tym serwerze nie ma stref maszyn wirtualnych.” bez „brak danych”. Bez tej zmiany kafelek
   danaco-server zawsze będzie „Wymaga uwagi”.
3. O1 (`app/diagnostyka/akcje.py`, obszar usluga-i-akcje): w `szczegoly` przygotowania wartość „Stan” to identyfikator
   (`dziala`, `zatrzymana`, `awaria`) — podać etykietę po polsku („działa”, „zatrzymana”, „awaria”, „uruchamia się”,
   „zatrzymuje się”); „W tym stanie od … UTC” — podać czas w strefie Europe/Warsaw. Dotyczy usług i maszyn.
4. O2 (`app/diagnostyka/procesy.py`, obszar zbieranie-systemu): skutek „Proces działa w {nazwa_grupy}” daje „w kontener
   nexus-clamav-1” — dla grup `kontener X` pisać „w kontenerze X”.
5. Opis `app/testy/przegladarka/OPIS.md` (z gałęzi zbieranie-uslug, `e064b6b`): uzupełnić zdanie o pominięciu — „pomijany,
   gdy brak Node.js, modułu Playwright albo przeglądarki Chromium (kod wyjścia scenariuszy 3)”; scenariusze obejmują też
   axe-core, szerokości 820 i 1366 px i okna wszystkich napraw.
6. Test w przeglądarce po scaleniu:
   `cd <repo>/diagnostyka && DANACO_TESTY_PRZEGLADARKA=1 PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app -p test_strona_przegladarka.py`
   (64 sprawdzenia, ok. 30 s).
7. Po wdrożeniu sprawdzić na stronie z usługi: fokus z klawiatury na komórce „Akcja” procesu chronionego pokazuje powód;
   okno restartu serwera ma niezasłonięte pole hasła; po U8 kafelek danaco-server bez „brak danych: maszyny wirtualne”.
8. Obserwacje środowiska: `wg-danaco` nie istnieje na danaco-nexus (`ip -br addr`), więc sąsiad idzie zapasową drogą SSH
   — stąd wpisy `runuser … session opened/closed for user admin` co 15 s (nie „mimo działającego WireGuard”); alarmy
   o jednostkach `run-p*.service` w awarii usuwa zmiana z gałęzi zbieranie-uslug (`1f3179e`). Pozostawiona instancja
   próbna poprzedniej orkiestracji: PID 964933, port 127.0.0.1:18971 — do usunięcia przez agenta końcowego.
9. Kontrola porządku (`danaco-porzadek-kontrola --zakres <worktree>/diagnostyka`) zgłasza 7 plików `OPIS.md` do zmiany
   na `README.md` (standard katalogów z 02.10) — sprzeczne z decyzją D8 planu; do rozstrzygnięcia przez agenta
   końcowego lub właściciela. Wpisy `przegladarka/` i `stan_probny.py` w `app/testy/OPIS.md` dodała gałąź zbieranie-uslug.
10. Nie wykonywałem: restartu serwera (tylko okno i odrzucenie złej nazwy), zwolnienia pamięci podręcznej, zatrzymania
    maszyny na żywo (żadna nie działała) ani żadnej akcji na danaco-server.
