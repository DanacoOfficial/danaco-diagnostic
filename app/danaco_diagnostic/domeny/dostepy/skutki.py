"""Skutki zmiany modelu dostępów w repozytorium danaco-config: z modelu (`dostepy.Model`) i bieżących plików powstają nowe treści plików.

Generator jest czystą funkcją treści (bez systemu i bez git), więc ten sam wynik daje podgląd i zapis. Co powstaje:
* `accounts.tsv` — wiersze kont technicznych z modelu (rodzaj `program`, gid = uid, `dom=` i opcje); istniejący wiersz tego samego konta
  na tym samym serwerze jest zastępowany, innych wierszy generator nie dotyka i niczego nie usuwa (konto usuwa się osobną decyzją);
* `keys.tsv`, `keys/<id>.pub` i `authorized-keys.tsv` — klucze wynikające z modelu (`dostepy.klucze_modelu`), gdy ich klucz publiczny jest znany
  (wygenerowany na serwerze źródłowym); klucz założony kiedyś ekranem, którego model już nie wymaga, dostaje stan `do-usuniecia`, a jego wpisy
  `authorized-keys.tsv` znikają (to odbiera dostęp przy następnym wdrożeniu kluczy);
* polecenia kont technicznych (`remote-commands.tsv`, gdy ekran je zmienia) i sudoers kont technicznych wynikające z ich wierszy `sudo -n …`
  (plik zmienia się tylko, gdy zmienia się lista poleceń sudo) oraz ich wiersze w manifeście wdrożenia;
* `AllowUsers` i `Match User` (blok ForceCommand) w pliku dostępu SSH kont technicznych każdego serwera, `AllowUsers` konta Danaco Official w osobnym pliku;
* `pc-access.tsv`: dostęp konta asystenta panelu i kont z przełącznika do wspólnego klucza komputera (`dostep` tak/nie, kto i kiedy zmienił);
* plik ssh_config Danaco Official każdego serwera (aliasy pozostałych serwerów i komputera; do komputera przez ProxyCommand z kontrolą pc-access.tsv) i jego wiersz w manifeście;
* wpisy (`wpisy` automatów i asystenta): wybrane konto, klucz albo pole asystenta w ustawieniach programów (JSON, `klucz: wartość`,
  `KLUCZ = "wartość"`, `KLUCZ=wartość`, RunAs w sudoers, `User` i `IdentityFile` w ssh_config).
"""

import copy
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from ... import config_git
from . import model as d
from ...uwierzytelnianie import BladAkcji

NAGLOWEK_KLUCZY = ("id", "typ", "odcisk", "konto", "plik_prywatny", "cel", "komentarz", "stan", "uwagi")
PRZEDROSTEK_KONFIGURACJI_SERWERA = "danaco-server-config/"
OPIS_WYGENEROWANEGO = "Wygenerowane z danaco-config: {sciezka} — wdraża danaco-config-deploy (kopia); nie edytować na serwerze, zmiana w repozytorium."


@dataclass(frozen=True)
class KluczPubliczny:
    linia: str
    odcisk: str


@dataclass
class Skutki:
    pliki: dict[str, str]
    brakujace: list[d.Klucz]
    klucze: list[d.Klucz]
    wycofane: list[str] = field(default_factory=list)
    miejsca: list[str] = field(default_factory=list)
    # Wszystkie pliki, które generator przeczytał (także niezmienione): ich wersja chroni zapis przed równoczesną zmianą.
    czytane: list[str] = field(default_factory=list)
    uwagi: list[str] = field(default_factory=list)


Czytaj = Callable[[str], str | None]


def _rozwin(wzor: str, **wartosci: str) -> str:
    wynik = wzor
    for nazwa, wartosc in wartosci.items():
        wynik = wynik.replace("{" + nazwa + "}", wartosc)
    if "{" in wynik or "}" in wynik:
        raise BladAkcji("zle-zadanie", f"Model dostępów: ścieżka „{wzor}” ma nieznane pole w nawiasach klamrowych.")
    return wynik


def _sciezka_serwera(wzor: str, s: d.Serwer, **inne: str) -> str:
    return _rozwin(wzor, serwer=s.nazwa, katalog=s.katalog, **inne)


class _Pliki:
    """Treści plików repozytorium w trakcie budowy: odczyt raz, kolejne zmiany na bieżącej treści."""

    def __init__(self, czytaj: Czytaj) -> None:
        self._czytaj = czytaj
        self.poczatkowe: dict[str, str | None] = {}
        self.biezace: dict[str, str | None] = {}

    def tekst(self, sciezka: str) -> str | None:
        if sciezka not in self.biezace:
            self.poczatkowe[sciezka] = self.biezace[sciezka] = self._czytaj(sciezka)
        return self.biezace[sciezka]

    def wymagany(self, sciezka: str) -> str:
        tekst = self.tekst(sciezka)
        if tekst is None:
            raise BladAkcji("cel-niedozwolony", f"Brak pliku {sciezka} w repozytorium konfiguracji, a model dostępów go wskazuje.")
        return tekst

    def ustaw(self, sciezka: str, tresc: str) -> None:
        self.tekst(sciezka)
        self.biezace[sciezka] = tresc

    def zmienione(self) -> dict[str, str]:
        return {s: t for s, t in self.biezace.items() if t is not None and t != self.poczatkowe.get(s)}


def _wiersze(tekst: str) -> list[str]:
    return tekst.splitlines()


def _zloz(wiersze: list[str]) -> str:
    return "\n".join(wiersze) + "\n"


