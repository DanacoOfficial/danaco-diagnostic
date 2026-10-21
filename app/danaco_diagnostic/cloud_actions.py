"""Akcje strony „Chmura” z potwierdzeniem: wysłanie pliku z serwera do zasobnika S3 i usunięcie obiektu z zasobnika.

Moduł wpisuje się do `akcje_zarzadzania.MODULY` (te same kroki co inne akcje: `przygotuj` z opisem skutków i jednorazowym tokenem, `wykonaj`, wpis w dzienniku
akcji i historii napraw). Usunięcie wymaga ponownego hasła Danaco Official także w zalogowanej sesji; w chmurze nie ma kosza ani wersji obiektów, więc okno
potwierdzenia mówi to wprost. Po każdej zmianie skutek jest sprawdzany osobnym zapytaniem (`HEAD`): rozmiar po wysłaniu, brak obiektu po usunięciu.
Wysyłać wolno tylko pliki z katalogów `cloud.upload_roots`. Zmian DNS ani innych zasobów chmury moduł nie ma.
"""

from __future__ import annotations

from typing import Any

from .cloud_http import CloudError
from .cloud_s3 import check_bucket, check_key
from .cloud_service import CloudService, check_upload_source, service_for
from .kontekst import Kontekst
from .opis_akcji import OpisAkcji
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

UPLOAD = "cloud.object.upload"
DELETE = "cloud.object.delete"
AKCJE = (UPLOAD, DELETE)
# Hasło sprawdza tylko serwer strony: te akcje nie przechodzą kanałem podpisanym do drugiego serwera (`akcje_zarzadzania.TYLKO_LOKALNIE`).
LOKALNE = AKCJE
PROVIDER = "huggingface"
PROVIDER_LABEL = "Hugging Face (S3)"
NO_TRASH = "W chmurze nie ma kosza ani wersji obiektów: usunięty albo nadpisany obiekt znika bezpowrotnie."


def _size_text(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}".replace(".", ",")
        value /= 1024
    return f"{size} B"


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    required = {"dostawca", "zasobnik", "klucz"} | ({"sciezka"} if akcja == UPLOAD else set())
    optional = {"nadpisz"} if akcja == UPLOAD else set()
    if not isinstance(cel, dict) or not required <= set(cel) <= required | optional:
        raise BladAkcji("zle-zadanie", "Obiekt trzeba wskazać dostawcą, zasobnikiem i kluczem" + (", a plik — ścieżką na serwerze." if akcja == UPLOAD else "."))
    if cel["dostawca"] != PROVIDER:
        raise BladAkcji("zle-zadanie", "Zasobniki obiektów są dostępne tylko u dostawcy huggingface.")
    result: dict[str, Any] = {"dostawca": PROVIDER, "zasobnik": check_bucket(cel["zasobnik"]), "klucz": check_key(cel["klucz"])}
    if akcja == UPLOAD:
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


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    service = _service(ustawienia)
    bucket, key = cel["zasobnik"], cel["klucz"]
    existing = service.s3().head(bucket, key)
    base = [("Dostawca", PROVIDER_LABEL), ("Zasobnik", bucket), ("Klucz obiektu", key)]
    if akcja == DELETE:
        if existing is None:
            raise CloudError("chmura-nie-ma", f"Obiektu {key} nie ma już w zasobniku {bucket}. Odśwież listę.")
        return OpisAkcji(
            f"Usunąć obiekt {key} z zasobnika {bucket}?",
            ["Obiekt zostanie skasowany w magazynie Hugging Face, a po usunięciu sprawdzimy, że go tam nie ma.", NO_TRASH,
             "Pobierz obiekt wcześniej, jeśli może być jeszcze potrzebny."],
            "wysokie", "usunięcie z chmury jest nieodwracalne i omija każdy kosz.", "nie", "Nie. W chmurze nie ma kosza ani wersji; obiekt można tylko wysłać od nowa z kopii na serwerze.",
            base + [("Rozmiar", _size_text(existing["rozmiar_b"])), ("Zmieniono", existing.get("zmieniono") or "—"), ("Suma ETag", existing.get("etag") or "—")],
            krytyczne_skutek="Obiekt zostanie trwale usunięty z chmury — bez kosza i bez możliwości przywrócenia.", wymaga_hasla=True)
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


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    service = _service(ustawienia)
    s3 = service.s3()
    bucket, key = cel["zasobnik"], cel["klucz"]
    before = s3.head(bucket, key)
    if akcja == DELETE:
        if before is None:
            raise BladAkcji("cel-zmienil-sie", f"Obiektu {key} nie ma już w zasobniku {bucket}; nic nie usunięto.")
        s3.delete(bucket, key)
        if s3.head(bucket, key) is not None:
            raise BladAkcji("blad-wykonania", "Magazyn przyjął usunięcie, ale obiekt nadal jest widoczny. Odśwież listę i sprawdź zasobnik.")
        service.refresh("huggingface")
        return {"komunikat": f"Obiekt {key} został usunięty z zasobnika {bucket}.", "szczegoly": {"zasobnik": bucket, "klucz": key, "usuniety_rozmiar_b": before["rozmiar_b"]}}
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
