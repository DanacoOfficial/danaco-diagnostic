"""Akcje widoku „Konta modelu”: odsłonięcie tokenu, zapis nowego tokenu, logowanie OAuth nowego tokenu i pomiar kont na żądanie.

* `model-account-reveal` — pełny token konta dla strony (podgląd i kopiowanie). Zawsze po ponownym podaniu hasła Danaco Official
  (ten sam pomocnik z limitem prób co przy edytorze hooków); dziennik akcji zapisuje przygotowanie, hasło i wykonanie z nazwą konta,
  bez wartości. Token wraca wyłącznie w polu `token` odpowiedzi tej akcji (nie w `komunikat` ani `szczegoly`, które trafiają do dziennika).
* `model-account-token-set` — nowy token przychodzi jako sekret żądania (poza `cel`, więc nie trafia do dziennika), idzie na stdin
  pomocnika `danaco-official-accounts set N --verify` (kontrola jednym zapytaniem API, zapis atomowy root:admin 0640). Też po haśle.
* `model-account-oauth-start` — początek logowania OAuth (jak setup-token klienta Code CLI): panel generuje PKCE i state, trzyma weryfikator w pamięci
  (`config_accounts_oauth`) i zwraca adres logowania Anthropic oraz identyfikator przebiegu. Nic nie zapisuje, więc bez hasła (hasło przy dokończeniu).
* `model-account-oauth-finish` — dokończenie: kod wklejony po zalogowaniu (sekret żądania, poza `cel`) i weryfikator idą na stdin pomocnika
  `oauth-finish N`, który wymienia kod na token, sprawdza go w API, zapisuje źródło i rozsyła do wszystkich kopii na obu serwerach. Po haśle.
  Token nie wraca do panelu; odpowiedź ma raport per kopia (ścieżka, zapis, restart) bez wartości tokenu.
* `model-account-check` — pomiar wszystkich kont jednostką `danaco-model-accounts.service` (bez hasła, nic nie zmienia w tokenach).

Akcje działają na serwerze strony (pomocnik jest na obu serwerach); zapis tokenu rozsyła go sam pomocnik: do kopii z rejestru konsumentów
w danaco-config na tym serwerze i przez ssh na drugi serwer (`set N --verify --propagate`, `oauth-finish N`).
"""

from __future__ import annotations

import json
from typing import Any

from . import config_accounts, config_accounts_oauth
from .kontekst import Kontekst
from .opis_akcji import OpisAkcji
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

ODSLON = "model-account-reveal"
USTAW = "model-account-token-set"
SPRAWDZ = "model-account-check"
OAUTH_POCZATEK = "model-account-oauth-start"
OAUTH_KONIEC = "model-account-oauth-finish"
AKCJE = (ODSLON, USTAW, SPRAWDZ, OAUTH_POCZATEK, OAUTH_KONIEC)
WYMAGAJA_HASLA = (ODSLON, USTAW, OAUTH_KONIEC)
#: Akcje wykonywane wyłącznie w panelu serwera strony (hasło sprawdza tylko on, a przebieg OAuth żyje w jego pamięci).
LOKALNE = (*WYMAGAJA_HASLA, OAUTH_POCZATEK)
SET = USTAW  # alias do fali 3 (`akcje_zarzadzania.py`, W04)
OAUTH_FINISH = OAUTH_KONIEC  # alias do fali 3 (`akcje_zarzadzania.py`, W04)
MAKS_KOPII_W_RAPORCIE = 40


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == SPRAWDZ:
        if cel not in (None, {}):
            raise BladAkcji("zle-zadanie", "Pomiar kont nie przyjmuje celu.")
        return {}
    wymagane = {"konto", "przebieg"} if akcja == OAUTH_KONIEC else {"konto"}
    if not isinstance(cel, dict) or set(cel) != wymagane:
        raise BladAkcji("zle-zadanie", "Żądanie musi wskazać konto modelu (account-N)" + (" i przebieg logowania." if akcja == OAUTH_KONIEC else "."))
    config_accounts.numer_konta(cel["konto"])
    if akcja == OAUTH_KONIEC:
        return {"konto": cel["konto"], "przebieg": config_accounts_oauth.waliduj_identyfikator(cel["przebieg"])}
    return {"konto": cel["konto"]}


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    del ustawienia, cel
    return akcja in WYMAGAJA_HASLA


def waliduj_sekret(cel: dict[str, Any], sekret: Any) -> str:
    return config_accounts.sprawdz_sekret_tokenu(cel, sekret)