# --- accounts.tsv ------------------------------------------------------------------------------------------------------------------


def wiersz_konta(k: d.KontoTechniczne, s: d.Serwer) -> str:
    opcje = ",".join([f"dom={_sciezka_serwera(k.dom, s)}", *k.opcje])
    return "\t".join([s.katalog, k.nazwa, str(k.uid), str(k.uid), "", k.opis, "program", opcje])


def _konta(m: d.Model, p: _Pliki) -> None:
    sciezka = m.pliki.konta
    wiersze = _wiersze(p.wymagany(sciezka))
    for k in m.konta_techniczne:
        for nazwa in k.serwery:
            s = m.serwery[nazwa]
            nowy = wiersz_konta(k, s)
            indeks = next((i for i, w in enumerate(wiersze) if not w.startswith("#") and w.split("\t")[:2] == [s.katalog, k.nazwa] and w.split("\t")[6:7] == ["program"]), None)
            if indeks is not None:
                # Istniejący wiersz (opis, dom, opcje) prowadzą sesje kont; ekran pilnuje tylko numeru.
                pola = wiersze[indeks].split("\t")
                if pola[2:4] != [str(k.uid), str(k.uid)]:
                    raise BladAkcji("cel-niedozwolony", f"Konto {k.nazwa} na {s.nazwa} ma w {sciezka} numer {pola[2]}, a model dostępów {k.uid}.")
                continue
            if indeks is None:
                zajety = next((w for w in wiersze if not w.startswith("#") and len(w.split("\t")) > 3 and w.split("\t")[0] == s.katalog and str(k.uid) in (w.split("\t")[2], w.split("\t")[3])
                               and w.split("\t")[1] != k.nazwa), None)
                if zajety is not None:
                    nazwa_zajetego = zajety.split("\t")[1]
                    raise BladAkcji("cel-niedozwolony", f"Numer {k.uid} konta {k.nazwa} jest już zajęty na {s.nazwa} w {sciezka}: {nazwa_zajetego}.")
                wiersze.append(nowy)
    p.ustaw(sciezka, _zloz(wiersze))


# --- klucze: keys.tsv, keys/<id>.pub, authorized-keys.tsv ------------------------------------------------------------------------


def _wiersz_klucza(m: d.Model, k: d.Klucz, pub: KluczPubliczny) -> list[str]:
    return [k.id, f"ssh-{m.typ_klucza}", pub.odcisk, f"{m.serwery[k.zrodlo].katalog}:{k.wlasciciel}", m.sciezka_klucza(k.id), k.opis, k.komentarz, "zostaje", d.ZNACZNIK_EKRANU]


def _serwer_autoryzacji(m: d.Model, k: d.Klucz) -> str:
    return d.CEL_KOMPUTER if k.cel_serwer == d.CEL_KOMPUTER else m.serwery[k.cel_serwer].katalog


def _klucze(m: d.Model, p: _Pliki, publiczne: dict[str, KluczPubliczny]) -> tuple[list[d.Klucz], list[str]]:
    potrzebne = d.klucze_modelu(m)
    if any(WZOR_SIECI.search(k.opcje) for k in potrzebne):
        # Odwołania {siec:…} rozwija generator kluczy przy wdrożeniu: każda sieć musi być w networks.tsv już teraz.
        if not m.pliki.sieci or p.tekst(m.pliki.sieci) is None:
            raise BladAkcji("cel-niedozwolony", "Opcje kluczy odwołują się do sieci z networks.tsv, a tego rejestru nie ma w repozytorium konfiguracji.")
        sieci = czytaj_sieci(p.tekst(m.pliki.sieci))
        for k in potrzebne:
            rozwin_sieci(k.opcje, sieci)
    znane = [k for k in potrzebne if k.id in publiczne]
    brakujace = [k for k in potrzebne if k.id not in publiczne]
    potrzebne_id = {k.id for k in potrzebne}

    rejestr = _wiersze(p.wymagany(m.pliki.klucze))
    pozycje = {w.split("\t")[0]: i for i, w in enumerate(rejestr) if w and not w.startswith("#")}
    wycofane: list[str] = []
    for i, w in enumerate(rejestr):
        pola = w.split("\t")
        if w.startswith("#") or len(pola) < 9 or pola[0] == "id":
            continue
        if d.ZNACZNIK_EKRANU in pola[8] and pola[0] not in potrzebne_id and pola[7] != "do-usuniecia":
            pola[7] = "do-usuniecia"
            rejestr[i] = "\t".join(pola)
            wycofane.append(pola[0])
    for k in znane:
        nowy = "\t".join(_wiersz_klucza(m, k, publiczne[k.id]))
        if k.id in pozycje:
            stary = rejestr[pozycje[k.id]].split("\t")
            if d.ZNACZNIK_EKRANU not in (stary[8] if len(stary) > 8 else ""):
                # Klucz z rejestru spoza ekranu (np. przemianowany klucz monitora): ten sam odcisk = wiersz i plik zostają bez zmian.
                if len(stary) < 3 or stary[2] != publiczne[k.id].odcisk:
                    raise BladAkcji("cel-niedozwolony", f"Klucz {k.id} jest już w rejestrze z innym odciskiem i nie powstał na ekranie Dostępy; uzgodnij go ręcznie.")
                continue
            rejestr[pozycje[k.id]] = nowy
        else:
            rejestr.append(nowy)
        p.ustaw(f"{m.pliki.katalog_publicznych}/{k.id}.pub", publiczne[k.id].linia.rstrip("\n") + "\n")
    p.ustaw(m.pliki.klucze, _zloz(rejestr))

    autoryzacje = _wiersze(p.wymagany(m.pliki.autoryzacje))
    usuwane = set(wycofane)
    autoryzacje = [w for w in autoryzacje if w.startswith("#") or len(w.split("\t")) < 3 or w.split("\t")[2] not in usuwane]
    for k in znane:
        serwer = _serwer_autoryzacji(m, k)
        nowy = "\t".join([serwer, k.cel_konto, k.id, k.opcje])
        indeks = next((i for i, w in enumerate(autoryzacje) if not w.startswith("#") and w.split("\t")[:1] == [serwer] and w.split("\t")[2:3] == [k.id]), None)
        if indeks is None:
            autoryzacje.append(nowy)
        else:
            autoryzacje[indeks] = nowy
    # Zmiana konta celu automatu zostawiłaby stary wiersz tego samego klucza na innym koncie: wiersze kluczy ekranu muszą odpowiadać modelowi.
    oczekiwane = {(_serwer_autoryzacji(m, k), k.cel_konto, k.id) for k in znane}
    nasze = {k.id for k in znane}
    autoryzacje = [w for w in autoryzacje if w.startswith("#") or len(w.split("\t")) < 3 or w.split("\t")[2] not in nasze or tuple(w.split("\t")[:3]) in oczekiwane]
    p.ustaw(m.pliki.autoryzacje, _zloz(autoryzacje))
    return brakujace, wycofane


