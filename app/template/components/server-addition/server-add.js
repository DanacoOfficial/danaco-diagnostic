// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { adresSerwera } from "../../common/routes.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { kolejnoscSerwerow } from "../../common/servers.js";
import { LABELS } from "../../common/labels.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource, bindResource } from "../../common/resource-model.js";
import { dropForm, ensureForm } from "../../common/form-model.js";
import { cyklTeraz, zadanieJson } from "../../common/communication.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { komunikat } from "../message/message.js";
import { confirmAction } from "../confirm/confirm.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { moznaZmieniacSerwery } from "./server-addition.js";

/* ---------- Dodawanie serwera (pakiet na żądanie „server-add”) ----------
   Formularz na `form` + `form-actions` (nazwa, adres, konto SSH; walidacja jak w usłudze), „Zastosuj” otwiera okno potwierdzenia z ryzykiem i skutkiem, a dodanie idzie przez to okno.
   Postęp (sprawdzenie dostępu, instalacja, pierwszy odczyt) to sekcja z zasobem `Resource` (odczyt co 2 s, dopóki trwa), kroki to `fact-list` ze stanem. Przy braku dostępu SSH sekcja pokazuje
   klucz publiczny do skopiowania. Stan dodawania zostaje w `app.serwery`, bo czyta go też menu i strona serwera. */
