// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { dataGodzina, tablica } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { zParametrami } from "../../common/routes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource, bindResource } from "../../common/resource-model.js";
import { dropForm, ensureForm } from "../../common/form-model.js";
import { zadanieJson } from "../../common/communication.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { kluczeDostepuWPrzegladarce, pochodzenieKlucza, wylogujLokalnie, zarejestrujUrzadzenie } from "../login/login.js";
import { zmianaProfilu } from "../phone/phone.js";
import { WIELKOSCI_TEKSTU, wielkoscTekstu, zastosujWielkoscTekstu } from "./appearance.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../notification/notification.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { plakietka } from "../badge/badge.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { phoneReload, phoneSection } from "../phone/phone-view.js";

/* ---------- Profil właściciela (pakiet na żądanie „profile”) ----------
   Szkielet strony (Wstecz, okruszki, świeżość z ⟳, karty w adresie `?karta=`): Konto (wygląd, hasło, adres e-mail), Urządzenia (klucze logowania i zalogowane urządzenia jako `data-table`)
   oraz Powiadomienia (sekcja „Telefon i powiadomienia”). Formularze to `form` + `form-actions` (walidacja przy opuszczeniu pola, licznik zmian, „Zastosuj” z oknem potwierdzenia i podglądem
   „było → będzie”), odczyt profilu to zasób `Resource`, a czynności na urządzeniach idą przez okno potwierdzenia (także zbiorczo, jednym oknem). Hasła nie zostają w pamięci formularza po zapisie. */
const PROFILE_LABELS = {
  title: "Profil", kicker: topicLabelOfRoute("profile"), lead: "Konto właściciela: wygląd strony, hasło, adres e-mail, urządzenia do logowania i powiadomienia.",
  tabs: "Karty profilu", account: "Konto", devices: "Urządzenia", notifications: "Powiadomienia",
  appearance: "Wygląd", password: "Hasło", email: "Adres e-mail", keys: "Urządzenia do logowania", sessions: "Zalogowane urządzenia",
  textSize: "Wielkość tekstu", currentPassword: "Obecne hasło", newPassword: "Nowe hasło", repeatPassword: "Powtórz hasło", newEmail: "Nowy adres", code: "Kod z e-maila", currentEmail: "Obecny adres",
  add: "Dodaj to urządzenie", remove: "Usuń", logout: "Wyloguj", name: "Urządzenie", origin: "Rodzaj", added: "Dodane", last: "Ostatnio", source: "Źródło", since: "Od", here: "To urządzenie", other: "Inny adres",
};
const PROFILE_TABS = [{ id: "konto", label: PROFILE_LABELS.account }, { id: "urzadzenia", label: PROFILE_LABELS.devices }, { id: "powiadomienia", label: PROFILE_LABELS.notifications }];
const PROFILE_STATE = { owner: null, emailSent: false, emailAddress: "" };
const PROFILE_FORMS = ["profile-appearance", "profile-password", "profile-email", "profile-email-code"];

const profileResource = bindResource(createResource({ source: "manual", isEmpty: () => false }), async () => {
  const r = await zadanieJson(app.adres, "/api/profil", { limit: CZAS.limitStan });
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  if (!(r.siec && r.dane && r.dane.ok === true)) throw new Error(bladZOdpowiedzi(r).komunikat);
  return r.dane;
}, { onChange: () => odswiezWidok() });

/* Po wylogowaniu `app.profil` jest nowym obiektem: zasób, formularze i etap zmiany adresu zaczynają od zera. Dane starsze niż 30 s są odświeżane przy wejściu na stronę. */
function profileSync() {
  if (PROFILE_STATE.owner !== app.profil) {
    PROFILE_STATE.owner = app.profil;
    Object.assign(profileResource, { state: "idle", data: null, error: null, fetchedAt: null, requestId: profileResource.requestId + 1, pending: null });
    Object.assign(PROFILE_STATE, { emailSent: false, emailAddress: "" });
    for (const key of PROFILE_FORMS) dropForm(key);
  }
  if (!app.sesja || !app.adres) return;
  if (profileResource.state === "idle" || (profileResource.state === "ready" && !profileResource.pending && Date.now() - profileResource.fetchedAt > 30000)) profileResource.reload();
}