def waliduj_kod_logowania(cel: dict[str, Any], sekret: Any) -> str:
    del cel
    return config_accounts_oauth.waliduj_kod(sekret)


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    serwer = ustawienia.serwer
    if akcja == SPRAWDZ:
        return OpisAkcji(
            f"Zmierzyć teraz wszystkie konta modelu na serwerze {serwer}?",
            ["Program pomiaru wyśle po jednym minimalnym zapytaniu na każde konto i zapisze nowy stan (zużycie 5 h i tygodnia, odnowienia, organizacje)."],
            "niskie", "pomiar zużywa ułamek limitu każdego konta i niczego nie zmienia w tokenach ani regułach.", "tak", "Nie wymaga cofania.",
            [("Serwer", serwer), ("Jednostka", "danaco-model-accounts.service")])
    konto = cel["konto"]
    if akcja == OAUTH_POCZATEK:
        return OpisAkcji(
            f"Rozpocząć logowanie po nowy token konta {konto}?",
            ["Panel przygotuje adres logowania Anthropic (PKCE) i pokaże go w oknie; zaloguj się na koncie, którego token wymieniasz, i skopiuj kod ze strony po zalogowaniu.",
             "Nic się jeszcze nie zapisuje: token powstanie dopiero po wklejeniu kodu i podaniu hasła Danaco Official.",
             f"Logowanie jest ważne {config_accounts_oauth.CZAS_PRZEBIEGU_S // 60} minut i działa jednorazowo."],
            "niskie", "adres logowania nie jest sekretem, a weryfikator zostaje w pamięci panelu.", "tak", "Nie wymaga cofania: niedokończone logowanie wygasa samo.",
            [("Konto", konto), ("Serwer", serwer)])
    if akcja == OAUTH_KONIEC:
        config_accounts_oauth.sprawdz_przebieg(cel["przebieg"], konto, k.teraz_unix())
        return OpisAkcji(
            f"Wymienić kod na nowy token konta {konto} i zapisać go na obu serwerach?",
            ["Pomocnik wymieni kod na token długoterminowy (ważny rok), sprawdzi go jednym zapytaniem do API i dopiero wtedy zapisze: token odrzucony nie zostanie zapisany.",
             "Poprzedni token zostanie zastąpiony w źródle (/etc/danaco/secrets/api/model-accounts) i we wszystkich kopiach z rejestru konsumentów (asystent diagnostic, asystent Lex wraz z jego restartem) na tym serwerze oraz na drugim.",
             "Wynik poda każdą kopię osobno: ścieżkę, status zapisu i restartu. Wartość tokenu nie pojawi się w panelu."],
            "wysokie", "błędny albo cudzy token odetnie to konto od pracy, a restart asystenta Lex chwilowo przerwie jego usługę.", "czesciowo",
            "Poprzedniego tokenu panel nie przechowuje: przywraca się go, zapisując go ponownie (przycisk „Nowy token”).",
            [("Konto", konto), ("Serwer", serwer), ("Plik", f"/etc/danaco/secrets/api/model-accounts/{konto} (root:admin 0640) i kopie z rejestru konsumentów")], wymaga_hasla=True)
    if akcja == ODSLON:
        return OpisAkcji(
            f"Pokazać pełny token konta {konto}?",
            ["Token pojawi się w oknie strony z przyciskiem kopiowania i zniknie po zamknięciu okna albo po minucie.",
             "Kto zna token, korzysta z limitów tego konta bez logowania; nie wklejaj go do rozmów ani plików.",
             "Odsłonięcie trafia do dziennika akcji panelu i dziennika systemowego (bez wartości tokenu)."],
            "wysokie", "pełny token daje dostęp do konta modelu.", "nie", "Gdy token wyciekł, wymień go: „Nowy token” w tym widoku.",
            [("Konto", konto), ("Serwer", serwer)], wymaga_hasla=True)
    return OpisAkcji(
        f"Zapisać nowy token konta {konto} na serwerze {serwer}?",
        ["Przed zapisem pomocnik sprawdzi token jednym zapytaniem do API: token odrzucony (401/403) nie zostanie zapisany.",
         "Poprzedni token zostanie zastąpiony w źródle i we wszystkich kopiach z rejestru konsumentów (asystent diagnostic, asystent Lex wraz z jego restartem) na tym serwerze i na drugim.",
         "Proxy kont modelu i program pomiaru czytają plik przy każdym użyciu, więc nowy token działa od następnego zapytania; wynik poda każdą kopię osobno."],
        "wysokie", "błędny albo cudzy token odetnie to konto od pracy do czasu wymiany.", "czesciowo",
        "Poprzedniego tokenu panel nie przechowuje: przywraca się go, zapisując go ponownie tym samym przyciskiem.",
        [("Konto", konto), ("Serwer", serwer), ("Plik", f"/etc/danaco/secrets/api/model-accounts/{konto} (root:admin 0640)")], wymaga_hasla=True)


