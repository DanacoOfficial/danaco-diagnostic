// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { serviceConnected } from "../../common/service-connection.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../common/on-demand-package.js";
import { routeAddress } from "../../common/route-registry.js";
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
