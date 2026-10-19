"""Limity warstwy HTTP: rozmiary treści żądań, czasy operacji na serwerach, liczba połączeń i długości wpisów dziennika.

Wartości w tym pliku są jedynym miejscem prawdy. Moduły domen nie są tu importowane: zależności od limitów domen (np. czas kopiowania plików
plus zapas na połączenie SSH) są zapisane jako liczby, a zgodność z domenami pilnuje `testy/test_http_rejestr.py`."""

# --- połączenia ---------------------------------------------------------------------------------------------------------------
# Najwyżej tyle połączeń obsługiwanych naraz przez jeden serwer; nadmiarowe są zamykane bez odpowiedzi (Caddy i strona ponawiają żądanie).
MAKS_POLACZEN = 64
# Czas bezczynności połączenia, po którym wątek obsługi żądania kończy pracę.
LIMIT_CZASU_POLACZENIA_S = 20

# --- rozmiary treści żądań ------------------------------------------------------------------------------------------------------
# Zwykłe żądanie JSON ze strony.
MAKS_TRESC_B = 16 * 1024
# Zapis pliku tekstowego z eksploratora: do 2 MiB tekstu, w JSON nawet kilka razy więcej przez znaki ucieczki.
# Caddy przepuszcza w tej trasie 12 MB (12 000 000 B); limit usługi jest mniejszy, więc odmowę zawsze daje usługa z czytelnym komunikatem.
MAKS_TRESC_ZAPISU_B = 11 * 1000 * 1000
# Caddy przepuszcza w trasach asystenta pytania i mowy 64 KB (65 536 B), więc pytanie z opisem ekranu musi się w tym zmieścić;
# nagranie do rozpoznania ma w Caddy osobny limit 8 MB (8 000 000 B), a usługa przyjmuje mniej, żeby odmowę dawała ona, a nie Caddy.
MAKS_TRESC_ASYSTENTA_B = 60 * 1000
MAKS_NAGRANIA_ASYSTENTA_B = 7 * 1000 * 1000
# Plik dołączony do rozmowy z asystentem: do 5 MB; trasa wymaga w Caddy osobnego limitu treści (jak nagranie), bo pozostałe mają 64 KB.
MAKS_ZALACZNIKA_ASYSTENTA_B = 5 * 1000 * 1000
# Po odmowie wysłanej przed odczytem treści usługa porzuca nieprzeczytaną treść najwyżej do tej granicy (trzykrotność największego załącznika).
MAKS_ODRZUCANEJ_TRESCI_B = 15 * 1000 * 1000
# Podgląd zmiany treści instrukcji, bloków i polityki serwera: ta sama granica Caddy (64 KB); największy blok wspólny (zasady nexusa) ma 37 KB.
MAKS_TRESC_KONFIGURACJI_B = 60 * 1000
# Wpisanie do terminala: do 32 KiB bajtów w base64 w JSON, czyli poniżej granicy 64 KB w Caddy.
MAKS_TRESC_TERMINALA_B = 60 * 1000
# Identyfikator strony albo usługi w adresie szczegółów stron.
MAKS_DLUGOSC_ID_CELU = 300

# --- dziennik akcji: długości wpisów ----------------------------------------------------------------------------------------
# Katalog startowy terminala w dzienniku odmów: tyle, ile pomieści ścieżka systemu (dłuższy i tak zostaje odrzucony).
MAKS_KATALOG_W_DZIENNIKU = 4096
# Pakowanie zaznaczonych: do dziennika akcji trafia początek listy nazw i ich liczba.
MAKS_NAZW_W_DZIENNIKU = 50
# Widok surowy historii napraw: domyślna liczba wpisów.
LIMIT_SUROWEGO_DZIENNIKA = 30

# --- czasy operacji na serwerach (sekundy) ----------------------------------------------------------------------------------
LIMIT_WYSYLANIA_S = 600
LIMIT_SZUKANIA_S = 60
LIMIT_KOSZA_S = 60
LIMIT_PRZYWRACANIA_S = 3700
LIMIT_PODGLADU_UPRAWNIEN_S = 130
LIMIT_ZMIANY_UPRAWNIEN_S = 1100
LIMIT_ODCZYTU_PUNKTU_S = 120
# Limity usługi są większe od limitów operacji na serwerze docelowym o czas na połączenie SSH i odpowiedź; liczby poniżej to limit domeny
# (właściwości, kopiowanie, pakowanie, montowanie punktu kopii) powiększony o zapas — test sprawdza zgodność z tymi limitami.
LIMIT_ROZMIARU_KATALOGU_S = 70.0
LIMIT_SUMY_PLIKU_S = 300.0
LIMIT_KOPIOWANIA_PLIKOW_S = 1900
LIMIT_PAKOWANIA_PLIKOW_S = 1000
LIMIT_MONTOWANIA_PUNKTU_S = 360.0
# Operacje repozytorium konfiguracji: odczyty i kontrola trwają krótko; zapis, cofnięcie i wdrożenie dostają czas testów i narzędzi wdrożenia.
LIMIT_KONFIGURACJI_S = 120
LIMIT_DODATKOWY_KONFIGURACJI_S = 60
