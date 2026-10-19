# konta-modelu

## Cel
Ekran „Konta modelu” (`#/konta-modelu`): tabela kont modelu, klucze dostępu, logowanie do subskrypcji i reguły przełączania kont. Zakres: tabela kont modelu (stan i zużycie 5 h / tydzień, odnowienia, skrócony identyfikator organizacji z grupą kont tej samej organizacji, etykieta `@domena` albo adres, liczba pracujących agentów w tle, maska klucza dostępu: prefiks, 4 ostatnie znaki i długość), pełny podgląd klucza z kopiowaniem po ponownym podaniu hasła Danaco Official (akcja `model-account-reveal`, klucz w pamięci strony przez minutę), tworzenie nowego klucza ze strony przez logowanie do subskrypcji (OAuth; akcje `model-account-oauth-start` — adres logowania Anthropic z PKCE, i `model-account-oauth-finish` — kod wklejony po zalogowaniu jako sekret żądania; wymianę kodu na klucz, kontrolę w usłudze Anthropic, zapis i rozesłanie do wszystkich kopii na wszystkich serwerach robi pomocnik roota, a wynik to raport per kopia: ścieżka, zapis, ponowne uruchomienie), pole etykiety konta (zapis w `labels.json` przez rodzaj `model-accounts`), alternatywnie wymiana klucza wklejonego przez Danaco Official (akcja `model-account-token-set`, sekret żądania poza celem, kontrola jednym zapytaniem do usługi Anthropic, to samo rozesłanie), pomiar kont na żądanie (`model-account-check`) oraz reguły przełączania kont: kolejność, próg, wiek stanu, interwał, wyłączenie z rotacji, rezerwa dla sesji głównej, przypięcia sesji i etykiety — z podglądem różnic i zapisem przez okno potwierdzenia z hasłem (rodzaj `model-accounts` w `zapisz-zasob-konfiguracji`).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: żaden.
- Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `pobierzKontaModelu(t)`
  - `widokKontModelu()`
<!-- koniec -->
- Wywołanie: `wspolne/widoki.js` woła widok przez `wspolne/pakiet-na-zadanie.js` po wejściu na trasę `#/konta-modelu`; arkusz stylów jest w stronie głównej. Wejście: wyszukiwarka („Konta modelu”) i odnośnik w karcie „Konta” ekranu Koszty.
- Dane: `GET /api/model-accounts` (bez kluczy dostępu), `POST /api/danaco-config/podglad-zasobu` (rodzaj `model-accounts`), akcje `model-account-reveal`, `model-account-token-set`, `model-account-oauth-start`, `model-account-oauth-finish`, `model-account-check`, `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `konta-modelu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konta-modelu.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konta-modelu.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odsłonięty klucz dostępu żyje tylko w pamięci strony i znika po minucie albo przyciskiem „Ukryj”. Kod logowania i identyfikator przebiegu żyją w pamięci strony do zakończenia; weryfikator PKCE nigdy nie opuszcza usługi diagnostyki (przebieg wygasa po 15 minutach).
