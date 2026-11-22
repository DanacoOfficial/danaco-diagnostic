// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Poczta: logika widoków bez DOM (testy w node: testy/modele_js/mail-model.test.mjs) ----------
   Wiersze list kont, domen, reguł przekazywania i wiadomości, wymiary filtrów (stan, domena, rozmiar), plany działań zbiorczych (kogo pominąć i dlaczego), opisy pól formularzy
   dla klocka `form` oraz adresy stron Poczty (adresy `#/poczta…` zostają bez zmian, stan widoku jest po „?”). */
const MAIL_MIB = 1048576;

export const MAIL_OFFLINE = "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.";
const MAIL_GIB = 1073741824;

export const MAIL_TABS = [{ id: "konta", label: "Konta" }, { id: "domeny", label: "Domeny" }, { id: "przekazywanie", label: "Przekazywanie" }];
export const MAIL_DEFAULT_TAB = "konta";
export const MAIL_ACCOUNT_TABS = [{ id: "ustawienia", label: "Ustawienia" }, { id: "aliasy", label: "Aliasy" }];
export const MAIL_ACCOUNT_DEFAULT_TAB = "ustawienia";

export function mailTab(value) {
  return MAIL_TABS.some((tab) => tab.id === value) ? value : MAIL_DEFAULT_TAB;
}

export function mailAccountTab(value) {
  return MAIL_ACCOUNT_TABS.some((tab) => tab.id === value) ? value : MAIL_ACCOUNT_DEFAULT_TAB;
}

/* ----- adresy ----- */
function mailSegment(value) {
  return encodeURIComponent(String(value));
}

export function mailAddress(tab) {
  return tab && tab !== MAIL_DEFAULT_TAB ? "#/poczta?karta=" + tab : "#/poczta";
}

export function mailAccountAddress(id, tab) {
  return "#/poczta/konto/" + mailSegment(id) + (tab && tab !== MAIL_ACCOUNT_DEFAULT_TAB ? "?karta=" + tab : "");
}

export function mailDomainAddress(id) {
  return "#/poczta/domena/" + mailSegment(id);
}

export function mailMailboxAddress(account, folder, message) {
  return "#/poczta/skrzynka/" + mailSegment(account) + (folder ? "/" + mailSegment(folder) + (message ? "/" + mailSegment(message) : "") : "");
}

/* Adres listy kont z filtrem domeny (`?f=domena.<id>`), jeśli identyfikator mieści się w dozwolonym zapisie filtra. */
export function mailFilteredAddress(tab, dimension, value) {
  const base = mailAddress(tab);
  return mailFilterValueOk(value) ? base + (base.includes("?") ? "&" : "?") + "f=" + dimension + "." + value : base;
}

export function mailFilterValueOk(value) {
  return /^[A-Za-z0-9_-]{1,40}$/.test(String(value));
}

function mailList(value) {
  return Array.isArray(value) ? value : [];
}

/* ----- konta ----- */
export const MAIL_ACCOUNT_STATES = [["aktywne", "Aktywne"], ["prawie-pelne", "Prawie pełne"], ["wylaczone", "Wyłączone"], ["administrator", "Administrator"]];
export const MAIL_STATE_LEVELS = { aktywne: "ok", "prawie-pelne": "uwaga", wylaczone: "uwaga", administrator: "info" };
export const MAIL_STATE_HINTS = {
  administrator: "Konto administracyjne serwera pocztowego, którego używa diagnostyka.",
  wylaczone: "Konto nie może się zalogować, ale nadal przyjmuje pocztę.",
  "prawie-pelne": "Skrzynka zajmuje ponad 90% limitu.",
  aktywne: "Konto może się logować i odbierać pocztę.",
};
export const MAIL_SIZE_BUCKETS = [["do-100-mib", "Do 100 MiB"], ["do-1-gib", "100 MiB – 1 GiB"], ["ponad-1-gib", "Ponad 1 GiB"]];

export function mailAccountState(account) {
  if (account.administrator) return "administrator";
  if (account.wylaczone) return "wylaczone";
  if (account.limit_b && account.rozmiar_b >= 0.9 * account.limit_b) return "prawie-pelne";
  return "aktywne";
}