# --- sudoers, manifest, AllowUsers, ssh_config właściciela ------------------------------------------------------------------------


def _alias_sudo(nazwa: str) -> str:
    return re.sub(r"[^A-Z0-9]", "_", nazwa.upper())


def tresc_sudoers(sciezka: str, k: d.KontoTechniczne, polecenia: list[str], plik_polecen: str) -> str:
    return _zloz([
        "# " + OPIS_WYGENEROWANEGO.format(sciezka=sciezka),
        f"# Konto techniczne {k.nazwa}: {k.opis}. Polecenia sudo wynikają z {plik_polecen} (ekran Dostępy panelu diagnostic).",
        f"{k.nazwa} ALL=(root) NOPASSWD: {', '.join(polecenia)}",
    ])


def _polecenia_sudoers(tekst: str | None, konto: str) -> set[str] | None:
    """Polecenia z wiersza `<konto> ALL=(root) NOPASSWD: …` istniejącego pliku (z rozwiniętymi `Cmnd_Alias`), żeby nie przepisywać pliku,
    który daje te same polecenia."""
    aliasy: dict[str, list[str]] = {}
    for wiersz in (tekst or "").splitlines():
        alias = re.match(r"^Cmnd_Alias\s+([A-Z][A-Z0-9_]*)\s*=\s*(.+)$", wiersz)
        if alias:
            aliasy[alias.group(1)] = [x.strip() for x in alias.group(2).split(",")]
            continue
        dopasowanie = re.match(rf"^{re.escape(konto)} ALL=\(root\) NOPASSWD: (.+)$", wiersz)
        if dopasowanie:
            return {y for x in dopasowanie.group(1).split(",") for y in aliasy.get(x.strip(), [x.strip()])}
    return None


def _manifest(m: d.Model, p: _Pliki, wpisy: list[tuple[str, str, str]]) -> None:
    """Dopisuje brakujące wiersze manifestu wdrożenia (serwer, plik względem danaco-server-config, plik na serwerze, `copy`)."""
    wiersze = _wiersze(p.wymagany(m.pliki.manifest))
    obecne = {tuple(w.split("\t")[:2]) for w in wiersze if w and not w.startswith("#")}
    for katalog, plik, cel in wpisy:
        if not plik.startswith(PRZEDROSTEK_KONFIGURACJI_SERWERA):
            raise BladAkcji("zle-zadanie", f"Model dostępów: plik {plik} wdrażany manifestem musi leżeć w {PRZEDROSTEK_KONFIGURACJI_SERWERA}.")
        wzgledny = plik.removeprefix(PRZEDROSTEK_KONFIGURACJI_SERWERA)
        if (katalog, wzgledny) not in obecne:
            wiersze.append("\t".join([katalog, wzgledny, cel, "copy"]))
            obecne.add((katalog, wzgledny))
    p.ustaw(m.pliki.manifest, _zloz(wiersze))


def _polecenia(m: d.Model, p: _Pliki, nowe: list[d.Polecenie] | None) -> list[d.Polecenie]:
    """Polecenia kont technicznych: zapis nowej listy (komentarze i nagłówek pliku zostają) albo odczyt obecnej."""
    if not m.pliki.polecenia_zdalne:
        return []
    if nowe is None:
        return d.czytaj_polecenia(p.tekst(m.pliki.polecenia_zdalne))
    stare = _wiersze(p.tekst(m.pliki.polecenia_zdalne) or "")
    wstep = [w for w in stare if w.startswith("#") or tuple(w.split("\t")) == d.NAGLOWEK_POLECEN]
    if not wstep:
        wstep = ["\t".join(d.NAGLOWEK_POLECEN)]
    p.ustaw(m.pliki.polecenia_zdalne, _zloz(wstep + ["\t".join([x.serwer, x.konto, x.wzorzec, x.opis]) for x in nowe]))
    return nowe


