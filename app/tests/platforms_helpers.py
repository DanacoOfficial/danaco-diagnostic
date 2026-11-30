# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dane próbne modułu „Platformy”: stan zbiorczy dwóch serwerów w kształcie kontraktu (`/api/stan`) z usługami, kontenerami, celami i wynikami sprawdzania stron,
alarmami oraz sekcją `platformy` (rejestr wydań i rozmiary baz), a także odpowiedzi API liczone prawdziwym kodem (`odpowiedzi`) dla stubu przeglądarkowego i zrzutów.

Stan bazowy jest zdrowy; testy wprowadzają pojedyncze zmiany (`usluga`, `kontener`, `wynik`, `serwer_niedostepny` itd.) i sprawdzają ocenę platform.
Nazwy usług, hostów i projektów pochodzą z prawdziwej konfiguracji serwerów (Caddy, systemd, danaco-projects); wartości (czasy, rozmiary, wersje) są próbne.
"""

import copy
import json
import sys
from pathlib import Path
from typing import Any

from danaco_diagnostic import platforms_model
from danaco_diagnostic.context import iso
from danaco_diagnostic.platforms_settings import PlatformsSettings, from_dict

NOW = 1_792_605_000.0
SERVER = "danaco-server"
NEXUS = "danaco-nexus"
GB = 1024 ** 3


def usluga(nazwa: str, stan: str = "dziala", waznosc: str = "projekt", katalog: str | None = None, **dodatkowe: Any) -> dict[str, Any]:
    return {
        "jednostka": nazwa, "opis": f"Usługa {nazwa}", "stan": stan, "pod_stan": "running" if stan == "dziala" else "dead", "od": iso(NOW - 86400), "pamiec_b": 80 * 1024 * 1024,
        "restarty": 0, "krytyczna": False, "dodatkowa": False, "niewczytana": False, "autostart": True, "uwaga": None, "wyzwalacze": [], "projekt": "p", "waznosc": waznosc,
        "opis_prosty": None, "katalog_roboczy": katalog, **dodatkowe,
    }


def kontener(nazwa: str, obraz: str = "nginx:1", stan: str = "dziala", projekt: str | None = None, **dodatkowe: Any) -> dict[str, Any]:
    return {
        "nazwa": nazwa, "obraz": obraz, "stan": stan, "zdrowie": "zdrowy" if stan == "dziala" else None, "od": iso(NOW - 86400), "pamiec_b": 50 * 1024 * 1024, "restarty": 0,
        "projekt": projekt, "porty": [], "restart_polityka": "unless-stopped", "oom": False, **dodatkowe,
    }


def cel(host: str, grupa: str = "witryny", serwer: str = SERVER, kody: tuple[int, ...] = (200,), poziom_maks: str = "krytyczny", typ: str = "https", port: int | None = None,
        nazwa: str | None = None, sciezka: str = "/") -> dict[str, Any]:
    identyfikator = f"https:{host}{'' if sciezka == '/' else sciezka}" if typ == "https" else f"poczta:{host}:{port}"
    return {
        "id": identyfikator, "nazwa": nazwa or (host if typ == "https" else f"{host}, port {port}"), "typ": typ, "grupa": grupa, "rodzaj": "usluga" if grupa == "uslugi" else grupa,
        "host": host, "serwer": serwer, "sciezka": sciezka, "port": port, "kody": list(kody), "poziom_maks": poziom_maks,
    }


def wynik(cel_: dict[str, Any], stan: str = "ok", droga: str = "zewnatrz", dni: float | None = 60, kod: int | None = 200, czas_ms: int = 80, **dodatkowe: Any) -> dict[str, Any]:
    ocena = {"ok": "ok", "uwaga": "uwaga", "blad": "blad"}.get(stan, "nieznany")
    return {
        "id": cel_["id"], "droga": droga, "stan": ocena, "potwierdzony": ocena, "poziom_alarmu": None, "kod": kod, "czas_ms": czas_ms, "certyfikat_dni": dni,
        "certyfikat_do": iso(NOW + dni * 86400) if dni is not None else None, "dns_zgodny": True, "dns_adresy": [], "powody": [], "sprawdzono": iso(NOW - 20),
        "od": iso(NOW - 5 * 86400), "nieudane_z_rzedu": 0, "dostepnosc": {"h24": 100.0, "d7": 99.98, "d30": 99.9}, **dodatkowe,
    }


def alarm(poziom: str, obszar: str, cel_: str, tekst: str, serwer_klucz: str = "") -> dict[str, Any]:
    return {"id": f"{obszar}:{cel_}:{poziom}{serwer_klucz}", "poziom": poziom, "obszar": obszar, "tekst": tekst, "od": iso(NOW - 3600), "cel": cel_, "rada": "Sprawdź dziennik."}


def wydanie(projekt: str, wydanie_: str, program: str | None = None, zbudowano: float = NOW - 5 * 86400, **dodatkowe: Any) -> dict[str, Any]:
    return {
        "projekt": projekt, "program": program, "srodowisko": "production", "wydanie": wydanie_, "commit": wydanie_.rsplit("-", 1)[-1] + "0" * 33, "ref": "main", "zbudowano": iso(zbudowano),
        "liczba_wydan": 3, "zrodlo": "current", "poprzednie": [{"wydanie": "poprzednie-0000000", "zbudowano": iso(zbudowano - 86400)}], **dodatkowe,
    }


def baza(nazwa: str, rozmiar_gb: float, sciezka: str) -> dict[str, Any]:
    return {"nazwa": nazwa, "sciezka": sciezka, "rozmiar_b": int(rozmiar_gb * GB), "zmierzono": iso(NOW - 600), "powod": None, "niepelny": False}


def _strony(cele: list[dict[str, Any]], wyniki: list[dict[str, Any]]) -> dict[str, Any]:
    return {"dostepne": True, "zmierzono": iso(NOW - 15), "co_ile_s": 60, "adresy_wlasne": [], "cele": cele, "wyniki": wyniki, "alarmy": [], "ostrzezenia": []}


def stan_bazowy() -> dict[str, Any]:
    """Stan zbiorczy zdrowego środowiska: danaco-server (Lex, e-kancelaria, Mail, Group, Too, Pilot, Core, Console, AiO, Diagnostic) i danaco-nexus (Nexus 1.0)."""
    cele_serwera = [
        cel("danaco-lex.pl"), cel("www.danaco-lex.pl", kody=(301,)), cel("test.danaco-lex.pl", grupa="testowe", kody=(401,), poziom_maks="informacja"),
        cel("e-kancelaria.app", grupa="uslugi"), cel("login.e-kancelaria.app", grupa="uslugi", kody=(200,)), cel("api.e-kancelaria.app", grupa="uslugi", sciezka="/health", nazwa="e-kancelaria.app: API Workera i baza D1"),
        cel("e-kancelaria.app", grupa="uslugi", sciezka="/api/health", nazwa="e-kancelaria.app: API aplikacji"),
        cel("e-kancelaria.app", grupa="uslugi", sciezka="/engine/stan", nazwa="e-kancelaria.app: proxy analiz"),
        cel("mail.danaco-group.pl", grupa="poczta", kody=(200,)), cel("mail.danaco-group.pl", grupa="poczta", typ="poczta", port=25), cel("mail.danaco-group.pl", grupa="poczta", typ="poczta", port=587),
        cel("mail.danaco-core.pl", grupa="poczta"), cel("mta-sts.danaco-lex.pl", grupa="poczta", kody=(404,), poziom_maks="ostrzezenie"),
        cel("www.danaco-group.pl"), cel("cloud.danaco-group.pl", grupa="uslugi", kody=(302,)), cel("test.danaco-group.pl", grupa="testowe", kody=(401,), poziom_maks="informacja"),
        cel("too.danaco-group.pl", grupa="uslugi"), cel("hub.danaco-core.pl", grupa="uslugi", kody=(302,)), cel("mcp.danaco-core.pl", grupa="uslugi", kody=(401,)),
        cel("cloud.danaco-core.pl", grupa="uslugi", kody=(302,)), cel("console.danaco-group.pl", grupa="uslugi"), cel("pobierz.danaco-group.pl", grupa="uslugi"),
        cel("admin.danaco-group.pl", grupa="uslugi"), cel("login.danaco-group.pl", grupa="uslugi"), cel("diagnostyka.danaco-group.pl", grupa="uslugi", kody=(200,)),
        cel("hp.danaco-group.pl", grupa="witryny", kody=(401,)),
    ]
    cele_nexusa = [
        cel("danaco-nexus.pl", serwer=NEXUS), cel("app.danaco-nexus.pl", grupa="uslugi", serwer=NEXUS), cel("api.danaco-nexus.pl", grupa="uslugi", serwer=NEXUS, kody=(301,)),
        cel("nexus.danaco-nexus.pl", grupa="uslugi", serwer=NEXUS), cel("test.danaco-nexus.pl", grupa="testowe", serwer=NEXUS, kody=(401,), poziom_maks="informacja"),
        cel("cloud.danaco-nexus.pl", grupa="uslugi", serwer=NEXUS, kody=(302,)),
        cel("mail.danaco-nexus.pl", grupa="poczta", serwer=NEXUS), cel("mail.danaco-nexus.pl", grupa="poczta", serwer=NEXUS, typ="poczta", port=25),
    ]
    kontrola_nexusa = [wynik(c) for c in cele_serwera]
    kontrola_serwera = [wynik(c) for c in cele_nexusa]
    lex_katalog = f"/{SERVER}/danaco-projects/danaco-lex/environments/production/current/services/lex/most"
    uslugi_serwera = [
        *[usluga(n, katalog=lex_katalog) for n in ("danaco-lex-api.service", "danaco-lex-query.service", "danaco-lex-site.service", "danaco-lex-assistant.service", "danaco-lex-pdf.service")],
        usluga("danaco-lex-mcp-pp.service", stan="zatrzymana", dodatkowa=True, autostart=False),
        usluga("danaco-postgresql-18.service", waznosc="system"),
        *[usluga(n) for n in ("e-kancelaria.service", "danaco-e-kancelaria-analysis-proxy.service", "danaco-e-kancelaria-pdf-generator.service", "danaco-e-kancelaria-lexarena.service")],
        usluga("danaco-e-kancelaria-lexarena-staging.service"),
        usluga("danaco-mail-server.service"), usluga("danaco-mail.service"), usluga("danaco-core-mail.service"),
        usluga("danaco-group-cloud-backup.service", stan="zatrzymana", dodatkowa=True, waznosc="narzedzie"),
        usluga("danaco-too.service"), usluga("danaco-too-worker.service"), usluga("danaco-too-postgresql.service", waznosc="system"),
        usluga("danaco-instytucje-api.service"), usluga("danaco-instytucje-search.service"), usluga("danaco-instytucje-update.service", stan="zatrzymana", dodatkowa=True, waznosc="narzedzie"),
        usluga("danaco-hub.service"), usluga("danaco-eadmin-core.service"), usluga("danaco-mcp.service"), usluga("danaco-mcp-lex.service"),
        usluga("danaco-lynx-ai.service"), usluga("danaco-console.service"), usluga("danaco-console-studio.service"), usluga("danaco-aio.service"),
        usluga("danaco-diagnostic.service", krytyczna=True), usluga("danaco-caddy.service", waznosc="system", krytyczna=True), usluga("ssh.service", waznosc="system"),
    ]
    kontenery_serwera = [
        kontener("danaco-group-cloud-app-1", "nextcloud:34.0.4-apache", projekt="danaco-group"), kontener("danaco-group-cloud-db-1", "postgres:16-alpine", projekt="danaco-group"),
        kontener("danaco-group-cloud-redis-1", "redis:7-alpine", projekt="danaco-group"), kontener("danaco-collabora", "collabora/code:26.04", projekt="danaco-collabora"),
        kontener("danaco-aio-postgres-1", "postgres:16-alpine", projekt="danaco-aio"), kontener("danaco-aio-redis-1", "redis:7-alpine", projekt="danaco-aio"),
        kontener("danaco-aio-minio-1", "minio/minio:RELEASE.2025-09-07T16-13-09Z", projekt="danaco-aio"),
        kontener("danaco-core-cloud-app-1", "nextcloud:34.0.4-apache", projekt="danaco-core"), kontener("danaco-core-cloud-db-1", "postgres:16-alpine", projekt="danaco-core"),
        kontener("qdrant", "qdrant/qdrant:v1.19.1"), kontener("kui-proba-1011", "redis:7-alpine", stan="zatrzymany", restart_polityka="no", zdrowie=None),
    ]
    uslugi_nexusa = [
        usluga("danaco-nexus-api.service"), usluga("danaco-nexus-home.service"), usluga("danaco-nexus-worker.service"), usluga("danaco-nexus-postgres.service", waznosc="system"),
        usluga("danaco-nexus-valkey.service"), usluga("danaco-nexus-qdrant.service"), usluga("nexus-one@production.service"), usluga("danaco-nexus-2-indeks-python.service", waznosc="narzedzie"),
        usluga("danaco-diagnostic.service", krytyczna=True), usluga("danaco-nexus-staging.service", waznosc="narzedzie"),
    ]
    serwer = {
        "serwer": SERVER, "osiagalny": True, "zebrano": iso(NOW - 10), "uslugi": uslugi_serwera, "kontenery": {"dostepne": True, "powod": None, "lista": kontenery_serwera},
        "strony": _strony(cele_serwera, kontrola_nexusa), "alarmy": [],
        "platformy": {"dostepne": True, "zebrano": iso(NOW - 30), "wydania": [
            wydanie("danaco-lex", "2026-10-14-990814b4"), wydanie("danaco-e-kancelaria", "2026-10-14-bc4eaacf", program="website"),
            wydanie("danaco-e-kancelaria", "2026-10-14-aa11bb22", program="analysis", zbudowano=NOW - 6 * 86400), wydanie("danaco-mail", "2026-10-14-92f98a39"),
            wydanie("danaco-group", "2026-10-14-f18e99a9"), wydanie("danaco-too", "20261017-f60baa8", zbudowano=NOW - 4 * 86400), wydanie("danaco-pilot", "2026-10-14-4fe8c284"),
            wydanie("danaco-core", "2026-10-15-9a618988"), wydanie("danaco-lynx", "2026-10-14-c988dbcf"), wydanie("danaco-console", "2026-10-14-6a910fe4"),
            wydanie("danaco-aio", "2026-10-14-ac7a8784"), wydanie("danaco-lex-instytucje", "2026-10-14-b01fa549"),
            {**wydanie("danaco-diagnostic", "fac5fe72", zbudowano=NOW - 86400), "projekt": None, "platforma": "diagnostic", "zrodlo": "plik-wersji", "poprzednie": []},
        ], "bazy": [
            baza("danaco-postgresql-18.service", 41.5, f"/{SERVER}/danaco-projects/danaco-lex/environments/production/databases/postgresql-18/lex"),
            baza("qdrant", 6.2, f"/{SERVER}/danaco-projects/danaco-lex/bazy-danych/qdrant/storage"),
            baza("danaco-too-postgresql.service", 1.3, f"/{SERVER}/danaco-projects/danaco-too/environments/production/databases/postgresql-18/too"),
            baza("danaco-mail-server.service", 3.9, f"/{SERVER}/danaco-mail/server"),
            baza("danaco-group-cloud-db-1", 0.4, "/danaco-server/danaco-cache/containers/docker/volumes/danaco-group_cloud_db/_data"),
            baza("danaco-aio-postgres-1", 0.2, "/danaco-server/danaco-cache/containers/docker/volumes/danaco-aio_aio_pg/_data"),
        ]},
    }
    nexus = {
        "serwer": NEXUS, "osiagalny": True, "zebrano": iso(NOW - 12), "uslugi": uslugi_nexusa, "kontenery": {"dostepne": True, "powod": None, "lista": [
            kontener("nexus-minio-1", "minio/minio:latest", projekt="nexus-1.0"),
        ]}, "strony": _strony(cele_nexusa, kontrola_serwera), "alarmy": [],
        "platformy": {"dostepne": True, "zebrano": iso(NOW - 40), "wydania": [wydanie("danaco-nexus-1.0", "2026-10-12-1234abcd")], "bazy": []},
    }
    return {"wersja_kontraktu": 1, "wygenerowano": iso(NOW - 5), "zrodlo": SERVER, "kolejnosc": [NEXUS, SERVER], "serwery": {SERVER: serwer, NEXUS: nexus}}


def zmien(stan: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(stan)


def znajdz_usluge(stan: dict[str, Any], serwer: str, nazwa: str) -> dict[str, Any]:
    return next(u for u in stan["serwery"][serwer]["uslugi"] if u["jednostka"] == nazwa)


def znajdz_kontener(stan: dict[str, Any], serwer: str, nazwa: str) -> dict[str, Any]:
    return next(k for k in stan["serwery"][serwer]["kontenery"]["lista"] if k["nazwa"] == nazwa)


def znajdz_wynik(stan: dict[str, Any], identyfikator: str) -> dict[str, Any]:
    """Wynik sprawdzenia celu (z sekcji serwera, który go sprawdza z zewnątrz)."""
    for serwer in stan["serwery"].values():
        for w in serwer["strony"]["wyniki"]:
            if w["id"] == identyfikator:
                return w
    raise KeyError(identyfikator)


def ustawienia(**pola: Any) -> PlatformsSettings:
    return from_dict(pola) if pola else PlatformsSettings()


def model(stan: dict[str, Any] | None = None, **pola: Any) -> platforms_model.Model:
    return platforms_model.build(stan or stan_bazowy(), ustawienia(**pola), now=NOW)


def odpowiedzi(katalog: Path) -> list[Path]:
    """Zapisuje odpowiedzi API liczone prawdziwym kodem na stanie próbnym (stub przeglądarki i zrzuty): `platforms-list.json`, `platforms-services.json`, `platforms-detail-<id>.json`."""
    katalog.mkdir(parents=True, exist_ok=True)
    stan = stan_bazowy()
    znajdz_usluge(stan, SERVER, "danaco-lex-query.service").update(stan="awaria", pod_stan="failed")
    znajdz_wynik(stan, "https:app.danaco-nexus.pl").update(certyfikat_dni=9, certyfikat_do=iso(NOW + 9 * 86400))
    znajdz_wynik(stan, "https:mcp.danaco-core.pl").update(stan="blad", kod=502, powody=["Odpowiedź 502 zamiast 401."])
    stan["serwery"][SERVER]["alarmy"].append(alarm("krytyczny", "usluga", "danaco-lex-query.service", "Usługa danaco-lex-query.service zatrzymała się z błędem."))
    m = model(stan)
    zapisane = []
    zawartosc = {"platforms-list.json": m.listing(), "platforms-services.json": m.services(), **{f"platforms-detail-{p.id}.json": m.detail(p.id) for p in m.catalog.platforms}}
    for nazwa, dane in zawartosc.items():
        sciezka = katalog / nazwa
        sciezka.write_text(json.dumps(dane, ensure_ascii=False, indent=1), encoding="utf-8")
        zapisane.append(sciezka)
    return zapisane


if __name__ == "__main__":
    for plik in odpowiedzi(Path(sys.argv[1])):
        print(plik)
