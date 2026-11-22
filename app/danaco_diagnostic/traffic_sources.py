# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Skąd przyszedł odwiedzający (nagłówek Referer i parametry kampanii) oraz język przeglądarki."""

import re
from urllib.parse import parse_qs, urlsplit

ZRODLO_BEZPOSREDNIO = "bezpośrednio"
ZRODLO_WYSZUKIWARKA = "wyszukiwarka"
ZRODLO_SPOLECZNOSC = "serwis społecznościowy"
ZRODLO_KAMPANIA = "kampania"
ZRODLO_STRONA = "inna strona"
TYPY_ZRODEL = (ZRODLO_BEZPOSREDNIO, ZRODLO_WYSZUKIWARKA, ZRODLO_SPOLECZNOSC, ZRODLO_KAMPANIA, ZRODLO_STRONA)

# Fragment nazwy hosta (po usunięciu „www.”) → nazwa. Sprawdzane kolejno; pierwszy pasujący wygrywa.
_WYSZUKIWARKI: tuple[tuple[re.Pattern[str], str], ...] = tuple((re.compile(wzor), nazwa) for wzor, nazwa in (
    (r"(^|\.)gemini\.google\.com$", "Gemini"),
    (r"(^|\.)google\.(com|[a-z]{2,3}|(co|com)\.[a-z]{2})$", "Google"),
    (r"(^|\.)bing\.com$", "Bing"),
    (r"(^|\.)duckduckgo\.com$", "DuckDuckGo"),
    (r"(^|\.)yahoo\.[a-z.]+$", "Yahoo"),
    (r"(^|\.)yandex\.[a-z.]+$|^ya\.ru$", "Yandex"),
    (r"(^|\.)ecosia\.org$", "Ecosia"),
    (r"(^|\.)baidu\.com$", "Baidu"),
    (r"(^|\.)search\.brave\.com$", "Brave"),
    (r"(^|\.)qwant\.com$", "Qwant"),
    (r"(^|\.)startpage\.com$", "Startpage"),
    (r"(^|\.)onet\.pl$", "Onet"),
    (r"(^|\.)wp\.pl$|^szukaj\.wp\.pl$", "WP"),
    (r"(^|\.)perplexity\.ai$", "Perplexity"),
    (r"(^|\.)chatgpt\.com$|(^|\.)chat\.openai\.com$", "ChatGPT"),
    (r"(^|\.)copilot\.microsoft\.com$", "Copilot"),
))
_SPOLECZNOSCI: tuple[tuple[re.Pattern[str], str], ...] = tuple((re.compile(wzor), nazwa) for wzor, nazwa in (
    (r"(^|\.)facebook\.com$|^fb\.com$|^l\.facebook\.com$|^lm\.facebook\.com$", "Facebook"),
    (r"(^|\.)instagram\.com$", "Instagram"),
    (r"(^|\.)linkedin\.com$|^lnkd\.in$", "LinkedIn"),
    (r"^t\.co$|(^|\.)twitter\.com$|(^|\.)x\.com$", "X"),
    (r"(^|\.)youtube\.com$|^youtu\.be$", "YouTube"),
    (r"(^|\.)reddit\.com$", "Reddit"),
    (r"(^|\.)pinterest\.[a-z.]+$", "Pinterest"),
    (r"(^|\.)tiktok\.com$", "TikTok"),
    (r"(^|\.)whatsapp\.com$|^wa\.me$", "WhatsApp"),
    (r"(^|\.)t\.me$|(^|\.)telegram\.org$", "Telegram"),
))
PARAMETRY_KAMPANII = ("utm_source", "utm_medium", "utm_campaign")
# Identyfikatory kliknięcia dopisywane do adresu przez systemy reklamowe: wystarczy ich obecność, wartości nie są zapisywane.
IDENTYFIKATORY_KLIKNIECIA: tuple[tuple[str, str], ...] = (
    ("gclid", "Google Ads"), ("gbraid", "Google Ads"), ("wbraid", "Google Ads"), ("fbclid", "Facebook"), ("msclkid", "Microsoft Ads"),
)
# Wartości `utm_medium` oznaczające ruch z płatnej reklamy; tylko przy nich `utm_source` jest nazwą systemu reklamowego.
MEDIA_PLATNE = ("cpc", "ppc", "paid", "paidsearch", "paid_search", "paid-search", "cpm", "display", "paid_social", "paidsocial")
SYSTEMY_REKLAMOWE = {
    "google": "Google Ads", "googleads": "Google Ads", "google_ads": "Google Ads", "google-ads": "Google Ads", "adwords": "Google Ads", "google.com": "Google Ads",
    "facebook": "Facebook", "fb": "Facebook", "meta": "Facebook", "instagram": "Facebook", "bing": "Microsoft Ads", "microsoft": "Microsoft Ads", "msn": "Microsoft Ads",
}
# Aplikacje na Androidzie podają jako odsyłacz `android-app://<pakiet>`.
_APLIKACJE_ANDROID: dict[str, tuple[str, str]] = {
    "com.google.android.googlequicksearchbox": (ZRODLO_WYSZUKIWARKA, "Google"),
    "com.facebook.katana": (ZRODLO_SPOLECZNOSC, "Facebook"),
    "com.instagram.android": (ZRODLO_SPOLECZNOSC, "Instagram"),
    "com.linkedin.android": (ZRODLO_SPOLECZNOSC, "LinkedIn"),
    "com.twitter.android": (ZRODLO_SPOLECZNOSC, "X"),
    "org.telegram.messenger": (ZRODLO_SPOLECZNOSC, "Telegram"),
    "com.whatsapp": (ZRODLO_SPOLECZNOSC, "WhatsApp"),
}
_JEZYK = re.compile(r"^\s*([A-Za-z]{2,3})(?:[-_][A-Za-z0-9]{2,8})*\s*(?:;|,|$)")


