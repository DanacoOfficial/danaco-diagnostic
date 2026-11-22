// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { MESSAGES } from "../../common/labels.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { opisRyzyka, proponowanyKomunikat, wymagaPotwierdzenia } from "../../common/configuration-model.js";
import { zmienKonfiguracje } from "../../common/configuration-data.js";
import { changeCount, changedIds, commitForm, dropForm, ensureForm, errorCount, resetForm, validateForm } from "../../common/form-model.js";
import { unregisterLeaveGuard } from "../../common/leave-guard.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { oglos, powiadom } from "../notification/notification.js";
import { section } from "../section/section.js";
import { confirmAction } from "../confirm/confirm.js";
import { formView, focusFirstInvalid } from "../form/form.js";
import { formActions } from "../form-actions/form-actions.js";
import { CONFIG_REPO_LABELS, readConfigRepo } from "../configuration-repository/config-repo-resource.js";
import { wynikTestow, wynikWdrozenia } from "../configuration-deployment/configuration-deployment.js";
import { editPreviewRows, editSummary, editSummaryText } from "./config-edit-model.js";

/* ---------- Edycja pliku repozytorium konfiguracji: formularz, przyklejony pasek zapisu i okno potwierdzenia ----------
   Treść, opis zatwierdzenia i opcje po zapisie są polami `form`; pasek `form-actions` przykleja się do dołu strony. „Zapisz” najpierw sprawdza zmianę w usłudze (kontrola składni, ocena ryzyka,
   nic nie zapisuje), a potem pokazuje w oknie potwierdzenia podgląd różnic „było → będzie”, ryzyka i skutki; zapis, testy i wdrożenie wykonuje dopiero potwierdzenie.
   Usunięcie pliku to czynność z menu „Więcej” strony (`usunPlikAkcja`) z własnym oknem. */
const editStates = new Map();
const editResults = new Map();

function editState(key) {
  if (!editStates.has(key)) editStates.set(key, { nsAtOpen: undefined, busy: null, error: null });
  return editStates.get(key);
}

function riskList(risks, key) {
  const list = tablica(risks);
  if (!list.length) return null;
  return h("ul", { klasa: "configuration-editing-ryzyka", klucz: key }, list.map((r, i) => h("li", { klucz: key + "|" + i },
    plakietka(opisRyzyka(r.rodzaj).poziom, opisRyzyka(r.rodzaj).tekst, null), " ", h("span", null, r.opis || ""))));
}

function editSections(plik, path, form) {
  const summary = form ? editSummary(form.initial.tresc, form.values.tresc) : { added: 0, removed: 0, blocks: 0 };
  const lines = form ? String(form.values.tresc || "").split("\n").length : 8;
  const after = [];
  if (tablica(plik.testy).length) after.push({ id: "testy", type: "switch", label: "Uruchom testy katalogu", hint: "Testy katalogu " + plik.katalog + " idą przed zatwierdzeniem; przy niepowodzeniu plik wraca do poprzedniej treści." });
  if (plik.wdrozenie) after.push({ id: "wdroz", type: "switch", label: "Wdróż po zapisie", hint: "Narzędzie katalogu " + plik.katalog + " zmieni działający system." });
  const sections = [
    { id: "tresc", title: "Treść", fields: [{ id: "tresc", type: "textarea", label: "Treść pliku", mono: true, rows: Math.min(22, Math.max(8, lines + 2)), hint: editSummaryText(summary) }] },
    { id: "zatwierdzenie", title: "Zatwierdzenie", fields: [{ id: "komunikat", type: "text", label: "Opis zatwierdzenia", required: true, maxLength: 200, hint: "Krótko: co i dlaczego zmieniasz. Trafi do historii gita." }] },
  ];
  if (after.length) sections.push({ id: "po-zapisie", title: "Po zapisie", fields: after });
  return sections;
}

