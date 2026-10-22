import { h } from "../../wspolne/drzewo-dom.js";
import { serviceConnected } from "../../wspolne/service-connection.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { printerFreshness, printerData } from "./printer-data.js";

/* ---------- Skanowanie (karta „skanowanie”): widok skanera osadzony z pakietu `scanner` ----------
   Skanowanie ma własny pakiet na żądanie (`scanner`): formularz skanu, postęp zadania, lista skanów z podglądem i magazyn. Karta Drukarka ładuje ten pakiet, gdy ją otworzysz,
   i rysuje jego treść (`scannerEmbedded`) w swoim szkielecie; do czasu załadowania (albo po błędzie) pokazuje stan ładowania z „Spróbuj ponownie” i link do osobnej strony Skaner.
   Moduły skanera nie są importowane do pakietu Drukarki: wspólny moduł dwóch pakietów trafiłby do strony głównej i zwiększył ją. */
const PRINTER_SCANNER_PACKAGE = "scanner";

export function printerScanView(t) {
  const api = pakietNaZadanieGotowy(PRINTER_SCANNER_PACKAGE);
  if (api && typeof api.scannerEmbedded === "function") return api.scannerEmbedded(t);
  const link = { id: "open-scanner", label: "Strona Skaner", href: routeAddress("scanner"), opis: "Otwiera samodzielną stronę Skaner." };
  const base = { freshness: printerFreshness(printerData.status), refresh: () => ponowPakietNaZadanie(PRINTER_SCANNER_PACKAGE), actions: { more: [link] } };
  if (!serviceConnected()) return Object.assign(base, { tresc: [] });
  zaladujPakietNaZadanie(PRINTER_SCANNER_PACKAGE);
  const error = pakietNaZadanieBlad(PRINTER_SCANNER_PACKAGE);
  return Object.assign(base, { tresc: [h("div", { klasa: "printer-skanowanie-ladowanie", klucz: "printer|skanowanie|pakiet", "data-stan": error ? "blad" : "ladowanie" },
    error ? bladPobierania("Nie udało się wczytać skanera: " + error, () => ponowPakietNaZadanie(PRINTER_SCANNER_PACKAGE), "printer|skanowanie|blad") : ladowanie("Wczytuję skaner…", "printer|skanowanie|ladowanie"))] });
}