export function mailSizeBucket(bytes) {
  const size = Number(bytes) || 0;
  if (size < 100 * MAIL_MIB) return "do-100-mib";
  return size < MAIL_GIB ? "do-1-gib" : "ponad-1-gib";
}

export function mailUsagePercent(size, limit) {
  return limit ? Math.round((100 * (size || 0)) / limit) : null;
}

/* Wiersze listy kont ze wszystkich domen przeglądu. */
export function mailAccountRows(domains) {
  return mailList(domains).flatMap((domain) => mailList(domain.konta).map((account) => ({
    id: account.id, address: account.adres, name: account.nazwa || "", description: account.opis || "", domainId: account.domena_id || domain.id, domainName: domain.nazwa,
    size: account.rozmiar_b || 0, limit: account.limit_b || null, usage: mailUsagePercent(account.rozmiar_b, account.limit_b), aliases: mailList(account.aliasy), disabled: !!account.wylaczone,
    admin: !!account.administrator, created: account.utworzono || null, state: mailAccountState(account), sizeBucket: mailSizeBucket(account.rozmiar_b),
  })));
}

export function mailAccountText(row) {
  return [row.address, row.name, row.description, row.domainName].concat(row.aliases.map((alias) => alias.adres)).join(" ");
}

export function mailAccountById(domains, id) {
  return mailAccountRows(domains).find((row) => row.id === id) || null;
}

/* Wymiary filtrów listy kont: stan, domena (tylko identyfikatory dozwolone w adresie) i rozmiar skrzynki. */
export function mailAccountDimensions(domains) {
  return [
    { id: "stan", label: "Stan", value: (row) => row.state, options: MAIL_ACCOUNT_STATES.map(([value, label]) => ({ value, label })) },
    { id: "domena", label: "Domena", value: (row) => row.domainId, options: mailList(domains).filter((domain) => mailFilterValueOk(domain.id)).map((domain) => ({ value: domain.id, label: "@" + domain.nazwa })) },
    { id: "rozmiar", label: "Rozmiar", value: (row) => row.sizeBucket, options: MAIL_SIZE_BUCKETS.map(([value, label]) => ({ value, label })) },
  ];
}

/* ----- domeny ----- */
export const MAIL_DOMAIN_STATES = [["wlaczona", "Włączona"], ["wylaczona", "Wyłączona"]];
export const MAIL_DOMAIN_CONTENT = [["z-kontami", "Z kontami"], ["puste", "Bez kont"]];

export function mailDomainRows(domains) {
  return mailList(domains).map((domain) => {
    const accounts = mailList(domain.konta);
    const size = accounts.reduce((sum, account) => sum + (account.rozmiar_b || 0), 0);
    return {
      id: domain.id, name: domain.nazwa, description: domain.opis || "", enabled: !!domain.wlaczona, state: domain.wlaczona ? "wlaczona" : "wylaczona", accountCount: accounts.length,
      aliasCount: accounts.reduce((sum, account) => sum + mailList(account.aliasy).length, 0), size, content: accounts.length ? "z-kontami" : "puste", sizeBucket: mailSizeBucket(size),
    };
  });
}

export function mailDomainText(row) {
  return [row.name, row.description].join(" ");
}

export function mailDomainById(domains, id) {
  return mailDomainRows(domains).find((row) => row.id === id) || null;
}

export function mailDomainDimensions() {
  return [
    { id: "stan", label: "Stan", value: (row) => row.state, options: MAIL_DOMAIN_STATES.map(([value, label]) => ({ value, label })) },
    { id: "konta", label: "Konta", value: (row) => row.content, options: MAIL_DOMAIN_CONTENT.map(([value, label]) => ({ value, label })) },
    { id: "rozmiar", label: "Rozmiar", value: (row) => row.sizeBucket, options: MAIL_SIZE_BUCKETS.map(([value, label]) => ({ value, label })) },
  ];
}

/* Podsumowanie przeglądu do podtytułu strony: domeny, konta, zajęte miejsce, wyłączone konta. */
export function mailSummary(domains) {
  const accounts = mailAccountRows(domains);
  return { domains: mailList(domains).length, accounts: accounts.length, size: accounts.reduce((sum, row) => sum + row.size, 0), disabled: accounts.filter((row) => row.disabled).length };
}