def _sudoers(m: d.Model, p: _Pliki, polecenia: list[d.Polecenie]) -> list[tuple[str, str, str]]:
    manifest = []
    for k in m.konta_techniczne:
        for nazwa in k.serwery:
            s = m.serwery[nazwa]
            sudo = [x for x in (d.polecenie_sudo(q.wzorzec) for q in polecenia if q.konto == k.nazwa and d.dotyczy_serwera(q, nazwa)) if x]
            if not sudo:
                continue
            sciezka = _sciezka_serwera(m.pliki.sudoers, s, konto=k.nazwa)
            if _polecenia_sudoers(p.tekst(sciezka), k.nazwa) != set(sudo):
                p.ustaw(sciezka, tresc_sudoers(sciezka, k, sudo, m.pliki.polecenia_zdalne))
            manifest.append((s.katalog, sciezka, _sciezka_serwera(m.pliki.sudoers_wdrozony, s, konto=k.nazwa)))
    return manifest


def _dopisz_allowusers(p: _Pliki, sciezka: str, konta: list[str]) -> list[str]:
    wiersze = _wiersze(p.wymagany(sciezka))
    indeks = next((i for i, w in enumerate(wiersze) if re.match(r"^AllowUsers\s", w)), None)
    if indeks is None:
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie ma wiersza AllowUsers, więc ekran nie dopisze do niego kont.")
    obecne = wiersze[indeks].split()[1:]
    wiersze[indeks] = "AllowUsers " + " ".join(obecne + [k for k in dict.fromkeys(konta) if k not in obecne])
    return wiersze


def _dostep_ssh(m: d.Model, p: _Pliki, klucze: list[d.Klucz], uwagi: list[str]) -> None:
    """Konta techniczne celu: `AllowUsers` i — dla kont z opcją ssh-wymuszone — `Match User` bloku ForceCommand w pliku dostępu kont technicznych.
    Konta panelu celu (terminal, asystent): `AllowUsers` w pliku kont sesji (`dostep_ssh_wlasciciela`)."""
    techniczne = {k.nazwa for k in m.konta_techniczne}
    for s in m.serwery.values():
        konta = [k.cel_konto for k in klucze if k.cel_serwer == s.nazwa and k.cel_konto in techniczne]
        if konta:
            sciezka = _sciezka_serwera(m.pliki.dostep_ssh, s)
            wiersze = _dopisz_allowusers(p, sciezka, konta)
            wymuszone = [k for k in dict.fromkeys(konta) if (kt := m.konto_techniczne(k)) is not None and "ssh-wymuszone" in kt.opcje]
            linie_match = [i for i, w in enumerate(wiersze) if re.match(r"^Match User\s", w)]
            for konto in dict.fromkeys(konta):
                if any(konto in wiersze[i].split(None, 2)[2].split(",") for i in linie_match):
                    continue
                if konto in wymuszone:
                    cel = next((i for i in linie_match if any(x in wymuszone for x in wiersze[i].split(None, 2)[2].split(","))), None)
                    if cel is None:
                        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie ma bloku Match User kont z poleceniem wymuszonym, do którego należy dopisać {konto}.")
                    wiersze[cel] = wiersze[cel] + "," + konto
                else:
                    uwagi.append(f"Konto {konto} na {s.nazwa} nie ma w {sciezka} własnego bloku Match (bez polecenia wymuszonego); dopisz go w repozytorium.")
            p.ustaw(sciezka, _zloz(wiersze))
        panelu = [k.cel_konto for k in klucze if k.cel_serwer == s.nazwa and k.cel_konto not in techniczne and k.cel_serwer != d.CEL_KOMPUTER]
        if panelu:
            if not m.pliki.dostep_ssh_wlasciciela:
                uwagi.append(f"Model nie wskazuje pliku AllowUsers kont panelu (pliki.dostep_ssh_wlasciciela); logowanie {', '.join(dict.fromkeys(panelu))} na {s.nazwa} zależy od obecnej konfiguracji sshd.")
                continue
            sciezka = _sciezka_serwera(m.pliki.dostep_ssh_wlasciciela, s)
            p.ustaw(sciezka, _zloz(_dopisz_allowusers(p, sciezka, panelu)))


NAGLOWEK_DOSTEPU_KOMPUTERA = ("serwer", "konto", "klucz", "dostep", "zmienil", "kiedy")
NAGLOWEK_SIECI = ("nazwa", "adresy", "opis")
NAGLOWEK_HOSTOW = ("alias", "adres", "hostkeyalias", "inne_nazwy", "opis")
WZOR_SIECI = re.compile(r"\{siec:([a-z0-9][a-z0-9-]{0,62})\}")


def _dane_tsv(tekst: str | None, naglowek: tuple[str, ...]) -> list[list[str]]:
    """Wiersze danych pliku rejestru (bez komentarzy `#` i wiersza nagłówka), uzupełnione do długości nagłówka."""
    wynik = []
    for w in (tekst or "").splitlines():
        pola = w.split("\t")
        if not w.strip() or w.startswith("#") or pola[: len(naglowek)] == list(naglowek):
            continue
        wynik.append(pola + [""] * (len(naglowek) - len(pola)))
    return wynik


def czytaj_sieci(tekst: str | None) -> dict[str, str]:
    """networks.tsv: nazwa sieci → adresy (po przecinku)."""
    return {w[0]: w[1] for w in _dane_tsv(tekst, NAGLOWEK_SIECI) if w[0]}


def czytaj_hosty(tekst: str | None) -> dict[str, tuple[str, str, tuple[str, ...]]]:
    """hosts.tsv: alias (także każda z inne_nazwy) → (adres, hostkeyalias, wszystkie nazwy hosta)."""
    wynik = {}
    for w in _dane_tsv(tekst, NAGLOWEK_HOSTOW):
        nazwy = (w[0], *[n for n in w[3].replace(",", " ").split() if n])
        for nazwa in nazwy:
            wynik[nazwa] = (w[1], w[2] or w[0], nazwy)
    return wynik


