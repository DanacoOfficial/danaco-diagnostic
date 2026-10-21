import { app } from "../../wspolne/stale.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";

/* ---------- Ładowanie widoków obszarów z pakietu „obszary” w programie głównym (etap C3b) ----------
   Widok obszaru jest w pakiecie na żądanie, który pobiera usługa; bez połączenia z usługą (strona otwarta z pliku) pakietu nie da się pobrać, więc strona mówi o tym wprost
   zamiast pokazywać wieczne „Wczytuję…”. Plik jest w programie głównym (nie w pakiecie), bo ładuje pakiet. */
export function obszarPolaczony() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

export function obszarZPakietuLubBrak(ctx, funkcja, nazwa, klucz, tekstBraku) {
  if (obszarPolaczony()) return trescObszaruZPakietu(ctx, funkcja, nazwa, klucz);
  return { statystyki: [], tresc: [pustyKomunikat(tekstBraku || nazwa + " są dostępne, gdy strona ma połączenie z usługą diagnostyki.", "info")] };
}
