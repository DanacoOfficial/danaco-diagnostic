import { app, CZAS } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { readEntryResource, entryView, safeEntryId } from "./area-entry.js";
import { bulkConfirm, bulkNamesList } from "./area-bulk.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Wspólne narzędzia widoków obszarów serwera (etap C3b, pakiet „obszary”): zasób z wpisu odczytu, działania zbiorcze w jednym oknie `confirm`, parametry adresu ----------
   Widoki Alarmy, Konta, Zapora, Uwierzytelnienia, Dostęp, Dzienniki, Kosz, Kopie i Historia napraw biorą dane z istniejących odczytów (`wpisZarzadzania`, `app.kosz`, `app.dziennik`),
   więc ten moduł zamienia je w obiekt `Resource` (stany: wczytywanie, odświeżanie, błąd ze starymi danymi, brak połączenia) bez zmiany sposobu pobierania.
   Działania zbiorcze wykonują te same akcje usługi co pojedyncze okna (`/api/akcje/przygotuj` → `/api/akcje/wykonaj`, wykonajNaprawe), ale po jednym potwierdzeniu w oknie `confirm`. */
const AREA_DIACRITICS = new RegExp("[\\u0300-\\u036f]", "g");

/* Zasób z wpisu odczytu { dane, blad, trwa, pobrano }, widok zasobu i bezpieczny identyfikator wiersza: `area-entry.js` (osobny moduł, bo używają go też pakiety poza „obszarami”). */
export const areaEntryResource = readEntryResource;
export const areaEntryView = entryView;
export const areaSafeId = safeEntryId;

/* Wartość filtra dozwolona w adresie (`?f=wymiar.wartość`): małe litery, cyfry i myślniki, do 40 znaków. */
export function areaSlug(text) {
  return String(text).toLowerCase().normalize("NFD").replace(AREA_DIACRITICS, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "inne";
}

/* Grupy wierszy: [{ id, label, rows }] w kolejności pierwszego wystąpienia; `order` (opcjonalnie) sortuje grupy. */
export function areaGroups(rows, keyOf, labelOf, order) {
  const map = new Map();
  for (const row of rows) {
    const key = String(keyOf(row));
    if (!map.has(key)) map.set(key, { id: areaSafeId(key), label: labelOf(row), rows: [] });
    map.get(key).rows.push(row);
  }
  const groups = Array.from(map.values());
  return order ? groups.sort(order) : groups;
}

/* Stan widoku w adresie (po „?”): odczyt i zmiana jednego parametru bez zmiany trasy. */
export function areaParam(name) {
  const params = app.trasa && app.trasa.parametry ? app.trasa.parametry : {};
  return typeof params[name] === "string" && params[name] ? params[name] : null;
}

export function areaSetParam(name, value) {
  zmienParametryAdresu({ [name]: value || null });
  odswiezWidok();
}

/* Przycisk-przełącznik z grupy opcji (np. „Grupuj: Serwer / Obszar / Brak”); opcja domyślna nie trafia do adresu. */
export function areaChoice(options) {
  const current = areaParam(options.param) || options.defaultValue;
  return h("div", { klasa: "area-kit-choice", klucz: "wybor|" + options.param, rola: "group", "aria-label": options.label, "data-wybor": options.param },
    h("span", { klasa: "area-kit-choice-label" }, options.label),
    options.options.map(([value, text]) => h("button", {
      type: "button", klasa: "area-kit-choice-button", klucz: "wybor|" + options.param + "|" + value, "aria-pressed": current === value ? "true" : "false", "data-wartosc": value,
      onclick: () => areaSetParam(options.param, value === options.defaultValue ? null : value),
    }, text)));
}

/* Czynność z blokadą serwera (serwer nie odpowiada albo naprawy wyłączone): zamiast wykonać, pokazuje powód. */
export function areaGuard(ctx, action) {
  return () => { if (ctx && ctx.blokada) powiadom(ctx.blokada, "info"); else action(); };
}

/* Działanie zbiorcze w jednym oknie `confirm` i lista nazw do okna: `area-bulk.js` (osobny moduł, bo używają go też pakiety poza „obszarami”). */
export const areaNamesList = bulkNamesList;
export const areaBulkConfirm = bulkConfirm;

/* Wykonanie akcji usługi dla jednej pozycji (przygotuj → wykonaj): to samo co przy pojedynczym oknie naprawy, hasło niepotrzebne (strona jest zalogowana). */
export function areaRunAction(server, action, target) {
  return wykonajNaprawe(server, action, target);
}

/* Zatwierdzenie pozycji kolejki przygotowanych napraw w trybie zbiorczym (to samo przygotowanie i wykonanie co „Zatwierdź” w Centrum napraw). */
export async function areaApproveQueueItem(p) {
  if (!app.adres) return { ok: false, komunikat: "Brak połączenia z usługą diagnostyki." };
  const prepared = await zadanieJson(app.adres, "/api/akcje/przygotuj", { metoda: "POST", cialo: { serwer: p.server, akcja: p.action, cel: p.target, queue_id: p.id }, limit: CZAS.limitStan });
  if (!prepared.siec) return { ok: false, komunikat: "Usługa diagnostyki nie odpowiedziała." };
  if (!prepared.dane || prepared.dane.ok !== true || typeof prepared.dane.token !== "string") return { ok: false, komunikat: (prepared.dane && prepared.dane.komunikat) || "Odmowa przygotowania." };
  const done = await zadanieJson(app.adres, "/api/akcje/wykonaj", { metoda: "POST", cialo: { token: prepared.dane.token, tryb: "bulk" }, limit: CZAS.limitAkcja });
  if (!done.siec) return { ok: false, komunikat: "Utracono połączenie w trakcie — sprawdź stan pozycji." };
  if (done.dane && done.dane.ok === true) return { ok: true, komunikat: done.dane.komunikat || "" };
  return { ok: false, komunikat: (done.dane && done.dane.komunikat) || "Naprawa nie powiodła się." };
}