def rozwin_sieci(tekst: str, sieci: dict[str, str]) -> str:
    """`{siec:<nazwa>}` → adresy z networks.tsv; nieznana sieć to odmowa (generator kluczy też by ją odrzucił)."""
    def zamien(dopasowanie: re.Match[str]) -> str:
        if dopasowanie.group(1) not in sieci:
            raise BladAkcji("cel-niedozwolony", f"Sieci {dopasowanie.group(1)} nie ma w rejestrze networks.tsv.")
        return sieci[dopasowanie.group(1)]

    return WZOR_SIECI.sub(zamien, tekst)


# Wartości kolumny `dostep` w pc-access.tsv (klucze-grupy): stały dostęp, tylko doraźnie po /haslo (D11), żadnego.
DOSTEPY_KOMPUTERA = ("tak", "haslo", "nie")


def czytaj_dostep_komputera(tekst: str | None) -> dict[tuple[str, str, str], str]:
    """`(katalog serwera, konto, klucz) → tak|haslo|nie` z pc-access.tsv (klucze-ssh 4.6: serwer, konto, klucz, dostep, zmienil, kiedy)."""
    return {(w[0], w[1], w[2]): w[3] for w in _dane_tsv(tekst, NAGLOWEK_DOSTEPU_KOMPUTERA) if w[0] and w[1]}


def _ustaw_dostep(wiersze: list[str], katalog: str, konto: str, klucz: str, dostep: str, teraz: str) -> None:
    nowy = "\t".join([katalog, konto, klucz, dostep, "wlasciciel", teraz])
    indeks = next((i for i, w in enumerate(wiersze) if w.split("\t")[:3] == [katalog, konto, klucz]), None)
    if indeks is None:
        wiersze.append(nowy)
    elif wiersze[indeks].split("\t")[3:4] != [dostep]:
        wiersze[indeks] = nowy


def _dostep_komputera(m: d.Model, p: _Pliki, teraz: str, konta: dict[tuple[str, str], str] | None) -> None:
    """pc-access.tsv: konto asystenta panelu na każdym serwerze (wspólny klucz, pole „komputer” asystenta) i przełącznik kont do wspólnego klucza komputera
    (`konta`: (katalog serwera, konto) → tak|haslo|nie; None = bez zmian). Wiersz zmienia się tylko przy zmianie wartości."""
    kk = m.konta_komputera
    if not m.pliki.dostep_komputera or kk is None:
        return
    obecny = p.tekst(m.pliki.dostep_komputera)
    wiersze = _wiersze(obecny) if obecny else ["\t".join(NAGLOWEK_DOSTEPU_KOMPUTERA)]
    if m.asystent.polaczenie_komputera is not None:
        # Asystent panelu łączy się z komputerem wspólnym kluczem jako swoje konto (D13): stały dostęp tego konta wynika z pola „komputer”.
        dostep = "tak" if m.asystent.komputer else "nie"
        for s in m.serwery.values():
            _ustaw_dostep(wiersze, s.katalog, m.asystent.konto, kk.klucz, dostep, teraz)
    if konta:
        for (katalog, konto), dostep in sorted(konta.items()):
            _ustaw_dostep(wiersze, katalog, konto, m.konta_komputera.klucz, dostep, teraz)
    if obecny is not None or len(wiersze) > 1:
        p.ustaw(m.pliki.dostep_komputera, _zloz(wiersze))


def _adres_hosta(m: d.Model, p: _Pliki, alias: str, zapasowy: str) -> tuple[str, str, tuple[str, ...]]:
    """Adres, HostKeyAlias i nazwy hosta z hosts.tsv (adres rozwinięty z networks.tsv); bez wiersza — adres z modelu."""
    hosty = czytaj_hosty(p.tekst(m.pliki.hosty)) if m.pliki.hosty else {}
    if alias in hosty:
        adres, klucz_hosta, nazwy = hosty[alias]
        sieci = czytaj_sieci(p.tekst(m.pliki.sieci)) if m.pliki.sieci else {}
        return rozwin_sieci(adres, sieci), klucz_hosta, nazwy
    if not zapasowy:
        raise BladAkcji("cel-niedozwolony", f"Hosta {alias} nie ma w rejestrze hosts.tsv, a model nie podaje jego adresu.")
    return zapasowy, alias, (alias,)