function profileReloadAll() {
  profileResource.reload();
  phoneReload();
}

/* Czynność na koncie przez okno potwierdzenia: `run` kończy się powodzeniem albo wyjątkiem z powodem (okno zostaje, a przycisk próbuje jeszcze raz); po powodzeniu toast i nowy odczyt profilu. */
function profileAct(spec) {
  confirmAction({
    verb: spec.verb, title: spec.title, target: spec.target, danger: !!spec.danger, risk: spec.risk, reversible: spec.reversible, preview: spec.preview,
    onConfirm: async () => {
      app.profil.zajete = spec.key;
      try { spec.result = await spec.run(); } finally { if (app.profil) app.profil.zajete = null; }
    },
  }).then((ok) => { if (ok) powiadom(spec.success(spec.result), "ok"); profileResource.reload(); });
}

/* Formularz po zapisie hasła albo kodu: wartości (bieżące i „zapisane”) są puste, a nowa generacja formularza zmusza pola do narysowania się od nowa, więc wpisany tekst nie zostaje ani w pamięci, ani w polu. */
function profileWipe(form) {
  for (const section of form.sections) for (const field of section.fields) { form.values[field.id] = ""; form.initial[field.id] = ""; }
  form.touched = {};
  form.errors = {};
  form.generation += 1;
}

/* ----- Konto: wygląd ----- */
function profileAppearance() {
  const form = ensureForm("profile-appearance", [{ id: "look", title: "Tekst", fields: [
    { id: "size", type: "select", label: PROFILE_LABELS.textSize, options: WIELKOSCI_TEKSTU.map(([value, label]) => ({ value, label })),
      hint: "Powiększa albo zmniejsza cały tekst strony i okna asystenta. Zostaje zapamiętane w tej przeglądarce." },
  ] }], { size: wielkoscTekstu() });
  const options = {
    target: "Ta przeglądarka", confirmTitle: "Zmienić wielkość tekstu?", successMessage: "Wielkość tekstu zmieniona.",
    risk: { level: "niskie", reason: "Zmiana dotyczy tylko tej przeglądarki." }, reversible: { value: "yes", note: "Wybierz poprzednią wielkość i zastosuj jeszcze raz." },
    onApply: (changed) => { zastosujWielkoscTekstu(changed.size); },
  };
  return section({ key: "profil-wyglad", title: PROFILE_LABELS.appearance }, formView(form, { label: "Ustawienia wyglądu", onApply: () => applyForm(form, options) }), formActions(form, options));
}

/* ----- Konto: hasło ----- */
function profilePassword() {
  const form = ensureForm("profile-password", [{ id: "pass", title: "Zmiana hasła", fields: [
    { id: "obecne", type: "password", label: PROFILE_LABELS.currentPassword, required: true },
    { id: "nowe", type: "password", label: PROFILE_LABELS.newPassword, required: true, hint: "Co najmniej 8 znaków. Hasło obowiązuje też w sesjach Claude; inne urządzenia zostaną wylogowane.",
      validate: (value) => (String(value).length < 8 ? "Nowe hasło musi mieć co najmniej 8 znaków." : null) },
    { id: "powtorz", type: "password", label: PROFILE_LABELS.repeatPassword, required: true, validate: (value, values) => (value !== values.nowe ? "Nowe hasło i jego powtórzenie się różnią." : null) },
  ] }], { obecne: "", nowe: "", powtorz: "" });
  const options = {
    target: "Hasło właściciela", confirmTitle: "Zmienić hasło?", successMessage: "Hasło zmienione. Obowiązuje też w sesjach Claude; inne urządzenia zostały wylogowane.",
    risk: { level: "srednie", reason: "Poprzednie hasło przestaje działać, a pozostałe urządzenia zostaną wylogowane." }, reversible: { value: "no", note: "Poprzedniego hasła nie da się przywrócić; ustaw nowe w tym samym formularzu." },
    onApply: async (changed, current) => {
      await zmianaProfilu("/api/profil/haslo", { obecne: current.values.obecne, nowe: current.values.nowe });
      profileWipe(current);
      profileResource.reload();
    },
  };
  return section({ key: "profil-haslo", title: PROFILE_LABELS.password }, formView(form, { label: "Zmiana hasła", onApply: () => applyForm(form, options) }), formActions(form, options));
}

