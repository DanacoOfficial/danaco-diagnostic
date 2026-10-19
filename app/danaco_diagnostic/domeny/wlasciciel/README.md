# app/danaco_diagnostic/domeny/wlasciciel

## Cel
Domena właściciela (warstwa 4): hasło właściciela sprawdzane modułem `haslo.py` z ustawień, limit błędnych haseł i blokada do zmiany hasła,
sesje strony (klucz sesji związany z adresem, godzina bezczynności), jednorazowe tokeny akcji, podpisy HMAC poleceń między serwerami
z adresatem i jednorazowym nonce, logowanie dwuetapowe (klucze dostępu WebAuthn albo kod z e-maila), zmiana zapomnianego hasła,
profil (e-mail, urządzenia, subskrypcje push), powiadomienia Web Push i adresy udanych logowań (ruch własny w odwiedzinach).
Kody błędów domeny: `KODY_BLEDOW` w `__init__.py`. `BladAkcji` (odmowa dla klienta) jest zdefiniowany w `rdzen/bledy.py`;
`uwierzytelnianie.py` reeksportuje go do fali 3, więc stare importy działają, a nowe moduły importują go z `rdzen.bledy`.

## Kto korzysta
- `usluga/kompozycja.py` (składa `Uwierzytelnianie`, `Logowanie`, `Profil`, `KluczeVapid`, `PowiadomieniaPush`), trasy `/api/sesja/*` i `/api/profil/*`
  w `serwer.py`, `akcje.py` i `sasiedzi.py` (podpisy między serwerami), `polecenia/wykonaj_podpisane.py` (`wykonaj-podpisane`), `powiadomienia_alarmow.py`
  (push o alarmach), moduły odwiedzin (adresy właściciela) — w fali 1 przez aliasy w korzeniu pakietu, a `BladAkcji` importuje
  z `uwierzytelnianie` niemal każdy moduł.
- Testy: `app/testy/test_uwierzytelnianie.py`, `test_logowanie.py`, `test_kody_logowania.py`, `test_powiadomienia_push.py`,
  `test_odwiedziny_klasyfikacja.py` (adresy właściciela).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (warstwa 4) | administrator | tak |
| `uwierzytelnianie.py` | reeksport `BladAkcji` (klasa jest w `rdzen/bledy.py`); hasło przez moduł z ustawień, blokada (`blokada-hasla.json`), sesje (zapis do `/run` przy zatrzymaniu), tokeny akcji, logowania wstępne (osobno logowania i resety), odstęp e-maili o resecie, podpisy HMAC i plik `nonce` (warstwa 4) | administrator | tak |
| `logowanie.py` | logowanie dwuetapowe, zmiana zapomnianego hasła, profil i urządzenia, powiadomienia e-mail o zdarzeniach bezpieczeństwa (warstwa 4) | administrator | tak |
| `klucze_dostepu.py` | klucze dostępu WebAuthn: opcje dla przeglądarki, weryfikacja rejestracji i logowania (ES256, RS256 ≥ 2048 bitów); `cryptography` ładowana w chwili użycia (warstwa 4) | administrator | tak |
| `cbor.py` | dekoder CBOR dla odpowiedzi WebAuthn (warstwa 4) | administrator | tak |
| `profil.py` | profil właściciela `wlasciciel.json` (0600): e-mail, urządzenia, subskrypcje push; zapis atomowy (warstwa 4) | administrator | tak |
| `powiadomienia_push.py` | Web Push: szyfrowanie treści (RFC 8291), podpis VAPID (`vapid.key`, 0600), wysyłka do usług push znanych przeglądarek; `cryptography` ładowana w chwili użycia (warstwa 4) | administrator | tak |
| `adresy_wlasciciela.py` | adresy udanych logowań w `adresy-wlasciciela.json` obok bazy odwiedzin (0600, 500 adresów, 180 dni) (warstwa 4) | administrator | tak |

## Sprzątanie
Pliki stanu i sekretów domeny leżą poza katalogiem programu (katalog profilu, stanu i odwiedzin z ustawień): `blokada-hasla.json` znika po zmianie
hasła, `nonce` czyści się przy każdym zapisie (wpisy starsze niż 2 minuty), plik sesji w `/run` jest usuwany po odczycie przy starcie,
`adresy-wlasciciela.json` przycina się do limitów przy zapisie; `wlasciciel.json` i `vapid.key` są trwałe.