def tresc_ssh_config_wlasciciela(m: d.Model, s: d.Serwer, sciezka: str, p: _Pliki | None = None) -> str:
    """Aliasy panelu diagnostic z serwera `s`: pozostałe serwery (osobny blok `Match localuser` dla każdego konta z kluczem: terminal, asystent; adres
    z hosts.tsv) i komputer właściciela (wspólny klucz D10; dostęp konta sprawdza ProxyCommand)."""
    p = p or _Pliki(lambda _: None)
    wiersze = ["# " + OPIS_WYGENEROWANEGO.format(sciezka=sciezka),
               f"# Panel diagnostic z {s.nazwa}: terminal zdalny, asystent i komputer właściciela (ekran Dostępy, model {d.PLIK_MODELU}). Każdy klucz czyta tylko jego konto."]
    sieci = czytaj_sieci(p.tekst(m.pliki.sieci)) if m.pliki.sieci else {}
    for konto, _ in m.konta_drugiego_serwera():
        for cel in m.serwery.values():
            if cel.nazwa == s.nazwa:
                continue
            zapasowy = cel.adres_vrack or (rozwin_sieci(f"{{siec:{cel.siec}}}", sieci) if cel.siec and sieci else "")
            adres, klucz_hosta, _ = _adres_hosta(m, p, cel.alias_ssh, zapasowy)
            wiersze += [f"Match localuser {konto} host {cel.alias_ssh}", f"    HostName {adres}", f"    HostKeyAlias {klucz_hosta}", f"    User {konto}",
                        f"    IdentityFile {m.klucz_konta(konto, s.nazwa, cel.nazwa)}", "    IdentitiesOnly yes", "    BatchMode yes"]
    pk = m.asystent.polaczenie_komputera
    if m.konta_komputera is not None and pk is not None:
        adres, klucz_hosta, nazwy = _adres_hosta(m, p, pk.alias, pk.adres)
        wiersze += [f"Match host {','.join(nazwy)}", f"    HostName {adres}", f"    HostKeyAlias {klucz_hosta}", f"    User {pk.konto}",
                    f"    IdentityFile {m.sciezka_klucza(m.konta_komputera.klucz)}", "    IdentitiesOnly yes", "    BatchMode yes"]
        if pk.pomocnik:
            # Przed każdym połączeniem pomocnik sprawdza pc-access.tsv (dostep=nie to odmowa), potem uruchamia trasę do komputera.
            ustawienia = f" --ustawienia {pk.ustawienia_pomocnika}" if pk.ustawienia_pomocnika else ""
            wiersze.append(f"    ProxyCommand {pk.pomocnik}{ustawienia} dostep-komputera %h %p")
    return _zloz(wiersze)


def _ssh_config_wlasciciela(m: d.Model, p: _Pliki) -> list[tuple[str, str, str]]:
    manifest = []
    for s in m.serwery.values():
        sciezka = _sciezka_serwera(m.pliki.ssh_config_wlasciciela, s)
        p.ustaw(sciezka, tresc_ssh_config_wlasciciela(m, s, sciezka, p))
        manifest.append((s.katalog, sciezka, _sciezka_serwera(m.pliki.ssh_config_wlasciciela_wdrozony, s)))
    return manifest


# --- wpisy ------------------------------------------------------------------------------------------------------------------------


def _ustaw_json(dane: Any, czlony: list[str], wartosc: Any, filtr: Callable[[Any], bool], sciezka: str) -> None:
    glowa, reszta = czlony[0], czlony[1:]
    if glowa.endswith("[*]"):
        lista = dane.get(glowa[:-3]) if isinstance(dane, dict) else None
        if not isinstance(lista, list):
            raise BladAkcji("cel-niedozwolony", f"W pliku {sciezka} pole {glowa[:-3]} nie jest listą.")
        for element in lista:
            if filtr(element):
                if not reszta or not isinstance(element, dict):
                    raise BladAkcji("zle-zadanie", f"Model dostępów: ścieżka w pliku {sciezka} musi kończyć się polem obiektu.")
                _ustaw_json(element, reszta, wartosc(element) if callable(wartosc) else wartosc, lambda _: True, sciezka)
        return
    if not isinstance(dane, dict):
        raise BladAkcji("cel-niedozwolony", f"W pliku {sciezka} pole {glowa} nie leży w obiekcie.")
    if not reszta:
        dane[glowa] = wartosc
        return
    if not isinstance(dane.get(glowa), dict):
        raise BladAkcji("cel-niedozwolony", f"W pliku {sciezka} brakuje obiektu {glowa}.")
    _ustaw_json(dane[glowa], reszta, wartosc, filtr, sciezka)


def _zamien_wiersz(tekst: str, wzor: re.Pattern[str], zamiana: Callable[[re.Match[str]], str], sciezka: str, opis: str) -> str:
    wiersze = _wiersze(tekst)
    trafione = False
    for i, w in enumerate(wiersze):
        dopasowanie = wzor.match(w)
        if dopasowanie:
            wiersze[i] = zamiana(dopasowanie)
            trafione = True
    if not trafione:
        raise BladAkcji("cel-niedozwolony", f"W pliku {sciezka} nie ma {opis}, który model dostępów każe zmienić.")
    return _zloz(wiersze)