/* ----- Konto: adres e-mail (dwa kroki: kod na nowy adres, potem zapis z kodem) ----- */
function profileEmail(data) {
  const sent = PROFILE_STATE.emailSent;
  const facts = factList({ key: "profil-email-fakty", label: PROFILE_LABELS.email, items: [
    { id: "current", label: PROFILE_LABELS.currentEmail, value: data.email || "brak" },
    sent ? { id: "sent", label: PROFILE_LABELS.newEmail, value: PROFILE_STATE.emailAddress, hint: "Kod z wiadomości wpisz poniżej; ważny jest 10 minut." } : null,
  ].filter(Boolean) });
  let formNode;
  if (!sent) {
    const form = ensureForm("profile-email", [{ id: "address", title: "Nowy adres", fields: [{ id: "email", type: "email", label: PROFILE_LABELS.newEmail, required: true, hint: "Na ten adres przyjdzie kod potwierdzający." }] }], { email: "" });
    const options = {
      target: "Adres e-mail właściciela", confirmTitle: "Wysłać kod na nowy adres?", successMessage: "Kod wysłany na nowy adres.",
      risk: { level: "niskie", reason: "Adres zmieni się dopiero po wpisaniu kodu z wiadomości." }, reversible: { value: "yes", note: "Bez kodu adres się nie zmienia." },
      onApply: async (changed, current) => {
        const address = String(current.values.email).trim();
        const answer = await zmianaProfilu("/api/profil/email/kod", { email: address });
        Object.assign(PROFILE_STATE, { emailSent: true, emailAddress: answer.email || address });
      },
    };
    formNode = [formView(form, { label: PROFILE_LABELS.newEmail, onApply: () => applyForm(form, options) }), formActions(form, options)];
  } else {
    const form = ensureForm("profile-email-code", [{ id: "code", title: "Potwierdzenie", fields: [{ id: "kod", type: "text", label: PROFILE_LABELS.code, required: true, mono: true, pattern: /^\s*\d{6}\s*$/, patternMessage: "Wpisz sześciocyfrowy kod z e-maila." }] }], { kod: "" });
    const options = {
      target: PROFILE_STATE.emailAddress, confirmTitle: "Zmienić adres e-mail?", successMessage: "Adres zmieniony.",
      risk: { level: "srednie", reason: "Kody logowania i powiadomienia będą przychodzić na nowy adres." }, reversible: { value: "partly", note: "Adres można zmienić jeszcze raz tą samą drogą." },
      onApply: async (changed, current) => {
        await zmianaProfilu("/api/profil/email", { kod: String(current.values.kod).trim() });
        Object.assign(PROFILE_STATE, { emailSent: false, emailAddress: "" });
        dropForm("profile-email");
        profileWipe(current);
        profileResource.reload();
      },
    };
    formNode = [formView(form, { label: PROFILE_LABELS.code, onApply: () => applyForm(form, options) }), formActions(form, options)];
  }
  const another = sent ? h("button", { type: "button", klasa: "button button-maly button-obrys", "data-akcja": "email-change-address", klucz: "email|inny", onclick: () => { Object.assign(PROFILE_STATE, { emailSent: false, emailAddress: "" }); dropForm("profile-email-code"); odswiezWidok(); } }, PROFILE_LABELS.other) : null;
  return section({ key: "profil-email", title: PROFILE_LABELS.email, actions: another }, facts, formNode);
}

