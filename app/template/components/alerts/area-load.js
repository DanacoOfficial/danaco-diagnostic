// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { serviceConnected } from "../../common/service-connection.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { pustyKomunikat } from "../message/message.js";

/* ---------- Ładowanie widoków obszarów z pakietu „obszary” w programie głównym ----------
   Widok obszaru jest w pakiecie na żądanie, który pobiera usługa; bez połączenia z usługą (strona otwarta z pliku) pakietu nie da się pobrać, więc strona mówi o tym wprost
   zamiast pokazywać wieczne „Wczytuję…”. Plik jest w programie głównym (nie w pakiecie), bo ładuje pakiet. */
export const obszarPolaczony = serviceConnected;

export function obszarZPakietuLubBrak(ctx, funkcja, nazwa, klucz, tekstBraku) {
  if (serviceConnected()) return trescObszaruZPakietu(ctx, funkcja, nazwa, klucz);
  return { statystyki: [], tresc: [pustyKomunikat(tekstBraku || nazwa + " są dostępne, gdy strona ma połączenie z usługą diagnostyki.", "info")] };
}