def _zapisz_wpis(p: _Pliki, w: d.Wpis, sciezka: str, wartosc: Any, wartosc_dla_celu: Callable[[str], Any] | None) -> None:
    tekst = p.wymagany(sciezka)
    if w.format == "json":
        try:
            dane = json.loads(tekst)
        except ValueError as blad:
            raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie jest poprawnym JSON: {blad}") from blad
        przed = copy.deepcopy(dane)
        if wartosc_dla_celu is not None:
            def filtr(e: Any) -> bool:
                return isinstance(e, dict) and wartosc_dla_celu(e.get("serwer")) is not None

            _ustaw_json(dane, w.sciezka.split("."), lambda e: wartosc_dla_celu(e.get("serwer")), filtr, sciezka)
        else:
            _ustaw_json(dane, w.sciezka.split("."), wartosc, lambda _: True, sciezka)
        if dane != przed:
            p.ustaw(sciezka, json.dumps(dane, ensure_ascii=False, indent=2) + "\n")
        return
    tekst_wartosci = ("true" if wartosc else "false") if isinstance(wartosc, bool) else str(wartosc)
    if w.format == "dwukropek":
        nowy = _zamien_wiersz(tekst, re.compile(rf"^{re.escape(w.klucz)}:.*$"), lambda _: f"{w.klucz}: {tekst_wartosci}", sciezka, f"wiersza „{w.klucz}:”")
    elif w.format == "przypisanie":
        # Komentarz na końcu wiersza (np. `KONTO = "…"  # opis`) zostaje.
        nowy = _zamien_wiersz(tekst, re.compile(rf'^{re.escape(w.klucz)} = "[^"]*"(\s+#.*)?$'), lambda m: f'{w.klucz} = "{tekst_wartosci}"{m.group(1) or ""}', sciezka,
                              f"przypisania {w.klucz}")
    elif w.format == "env":
        nowy = _zamien_wiersz(tekst, re.compile(rf"^(Environment=)?{re.escape(w.klucz)}=.*$"), lambda m: f"{m.group(1) or ''}{w.klucz}={tekst_wartosci}", sciezka, f"zmiennej {w.klucz}")
    elif w.format == "sudoers-runas":
        nowy = _zamien_wiersz(tekst, re.compile(rf"^{re.escape(w.uzytkownik)} ALL=\([^)]*\) NOPASSWD: {re.escape(w.alias)}\s*$"),
                              lambda _: f"{w.uzytkownik} ALL=({tekst_wartosci}) NOPASSWD: {w.alias}", sciezka, f"reguły {w.uzytkownik} → {w.alias}")
    elif w.format == "ssh-user":
        nowy = _zamien_wiersz(tekst, re.compile(r"^(\s*)User\s+\S+\s*$"), lambda m: f"{m.group(1)}User {tekst_wartosci}", sciezka, "wiersza User")
    else:
        nowy = _zamien_wiersz(tekst, re.compile(r"^(\s*)IdentityFile\s+\S+\s*$"), lambda m: f"{m.group(1)}IdentityFile {tekst_wartosci}", sciezka, "wiersza IdentityFile")
    p.ustaw(sciezka, nowy)


def _pliki_wpisu(m: d.Model, w: d.Wpis) -> list[tuple[str, d.Serwer | None]]:
    if "{katalog}" in w.plik or "{serwer}" in w.plik:
        return [(_sciezka_serwera(w.plik, s), s) for s in m.serwery.values()]
    return [(_rozwin(w.plik), None)]


def _wpisy_automatu(m: d.Model, a: d.Automat, p: _Pliki) -> None:
    if not a.konto:
        return
    for w in a.wpisy:
        for sciezka, s in _pliki_wpisu(m, w):
            cele = [cel for zrodlo, cel in a.kierunki if s is not None and zrodlo == s.nazwa]
            if s is not None and not cele:
                continue
            if w.wartosc == "klucz_prywatny":
                if s is None:
                    raise BladAkcji("zle-zadanie", f"Model dostępów: wpis klucza automatu {a.id} wymaga pliku na serwer ({{katalog}} w ścieżce).")
                klucz = {cel: m.sciezka_klucza(d.id_klucza(a.przedrostek_klucza, s.nazwa, cel)) for cel in cele}
                if w.format == "json" and "[*]" in w.sciezka:
                    _zapisz_wpis(p, w, sciezka, None, lambda serwer, klucz=klucz: klucz.get(serwer))
                else:
                    _zapisz_wpis(p, w, sciezka, klucz[cele[0]], None)
                continue
            if w.wartosc not in ("konto", "konto_zrodla", "ssh_konfiguracja"):
                raise BladAkcji("zle-zadanie", f"Model dostępów: wpis automatu {a.id} nie może zapisywać wartości „{w.wartosc}”.")
            if w.wartosc == "ssh_konfiguracja" and not a.ssh_konfiguracja:
                raise BladAkcji("zle-zadanie", f"Model dostępów: automat {a.id} nie ma pola ssh_konfiguracja, a wpis go zapisuje.")
            wartosc = {"konto": a.konto, "konto_zrodla": a.konto_zrodla, "ssh_konfiguracja": a.ssh_konfiguracja}[w.wartosc]
            if w.format == "json" and "[*]" in w.sciezka and s is not None:
                _zapisz_wpis(p, w, sciezka, None, lambda serwer, cele=cele, wartosc=wartosc: wartosc if serwer in cele else None)
            else:
                _zapisz_wpis(p, w, sciezka, wartosc, None)


def _bez_obiektu_json(p: _Pliki, w: d.Wpis, sciezka: str) -> bool:
    """Plik JSON bez obiektu, w którym leży wpis (np. ustawienia serwera bez sekcji `asystent`, gdy asystent tam nie działa)."""
    if w.format != "json":
        return False
    try:
        dane = json.loads(p.wymagany(sciezka))
    except ValueError:
        return False
    return isinstance(dane, dict) and w.sciezka.split(".")[0] not in dane


def _wpisy_asystenta(m: d.Model, p: _Pliki, uwagi: list[str]) -> None:
    wartosci = {"konto": m.asystent.konto, "bez_hasla": m.asystent.bez_hasla, "komputer": m.asystent.komputer, "drugi_serwer": m.asystent.drugi_serwer}
    for w in m.asystent.wpisy:
        if w.wartosc not in wartosci:
            raise BladAkcji("zle-zadanie", f"Model dostępów: wpis asystenta nie może zapisywać wartości „{w.wartosc}”.")
        # `{konto}` = konto asystenta: konfiguracja konta leży w danaco-users-config/<konto>-config (układ kont 17.10.2026).
        w = replace(w, plik=w.plik.replace("{konto}", m.asystent.konto))
        for sciezka, _ in _pliki_wpisu(m, w):
            if _bez_obiektu_json(p, w, sciezka):
                uwagi.append(f"{sciezka}: brak sekcji „{w.sciezka.split('.')[0]}” (asystent nie jest tam skonfigurowany); wpis {w.sciezka} pominięty.")
                continue
            _zapisz_wpis(p, w, sciezka, wartosci[w.wartosc], None)