function saveFacts(path, check, form, risks) {
  const kontrola = check.kontrola || {};
  const syntaxFailed = kontrola.ok === false && !kontrola.pominieta;
  const facts = [["Plik", path, "mono"], ["Opis zatwierdzenia", form.values.komunikat.trim()]];
  if (syntaxFailed) facts.push(["Kontrola składni", "Błąd (" + kontrola.rodzaj + ")" + (kontrola.wiersz ? " w wierszu " + kontrola.wiersz : "") + ": " + kontrola.komunikat]);
  else if (!kontrola.pominieta && kontrola.rodzaj) facts.push(["Kontrola składni", "Bez błędów (" + kontrola.rodzaj + ")"]);
  else facts.push(["Kontrola składni", "Dla tego rodzaju pliku jej nie ma"]);
  for (const r of risks) facts.push([opisRyzyka(r.rodzaj).tekst, r.opis || "Usługa prosi o potwierdzenie."]);
  for (const m of tablica(check.miejsca)) facts.push(["Na serwerze", m.plik_na_serwerze + (m.tryb === "dowiazanie" ? " — dowiązanie: zmiana działa od razu" : " — kopia przy wdrożeniu"), "mono"]);
  const after = [form.values.testy ? "testy katalogu" : null, form.values.wdroz ? "wdrożenie" : null].filter(Boolean);
  facts.push(["Po zapisie", after.length ? after.join(", ") : "Tylko zatwierdzenie w historii (bez wypychania)"]);
  return facts;
}

async function applyEdit(server, path, plik, form, state) {
  if (state.busy) return false;
  const first = validateForm(form);
  if (first !== null) {
    odswiezWidok();
    focusFirstInvalid(form);
    oglos(MESSAGES.formErrors(errorCount(form)));
    return false;
  }
  if (!changedIds(form).includes("tresc")) {
    powiadom("Zmień treść pliku, żeby ją zapisać.", "info");
    return false;
  }
  editResults.delete(server + "|" + path);
  Object.assign(state, { busy: "sprawdz", error: null });
  odswiezWidok();
  let check;
  try {
    check = await readConfigRepo(server, "sprawdz", { sciezka: path, tresc: form.values.tresc });
  } catch (error) {
    Object.assign(state, { busy: null, error: error.message });
    odswiezWidok();
    return false;
  }
  state.busy = null;
  odswiezWidok();
  const risks = tablica(check.ryzyka);
  const needsConfirm = wymagaPotwierdzenia(risks) || check.wymaga_potwierdzenia === true;
  const kontrola = check.kontrola || {};
  const syntaxFailed = kontrola.ok === false && !kontrola.pominieta;
  const deploys = !!form.values.wdroz;
  const resultKey = server + "|" + path;
  let outcome = null;
  const save = async (extra) => {
    const body = Object.assign({ sciezka: path, tresc: form.values.tresc, komunikat: form.values.komunikat.trim(), testy: !!form.values.testy, wdroz: deploys }, extra);
    if (state.nsAtOpen) body.zmieniono_ns = state.nsAtOpen;
    if (syntaxFailed) body.pomin_kontrole = true;
    const r = await zmienKonfiguracje(server, "zapisz", body, body.testy || body.wdroz);
    if (!r.ok) throw new Error(r.blad);
    if (r.dane.status === "testy-nieudane") {
      editResults.set(resultKey, r.dane);
      throw new Error("Testy katalogu nie przeszły. Plik wrócił do poprzedniej treści i nie powstało zatwierdzenie.");
    }
    outcome = r.dane;
  };
  let confirmed = await confirmAction({
    verb: syntaxFailed ? CONFIG_REPO_LABELS.saveAnyway : CONFIG_REPO_LABELS.save, title: syntaxFailed ? "Zapisać mimo błędu składni?" : (plik.nowy ? "Zapisać nowy plik?" : "Zapisać zmiany pliku?"), target: path,
    danger: syntaxFailed || needsConfirm || deploys, facts: saveFacts(path, check, form, risks), preview: editPreviewRows(form.initial.tresc, form.values.tresc),
    risk: { level: syntaxFailed || needsConfirm || deploys ? "wysokie" : (risks.length || form.values.testy ? "srednie" : "niskie"),
      reason: deploys ? "Po zapisie narzędzie wdrożenia zmieni działający system." : (syntaxFailed ? "Kontrola składni odrzuca tę treść." : (needsConfirm ? "Usługa uznała tę zmianę za ryzykowną i prosi o potwierdzenie." : "Zmiana trafia do historii gita, bez wypychania.")) },
    reversible: deploys ? { value: "partly", note: "Zatwierdzenie cofniesz w historii pliku, ale wdrożenie trzeba powtórzyć." } : { value: "yes", note: "Zmianę cofniesz w historii pliku." },
    onConfirm: () => save(needsConfirm ? { potwierdzam: path } : {}),
  });
  if (confirmed && outcome && outcome.status === "wymaga-potwierdzenia") {
    const asked = tablica(outcome.ryzyka);
    outcome = null;
    confirmed = await confirmAction({
      verb: CONFIG_REPO_LABELS.saveRisk, title: "Zapisać mimo ryzyka?", target: path, danger: true,
      facts: asked.map((r) => [opisRyzyka(r.rodzaj).tekst, r.opis || "Usługa prosi o potwierdzenie."]),
      risk: { level: "wysokie", reason: "Usługa zgłosiła ryzyko przy zapisie i prosi o potwierdzenie." }, reversible: { value: "yes", note: "Zmianę cofniesz w historii pliku." },
      onConfirm: () => save({ potwierdzam: path }),
    });
  }
  if (!confirmed || !outcome) { odswiezWidok(); return false; }
  editResults.set(resultKey, outcome);
  commitForm(form);
  state.nsAtOpen = undefined;
  powiadom("Zapisano plik " + path + " (zatwierdzenie " + String(outcome.rewizja).slice(0, 7) + ").", "ok");
  // Nowy plik istnieje już w repozytorium: dalej widać go jak każdy inny, a nie pusty formularz „nowego” pliku.
  if (plik.nowy) { unregisterLeaveGuard(editFormKey(server, path)); dropForm(editFormKey(server, path)); location.hash = adresKonfiguracji(server, path); }
  odswiezWidok();
  return true;
}