/* Liczba mnoga po polsku: 1 → forma pojedyncza, 2–4 (poza 12–14) → „kilka”, reszta → „wiele”. */
export function mailPlural(count, one, few, many) {
  const abs = Math.abs(count);
  if (abs === 1) return one;
  const last = abs % 10;
  const lastTwo = abs % 100;
  return last >= 2 && last <= 4 && !(lastTwo >= 12 && lastTwo <= 14) ? few : many;
}

export function mailCount(count, one, few, many) {
  return count + " " + mailPlural(count, one, few, many);
}

/* ----- stan formularza `form` bez importu klocka (pola zmienione względem zapisanych) ----- */
function mailSame(a, b) {
  return JSON.stringify(a === undefined ? null : a) === JSON.stringify(b === undefined ? null : b);
}

export function mailChangedIds(form) {
  return Object.keys(form.values).filter((id) => !mailSame(form.values[id], form.initial[id]));
}

export function mailIsDirty(form) {
  return mailChangedIds(form).length > 0;
}

/* Wartości wracają do zapisanych, błędy znikają; pola rysują się od nowa (ten sam skutek co „Przywróć wartości”). */
export function mailResetForm(form) {
  for (const id of Object.keys(form.values)) form.values[id] = form.initial[id] === undefined ? form.initial[id] : JSON.parse(JSON.stringify(form.initial[id]));
  form.touched = {};
  form.errors = {};
  form.generation += 1;
}

/* ----- działania zbiorcze: co wykonać, a kogo pominąć i dlaczego ----- */
export const MAIL_ACCOUNT_BULK = {
  disable: { skip: (row) => (row.admin ? "konto administracyjne" : (row.disabled ? "już wyłączone" : null)) },
  enable: { skip: (row) => (row.disabled ? null : "już włączone") },
  delete: { skip: (row) => (row.admin ? "konto administracyjne" : null) },
};

export function mailBulkAccountPlan(action, rows) {
  const rule = MAIL_ACCOUNT_BULK[action];
  const run = [];
  const skipped = [];
  for (const row of rows) {
    const reason = rule ? rule.skip(row) : "nieznane działanie";
    if (reason) skipped.push({ row, reason }); else run.push(row);
  }
  return { run, skipped };
}

export function mailBulkDomainPlan(rows) {
  const run = [];
  const skipped = [];
  for (const row of rows) {
    if (row.accountCount) skipped.push({ row, reason: "ma jeszcze " + mailCount(row.accountCount, "konto", "konta", "kont") }); else run.push(row);
  }
  return { run, skipped };
}

export function mailSkippedText(skipped, labelOf) {
  return skipped.map((item) => labelOf(item.row) + " (" + item.reason + ")").join(", ");
}

/* ----- przekazywanie (Cloudflare) ----- */
export function mailZones(cloudflare) {
  return cloudflare && cloudflare.dostepny ? mailList(cloudflare.strefy) : [];
}

export function mailAddressesCf(cloudflare) {
  return cloudflare && cloudflare.dostepny && Array.isArray(cloudflare.adresy) ? cloudflare.adresy : [];
}

export function mailRuleTarget(rule) {
  if (rule.akcja === "forward") return "→ " + mailList(rule.cele).join(", ");
  if (rule.akcja === "drop") return "Odrzucana";
  return rule.akcja || "—";
}

export function mailRuleRows(cloudflare) {
  return mailZones(cloudflare).flatMap((zone) => mailList(zone.reguly).map((rule) => ({
    id: rule.id, zoneId: zone.id, zoneName: zone.nazwa, accountId: zone.konto_id, address: rule.adres || "(wiele adresów)", name: rule.nazwa || "", enabled: !!rule.wlaczona,
    state: rule.wlaczona ? "wlaczona" : "wylaczona", target: mailRuleTarget(rule), targets: mailList(rule.cele),
  })));
}

export function mailRuleText(row) {
  return [row.address, row.name, row.zoneName, row.targets.join(" ")].join(" ");
}

export function mailRuleDimensions(cloudflare) {
  return [
    { id: "stan", label: "Stan", value: (row) => row.state, options: MAIL_DOMAIN_STATES.map(([value, label]) => ({ value, label })) },
    { id: "domena", label: "Domena", value: (row) => row.zoneId, options: mailZones(cloudflare).filter((zone) => mailFilterValueOk(zone.id)).map((zone) => ({ value: zone.id, label: "@" + zone.nazwa })) },
  ];
}

