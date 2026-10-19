# Poczta
Zakładka „Poczta” (`#/poczta`) zarządza serwerem pocztowym Stalwart 0.16 (usługa `danaco-poczta` na danaco-server) i przekazywaniem w Cloudflare.
- Strony: przegląd domen z kontami (rozmiar, limit, aliasy, stan, szukanie), konto (`#/poczta/konto/<id>`: hasło, limit, aliasy, wyłączenie, usunięcie),
  domena (`#/poczta/domena/<id>`: rekordy DNS MX, SPF, DKIM, DMARC do ustawienia u dostawcy domeny, usunięcie) i skrzynka (`#/poczta/skrzynka/<id>`: foldery,
  wiadomości, treść, załączniki; tylko do odczytu, treść HTML w ramce `sandbox` bez skryptów i bez obrazów z internetu).
- Hasło nowego konta albo zmienione generuje program (20 znaków) i pokazuje raz do skopiowania; hasło wpisane przez właściciela (pole ukryte, z przyciskiem „Pokaż hasło”) nie wraca na stronę.
  Hasła nie trafiają do dziennika akcji, dzienników systemowych ani odpowiedzi poza tą jedną. Usunięcie konta i domeny to ostrzeżenie z przyciskami „Usuń … na stałe” i „Anuluj”; adresu ani nazwy nie trzeba przepisywać, a usługa niczego takiego nie sprawdza.
  Konto administracyjne serwera pocztowego, którego używa diagnostyka, można zmienić (odmowa tylko techniczna, gdy diagnostyka nie ma jego hasła), a domenę z kontami albo aliasami można usunąć dopiero po ich usunięciu.
  Wyłączone konto nie może się zalogować (uprawnienie `authenticate`), ale nadal przyjmuje pocztę. Rekordów DNS program nie zmienia.
- Architektura: API Stalwarta (JMAP z obiektami `x:Domain`, `x:Account`, port 2580) słucha tylko na pętli zwrotnej danaco-server. Serwer naprawczy zleca operacje
  poleceniem `danaco-diagnostic poczta <operacja> -` (parametry, także hasła, tylko na standardowym wejściu: argumenty trafiłyby do dziennika sudo i systemd oraz na listę procesów) tym samym mechanizmem co eksplorator plików (lokalnie `systemd-run`, na innym serwerze Danaco SSH i `sudo -n`);
  żaden nowy port nie jest otwarty. Konto `admin` Stalwarta i jego hasło (`plik_hasla`, 0600) czyta tylko to polecenie. Każda trasa `/api/poczta/*` wymaga sesji,
  a każda zmiana trafia do dziennika akcji (adresy i identyfikatory, bez haseł).
- Ustawienia: sekcja `zarzadzanie_poczta` (`serwer`, `adres_api`, `uzytkownik`, `plik_hasla`, `plik_tokenu_cloudflare`); instalator dopisuje ją do żywych ustawień z pliku startowego.
- Cloudflare Email Routing (domeny bez skrzynek, np. e-kancelaria.app): reguły przekazywania (lista, dodanie, usunięcie) i adresy docelowe w strefach widocznych dla klucza dostępu.
  Klucz dostępu Cloudflare leży w pliku `plik_tokenu_cloudflare` (0600, root) i musi mieć uprawnienia „Zone: Read”, „Email Routing Rules: Edit” (strefa) i „Email Routing Addresses: Edit” (konto).
  Bez klucza dostępu strona pokazuje, gdzie go wpisać; konta pocztowe działają niezależnie.