function editFormKey(server, path) {
  return "config-repo-edit|" + server + "|" + path;
}

function resultView(key, w) {
  if (!w) return null;
  if (w.status === "testy-nieudane") {
    return section({ key: "config-repo-edit-result", title: "Wynik zapisu", level: "h3" },
      komunikat("krytyczne", "Testy katalogu nie przeszły. Plik wrócił do poprzedniej treści i nie powstało zatwierdzenie.", null), wynikTestow(w.testy, "edytor|testy"));
  }
  return section({ key: "config-repo-edit-result", title: "Wynik zapisu", level: "h3" },
    komunikat("info", "Zapisano plik i zatwierdzono zmianę " + String(w.rewizja).slice(0, 7) + " na gałęzi " + w.galaz + ". Zatwierdzenie jest lokalne: nic nie wypchnięto do repozytorium zdalnego.", null),
    w.testy ? wynikTestow(w.testy, "edytor|testy") : null,
    tablica(w.wdrozenie).map((d, i) => wynikWdrozenia(Object.assign({ tryb: d.tryb || "wdroz" }, d), "edytor|wdrozenie|" + i)),
    tablica(w.wdrozenie).some((d) => d.ok === false) ? komunikat("uwaga", "Wdrożenie się nie powiodło, a zatwierdzenie zostało. Cofnij je w historii pliku, jeśli to potrzebne.", null) : null);
}