# --- całość ------------------------------------------------------------------------------------------------------------------------


def serializuj_model(dane: dict[str, Any]) -> str:
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


def identyfikator_miejsca(sciezka: str) -> str | None:
    """`projekt/miejsce` miejsca Code CLI, do którego należy plik `sciezka` repozytorium (jak w rejestrze miejsc i w `render`), albo `None` poza miejscami.

    Funkcja repozytorium daje dla katalogów projektów człon nazwy bez przedrostka (`official` z `danaco-official-config`), a rejestr miejsc używa pełnej
    nazwy projektu (`danaco-official`, `danaco-too`); w układzie kont identyfikator pochodzi z `profile.json` i zostaje, jaki jest. Uzupełnienie
    nazwy działa też wtedy, gdy funkcja repozytorium zwróci już pełną nazwę projektu."""
    rozbior = config_git.rozbierz_plik_miejsca(sciezka)
    if rozbior is None:
        return None
    projekt, miejsce = rozbior[0], rozbior[1]
    if not sciezka.startswith(config_git.KATALOG_KONT + "/"):
        projekt = config_git.projekt_z_katalogu(f"danaco-{projekt}")
    return f"{projekt}/{miejsce}"


def zbuduj(m: d.Model, tekst_modelu: str, czytaj: Czytaj, publiczne: dict[str, KluczPubliczny], polecenia: list[d.Polecenie] | None = None,
           teraz: str = "", konta_komputera: dict[tuple[str, str], str] | None = None) -> Skutki:
    """Pliki repozytorium po zastosowaniu modelu `m` (którego treść to `tekst_modelu`) do bieżących plików czytanych funkcją `czytaj`;
    `polecenia` — nowa lista poleceń kont technicznych (None: bez zmian), `teraz` — data zmiany w pc-access.tsv."""
    p = _Pliki(czytaj)
    uwagi: list[str] = []
    p.ustaw(d.PLIK_MODELU, tekst_modelu)
    _konta(m, p)
    brakujace, wycofane = _klucze(m, p, publiczne)
    potrzebne = d.klucze_modelu(m)
    manifest = _sudoers(m, p, _polecenia(m, p, polecenia))
    manifest += _ssh_config_wlasciciela(m, p)
    _manifest(m, p, manifest)
    _dostep_ssh(m, p, potrzebne, uwagi)
    _dostep_komputera(m, p, teraz, konta_komputera)
    for a in m.automaty:
        _wpisy_automatu(m, a, p)
    _wpisy_asystenta(m, p, uwagi)
    pliki = p.zmienione()
    # Miejsca Code CLI do złożenia po zapisie: identyfikator (projekt/miejsce) każdej zmienionej ścieżki liczy funkcja repozytorium (oba układy katalogów),
    # a nazwę projektu uzupełnia `identyfikator_miejsca` (własny wzór generatora liczył `official/…` zamiast `danaco-official/…` — A05-01).
    miejsca = sorted({i for i in (identyfikator_miejsca(s) for s in pliki) if i})
    return Skutki(pliki, brakujace, potrzebne, wycofane, miejsca, sorted(s for s, t in p.poczatkowe.items() if t is not None), uwagi)


def roznice_wyborow(stary: d.Model | None, nowy: d.Model) -> list[dict[str, Any]]:
    """Różnice pól wyboru dla okna potwierdzenia („było → będzie”)."""
    przed = d.wybory(stary) if stary is not None else {"terminal": {}, "asystent": {}, "automaty": {}}
    po = d.wybory(nowy)
    etykiety_t = {"lokalny": "Terminal: ten serwer", "zdalny": "Terminal: pozostałe serwery", "konto": "Terminal: konto", "konsola_domyslna": "Terminal: konsola domyślna"}
    etykiety_a = {"konto": "Asystent: konto", "bez_hasla": "Asystent: pełne uprawnienia bez /haslo", "drugi_serwer": "Asystent: dostęp do pozostałych serwerów",
                  "komputer": "Asystent: dostęp do komputera właściciela"}
    wynik = []
    for pole, etykieta in etykiety_t.items():
        if przed["terminal"].get(pole) != po["terminal"][pole]:
            wynik.append({"etykieta": etykieta, "bylo": przed["terminal"].get(pole), "jest": po["terminal"][pole]})
    for konsola, wlaczona in po["terminal"]["konsole"].items():
        if przed["terminal"].get("konsole", {}).get(konsola) != wlaczona:
            wynik.append({"etykieta": f"Terminal: konsola {konsola}", "bylo": przed["terminal"].get("konsole", {}).get(konsola), "jest": wlaczona})
    for pole, etykieta in etykiety_a.items():
        if przed["asystent"].get(pole) != po["asystent"][pole]:
            wynik.append({"etykieta": etykieta, "bylo": przed["asystent"].get(pole), "jest": po["asystent"][pole]})
    etykiety_automatow = {a.id: a.etykieta for a in nowy.automaty}
    for automat, konto in po["automaty"].items():
        if przed["automaty"].get(automat) != konto:
            wynik.append({"etykieta": f"Automat {etykiety_automatow[automat]}: konto", "bylo": przed["automaty"].get(automat) or None, "jest": konto or None})
    return wynik