const SERVER_ADD_LABELS = { title: "Dodaj serwer", kicker: topicLabelOfRoute("add-server"), progress: "Postęp", key: "Klucz publiczny", another: "Dodaj kolejny", change: "Zmień dane", retry: "Spróbuj ponownie", open: "Otwórz serwer", name: "Nazwa", address: "Adres IP", account: "Konto SSH", data: "Dane serwera" };
const SERVER_ADD_STEPS = [
  { id: "dostep", text: "Sprawdzenie dostępu", hint: "Połączenie SSH i uprawnienia konta na nowym serwerze." },
  { id: "instalacja", text: "Instalacja programu", hint: "Kopiowanie i uruchomienie usługi diagnostyki." },
  { id: "polaczenie", text: "Pierwszy odczyt", hint: "Odczyt stanu z nowego serwera." },
];
const SERVER_ADD_STEP_STATES = { czeka: ["neutralna", "Oczekuje"], trwa: ["info", "W toku"], zrobione: ["ok", "Gotowe"], blad: ["krytyczne", "Błąd"] };
const SERVER_ADD_NAME = /^[A-Za-z][A-Za-z0-9-]{1,40}$/;
const SERVER_ADD_ADDRESS = /^(?:(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|[0-9A-Fa-f:]{2,39})$/;
const SERVER_ADD_ACCOUNT = /^[a-z_][a-z0-9_-]{0,31}$/;
const SERVER_ADD_SECTIONS = [{ id: "server", title: "Nowy serwer", fields: [
  { id: "nazwa", type: "text", label: SERVER_ADD_LABELS.name, required: true, mono: true, maxLength: 41, pattern: SERVER_ADD_NAME, patternMessage: "Nazwa może zawierać tylko małe litery, cyfry i myślniki (np. danaco-backup).",
    hint: "Małe litery, cyfry i myślniki, np. danaco-backup. Pod tą nazwą serwer pojawi się na Pulpicie." },
  { id: "adres", type: "text", label: SERVER_ADD_LABELS.address, required: true, mono: true, pattern: SERVER_ADD_ADDRESS, patternMessage: "Podaj adres IP albo nazwę serwera (np. 51.68.10.20).",
    hint: "Adres IP albo nazwa, pod którą ten serwer łączy się z nowym przez SSH." },
  { id: "konto", type: "text", label: SERVER_ADD_LABELS.account, required: true, mono: true, pattern: SERVER_ADD_ACCOUNT, patternMessage: "Niepoprawna nazwa konta SSH.", hint: "Konto, na które logujemy się, żeby zainstalować program." },
] }];
const SERVER_ADD_FORM = "server-add";

/* Odczyt postępu dodawania z usługi; kolejny odczyt co 2 s, dopóki dodawanie trwa, a po pierwszym powodzeniu odświeżenie stanu serwerów. */
async function serverAddFetch() {
  const sw = app.serwery;
  clearTimeout(sw.czasomierz);
  const r = await zadanieJson(app.adres, "/api/serwery/dodawanie", { limit: CZAS.limitStan });
  if (!(r.siec && r.dane && r.dane.ok === true)) throw new Error(bladZOdpowiedzi(r).komunikat);
  const previous = sw.dodawanie;
  sw.pobrano = true;
  sw.dodawanie = r.dane.dodawanie;
  if (sw.dodawanie && sw.dodawanie.wynik === "ok" && (!previous || previous.wynik !== "ok")) cyklTeraz();
  if (sw.dodawanie && sw.dodawanie.wynik === "trwa") sw.czasomierz = setTimeout(() => { if (app.trasa && app.trasa.widok === "dodaj-serwer") serverAddResource.reload(); }, 2000);
  return sw.dodawanie;
}

const serverAddResource = bindResource(createResource({ source: "manual", isEmpty: () => false }), serverAddFetch, { onChange: () => odswiezWidok() });

/* Dodanie serwera: obietnica kończy się powodzeniem albo wyjątkiem z powodem (okno potwierdzenia pokazuje go przy przycisku, który próbuje jeszcze raz). */
async function serverAddRequest(values) {
  const sw = app.serwery;
  sw.zajete = true;
  try {
    const r = await zadanieJson(app.adres, "/api/serwery/dodaj", { metoda: "POST", cialo: { nazwa: String(values.nazwa).trim(), adres: String(values.adres).trim(), konto: String(values.konto || "danaco-official").trim() }, limit: CZAS.limitAkcja });
    if (r.siec && r.dane && r.dane.ok === true) {
      sw.dodawanie = r.dane.dodawanie;
      serverAddResource.reload();
      return;
    }
    if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
      wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
      throw new Error(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    }
    throw new Error(bladZOdpowiedzi(r).komunikat);
  } finally {
    sw.zajete = false;
  }
}

const SERVER_ADD_RISK = { level: "srednie", reason: "Na nowym serwerze zostanie zainstalowany program diagnostyki (przez SSH); trwa to kilka minut." };
const SERVER_ADD_REVERSIBLE = { value: "partly", note: "Serwer można usunąć z listy („Więcej ▾” na jego stronie); program na nim odinstalujesz razem z usunięciem." };

function serverAddRetry(d) {
  confirmAction({
    verb: LABELS.retry, title: "Spróbować dodać serwer jeszcze raz?", target: d.nazwa + " · " + d.konto + "@" + d.adres, risk: SERVER_ADD_RISK, reversible: SERVER_ADD_REVERSIBLE,
    onConfirm: () => serverAddRequest({ nazwa: d.nazwa, adres: d.adres, konto: d.konto }),
  });
}

function serverAddAnother(keepData, d) {
  app.serwery.dodawanie = null;
  dropForm(SERVER_ADD_FORM);
  if (keepData && d) {
    const form = ensureForm(SERVER_ADD_FORM, SERVER_ADD_SECTIONS, { konto: "danaco-official" });
    Object.assign(form.values, { nazwa: d.nazwa, adres: d.adres, konto: d.konto });
  }
  odswiezWidok();
}

function serverAddProgress(d) {
  const current = SERVER_ADD_STEPS.findIndex((step) => step.id === d.etap);
  const items = SERVER_ADD_STEPS.map((step, index) => {
    let state = "czeka";
    if (d.wynik === "ok" || index < current) state = "zrobione";
    else if (index === current) state = d.wynik === "blad" ? "blad" : "trwa";
    const [level, text] = SERVER_ADD_STEP_STATES[state];
    return { id: step.id, label: step.text, value: step.hint, state: { level, text }, hint: state === "blad" ? tekstLub(d.komunikat, "Nie udało się dodać serwera.") : null };
  });
  return [
    d.wynik === "ok" ? komunikat("info", "Serwer " + d.nazwa + " dodany.") : null,
    d.wynik === "blad" ? komunikat("krytyczne", tekstLub(d.komunikat, "Nie udało się dodać serwera.")) : null,
    factList({ key: "dodawanie-kroki", label: "Kroki dodawania serwera", items }),
  ];
}

function serverAddKey(d) {
  if (d.wynik !== "blad" || !d.klucz_publiczny) return null;
  return section({ key: "dodawanie-klucz", title: SERVER_ADD_LABELS.key, subtitle: "Plik ~/.ssh/authorized_keys konta " + d.konto + " na serwerze " + d.adres + "." },
    factList({ key: "dodawanie-klucz", label: SERVER_ADD_LABELS.key, items: [{ id: "key", label: SERVER_ADD_LABELS.key, value: h("pre", { klasa: "serwery-dodawanie-klucz", klucz: "klucz-tresc" }, d.klucz_publiczny), copy: d.klucz_publiczny }] }));
}

function serverAddActions(d) {
  if (!d) return {};
  const inData = d.wynik === "ok" && kolejnoscSerwerow().includes(d.nazwa);
  const another = d.wynik === "blad" ? { id: "change", label: SERVER_ADD_LABELS.change, onclick: () => serverAddAnother(true, d) } : { id: "another", label: SERVER_ADD_LABELS.another, onclick: () => serverAddAnother(false, d) };
  if (inData) return { main: { id: "open-server", label: SERVER_ADD_LABELS.open, href: adresSerwera(d.nazwa) }, more: [another] };
  if (d.wynik === "blad") return { main: { id: "retry", label: SERVER_ADD_LABELS.retry, onclick: () => serverAddRetry(d) }, more: [another] };
  return d.wynik === "trwa" ? {} : { more: [another] };
}

export function serverAddView() {
  const sw = app.serwery;
  if (!sw.pobrano && serverAddResource.state === "idle") serverAddResource.reload();
  const base = {
    tytul: SERVER_ADD_LABELS.title, kicker: SERVER_ADD_LABELS.kicker, h1: SERVER_ADD_LABELS.title,
    lead: "Podłącz kolejny serwer: program sprawdzi dostęp SSH, zainstaluje diagnostykę i pobierze pierwszy odczyt.",
    freshness: { at: serverAddResource.fetchedAt, source: "manual", connected: app.tryb === "na-zywo" },
    refresh: () => serverAddResource.reload(),
  };
  if (!moznaZmieniacSerwery()) {
    return Object.assign(base, { tresc: [komunikat("info", "Serwery można dodawać, gdy strona ma połączenie z usługą diagnostyki.")] });
  }
  const d = sw.dodawanie;
  if (d) {
    return Object.assign(base, {
      actions: serverAddActions(d),
      tresc: [
        h("div", { klasa: "server-add", klucz: "dodawanie-postep", "data-widok": "server-add", "data-wynik": d.wynik || null },
          section({ key: "dodawanie-postep", title: SERVER_ADD_LABELS.progress, subtitle: d.nazwa + " · " + d.konto + "@" + d.adres, resource: serverAddResource, render: () => serverAddProgress(d), resourceOptions: { what: "postęp dodawania", height: 160 } }),
          serverAddKey(d)),
      ],
    });
  }
  const form = ensureForm(SERVER_ADD_FORM, SERVER_ADD_SECTIONS, { konto: "danaco-official" });
  const options = {
    target: String(form.values.nazwa || "").trim() + " · " + form.values.konto + "@" + String(form.values.adres || "").trim(), confirmTitle: "Dodać serwer?",
    risk: SERVER_ADD_RISK, reversible: SERVER_ADD_REVERSIBLE, successMessage: "Dodawanie serwera rozpoczęte.",
    onApply: (changed, current) => serverAddRequest(current.values),
  };
  return Object.assign(base, {
    tresc: [
      h("div", { klasa: "server-add", klucz: "dodawanie-formularz", "data-widok": "server-add" },
        section({ key: "dodawanie-formularz", title: SERVER_ADD_LABELS.data, subtitle: "Dane nowego serwera; „Zastosuj” pokaże podsumowanie i skutki do potwierdzenia." },
          formView(form, { label: SERVER_ADD_LABELS.title, onApply: () => applyForm(form, options) }), formActions(form, options))),
    ],
  });
}
