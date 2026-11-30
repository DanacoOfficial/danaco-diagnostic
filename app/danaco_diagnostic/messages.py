# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Treść wiadomości e-mail do właściciela: wersja tekstowa i HTML w wyglądzie Danaco Group (logo, jasne tło, duży kod).

HTML jest zbudowany z tabel i stylów w atrybutach — tak wyświetlają go poprawnie programy pocztowe (Outlook, Gmail,
poczta w telefonie). Logo jest dołączone do wiadomości (cid), więc widać je bez pobierania obrazów z sieci.
"""

import html
from dataclasses import dataclass

GRANAT = "#131D33"
ZLOTY = "#FDD000"
TLO = "#F5F2EB"
TEKST = "#3B4658"
TEKST_SLABY = "#6B7785"
LINIA = "#E6E1D6"
CID_LOGO = "logo-danaco"


@dataclass(frozen=True)
class Wiadomosc:
    temat: str
    tekst: str
    html: str


def zbuduj(temat: str, tytul: str, akapity: list[str], kod: str | None = None, uwaga: str | None = None,
           przycisk: tuple[str, str] | None = None, tabele: list[list[tuple[str, str]]] | None = None) -> Wiadomosc:
    """Wiadomość z tytułem, akapitami, opcjonalnym kodem (duże cyfry), tabelami (listy par „etykieta, wartość”, po akapitach), przyciskiem (napis, adres)
    i wyróżnioną uwagą na końcu."""
    linie = [tytul, ""]
    if kod:
        linie += [f"Kod: {kod}", ""]
    linie += [*akapity]
    for tabela in tabele or []:
        linie += ["", *(f"{etykieta}: {wartosc}" for etykieta, wartosc in tabela)]
    if przycisk:
        linie += ["", f"{przycisk[0]}: {przycisk[1]}"]
    if uwaga:
        linie += ["", uwaga]
    linie += ["", "—", "Stan serwerów Danaco · https://diagnostyka.danaco-group.pl", "Wiadomość wysłana automatycznie, nie odpowiadaj na nią."]
    e = html.escape
    blok_kodu = (
        f'<tr><td style="padding:8px 40px 24px"><div style="font:600 34px/1 \'Courier New\',monospace;letter-spacing:10px;'
        f'color:{GRANAT};background:{TLO};border:1px solid {LINIA};border-radius:12px;padding:20px 0;text-align:center">{e(kod)}</div></td></tr>'
        if kod else ""
    )
    blok_uwagi = (
        f'<tr><td style="padding:0 40px 28px"><div style="border-left:3px solid {ZLOTY};padding:10px 14px;background:#FFFBEA;'
        f'color:{TEKST};font:400 14px/1.5 Arial,sans-serif">{e(uwaga)}</div></td></tr>'
        if uwaga else ""
    )
    blok_przycisku = (
        f'<tr><td style="padding:6px 40px 26px"><a href="{e(przycisk[1])}" style="display:inline-block;background:{GRANAT};color:#FFFFFF;'
        f'font:600 15px/1 Arial,sans-serif;text-decoration:none;border-radius:10px;padding:14px 22px">{e(przycisk[0])}</a></td></tr>'
        if przycisk else ""
    )
    akapity_html = "".join(
        f'<p style="margin:0 0 14px;color:{TEKST};font:400 15px/1.6 Arial,sans-serif">{e(a)}</p>' for a in akapity
    )
    tabele_html = "".join(
        f'<tr><td style="padding:0 40px 18px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid {LINIA};border-radius:10px;border-collapse:separate">'
        + "".join(
            f'<tr><td style="padding:8px 12px;border-bottom:1px solid {LINIA};color:{TEKST_SLABY};font:600 12px/1.4 Arial,sans-serif;width:30%;vertical-align:top">{e(etykieta)}</td>'
            f'<td style="padding:8px 12px;border-bottom:1px solid {LINIA};color:{TEKST};font:400 14px/1.5 Arial,sans-serif">{e(wartosc)}</td></tr>'
            for etykieta, wartosc in tabela
        )
        + "</table></td></tr>"
        for tabela in tabele or []
    )
    tresc_html = f"""<!doctype html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(temat)}</title></head>
<body style="margin:0;padding:0;background:{TLO}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{TLO};padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#FFFFFF;border:1px solid {LINIA};border-radius:16px">
<tr><td style="padding:28px 40px 8px"><img src="cid:{CID_LOGO}" width="192" height="32" alt="Danaco Group" style="display:block;border:0"></td></tr>
<tr><td style="padding:0 40px"><div style="height:2px;width:40px;background:{ZLOTY};margin:18px 0 14px"></div>
<p style="margin:0 0 6px;color:#7A6100;font:700 11px/1.4 Arial,sans-serif;letter-spacing:2px;text-transform:uppercase">Stan serwerów Danaco</p>
<h1 style="margin:0 0 18px;color:{GRANAT};font:400 26px/1.25 Arial,sans-serif">{e(tytul)}</h1></td></tr>
{blok_kodu}
<tr><td style="padding:0 40px 10px">{akapity_html}</td></tr>
{tabele_html}
{blok_przycisku}
{blok_uwagi}
<tr><td style="padding:18px 40px 26px;border-top:1px solid {LINIA};color:{TEKST_SLABY};font:400 12px/1.6 Arial,sans-serif">
<a href="https://diagnostyka.danaco-group.pl" style="color:{GRANAT}">diagnostyka.danaco-group.pl</a><br>Wiadomość wysłana automatycznie, nie odpowiadaj na nią.</td></tr>
</table></td></tr></table></body></html>"""
    return Wiadomosc(temat, "\n".join(linie) + "\n", tresc_html)
