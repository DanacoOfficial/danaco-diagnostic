# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje strony „Chmura” z potwierdzeniem: wysłanie pliku z serwera do zasobnika S3 i usunięcie obiektów z zasobnika (jeden obiekt albo partia do 10).

Moduł wpisuje się do `akcje_zarzadzania.MODULY` (te same kroki co inne akcje: `przygotuj` z opisem skutków i jednorazowym tokenem, `wykonaj`, wpis w dzienniku
akcji i historii napraw). Usunięcie wymaga ponownego hasła Danaco Official także w zalogowanej sesji; w chmurze nie ma kosza ani wersji obiektów, więc okno
potwierdzenia mówi to wprost. Po każdej zmianie skutek jest sprawdzany osobnym zapytaniem (`HEAD`): rozmiar po wysłaniu, brak obiektu po usunięciu.
Wysyłać wolno tylko pliki z katalogów `cloud.upload_roots`. Zapytania akcji liczą się do osobnego limitu (`huggingface-akcje`), żeby odczyty strony ich nie wyczerpały.
Zmian DNS ani innych zasobów chmury moduł nie ma.
"""

from __future__ import annotations

from typing import Any

from .cloud_http import CloudError
from .cloud_s3 import check_bucket, check_key
from .cloud_service import CloudService, check_upload_source, service_for
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

UPLOAD = "cloud.object.upload"
DELETE = "cloud.object.delete"
AKCJE = (UPLOAD, DELETE)
# Hasło sprawdza tylko serwer strony: te akcje nie przechodzą kanałem podpisanym do drugiego serwera (`akcje_zarzadzania.TYLKO_LOKALNIE`).
LOKALNE = AKCJE
PROVIDER = "huggingface"
PROVIDER_LABEL = "Hugging Face (S3)"
MAX_DELETE_BATCH = 10
NO_TRASH = "W chmurze nie ma kosza ani wersji obiektów: usunięty albo nadpisany obiekt znika bezpowrotnie."


def _size_text(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}".replace(".", ",")
        value /= 1024
    return f"{size} B"


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    key_field = "klucze" if akcja == DELETE else "klucz"
    required = {"dostawca", "zasobnik", key_field} | ({"sciezka"} if akcja == UPLOAD else set())
    optional = {"nadpisz"} if akcja == UPLOAD else set()
    if not isinstance(cel, dict) or not required <= set(cel) <= required | optional:
        raise BladAkcji("zle-zadanie", "Obiekt trzeba wskazać dostawcą, zasobnikiem i " + ("kluczami obiektów." if akcja == DELETE else "kluczem, a plik — ścieżką na serwerze."))
    if cel["dostawca"] != PROVIDER:
        raise BladAkcji("zle-zadanie", "Zasobniki obiektów są dostępne tylko u dostawcy huggingface.")
    result: dict[str, Any] = {"dostawca": PROVIDER, "zasobnik": check_bucket(cel["zasobnik"])}
    if akcja == DELETE:
        keys = cel["klucze"]
        if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_DELETE_BATCH:
            raise BladAkcji("zle-zadanie", f"Do usunięcia podaj od 1 do {MAX_DELETE_BATCH} kluczy obiektów jednocześnie.")
        checked = [check_key(k) for k in keys]
        if len(set(checked)) != len(checked):
            raise BladAkcji("zle-zadanie", "Klucze obiektów do usunięcia nie mogą się powtarzać.")
        result["klucze"] = checked
        return result
    result["klucz"] = check_key(cel["klucz"])
    if not isinstance(cel["sciezka"], str):
        raise BladAkcji("sciezka-niepoprawna", "Podaj bezwzględną ścieżkę pliku na serwerze.")
    result["sciezka"] = cel["sciezka"]
    if "nadpisz" in cel and not isinstance(cel["nadpisz"], bool):
        raise BladAkcji("zle-zadanie", "Pole „nadpisz” musi być wartością logiczną.")
    result["nadpisz"] = bool(cel.get("nadpisz", False))
    return result


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    """Usunięcie z chmury zawsze po ponownym haśle; wysłanie tylko po potwierdzeniu w oknie."""
    return akcja == DELETE


def _service(ustawienia: Ustawienia) -> CloudService:
    service = service_for(ustawienia)
    if not service.settings.enabled:
        raise BladAkcji("akcje-niedostepne", "Strona „Chmura” jest wyłączona w ustawieniach usługi.")
    return service


def _prepare_delete(service: CloudService, bucket: str, keys: list[str]) -> OpisAkcji:
    s3 = service.s3_actions()
    heads = {key: s3.head(bucket, key) for key in keys}
    missing = [key for key, head in heads.items() if head is None]
    if missing:
        raise CloudError("chmura-nie-ma", f"Nie ma już w zasobniku {bucket}: {', '.join(missing[:3])}{' i innych' if len(missing) > 3 else ''}. Odśwież listę.")
    total = sum(h["rozmiar_b"] for h in heads.values() if h)
    many = len(keys) > 1
    subject = f"{len(keys)} obiektów" if many else f"obiekt {keys[0]}"
    details = [("Dostawca", PROVIDER_LABEL), ("Zasobnik", bucket), ("Liczba obiektów", str(len(keys))), ("Łączny rozmiar", _size_text(total))]
    details += [(f"Obiekt {i + 1}" if many else "Klucz obiektu", f"{key} ({_size_text(heads[key]['rozmiar_b'])})") for i, key in enumerate(keys[:5])]
    if len(keys) > 5:
        details.append(("Pozostałe", f"jeszcze {len(keys) - 5}"))
    return OpisAkcji(
        f"Usunąć {subject} z zasobnika {bucket}?",
        [f"{'Obiekty zostaną skasowane' if many else 'Obiekt zostanie skasowany'} w magazynie Hugging Face, a po usunięciu sprawdzimy, że {'ich' if many else 'go'} tam nie ma.", NO_TRASH,
         "Pobierz obiekty wcześniej, jeśli mogą być jeszcze potrzebne."],
        "wysokie", "usunięcie z chmury jest nieodwracalne i omija każdy kosz.", "nie",
        "Nie. W chmurze nie ma kosza ani wersji; obiekt można tylko wysłać od nowa z kopii na serwerze.", details,
        krytyczne=f"{'Obiekty zostaną trwale usunięte' if many else 'Obiekt zostanie trwale usunięty'} z chmury — bez kosza i bez możliwości przywrócenia.", wymaga_hasla=True)


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    service = _service(ustawienia)
    bucket = cel["zasobnik"]
    if akcja == DELETE:
        return _prepare_delete(service, bucket, cel["klucze"])
    key = cel["klucz"]
    existing = service.s3_actions().head(bucket, key)
    base = [("Dostawca", PROVIDER_LABEL), ("Zasobnik", bucket), ("Klucz obiektu", key)]
    source, size = check_upload_source(cel["sciezka"], service.settings)
    if existing is not None and not cel["nadpisz"]:
        raise BladAkcji("istnieje", f"Obiekt {key} już jest w zasobniku {bucket}. Zmień klucz albo zaznacz nadpisanie.")
    warnings = ["Plik zostanie skopiowany z tego serwera do zewnętrznego magazynu S3 Hugging Face; po wysłaniu sprawdzimy jego rozmiar w chmurze."]
    if existing is not None:
        warnings.append(f"Istniejący obiekt ({_size_text(existing['rozmiar_b'])}) zostanie nadpisany. {NO_TRASH}")
    return OpisAkcji(
        f"Wysłać plik {source.name} do zasobnika {bucket}?", warnings, "srednie",
        "plik opuszcza serwer i trafia do usługi zewnętrznej" + ("; nadpisanie jest nieodwracalne." if existing is not None else "."), "tak",
        "Wysłany obiekt można usunąć z chmury (czynność z hasłem)." + (" Nadpisanego obiektu nie da się odzyskać." if existing is not None else ""),
        base + [("Plik na serwerze", str(source)), ("Rozmiar", _size_text(size)), ("Nadpisanie", "tak" if existing is not None else "nie")])


def _execute_delete(service: CloudService, bucket: str, keys: list[str]) -> dict[str, Any]:
    s3 = service.s3_actions()
    removed: list[str] = []
    failed: list[str] = []
    size = 0
    for key in keys:
        before = s3.head(bucket, key)
        if before is None:
            failed.append(f"{key}: obiektu nie ma już w zasobniku")
            continue
        try:
            s3.delete(bucket, key)
            if s3.head(bucket, key) is not None:
                failed.append(f"{key}: magazyn przyjął usunięcie, ale obiekt nadal jest widoczny")
                continue
        except CloudError as error:
            failed.append(f"{key}: {error.komunikat}")
            continue
        removed.append(key)
        size += before["rozmiar_b"]
    service.refresh("huggingface")
    if not removed:
        raise BladAkcji("blad-wykonania", "Nie usunięto żadnego obiektu. " + " ".join(failed[:3]))
    many = len(keys) > 1
    message = (f"Usunięto {len(removed)} z {len(keys)} obiektów z zasobnika {bucket}." if many else f"Obiekt {removed[0]} został usunięty z zasobnika {bucket}.")
    return {"komunikat": message, "wiersze": failed, "szczegoly": {"zasobnik": bucket, "usunieto": len(removed), "nieudane": len(failed), "usuniety_rozmiar_b": size}}


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    service = _service(ustawienia)
    bucket = cel["zasobnik"]
    if akcja == DELETE:
        return _execute_delete(service, bucket, cel["klucze"])
    s3 = service.s3_actions()
    key = cel["klucz"]
    before = s3.head(bucket, key)
    source, size = check_upload_source(cel["sciezka"], service.settings)
    if before is not None and not cel["nadpisz"]:
        raise BladAkcji("cel-zmienil-sie", f"Obiekt {key} pojawił się w zasobniku {bucket} od otwarcia okna. Odśwież listę i zdecyduj o nadpisaniu.")
    s3.put_file(bucket, key, source)
    after = s3.head(bucket, key)
    if after is None or after["rozmiar_b"] != size:
        raise BladAkcji("blad-wykonania", f"Wysłano plik, ale rozmiar w chmurze ({'brak obiektu' if after is None else _size_text(after['rozmiar_b'])}) "
                        f"nie zgadza się z rozmiarem pliku ({_size_text(size)}). Spróbuj jeszcze raz.")
    service.refresh("huggingface")
    return {"komunikat": f"Plik {source.name} został wysłany do zasobnika {bucket} jako {key}.",
            "szczegoly": {"zasobnik": bucket, "klucz": key, "rozmiar_b": size, "etag": after.get("etag")}}
