"""Sekcja „Code CLI” na stronie miejsca Danaco Config w prawdziwej przeglądarce: grupy, wyszukiwarka, filtr, kontrolki według typu, blokady z powodem,
wartość startowa, podgląd zmian `code-cli:<id>` drogą formularza zmiany i zapis przez okno potwierdzenia (scenariusze `przegladarka/config-code-cli.cjs`)."""

from .pomoce import przegladarka


class TestSekcjiCodeCliWPrzegladarce(przegladarka.PrzypadekZDanymiDanacoConfig):
    scenariusz = "config-code-cli.cjs"