export function mailZoneRows(cloudflare) {
  return mailZones(cloudflare).map((zone) => {
    let routing = "Stan nieznany";
    let level = "neutralna";
    let hint = "Token Cloudflare nie czyta ustawień przekazywania, ale reguły są widoczne.";
    if (zone.blad) { routing = "Brak dostępu"; level = "uwaga"; hint = zone.blad; }
    else if (zone.routing) {
      routing = zone.routing.wlaczony ? "Przekazywanie włączone" : "Przekazywanie wyłączone";
      level = zone.routing.wlaczony ? "ok" : "neutralna";
      hint = zone.routing.wlaczony ? "Cloudflare przyjmuje pocztę tej domeny i przekazuje ją według reguł." : "Cloudflare nie obsługuje poczty tej domeny.";
    }
    return { id: zone.id, name: zone.nazwa, routing, level, hint, error: zone.blad || null, rules: mailList(zone.reguly).length, catchAll: zone.catch_all ? (zone.catch_all.wlaczona ? mailRuleTarget(zone.catch_all) : "nieobsługiwana") : null };
  });
}

export function mailAddressRows(cloudflare) {
  return mailAddressesCf(cloudflare).map((address) => ({ id: address.id, email: address.email, verified: !!address.zweryfikowany, state: address.zweryfikowany ? "potwierdzony" : "czeka", accountId: address.konto_id }));
}

export function mailVerifiedTargets(cloudflare, zone) {
  return mailAddressesCf(cloudflare).filter((address) => address.konto_id === zone.konto_id && address.zweryfikowany);
}

/* ----- wiadomości ----- */
export const MAIL_FOLDER_ROLES = { inbox: "Odebrane", drafts: "Szkice", sent: "Wysłane", junk: "Spam", trash: "Kosz" };
export const MAIL_MESSAGE_STATES = [["nieprzeczytane", "Nieprzeczytane"], ["przeczytane", "Przeczytane"]];
export const MAIL_MESSAGE_ATTACHMENTS = [["z-zalacznikiem", "Z załącznikiem"], ["bez-zalacznika", "Bez załącznika"]];
export const MAIL_PAGE_SIZE = 50;

export function mailFolderName(folder) {
  return MAIL_FOLDER_ROLES[folder.rola] || folder.nazwa;
}

export function mailPickFolder(folders, id) {
  const list = mailList(folders);
  return list.find((folder) => folder.id === id) || list.find((folder) => folder.rola === "inbox") || list[0] || null;
}

export function mailSenderName(list) {
  const items = mailList(list);
  return items.length ? (items[0].nazwa || items[0].adres) : "";
}

export function mailPersons(list) {
  const items = mailList(list);
  return items.length ? items.map((item) => (item.nazwa ? item.nazwa + " <" + item.adres + ">" : item.adres)).join(", ") : "";
}

export function mailMessageRows(page) {
  return mailList(page && page.wiadomosci).map((message) => ({
    id: message.id, subject: message.temat || "(bez tematu)", from: mailSenderName(message.od), date: message.data || null, size: message.rozmiar_b || 0, unread: !!message.nieprzeczytana,
    attachment: !!message.zalaczniki, readState: message.nieprzeczytana ? "nieprzeczytane" : "przeczytane", attachmentState: message.zalaczniki ? "z-zalacznikiem" : "bez-zalacznika",
  }));
}

export function mailMessageDimensions() {
  return [
    { id: "stan", label: "Stan", value: (row) => row.readState, options: MAIL_MESSAGE_STATES.map(([value, label]) => ({ value, label })) },
    { id: "zalacznik", label: "Załącznik", value: (row) => row.attachmentState, options: MAIL_MESSAGE_ATTACHMENTS.map(([value, label]) => ({ value, label })) },
  ];
}

/* Zakres strony wiadomości: „od–do z razem”, poprzednia i następna pozycja (null, gdy nie ma dokąd). */
export function mailPageRange(page) {
  const count = mailList(page && page.wiadomosci).length;
  const from = (page && page.pozycja ? page.pozycja : 0);
  const total = page && Number.isFinite(page.razem) ? page.razem : count;
  return { from: count ? from + 1 : 0, to: from + count, total, newer: from > 0 ? Math.max(0, from - MAIL_PAGE_SIZE) : null, older: from + count < total ? from + count : null };
}

