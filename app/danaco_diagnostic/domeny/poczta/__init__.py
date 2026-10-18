"""Domena poczty: serwer pocztowy Stalwart (klient JMAP i operacje zarządzania wykonywane na serwerze pocztowym) oraz przekazywanie poczty
w Cloudflare (Cloudflare Email Routing). Zlecanie operacji serwerowi pocztowemu z serwera naprawczego: `serwerow.py` (adapter nad poleceniami
zdalnymi, przenoszony osobno).

Moduły domeny nie są tu importowane (cykle importów); `KODY_BLEDOW` to kody odmów tej domeny ze statusami HTTP, scalane przez warstwę HTTP.
"""

from http import HTTPStatus

__all__ = ["KODY_BLEDOW", "cloudflare", "serwerow", "stalwart", "zarzadzanie"]

# Kody zgłaszane przez moduły domeny (`stalwart`, `zarzadzanie`, `cloudflare`, `serwerow`). `konto-nieznane` zgłaszają też konta serwera
# i katalog terminala (ten sam status); `poczta-niedostepna` należy do logowania (SMTP z `wspolne`), nie do tej domeny.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "poczta-nieskonfigurowana": HTTPStatus.SERVICE_UNAVAILABLE,
    "stalwart-niedostepny": HTTPStatus.BAD_GATEWAY,
    "stalwart-odmowa": HTTPStatus.BAD_GATEWAY,
    "stalwart-blad": HTTPStatus.BAD_GATEWAY,
    "konto-nieznane": HTTPStatus.NOT_FOUND,
    "domena-nieznana": HTTPStatus.NOT_FOUND,
    "alias-nieznany": HTTPStatus.NOT_FOUND,
    "wiadomosc-nieznana": HTTPStatus.NOT_FOUND,
    "zalacznik-nieznany": HTTPStatus.NOT_FOUND,
    "konto-chronione": HTTPStatus.CONFLICT,
    "domena-niepusta": HTTPStatus.CONFLICT,
    "cloudflare-brak-tokenu": HTTPStatus.SERVICE_UNAVAILABLE,
    "cloudflare-odmowa": HTTPStatus.BAD_GATEWAY,
    "cloudflare-blad": HTTPStatus.BAD_GATEWAY,
    "cloudflare-niedostepny": HTTPStatus.BAD_GATEWAY,
}
