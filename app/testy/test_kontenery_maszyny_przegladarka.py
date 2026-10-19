"""Grupowanie kontenerów według projektu, usunięcie zatrzymanego kontenera, woluminy kontenerów, uruchomienie maszyny w strefie i pobranie jej wyników w prawdziwej przeglądarce."""

from datetime import datetime, timedelta, timezone
from typing import Any

from .pomoce import przegladarka
from .pomoce.stan_probny import stan_zbiorczy


def stan_kontenerow_i_maszyn(adresy: list[str], teraz: datetime | None = None) -> dict[str, Any]:
    """Stan próbny z kontenerami w dwóch projektach (w tym zatrzymanym krytycznym) i z maszyną uruchomioną z tej strony."""
    teraz = teraz or datetime.now(timezone.utc)
    stan = stan_zbiorczy(adresy, teraz)
    nexus = stan["serwery"]["danaco-nexus"]
    zatrzymany = next(c for c in nexus["kontenery"]["lista"] if c["nazwa"] == "nexus-migracja-1")
    nexus["kontenery"]["lista"] += [
        {**zatrzymany, "nazwa": "poczta-przedsionek-1", "obraz": "stalwart:latest", "projekt": "nexus-mail-przedsionek"},
        {**zatrzymany, "nazwa": "nexus-db-1", "obraz": "postgres:17", "krytyczny": True},
    ]
    linux = next(s for s in nexus["maszyny"]["strefy"] if s["strefa"] == "linux")
    linux.update({"wolne_gniazda": 0, "akcje": []})
    linux["maszyny"][1].update({
        "stan": "dziala", "sesja": "danaco-diagnostic", "wlasciciel": "root", "rola": "admin", "od": (teraz - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trwa_s": 300, "bezczynna_s": 20, "akcje": ["zatrzymaj-maszyne"], "uruchomiona_stad": True, "mozna_pobrac_wyniki": True,
    })
    return stan


class TestKontenerowIMaszynWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "kontenery-maszyny.cjs"

    def stan(self, adresy: list[str], teraz: datetime) -> dict[str, Any]:
        return stan_kontenerow_i_maszyn(adresy, teraz)
