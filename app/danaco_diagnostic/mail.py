# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wysyłka wiadomości do właściciela (kody logowania, powiadomienia) przez pocztę firmową: SMTP z STARTTLS i logowaniem.

Hasło konta nadawcy jest czytane z pliku przy każdej wysyłce i nie trafia do dziennika.
"""

import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from pathlib import Path

from .log import dziennik
from .messages import CID_LOGO, Wiadomosc
from .settings import Poczta as UstawieniaPoczty
from .authentication import BladAkcji

CZAS_POLACZENIA_S = 20


class Poczta:
    def __init__(self, ustawienia: UstawieniaPoczty | None, wyslij_smtp=None, logo: Path | None = None) -> None:
        self.ustawienia = ustawienia
        self._wyslij_smtp = wyslij_smtp or self._smtp
        self.logo = logo

    @property
    def dostepna(self) -> bool:
        return self.ustawienia is not None

    def _smtp(self, wiadomosc: EmailMessage) -> None:
        u = self.ustawienia
        haslo = u.plik_hasla.read_text(encoding="utf-8").strip()
        with smtplib.SMTP(u.serwer, u.port, timeout=CZAS_POLACZENIA_S) as polaczenie:
            polaczenie.starttls(context=ssl.create_default_context())
            polaczenie.login(u.nadawca, haslo)
            polaczenie.send_message(wiadomosc)

    def wyslij(self, do: str, wiadomosc_tresc: Wiadomosc) -> None:
        if self.ustawienia is None:
            raise BladAkcji("poczta-niedostepna", "Wysyłka poczty nie jest skonfigurowana na tym serwerze.")
        wiadomosc = EmailMessage()
        wiadomosc["From"] = f"Stan serwerów Danaco <{self.ustawienia.nadawca}>"
        wiadomosc["To"] = do
        wiadomosc["Subject"] = wiadomosc_tresc.temat
        wiadomosc["Date"] = formatdate(time.time(), localtime=False)
        wiadomosc["Message-ID"] = make_msgid(domain=self.ustawienia.nadawca.split("@", 1)[1])
        wiadomosc["Auto-Submitted"] = "auto-generated"
        wiadomosc.set_content(wiadomosc_tresc.tekst)
        wiadomosc.add_alternative(wiadomosc_tresc.html, subtype="html")
        if self.logo is not None and self.logo.is_file():
            wiadomosc.get_payload()[1].add_related(self.logo.read_bytes(), "image", "png", cid=f"<{CID_LOGO}>")
        try:
            self._wyslij_smtp(wiadomosc)
        except (OSError, smtplib.SMTPException) as blad:
            dziennik.blad_zrodla("poczta", blad)
            raise BladAkcji("poczta-niedostepna", "Nie udało się wysłać wiadomości. Spróbuj za chwilę.") from blad