/* ----- Urządzenia do logowania (klucze: twarz, odcisk palca, klucz sprzętowy) ----- */
function profileRemoveKeys(keys) {
  const names = keys.map((u) => u.nazwa).join(", ");
  profileAct({
    key: "urzadzenia", verb: PROFILE_LABELS.remove, title: keys.length > 1 ? "Usunąć " + keys.length + " urządzenia z profilu?" : "Usunąć urządzenie z profilu?", target: names, danger: true,
    risk: { level: "srednie", reason: "Z usuniętego urządzenia nie zalogujesz się już twarzą ani odciskiem palca; zostaje login kodem z e-maila." },
    reversible: { value: "yes", note: "Urządzenie można dodać ponownie z jego przeglądarki przyciskiem „" + PROFILE_LABELS.add + "”." },
    preview: keys.map((u) => ({ id: u.id, label: u.nazwa, before: "dodane", after: "usunięte" })),
    run: async () => { for (const u of keys) await zmianaProfilu("/api/profil/urzadzenie/usun", { id: u.id }); },
    success: () => (keys.length > 1 ? "Urządzenia usunięte." : "Urządzenie usunięte."),
  });
}

function profileAddKey() {
  profileAct({
    key: "dodaj", verb: "Dodaj", title: "Dodać to urządzenie do logowania?", target: "Ta przeglądarka",
    risk: { level: "niskie", reason: "Przeglądarka poprosi o twarz, odcisk palca albo klucz; od tej pory logujesz się nimi bez kodu z e-maila." },
    reversible: { value: "yes", note: "Urządzenie usuniesz z listy przyciskiem „" + PROFILE_LABELS.remove + "”." },
    run: async () => { const wynik = await zarejestrujUrzadzenie(app.sesja); if (!wynik.ok) throw new Error(wynik.blad); return wynik; },
    success: (wynik) => (wynik.juzDodane ? "To urządzenie jest już na liście." : "Urządzenie dodane."),
  });
}

function profileKeys(data) {
  const keys = tablica(data.urzadzenia).map((u) => Object.assign({}, u, { id: String(u.id) }));
  const canAdd = !!data.dodawanie_urzadzen && kluczeDostepuWPrzegladarce();
  const add = canAdd ? h("button", { type: "button", klasa: "button button-maly", "data-akcja": "key-add", klucz: "klucze|dodaj", opis: OPISY.przyciski.dodajUrzadzenie, onclick: profileAddKey }, PROFILE_LABELS.add) : null;
  const table = dataTable({
    key: "profil-klucze", label: PROFILE_LABELS.keys, rows: keys, select: true, defaultSort: "k-added", rowLabel: (row) => row.nazwa, emptyText: "Brak urządzeń. Logowanie wymaga kodu z e-maila.",
    columns: [
      { id: "k-name", label: PROFILE_LABELS.name, priority: 1, main: true, sortable: true, value: (row) => row.nazwa },
      { id: "k-origin", label: PROFILE_LABELS.origin, priority: 2, sortable: true, value: (row) => pochodzenieKlucza(row) },
      { id: "k-added", label: PROFILE_LABELS.added, priority: 2, sortable: true, value: (row) => row.dodano || "", render: (row) => dataGodzina(row.dodano) || "—" },
      { id: "k-last", label: PROFILE_LABELS.last, priority: 3, sortable: true, value: (row) => row.ostatnio || "", render: (row) => (row.ostatnio ? dataGodzina(row.ostatnio) : "—") },
    ],
    actions: (row) => ({ main: { label: PROFILE_LABELS.remove, icon: "kosz", opis: OPISY.przyciski.usunUrzadzenie, onclick: () => profileRemoveKeys([row]) } }),
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", "data-akcja": "keys-remove-selected", klucz: "klucze|usun-zaznaczone", onclick: () => profileRemoveKeys(chosen) }, PROFILE_LABELS.remove + " zaznaczone"),
  });
  return section({ key: "profil-urzadzenia", title: PROFILE_LABELS.keys, subtitle: "Klucze, którymi logujesz się twarzą, odciskiem palca albo kluczem sprzętowym.", actions: add }, table);
}

/* ----- Zalogowane urządzenia (sesje) ----- */
function profileLogout(sessions) {
  const names = sessions.map((s) => s.opis || "Urządzenie").join(", ");
  profileAct({
    key: "sesje", verb: PROFILE_LABELS.logout, title: sessions.length > 1 ? "Wylogować " + sessions.length + " urządzenia?" : "Wylogować urządzenie?", target: names, danger: true,
    risk: { level: "niskie", reason: "Sesja na tamtym urządzeniu kończy się od razu; trzeba się tam zalogować ponownie." }, reversible: { value: "yes", note: "Urządzenie zaloguje się ponownie hasłem i kodem albo kluczem." },
    preview: sessions.map((s) => ({ id: s.id, label: s.opis || "Urządzenie", before: "zalogowane", after: "wylogowane" })),
    run: async () => { for (const s of sessions) await zmianaProfilu("/api/profil/sesja/wyloguj", { id: s.id }); },
    success: () => (sessions.length > 1 ? "Urządzenia wylogowane." : "Urządzenie wylogowane."),
  });
}