/* Karta „Edycja” pliku: `plik` to odpowiedź usługi (`nowy: true` dla ścieżki, której jeszcze nie ma w repozytorium). */
export function edytorPliku(serwer, sciezka, plik) {
  const key = serwer + "|" + sciezka;
  const state = editState(key);
  const values = { tresc: plik.tresc, komunikat: plik.nowy ? "Nowy plik " + sciezka : proponowanyKomunikat(sciezka), testy: false, wdroz: false };
  const form = ensureForm(editFormKey(serwer, sciezka), editSections(plik, sciezka, null), values);
  form.sections = editSections(plik, sciezka, form);
  const dirty = changeCount(form) > 0;
  if (!dirty) state.nsAtOpen = plik.zmieniono_ns;
  const stale = dirty && !plik.nowy && state.nsAtOpen !== plik.zmieniono_ns;
  const bar = formActions(form, { target: sciezka });
  const apply = bar.querySelector('[data-akcja="apply"]');
  if (apply) {
    apply.textContent = CONFIG_REPO_LABELS.save;
    apply.onclick = () => { if (!stale) applyEdit(serwer, sciezka, plik, form, state); };
    if (stale || state.busy) apply.setAttribute("aria-disabled", "true");
  }
  return h("div", { klasa: "configuration-editing", klucz: "edytor|" + sciezka },
    plik.nowy ? komunikat("info", "Takiego pliku jeszcze nie ma. Powstanie dopiero po zapisie, razem z zatwierdzeniem w historii.", null) : null,
    stale ? komunikat("uwaga", "Plik zmienił się na serwerze od chwili, gdy zaczynałeś edycję. Zapis jest zablokowany, żeby nie nadpisać cudzej zmiany; wczytaj aktualną treść i wprowadź zmianę jeszcze raz.",
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "edit-reload", onclick: () => { resetForm(form); state.nsAtOpen = plik.zmieniono_ns; odswiezWidok(); } }, CONFIG_REPO_LABELS.loadCurrent)) : null,
    riskList(plik.ryzyka, "edytor|ryzyka-pliku"),
    plik.niezatwierdzony ? komunikat("uwaga", "Plik ma niezatwierdzone zmiany. Zapis zatwierdzi cały jego bieżący stan razem z Twoją zmianą.", null) : null,
    formView(form, { label: "Edycja pliku " + sciezka, onApply: () => { if (!stale) applyEdit(serwer, sciezka, plik, form, state); } }),
    state.busy ? h("p", { klasa: "loading", rola: "status", klucz: "edytor|trwa" }, h("span", { klasa: "loading-kolko" }), state.busy === "sprawdz" ? "Sprawdzam zmianę…" : "Zapisuję i zatwierdzam zmianę…") : null,
    state.error ? h("p", { klasa: "field-blad", rola: "alert", klucz: "edytor|blad" }, state.error) : null,
    resultView(key, editResults.get(key)),
    bar);
}

/* Pozycja menu „Więcej” strony pliku: usunięcie pliku z oknem potwierdzenia (skutki, ryzyka z usługi, cofnięcie w historii). */
export function usunPlikAkcja(serwer, sciezka, plik) {
  const base = { id: "delete-file", label: CONFIG_REPO_LABELS.deleteFile + "…", danger: true };
  if (!plik) return Object.assign(base, { disabled: true, reason: "Plik jeszcze się wczytuje." });
  return Object.assign(base, {
    onclick: async () => {
      const risks = tablica(plik.ryzyka);
      const facts = [["Plik", sciezka, "mono"]];
      for (const r of risks) facts.push([opisRyzyka(r.rodzaj).tekst, r.opis || ""]);
      if (plik.niezatwierdzony) facts.push(["Niezatwierdzone zmiany", "Plik ma zmiany, które przepadłyby razem z nim. Usługa odmówi usunięcia, dopóki ich nie zatwierdzisz albo nie odrzucisz."]);
      const confirmed = await confirmAction({
        verb: CONFIG_REPO_LABELS.deleteFile, title: "Usunąć plik " + sciezka + "?", target: sciezka, danger: true, facts,
        risk: { level: "wysokie", reason: "Plik zniknie z repozytorium, a usunięcie zostanie zatwierdzone w jego historii (lokalnie, bez wypychania)." },
        reversible: { value: "partly", note: "Usunięcie cofniesz w historii pliku. Plik trafia do kosza serwera, a gdy kosz nie obejmuje tego miejsca, jego treść zostaje tylko w historii git." },
        onConfirm: async () => {
          const r = await zmienKonfiguracje(serwer, "usun", { sciezka, komunikat: "Usunięcie pliku " + sciezka, zmieniono_ns: plik.zmieniono_ns, potwierdzam: sciezka });
          if (!r.ok) throw new Error(r.blad);
          if (r.dane.status !== "usunieto") throw new Error("Usługa nie usunęła pliku: " + (r.dane.komunikat || "odpowiedź bez stanu usunięcia"));
          editStates.delete(serwer + "|" + sciezka);
          unregisterLeaveGuard(editFormKey(serwer, sciezka));
          dropForm(editFormKey(serwer, sciezka));
          powiadom("Usunięto plik " + sciezka + " (zatwierdzenie " + String(r.dane.rewizja).slice(0, 7) + ").", "ok");
        },
      });
      if (confirmed) location.hash = adresKonfiguracji(serwer);
    },
  });
}