def _blad_pomocnika(kod: int, komunikat: str, co: str) -> BladAkcji:
    if kod == 1 and "sudo" in komunikat.lower():
        return BladAkcji("blad-wykonania", f"{co}: konto usługi panelu nie ma reguły sudo dla pomocnika kont modelu (wdrożenie danaco-config).")
    return BladAkcji("blad-wykonania", f"{co}: {komunikat or f'pomocnik zakończył się kodem {kod}'}.")


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    serwer = ustawienia.serwer
    if akcja == SPRAWDZ:
        kod, _, komunikat = config_accounts.pomocnik(["check"])
        if kod != 0:
            raise _blad_pomocnika(kod, komunikat, "Pomiar kont się nie udał")
        return {"komunikat": f"Konta modelu na serwerze {serwer} zostały zmierzone.", "szczegoly": {"serwer": serwer}}
    konto = cel["konto"]
    numer = config_accounts.numer_konta(konto)
    if akcja == ODSLON:
        kod, wyjscie, komunikat = config_accounts.pomocnik(["reveal", numer])
        token = wyjscie.decode("ascii", "replace").strip()
        if kod != 0 or not token:
            raise _blad_pomocnika(kod, komunikat, f"Nie udało się odczytać tokenu konta {konto}")
        opis = config_accounts.zamaskuj(token)
        return {"komunikat": f"Token konta {konto} odsłonięty ({config_accounts.zamaskuj_tekst(opis)}).", "szczegoly": {"konto": konto, "serwer": serwer},
                "token": token}
    if akcja == OAUTH_POCZATEK:
        przebieg = config_accounts_oauth.rozpocznij_przebieg(konto, k.teraz_unix())
        return {"komunikat": f"Rozpoczęto logowanie po nowy token konta {konto}.", "szczegoly": {"konto": konto, "serwer": serwer, "wygasa_s": przebieg["wygasa_s"]}, **przebieg}
    sekret = k.sekret_zadania
    if sekret is None:
        raise BladAkcji("zle-zadanie", "Brakuje kodu logowania." if akcja == OAUTH_KONIEC else "Brakuje nowego tokenu konta.")
    if akcja == OAUTH_KONIEC:
        wejscie = json.dumps(config_accounts_oauth.dane_do_pomocnika(cel["przebieg"], konto, sekret, k.teraz_unix())).encode("ascii")
        kod, wyjscie, komunikat = config_accounts.pomocnik(["oauth-finish", numer], wejscie)
    else:
        kod, wyjscie, komunikat = config_accounts.pomocnik(["set", numer, "--verify", "--propagate"], (sekret + "\n").encode("ascii"))
    if kod != 0:
        raise _blad_pomocnika(kod, komunikat.replace(sekret, "…"), f"Nowy token konta {konto} nie został zapisany")
    try:
        dane = json.loads(wyjscie)
    except ValueError:
        dane = {}
    return _wynik_zapisu(konto, serwer, dane, sekret if akcja == USTAW else None)


def _kopie_raportu(dane: dict[str, Any]) -> list[dict[str, str]]:
    """Kopie z raportu pomocnika, tylko pola tekstowe z listy dozwolonej (bez wartości tokenu): serwer, identyfikator, ścieżka, zapis, restart."""
    kopie = dane.get("copies") if isinstance(dane.get("copies"), list) else []
    return [{k: config_accounts._bez_tokenow(str(w.get(k, ""))[:300]) for k in ("server", "id", "path", "write", "restart")} for w in kopie[:MAKS_KOPII_W_RAPORCIE] if isinstance(w, dict)]


def _kopia_zla(kopia: dict[str, str]) -> bool:
    return kopia["write"].startswith("błąd") or kopia["restart"].split(": ", 1)[-1].startswith("błąd")


def _wynik_zapisu(konto: str, serwer: str, dane: dict[str, Any], token: str | None) -> dict[str, Any]:
    """Odpowiedź akcji zapisu tokenu: maska, kontrola API i raport kopii; komunikat (trafia do dziennika) bez ścieżek i wartości."""
    kontrola = dane.get("verified") or {}
    lustro = dane.get("mirror") if isinstance(dane.get("mirror"), dict) else {}
    kopie = _kopie_raportu(dane)
    zapisane = sum(1 for k in kopie if k["write"] == "ok")
    zle = [k for k in kopie if _kopia_zla(k)]
    status_lustra = str(lustro.get("status", "")) or "brak"
    kompletnie = bool(dane.get("complete")) and not zle and status_lustra == "ok"
    maska = dane.get("mask") if isinstance(dane.get("mask"), dict) else (config_accounts.zamaskuj(token) if token else {})
    opis = config_accounts.zamaskuj_tekst({"prefix": maska.get("prefix", ""), "last4": maska.get("last4", ""), "length": maska.get("length", 0)} if maska else None)
    czesci = [f"Nowy token konta {konto} zapisany ({opis}; kontrola API: HTTP {kontrola.get('http', '—')}); zapisane kopie: {zapisane} z {len(kopie)}"]
    if status_lustra != "ok":
        czesci.append(f"drugi serwer: {status_lustra}" + (f" ({config_accounts._bez_tokenow(str(lustro.get('message', ''))[:200])})" if lustro.get("message") else ""))
    if zle:
        czesci.append(f"kopie z błędem: {len(zle)}")
    return {
        "komunikat": "; ".join(czesci) + ("." if kompletnie else ". Zapis jest niekompletny: sprawdź raport kopii."),
        "szczegoly": {"konto": konto, "serwer": serwer, "organizacja": kontrola.get("org"), "kompletnie": kompletnie, "lustro": status_lustra, "kopie": kopie},
    }
