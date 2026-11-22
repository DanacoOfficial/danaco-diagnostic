# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rozpoznanie programu odwiedzającego po nagłówku User-Agent: urządzenie, system, przeglądarka i roboty.

Robota rozpoznaje się po nazwie w nagłówku; robot wyszukiwarki, który się tak przedstawia, może być jeszcze
potwierdzony odwrotnym DNS (domeny z `Robot.domeny` sprawdza `weryfikacja_robotow`), bo nagłówek wpisze każdy.
Parser jest celowo prosty: wystarcza do podziału na komputer, telefon i tablet oraz kilka najczęstszych systemów
i przeglądarek.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from . import data_center_network as sieci_centrow_danych

RODZAJ_WYSZUKIWARKA = "wyszukiwarka"
RODZAJ_SZTUCZNA_INTELIGENCJA = "sztuczna inteligencja"
RODZAJ_SEO = "analiza SEO"
RODZAJ_SKANER = "skaner"
RODZAJ_NARZEDZIE = "narzędzie"
RODZAJ_PODGLAD = "podgląd linków"
RODZAJ_MONITORING = "monitoring"
RODZAJ_INNY = "inny robot"
RODZAJ_CENTRUM_DANYCH = "centrum danych"
RODZAJ_AUTOMAT_Z_CHMURY = "automat z chmury z przeglądarką"
RODZAJ_PRAWDOPODOBNY_AUTOMAT = "prawdopodobny automat"
RODZAJ_RUCH_WEWNETRZNY = "ruch wewnętrzny"
RODZAJ_UZYTKOWNIK_APLIKACJI = "zalogowany użytkownik aplikacji"
# Wizyta, której nie da się uznać ani za człowieka, ani za automat; liczona osobno i nigdy nie wchodzi do liczby ludzi.
RODZAJ_NIEPEWNY = "niepewny"
# Rodzaje zapisane dawniej w agregatach dni, których wizyt już nie ma, pokazywane pod obecną nazwą.
ZASTAPIONE_RODZAJE = {"możliwy człowiek przez VPN": RODZAJ_AUTOMAT_Z_CHMURY, "Możliwy człowiek przez VPN": "Automat z chmury z przeglądarką"}
RODZAJE_ROBOTOW = (
    RODZAJ_WYSZUKIWARKA, RODZAJ_SZTUCZNA_INTELIGENCJA, RODZAJ_SEO, RODZAJ_SKANER, RODZAJ_NARZEDZIE, RODZAJ_PODGLAD,
    RODZAJ_MONITORING, RODZAJ_CENTRUM_DANYCH, RODZAJ_AUTOMAT_Z_CHMURY, RODZAJ_PRAWDOPODOBNY_AUTOMAT, RODZAJ_RUCH_WEWNETRZNY, RODZAJ_UZYTKOWNIK_APLIKACJI, RODZAJ_INNY,
)

URZADZENIE_KOMPUTER = "komputer"
URZADZENIE_TELEFON = "telefon"
URZADZENIE_TABLET = "tablet"
URZADZENIE_INNE = "inne"


@dataclass(frozen=True)
class Robot:
    nazwa: str
    rodzaj: str
    # Sufiksy nazw hostów z odwrotnego DNS prawdziwego robota; puste = robota nie da się potwierdzić.
    domeny: tuple[str, ...] = ()


@dataclass(frozen=True)
class Agent:
    urzadzenie: str
    system: str
    przegladarka: str
    robot: Robot | None