function profileSessions(data) {
  const sessions = tablica(data.sesje).map((s) => Object.assign({}, s, { id: String(s.id) }));
  const table = dataTable({
    key: "profil-sesje", label: PROFILE_LABELS.sessions, rows: sessions, select: true, defaultSort: "s-since", rowLabel: (row) => row.biezaca ? PROFILE_LABELS.here : (row.opis || "Urządzenie"), emptyText: "Brak innych sesji.",
    columns: [
      { id: "s-name", label: PROFILE_LABELS.name, priority: 1, main: true, sortable: true, value: (row) => (row.biezaca ? PROFILE_LABELS.here : (row.opis || "Urządzenie")),
        render: (row) => (row.biezaca ? h("span", { klasa: "profil-nazwa" }, PROFILE_LABELS.here, plakietka("ok", "Bieżąca")) : (row.opis || "Urządzenie")) },
      { id: "s-source", label: PROFILE_LABELS.source, priority: 2, sortable: true, value: (row) => row.zrodlo || "" },
      { id: "s-since", label: PROFILE_LABELS.since, priority: 2, sortable: true, value: (row) => row.utworzono || "", render: (row) => dataGodzina(row.utworzono) || "—" },
    ],
    actions: (row) => (row.biezaca ? {} : { main: { label: PROFILE_LABELS.logout, icon: "zamknij", opis: OPISY.przyciski.wylogujSesje, onclick: () => profileLogout([row]) } }),
    bulk: (chosen) => (chosen.some((s) => !s.biezaca)
      ? h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", "data-akcja": "sessions-logout-selected", klucz: "sesje|wyloguj-zaznaczone", onclick: () => profileLogout(chosen.filter((s) => !s.biezaca)) }, PROFILE_LABELS.logout + " zaznaczone")
      : h("span", { klasa: "przyciszone", klucz: "sesje|bez-wylogowania" }, "Bieżącej sesji nie wylogujesz stąd.")),
  });
  return section({ key: "profil-sesje", title: PROFILE_LABELS.sessions, subtitle: "Sesje zalogowane teraz; wylogowanie kończy sesję na tamtym urządzeniu." }, table);
}

function profileTabs(t) {
  const known = PROFILE_TABS.some((tab) => tab.id === t.parametry.karta);
  const active = known ? t.parametry.karta : PROFILE_TABS[0].id;
  return { active, descriptor: { label: PROFILE_LABELS.tabs, active, items: PROFILE_TABS.map((tab) => ({ id: tab.id, label: tab.label, address: zParametrami("#/profil", Object.assign({}, t.parametry, { karta: tab.id === PROFILE_TABS[0].id ? null : tab.id })) })) } };
}

export function profileView(t) {
  profileSync();
  const tabs = profileTabs(t);
  const content = (data) => {
    if (tabs.active === "urzadzenia") return [profileKeys(data), profileSessions(data)];
    if (tabs.active === "powiadomienia") return [phoneSection()];
    return [profileAppearance(), profilePassword(), profileEmail(data)];
  };
  return {
    tytul: PROFILE_LABELS.title, kicker: PROFILE_LABELS.kicker, h1: PROFILE_LABELS.title, lead: PROFILE_LABELS.lead,
    tabs: tabs.descriptor, freshness: { at: profileResource.fetchedAt, source: "manual", connected: app.tryb === "na-zywo" }, refresh: () => profileReloadAll(),
    tresc: [h("div", { klasa: "profile", klucz: "profil|" + tabs.active, "data-widok": "profile", "data-karta-profilu": tabs.active },
      tabs.active === "powiadomienia" ? phoneSection() : resourceView(profileResource, { key: "profil", what: "profil", height: 240, render: content }))],
  };
}