/* ----- formularze (opisy pól dla klocka `form`) ----- */
export function mibToBytes(value) {
  if (value === null || value === undefined || value === "") return null;
  const number = typeof value === "number" ? value : Number(String(value).trim().replace(",", "."));
  return Number.isFinite(number) && number > 0 ? Math.round(number * MAIL_MIB) : NaN;
}

export function bytesToMib(bytes) {
  return bytes ? Math.round((bytes / MAIL_MIB) * 100) / 100 : null;
}

function mailLimitField(label) {
  return { id: "limit", type: "number", label, hint: "Puste pole oznacza brak limitu.", validate: (value) => (value === null || value === "" || (typeof value === "number" && value > 0) ? null : "Limit musi być liczbą większą od zera.") };
}

function mailPasswordField(label, hint) {
  return { id: "password", type: "password", label, hint, maxLength: 128, validate: (value) => (!value || String(value).length >= 12 ? null : "Hasło ma mieć od 12 do 128 znaków.") };
}

export function mailAccountFormSections(domains) {
  return [{ id: "account", title: "Dane konta", fields: [
    { id: "name", type: "text", label: "Nazwa przed @", required: true, maxLength: 64, mono: true },
    { id: "domain", type: "select", label: "Domena", required: true, options: mailList(domains).map((domain) => ({ value: domain.id, label: "@" + domain.nazwa })) },
    { id: "description", type: "text", label: "Opis", maxLength: 200 },
    mailLimitField("Limit (MiB)"),
    mailPasswordField("Hasło", "Puste pole oznacza hasło wygenerowane przez stronę."),
  ] }];
}

export function mailDomainFormSections() {
  return [{ id: "domain", title: "Dane domeny", fields: [
    { id: "name", type: "text", label: "Nazwa domeny", required: true, maxLength: 253, mono: true, pattern: /^([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$/, patternMessage: "Podaj nazwę domeny, np. przyklad.pl.", hint: "Rekordów DNS nie zmieniamy: pokażemy, które trzeba ustawić." },
    { id: "description", type: "text", label: "Opis", maxLength: 200 },
  ] }];
}

export function mailSettingsFormSections() {
  return [
    { id: "limit", title: "Limit skrzynki", fields: [mailLimitField("Limit (MiB)")] },
    { id: "password", title: "Hasło", fields: [mailPasswordField("Nowe hasło", "Co najmniej 12 znaków. Puste pole nie zmienia hasła.")] },
  ];
}

export function mailAliasFormSections(domains) {
  return [{ id: "alias", title: "Dane aliasu", fields: [
    { id: "name", type: "text", label: "Nazwa aliasu", required: true, maxLength: 64, mono: true },
    { id: "domain", type: "select", label: "Domena", required: true, options: mailList(domains).map((domain) => ({ value: domain.id, label: "@" + domain.nazwa })) },
  ] }];
}

export function mailTargetFieldId(target) {
  return "target-" + target.id;
}

export function mailRuleFormSections(zones, targets) {
  const anyTarget = (values) => targets.some((target) => values[mailTargetFieldId(target)] === true);
  return [
    { id: "rule", title: "Adres reguły", fields: [
      { id: "zone", type: "select", label: "Domena", required: true, options: mailList(zones).map((zone) => ({ value: zone.id, label: "@" + zone.nazwa })) },
      { id: "local", type: "text", label: "Adres przed @", required: true, maxLength: 64, mono: true },
      { id: "name", type: "text", label: "Nazwa reguły", maxLength: 100 },
    ] },
    { id: "targets", title: "Przekazuj na", description: targets.length ? "Wybierz co najmniej jeden potwierdzony adres." : "Najpierw dodaj i potwierdź adres docelowy.",
      fields: targets.map((target, index) => Object.assign({ id: mailTargetFieldId(target), type: "switch", label: target.email },
        index === 0 ? { validate: (_, values) => (anyTarget(values) ? null : "Zaznacz co najmniej jeden adres docelowy.") } : {})) },
  ];
}

export function mailTargetFormSections() {
  return [{ id: "target", title: "Dane adresu", fields: [{ id: "email", type: "email", label: "Adres e-mail", required: true, maxLength: 254, hint: "Cloudflare wyśle na ten adres link potwierdzający." }] }];
}
