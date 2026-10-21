# config-accounts

## Cel
Widok „Konta modelu” (`#/konta-modelu`): tabela kont modelu (stan i zużycie 5 h / tydzień, odnowienia, skrócony identyfikator organizacji z grupą kont tej samej organizacji, etykieta `@domena` albo adres, liczba pracujących agentów w tle, maska tokenu: prefiks, 4 ostatnie znaki i długość), pełny podgląd tokenu z kopiowaniem po ponownym podaniu hasła Danaco Official (akcja `model-account-reveal`, token w pamięci strony przez minutę), pełne tworzenie nowego tokenu z panelu przez logowanie OAuth (akcje `model-account-oauth-start` — adres logowania Anthropic z PKCE, i `model-account-oauth-finish` — kod wklejony po zalogowaniu jako sekret żądania; wymianę kodu na token, kontrolę API, zapis i rozesłanie do wszystkich kopii na obu serwerach robi pomocnik roota, a wynik to raport per kopia: ścieżka, zapis, restart), pole etykiety konta (zapis w `labels.json` przez rodzaj `model-accounts`), alternatywnie wymiana tokenu wklejonego przez Danaco Official (akcja `model-account-token-set`, sekret żądania poza celem, kontrola jednym zapytaniem API, to samo rozesłanie), pomiar kont na żądanie (`model-account-check`) oraz reguły przełączania kont: kolejność, próg, wiek stanu, interwał, wyłączenie z rotacji, rezerwa dla sesji głównej, przypięcia sesji i etykiety — z podglądem różnic i zapisem przez okno potwierdzenia z hasłem (rodzaj `model-accounts` w `zapisz-zasob-konfiguracji`).

Klocki (etap C2): `resource-state`, `data-table` + `filter-list` (lista kont), `detail-panel` (szczegóły konta, `?panel=`), `section` + `fact-list` (reguły i token), `confirm` („Zmierz teraz”, usuwanie); akcje z hasłem (`model-account-reveal`, `oauth-finish`, `token-set`, zapis reguł) zostają w dawnym oknie akcji, bo `confirm` nie ma pola hasła.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `wspolne/widoki.js` i `wspolne/pakiet-na-zadanie.js` wołają go po wejściu na trasę. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Wejście: wyszukiwarka („Konta modelu”) i odnośnik w karcie Koszty › Konta.
- Publiczny interfejs (eksporty): `widokKontModelu(t)`, `pobierzKontaModelu(t)`.
- Dane: `GET /api/model-accounts` (bez tokenów), `POST /api/danaco-config/podglad-zasobu` (rodzaj `model-accounts`), akcje `model-account-reveal`, `model-account-token-set`, `model-account-oauth-start`, `model-account-oauth-finish`, `model-account-check`, `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-accounts-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-accounts.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-accounts.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odsłonięty token żyje tylko w pamięci strony i znika po minucie albo przyciskiem „Ukryj”. Kod logowania i identyfikator przebiegu żyją w pamięci strony do zakończenia; weryfikator PKCE nigdy nie opuszcza panelu (przebieg wygasa po 15 minutach).
