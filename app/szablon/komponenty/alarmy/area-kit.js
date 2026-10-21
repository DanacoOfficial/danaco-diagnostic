import { app, CZAS } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { pluralPl } from "../../wspolne/labels.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { cyklTeraz, zadanieJson } from "../../wspolne/komunikacja.js";
import { pobierzObszarZarzadzania } from "../../wspolne/zarzadzanie.js";
import { errorReason } from "../../wspolne/resource-model.js";
import { resourceView } from "../resource-state/resource-state.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Wspólne narzędzia widoków obszarów serwera (etap C3b, pakiet „obszary”): zasób z wpisu odczytu, działania zbiorcze w jednym oknie `confirm`, parametry adresu ----------
   Widoki Alarmy, Konta, Zapora, Uwierzytelnienia, Dostęp, Dzienniki, Kosz, Kopie i Historia napraw biorą dane z istniejących odczytów (`wpisZarzadzania`, `app.kosz`, `app.dziennik`),
   więc ten moduł zamienia je w obiekt `Resource` (stany: wczytywanie, odświeżanie, błąd ze starymi danymi, brak połączenia) bez zmiany sposobu pobierania.
   Działania zbiorcze wykonują te same akcje usługi co pojedyncze okna (`/api/akcje/przygotuj` → `/api/akcje/wykonaj`, wykonajNaprawe), ale po jednym potwierdzeniu w oknie `confirm`. */
const AREA_PREVIEW_ROWS = 8;
const AREA_NAMES_IN_WINDOW = 12;
const AREA_DIACRITICS = new RegExp("[\\u0300-\\u036f]", "g");

/* Obiekt `Resource` z wpisu odczytu { dane, blad, trwa, pobrano }: bez danych — wczytywanie albo błąd, z danymi — gotowe, odświeżane albo błąd ze starymi danymi; offline bez własnego komunikatu. */
export function areaEntryResource(entry, options) {
  const opts = options || {};
  const hasData = entry.dane !== null && entry.dane !== undefined;
  const connected = app.tryb === "na-zywo";
  let state;
  if (!connected) state = "offline";
  else if (hasData) state = entry.trwa ? "refreshing" : (entry.blad ? "error" : ((opts.isEmpty && opts.isEmpty(entry.dane)) ? "empty" : "ready"));
  else state = entry.blad ? "error" : "loading";
  return {
    state, data: hasData ? entry.dane : null, error: entry.blad ? { message: errorReason(entry.blad), code: null } : null,
    fetchedAt: entry.pobrano ? entry.pobrano : null, source: "auto", isEmpty: opts.isEmpty || (() => false), reload: opts.reload || (() => { pobierzObszarZarzadzania(app.trasa, true); odswiezWidok(); }),
  };
}

/* Widok zasobu z wpisu odczytu: opcje jak w `resourceView` (what, emptyWhat, height, render, nextStep) plus `reload` i `isEmpty`. */
export function areaEntryView(key, entry, options) {
  const resource = areaEntryResource(entry, options);
  return resourceView(resource, Object.assign({ key, onRetry: resource.reload }, options));
}

/* Identyfikator wiersza dozwolony w adresie (`?row=`, `?panel=`): tylko znaki z listy trasy, do 150 znaków; powtórzenia dostają kolejny numer (zbiór `used` wspólny dla jednej listy). */
export function areaSafeId(text, used) {
  const base = String(text).replace(/[^A-Za-z0-9_.:@\/+-]/g, "_").slice(0, 150) || "pozycja";
  let id = base;
  if (used) {
    let n = 1;
    while (used.has(id)) { n += 1; id = base + "_" + n; }
    used.add(id);
  }
  return id;
}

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

/* Lista nazw do okna potwierdzenia: najwyżej kilkanaście, reszta jako „… i N kolejnych”. */
export function areaNamesList(names) {
  const shown = names.slice(0, AREA_NAMES_IN_WINDOW).join(", ");
  return names.length > AREA_NAMES_IN_WINDOW ? shown + " … i " + (names.length - AREA_NAMES_IN_WINDOW) + " " + pluralPl(names.length - AREA_NAMES_IN_WINDOW, "kolejna", "kolejne", "kolejnych") : shown;
}

function areaAfterBulk() {
  cyklTeraz();
  setTimeout(() => cyklTeraz(), 2000);
  try { pobierzObszarZarzadzania(app.trasa, true); } catch (_) { /* odczyt obszaru odświeży się przy następnym rysowaniu */ }
  odswiezWidok();
}

/* Działanie zbiorcze w jednym oknie `confirm`. spec: { verb, title, noun ("kont" — dopełniacz liczby mnogiej do podsumowań), items: [{ id, label, skip (powód pominięcia albo null), change: { before, after }, run: () => Promise<{ ok, komunikat }> }],
   risk: { level, reason }, reversible: { value, note }, effects (teksty „co się stanie”), danger, concurrency (1–4), done (callback po sukcesie) }.
   Pozycje pominięte są wymienione w oknie; błędy zostają w oknie, a ponowna próba wykonuje tylko pozycje, które się nie udały. Zwraca obietnicę prawdy po wykonaniu. */
export function areaBulkConfirm(spec) {
  const todo = spec.items.filter((item) => !item.skip);
  const skipped = spec.items.filter((item) => item.skip);
  if (!todo.length) { powiadom(skipped.length ? "Żadna z zaznaczonych pozycji nie pozwala na tę czynność: " + skipped[0].skip : "Nic nie zaznaczono.", "info"); return Promise.resolve(false); }
  const finished = new Set();
  const workers = Math.max(1, Math.min(spec.concurrency || 1, 4));
  const facts = [["Obejmie", areaNamesList(todo.map((item) => item.label))]];
  if (spec.effects && spec.effects.length) facts.push(["Co się stanie", spec.effects.join(" ")]);
  if (skipped.length) facts.push(["Pominie (" + skipped.length + ")", areaNamesList(skipped.map((item) => item.label + " — " + item.skip))]);
  const preview = todo.filter((item) => item.change).slice(0, AREA_PREVIEW_ROWS).map((item) => ({ id: item.id, label: item.label, before: item.change.before, after: item.change.after }));
  return confirmAction({
    verb: spec.verb, title: spec.title, target: todo.length + " " + (spec.noun || "pozycji"), facts, preview, danger: spec.danger,
    risk: spec.risk, reversible: spec.reversible,
    onConfirm: async () => {
      const queue = todo.filter((item) => !finished.has(item.id));
      const failures = [];
      const worker = async () => {
        while (queue.length) {
          const item = queue.shift();
          let result;
          try { result = await item.run(); } catch (error) { result = { ok: false, komunikat: errorReason(error) }; }
          if (result && result.ok) finished.add(item.id); else failures.push(item.label + " — " + ((result && result.komunikat) || "błąd"));
        }
      };
      await Promise.all(Array.from({ length: workers }, worker));
      if (failures.length) throw new Error("nieudane " + failures.length + " z " + (failures.length + finished.size) + ": " + failures.slice(0, 3).join("; ") + (failures.length > 3 ? " …" : ""));
    },
  }).then((ok) => {
    if (ok) {
      powiadom(spec.verb + ": " + todo.length + " " + (spec.noun || "pozycji") + ".", "ok");
      areaAfterBulk();
      if (spec.done) spec.done();
    }
    return ok;
  });
}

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