def _host(adres: str) -> str:
    try:
        host = urlsplit(adres).hostname or ""
    except ValueError:
        return ""
    return host.lower().removeprefix("www.")


def _bez_www(host: str) -> str:
    return host.lower().removeprefix("www.")


def _parametry(uri: str) -> dict[str, list[str]]:
    try:
        return parse_qs(urlsplit(uri).query)
    except ValueError:
        return {}


def _wartosc(parametry: dict[str, list[str]], nazwa: str) -> str:
    return (parametry.get(nazwa) or [""])[0].strip()


def kampania(uri: str) -> str | None:
    """Nazwa źródła kampanii z adresu wejścia: system reklamowy wskazany przez identyfikator kliknięcia (`gclid`, `fbclid`,
    `msclkid`), a bez niego `utm_source` (przy płatnym `utm_medium` sprowadzony do nazwy systemu reklamowego, żeby kampania
    nie rozpadała się na „Google Ads” i „google”), potem `utm_medium` i `utm_campaign`; None, gdy adres nie niesie informacji o kampanii.
    """
    parametry = _parametry(uri)
    if not parametry:
        return None
    for nazwa, system in IDENTYFIKATORY_KLIKNIECIA:
        if _wartosc(parametry, nazwa):
            return system
    zrodlo_utm = _wartosc(parametry, "utm_source")
    if zrodlo_utm:
        platne = _wartosc(parametry, "utm_medium").lower() in MEDIA_PLATNE
        return (SYSTEMY_REKLAMOWE.get(zrodlo_utm.lower()) if platne else None) or zrodlo_utm[:60]
    for nazwa in PARAMETRY_KAMPANII[1:]:
        wartosc = _wartosc(parametry, nazwa)
        if wartosc:
            return wartosc[:60]
    return None


def klik_reklamy(uri: str) -> bool:
    """Czy adres wejścia ma identyfikator kliknięcia reklamy Google (`gclid`, `gbraid`, `wbraid`): ktoś naprawdę kliknął reklamę."""
    parametry = _parametry(uri)
    return any(_wartosc(parametry, nazwa) for nazwa, system in IDENTYFIKATORY_KLIKNIECIA if system == "Google Ads")


def nazwa_kampanii(uri: str) -> str | None:
    """Nazwa kampanii (`utm_campaign`) jako szczegół źródła; osobna od nazwy systemu reklamowego, żeby jedno źródło miało jedną pozycję."""
    wartosc = _wartosc(_parametry(uri), "utm_campaign")
    return wartosc[:60] or None


def _aplikacja_android(odsylacz: str) -> tuple[str, str] | None:
    if not odsylacz.lower().startswith("android-app://"):
        return None
    pakiet = odsylacz[len("android-app://"):].split("/", 1)[0].split("?", 1)[0].lower()
    if not pakiet:
        return None
    return _APLIKACJE_ANDROID.get(pakiet, (ZRODLO_STRONA, pakiet[:100]))


def zrodlo(referer: str, uri_wejscia: str, host_witryny: str) -> tuple[str, str]:
    """(typ, nazwa) źródła wizyty; nazwa to wyszukiwarka, serwis, domena strony albo nazwa kampanii (dla bezpośrednich pusta).

    Odsyłacz z tej samej witryny oznacza wizytę, która zaczęła się po przerwie, więc liczy się jak wejście bezpośrednie.
    """
    nazwa_kampanii = kampania(uri_wejscia)
    if nazwa_kampanii:
        return ZRODLO_KAMPANIA, nazwa_kampanii
    aplikacja = _aplikacja_android(referer) if referer else None
    if aplikacja is not None:
        return aplikacja
    host = _host(referer) if referer else ""
    if not host or host == _bez_www(host_witryny):
        return ZRODLO_BEZPOSREDNIO, ""
    for wzor, nazwa in _WYSZUKIWARKI:
        if wzor.search(host):
            return ZRODLO_WYSZUKIWARKA, nazwa
    for wzor, nazwa in _SPOLECZNOSCI:
        if wzor.search(host):
            return ZRODLO_SPOLECZNOSC, nazwa
    return ZRODLO_STRONA, host[:100]


def jezyk(naglowek: str) -> str:
    """Pierwszy język z nagłówka Accept-Language jako dwie–trzy małe litery (`pl-PL,pl;q=0.9` → `pl`); pusty, gdy brak."""
    trafienie = _JEZYK.match(naglowek or "")
    return trafienie.group(1).lower() if trafienie else ""