# Kolejność ma znaczenie: pierwszy pasujący wzorzec (małe litery) wygrywa, więc nazwy szczegółowe stoją przed ogólnymi.
_ROBOTY: tuple[tuple[str, Robot], ...] = (
    # Aplikacja pulpitowa Nexusa i klient Claude wpisują swoją nazwę w User-Agent: ich ruch nie jest odwiedzinami ludzi. Klient Claude to program
    # właściciela, a aplikację Nexusa mogą mieć też klienci, więc nie jest ruchem własnym.
    ("nexusdesktop/", Robot("Aplikacja Nexus", RODZAJ_UZYTKOWNIK_APLIKACJI)),
    ("claude/", Robot("Aplikacja właściciela", RODZAJ_RUCH_WEWNETRZNY)),
    ("googlebot", Robot("Googlebot", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("adsbot-google", Robot("Google Ads", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("mediapartners-google", Robot("Google Ads", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("google-inspectiontool", Robot("Google (inspekcja adresu)", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("storebot-google", Robot("Google (sklepy)", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("googleother", Robot("Google (inne)", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("google-extended", Robot("Google (AI)", RODZAJ_SZTUCZNA_INTELIGENCJA, ("googlebot.com", "google.com"))),
    ("feedfetcher-google", Robot("Google (kanały)", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("google-read-aloud", Robot("Google (czytanie na głos)", RODZAJ_WYSZUKIWARKA, ("googlebot.com", "google.com"))),
    ("chrome-lighthouse", Robot("Lighthouse", RODZAJ_NARZEDZIE)),
    ("bingpreview", Robot("Bing (podgląd)", RODZAJ_WYSZUKIWARKA, ("search.msn.com",))),
    ("bingbot", Robot("Bingbot", RODZAJ_WYSZUKIWARKA, ("search.msn.com",))),
    ("msnbot", Robot("Bingbot", RODZAJ_WYSZUKIWARKA, ("search.msn.com",))),
    ("adidxbot", Robot("Bing Ads", RODZAJ_WYSZUKIWARKA, ("search.msn.com",))),
    ("yandex", Robot("Yandex", RODZAJ_WYSZUKIWARKA, ("yandex.ru", "yandex.net", "yandex.com"))),
    ("baiduspider", Robot("Baidu", RODZAJ_WYSZUKIWARKA, ("baidu.com", "baidu.jp"))),
    ("duckduckbot", Robot("DuckDuckGo", RODZAJ_WYSZUKIWARKA)),
    ("duckassistbot", Robot("DuckDuckGo (asystent)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("applebot", Robot("Applebot", RODZAJ_WYSZUKIWARKA, ("applebot.apple.com",))),
    ("petalbot", Robot("PetalBot", RODZAJ_WYSZUKIWARKA, ("petalsearch.com", "aspiegel.com"))),
    ("slurp", Robot("Yahoo", RODZAJ_WYSZUKIWARKA, ("crawl.yahoo.net",))),
    ("seznambot", Robot("Seznam", RODZAJ_WYSZUKIWARKA, ("seznam.cz",))),
    ("sogou", Robot("Sogou", RODZAJ_WYSZUKIWARKA)),
    ("360spider", Robot("360 Search", RODZAJ_WYSZUKIWARKA)),
    ("qwantify", Robot("Qwant", RODZAJ_WYSZUKIWARKA)),
    ("mojeekbot", Robot("Mojeek", RODZAJ_WYSZUKIWARKA)),
    ("coccocbot", Robot("Cốc Cốc", RODZAJ_WYSZUKIWARKA)),
    ("naver", Robot("Naver", RODZAJ_WYSZUKIWARKA)),
    ("ia_archiver", Robot("Internet Archive", RODZAJ_INNY)),
    ("archive.org_bot", Robot("Internet Archive", RODZAJ_INNY)),
    ("gptbot", Robot("GPTBot (OpenAI)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("chatgpt-user", Robot("ChatGPT", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("oai-searchbot", Robot("OpenAI (wyszukiwanie)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("claudebot", Robot("ClaudeBot (Anthropic)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("claude-web", Robot("Claude (Anthropic)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("claude-user", Robot("Claude (Anthropic)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("claude-searchbot", Robot("Claude (Anthropic)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("anthropic-ai", Robot("Anthropic", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("perplexity", Robot("Perplexity", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("ccbot", Robot("Common Crawl", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("amazonbot", Robot("Amazonbot", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("bytespider", Robot("Bytespider (ByteDance)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("meta-externalagent", Robot("Meta (AI)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("facebookbot", Robot("Meta (AI)", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("cohere", Robot("Cohere", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("diffbot", Robot("Diffbot", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("imagesiftbot", Robot("ImagesiftBot", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("timpibot", Robot("Timpibot", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("omgili", Robot("Omgili", RODZAJ_SZTUCZNA_INTELIGENCJA)),
    ("ahrefsbot", Robot("Ahrefs", RODZAJ_SEO)),
    ("ahrefssiteaudit", Robot("Ahrefs", RODZAJ_SEO)),
    ("semrushbot", Robot("Semrush", RODZAJ_SEO)),
    ("mj12bot", Robot("Majestic", RODZAJ_SEO)),
    ("dotbot", Robot("Moz (DotBot)", RODZAJ_SEO)),
    ("rogerbot", Robot("Moz (Rogerbot)", RODZAJ_SEO)),
    ("blexbot", Robot("BLEXBot", RODZAJ_SEO)),
    ("dataforseobot", Robot("DataForSEO", RODZAJ_SEO)),
    ("serpstatbot", Robot("Serpstat", RODZAJ_SEO)),
    ("seekportbot", Robot("Seekport", RODZAJ_SEO)),
    ("screaming frog", Robot("Screaming Frog", RODZAJ_SEO)),
    ("zoominfobot", Robot("ZoomInfo", RODZAJ_SEO)),
    ("barkrowler", Robot("Babbar", RODZAJ_SEO)),
    ("megaindex", Robot("MegaIndex", RODZAJ_SEO)),
    ("forestengine", Robot("ForestEngine", RODZAJ_SEO)),
    ("censys", Robot("Censys", RODZAJ_SKANER)),
    ("zgrab", Robot("zgrab", RODZAJ_SKANER)),
    ("masscan", Robot("masscan", RODZAJ_SKANER)),
    ("nmap", Robot("Nmap", RODZAJ_SKANER)),
    ("nuclei", Robot("Nuclei", RODZAJ_SKANER)),
    ("sqlmap", Robot("sqlmap", RODZAJ_SKANER)),
    ("nikto", Robot("Nikto", RODZAJ_SKANER)),
    ("expanse", Robot("Palo Alto Expanse", RODZAJ_SKANER)),
    ("netsystemsresearch", Robot("Net Systems Research", RODZAJ_SKANER)),
    ("internet-measurement", Robot("Internet Measurement", RODZAJ_SKANER)),
    ("l9explore", Robot("LeakIX", RODZAJ_SKANER)),
    ("l9tcpid", Robot("LeakIX", RODZAJ_SKANER)),
    ("leakix", Robot("LeakIX", RODZAJ_SKANER)),
    ("shodan", Robot("Shodan", RODZAJ_SKANER)),
    ("facebookexternalhit", Robot("Facebook (podgląd)", RODZAJ_PODGLAD)),
    ("facebookcatalog", Robot("Facebook (podgląd)", RODZAJ_PODGLAD)),
    ("twitterbot", Robot("X (podgląd)", RODZAJ_PODGLAD)),
    ("slackbot", Robot("Slack (podgląd)", RODZAJ_PODGLAD)),
    ("slack-imgproxy", Robot("Slack (podgląd)", RODZAJ_PODGLAD)),
    ("linkedinbot", Robot("LinkedIn (podgląd)", RODZAJ_PODGLAD)),
    ("whatsapp", Robot("WhatsApp (podgląd)", RODZAJ_PODGLAD)),
    ("telegrambot", Robot("Telegram (podgląd)", RODZAJ_PODGLAD)),
    ("discordbot", Robot("Discord (podgląd)", RODZAJ_PODGLAD)),
    ("skypeuripreview", Robot("Skype (podgląd)", RODZAJ_PODGLAD)),
    ("pinterestbot", Robot("Pinterest (podgląd)", RODZAJ_PODGLAD)),
    ("embedly", Robot("Embedly (podgląd)", RODZAJ_PODGLAD)),
    ("danaco-diagnostic", Robot("Diagnostyka Danaco", RODZAJ_MONITORING)),
    ("uptimerobot", Robot("UptimeRobot", RODZAJ_MONITORING)),
    ("pingdom", Robot("Pingdom", RODZAJ_MONITORING)),
    ("statuscake", Robot("StatusCake", RODZAJ_MONITORING)),
    ("betteruptime", Robot("Better Uptime", RODZAJ_MONITORING)),
    ("site24x7", Robot("Site24x7", RODZAJ_MONITORING)),
    ("uptime-kuma", Robot("Uptime Kuma", RODZAJ_MONITORING)),
    ("zabbix", Robot("Zabbix", RODZAJ_MONITORING)),
    ("nagios", Robot("Nagios", RODZAJ_MONITORING)),
    ("check_http", Robot("Nagios", RODZAJ_MONITORING)),
    ("go-http-client", Robot("Go (biblioteka HTTP)", RODZAJ_NARZEDZIE)),
    ("python-requests", Robot("Python (requests)", RODZAJ_NARZEDZIE)),
    ("python-urllib", Robot("Python (urllib)", RODZAJ_NARZEDZIE)),
    ("python-httpx", Robot("Python (httpx)", RODZAJ_NARZEDZIE)),
    ("aiohttp", Robot("Python (aiohttp)", RODZAJ_NARZEDZIE)),
    ("scrapy", Robot("Scrapy", RODZAJ_NARZEDZIE)),
    ("curl/", Robot("curl", RODZAJ_NARZEDZIE)),
    ("wget/", Robot("Wget", RODZAJ_NARZEDZIE)),
    ("libwww-perl", Robot("Perl (libwww)", RODZAJ_NARZEDZIE)),
    ("okhttp", Robot("OkHttp", RODZAJ_NARZEDZIE)),
    ("java/", Robot("Java", RODZAJ_NARZEDZIE)),
    ("apache-httpclient", Robot("Apache HttpClient", RODZAJ_NARZEDZIE)),
    ("node-fetch", Robot("Node.js (fetch)", RODZAJ_NARZEDZIE)),
    ("axios/", Robot("Node.js (axios)", RODZAJ_NARZEDZIE)),
    ("undici", Robot("Node.js (undici)", RODZAJ_NARZEDZIE)),
    ("headlesschrome", Robot("Chrome bez okna", RODZAJ_NARZEDZIE)),
    ("phantomjs", Robot("PhantomJS", RODZAJ_NARZEDZIE)),
    ("puppeteer", Robot("Puppeteer", RODZAJ_NARZEDZIE)),
    ("playwright", Robot("Playwright", RODZAJ_NARZEDZIE)),
    ("selenium", Robot("Selenium", RODZAJ_NARZEDZIE)),
    ("postmanruntime", Robot("Postman", RODZAJ_NARZEDZIE)),
    ("insomnia", Robot("Insomnia", RODZAJ_NARZEDZIE)),
    ("httpie", Robot("HTTPie", RODZAJ_NARZEDZIE)),
)
# Nazwa robota, o którym UA niczego nie mówi poza słowem „bot”, „crawler” albo „spider”.
_OGOLNY_ROBOT = re.compile(r"[a-z]bot[/;)\s-]|bot$|(?<![a-z])bot(?![a-z])|crawl|spider|scraper|fetcher|monitor|checker|probe|scanner|http[-_ ]?client")
_BRAK_AGENTA = Robot("Bez nazwy programu", RODZAJ_NARZEDZIE)
_NIEPELNY_NAGLOWEK = Robot("Nagłówek przeglądarki bez szczegółów", RODZAJ_INNY)
_INNY_ROBOT = Robot("Inny robot", RODZAJ_INNY)

_PRZEGLADARKI: tuple[tuple[str, str], ...] = (
    ("edg/", "Edge"), ("edga/", "Edge"), ("edgios/", "Edge"), ("edge/", "Edge"),
    ("opr/", "Opera"), ("opera", "Opera"), ("samsungbrowser", "Samsung Internet"), ("yabrowser", "Yandex Browser"),
    ("ucbrowser", "UC Browser"), ("vivaldi", "Vivaldi"), ("ddg/", "DuckDuckGo"), ("firefox/", "Firefox"), ("fxios", "Firefox"),
    ("crios", "Chrome"), ("chrome/", "Chrome"), ("chromium", "Chrome"), ("msie", "Internet Explorer"), ("trident/", "Internet Explorer"),
    ("safari/", "Safari"),
)


def _system(ua: str) -> str:
    if "windows phone" in ua:
        return "Windows Phone"
    if "android" in ua:
        return "Android"
    if "iphone" in ua or "ipad" in ua or "ipod" in ua:
        return "iOS"
    if "windows" in ua:
        return "Windows"
    if "cros" in ua:
        return "ChromeOS"
    if "mac os x" in ua or "macintosh" in ua:
        return "macOS"
    if "linux" in ua or "x11" in ua:
        return "Linux"
    return "Inny"


def _urzadzenie(ua: str) -> str:
    if "ipad" in ua or "tablet" in ua or ("android" in ua and "mobile" not in ua):
        return URZADZENIE_TABLET
    if "iphone" in ua or "ipod" in ua or "windows phone" in ua or "mobile" in ua:
        return URZADZENIE_TELEFON
    if any(slowo in ua for slowo in ("windows", "macintosh", "mac os x", "cros", "x11", "linux")):
        return URZADZENIE_KOMPUTER
    return URZADZENIE_INNE


def _przegladarka(ua: str) -> str:
    for fragment, nazwa in _PRZEGLADARKI:
        if fragment in ua:
            return nazwa
    return "Inna"


def _robot(ua: str) -> Robot | None:
    if not ua.strip() or ua.strip() == "-":
        return _BRAK_AGENTA
    if ua.strip() == "mozilla/5.0":
        # Prawdziwa przeglądarka podaje po tym ciągu system i engine renderowania; sam ciąg wpisują skrypty.
        return _NIEPELNY_NAGLOWEK
    for fragment, robot in _ROBOTY:
        if fragment in ua:
            return robot
    if _OGOLNY_ROBOT.search(ua):
        return _INNY_ROBOT
    if "mozilla/" not in ua and _przegladarka(ua) == "Inna":
        # Każda współczesna przeglądarka zaczyna nagłówek od „Mozilla/” (stara Opera jest rozpoznawana po nazwie);
        # bez tego to program lub skrypt, np. „ekancelaria-alarm” czy „domain-harvester/dev”, a nie człowiek.
        return _INNY_ROBOT
    return None


@lru_cache(maxsize=20000)
def rozpoznaj(user_agent: str) -> Agent:
    ua = user_agent.lower()
    robot = _robot(ua)
    if robot is not None:
        return Agent(URZADZENIE_INNE, "Inny", "Robot", robot)
    return Agent(_urzadzenie(ua), _system(ua), _przegladarka(ua), None)


NAZWA_CENTRUM_DANYCH = "Automat z centrum danych"
NAZWA_AUTOMAT_Z_CHMURY = "Automat z chmury z przeglądarką"
NAZWA_PRAWDOPODOBNY_AUTOMAT = "Przeglądarka bez pobranych zasobów strony"
NAZWA_RUCH_WEWNETRZNY = "Ruch własny"
NAZWA_ROTACJA_PRZEGLADAREK = "Automat zmieniający przeglądarki"
NAZWA_MASOWE_POBIERANIE = "Automat pobierający setki stron"
NAZWA_UZYTKOWNIK_APLIKACJI = "Zalogowany użytkownik aplikacji"
NAZWA_NIEPEWNY_ZAGRANICZNY = "Zagraniczne wejście bezpośrednie"
NAZWA_NIEPEWNY_NAWIGACJA = "Tylko nagłówek nawigacji"
NAZWA_NIEPEWNY_BEZ_DOWODU = "Wiele odsłon bez dowodu przeglądarki"


def ruch_z_centrum_danych(asn: int | None, zasoby: bool) -> tuple[str, str] | None:
    """(nazwa, rodzaj) wizyty przeglądarki z sieci centrum danych albo None, gdy sieć nie jest centrum danych.

    Przeglądarka z sieci chmury, która pobrała też pliki strony, to w praktyce automat z prawdziwą przeglądarką
    (sprawdzanie stron, skanowanie po wydaniu certyfikatu, pobieranie podglądów); ma osobny rodzaj, ale nie jest liczona
    jako człowiek. Sam nagłówek przeglądarki nie wystarcza, bo wpisuje go każdy skrypt.
    """
    if not sieci_centrow_danych.z_centrum_danych(asn):
        return None
    if zasoby:
        return NAZWA_AUTOMAT_Z_CHMURY, RODZAJ_AUTOMAT_Z_CHMURY
    return NAZWA_CENTRUM_DANYCH, RODZAJ_CENTRUM_DANYCH
