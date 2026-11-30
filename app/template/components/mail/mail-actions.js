// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty, dataGodzina } from "../../common/formatting.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../notification/notification.js";
import { mailBatch, mailChange, mailRefreshCloudflare, mailRefreshOverview, mailStore } from "./mail-api.js";
import { mailBulkAccountPlan, mailBulkDomainPlan, mailCount, mailSkippedText } from "./mail-model.js";

/* ---------- Poczta: czynności z oknem potwierdzenia ----------
   Wszystkie zmiany idą przez jedno okno `confirm` (ryzyko, „Czy da się cofnąć”, błąd usługi w oknie z ponowieniem). Działania zbiorcze to jedno okno na całe zaznaczenie:
   elementy, których nie wolno ruszyć (konto administracyjne, domena z kontami), są pominięte i wymienione w oknie. Istniejące akcje usługi: konto-wlacz, konto-usun,
   konto-haslo, alias-usun, domena-usun, cloudflare/regula-usun, cloudflare/adres-usun. */
const MAIL_ADMIN_WARNING = "To konto administracyjne serwera pocztowego, którego używa diagnostyka: zmiana odetnie diagnostykę od serwera pocztowego, a strona Poczta przestanie działać, dopóki konta nie naprawisz w konsoli serwera pocztowego.";

function mailAfter(promise, after) {
  return promise.then((ok) => { if (ok && after) after(); return ok; });
}

/* ----- konta ----- */
export function mailToggleAccount(row, after) {
  const enable = row.disabled;
  const spec = {
    verb: enable ? "Włącz" : "Wyłącz", title: enable ? "Włączyć konto?" : "Wyłączyć konto?", target: row.address, danger: !enable && row.admin,
    risk: enable ? { level: "niskie", reason: "Konto znów będzie mogło się logować." } : { level: row.admin ? "wysokie" : "srednie", reason: row.admin ? MAIL_ADMIN_WARNING : "Konto nie będzie mogło się zalogować, ale poczta nadal dochodzi." },
    reversible: { value: "yes", note: enable ? "Konto można wyłączyć z powrotem." : "Konto można włączyć z powrotem." },
    onConfirm: () => mailChange("konto-wlacz", { id: row.id, wlaczone: enable }),
  };
  return mailAfter(confirmAction(spec).then((ok) => {
    if (ok) { powiadom((enable ? "Włączono konto " : "Wyłączono konto ") + row.address + ".", "ok"); mailRefreshOverview(); }
    return ok;
  }), after);
}

export function mailDeleteAccount(row, after) {
  const spec = {
    verb: "Usuń", title: "Usunąć konto?", target: row.address, danger: true,
    risk: { level: "wysokie", reason: row.admin ? MAIL_ADMIN_WARNING : "Konto i wszystkie jego wiadomości zostaną usunięte." },
    reversible: { value: "no", note: "Konta i jego wiadomości nie da się odzyskać." },
    facts: [["Zajęte", bajty(row.size)], ["Aliasy", String(row.aliases.length)], ["Utworzone", dataGodzina(row.created) || ""]],
    onConfirm: () => mailChange("konto-usun", { id: row.id }),
  };
  return mailAfter(confirmAction(spec).then((ok) => {
    if (ok) { powiadom("Usunięto konto " + row.address + ".", "ok"); mailRefreshOverview(); }
    return ok;
  }), after);
}

export function mailGeneratePassword(row) {
  return confirmAction({
    verb: "Wygeneruj", title: "Wygenerować nowe hasło?", target: row.address, danger: row.admin,
    risk: { level: row.admin ? "wysokie" : "srednie", reason: row.admin ? MAIL_ADMIN_WARNING : "Dotychczasowe hasło przestaje działać." },
    reversible: { value: "no", note: "Poprzedniego hasła nie da się przywrócić. Nowe zobaczysz tylko raz." },
    onConfirm: async () => {
      const data = await mailChange("konto-haslo", { id: row.id, haslo: null });
      mailStore().password = { title: "Hasło zmienione", address: data.adres, password: data.haslo, accountId: null };
    },
  }).then((ok) => { if (ok) odswiezWidok(); return ok; });
}

/* Wyłączenie, włączenie albo usunięcie zaznaczonych kont jednym oknem; pominięci (administrator, już w żądanym stanie) są wymienieni w oknie. */
export function mailBulkAccounts(action, rows) {
  const plan = mailBulkAccountPlan(action, rows);
  const words = {
    disable: { verb: "Wyłącz", title: "Wyłączyć konta", done: "Wyłączono", level: "srednie", reason: "Konta nie będą mogły się zalogować, ale poczta nadal dochodzi.", rev: { value: "yes", note: "Konta można włączyć z powrotem." } },
    enable: { verb: "Włącz", title: "Włączyć konta", done: "Włączono", level: "niskie", reason: "Konta znów będą mogły się logować.", rev: { value: "yes", note: "Konta można wyłączyć z powrotem." } },
    delete: { verb: "Usuń", title: "Usunąć konta", done: "Usunięto", level: "wysokie", reason: "Konta i wszystkie ich wiadomości zostaną usunięte.", rev: { value: "no", note: "Kont i ich wiadomości nie da się odzyskać." } },
  }[action];
  if (!plan.run.length) {
    powiadom("Nic do zrobienia: " + (plan.skipped.length ? mailSkippedText(plan.skipped, (row) => row.address) : "brak zaznaczonych kont") + ".", "info");
    return Promise.resolve(false);
  }
  const done = new Set();
  const call = (row) => (action === "delete" ? mailChange("konto-usun", { id: row.id }) : mailChange("konto-wlacz", { id: row.id, wlaczone: action === "enable" }));
  return confirmAction({
    verb: words.verb, title: words.title + " (" + plan.run.length + ")?", target: plan.run.map((row) => row.address).join(", "), danger: action === "delete",
    risk: { level: words.level, reason: words.reason }, reversible: words.rev,
    facts: plan.skipped.length ? [["Pominięte", mailSkippedText(plan.skipped, (row) => row.address)]] : [],
    onConfirm: () => mailBatch(plan.run, done, call, (row) => row.address),
  }).then((ok) => {
    if (ok) { powiadom(words.done + " " + mailCount(plan.run.length, "konto", "konta", "kont") + ".", "ok"); }
    mailRefreshOverview();
    return ok;
  });
}

/* ----- aliasy ----- */
export function mailDeleteAlias(account, alias, after) {
  return mailAfter(confirmAction({
    verb: "Usuń", title: "Usunąć alias?", target: alias.adres, danger: true,
    risk: { level: "srednie", reason: "Poczta wysłana na ten adres przestanie dochodzić." }, reversible: { value: "yes", note: "Alias można dodać ponownie." },
    onConfirm: () => mailChange("alias-usun", { id: account.id, nazwa: alias.nazwa, domena_id: alias.domena_id }),
  }).then((ok) => {
    if (ok) { powiadom("Usunięto alias " + alias.adres + ".", "ok"); mailRefreshOverview(); }
    return ok;
  }), after);
}

export function mailBulkAliases(account, aliases) {
  const done = new Set();
  return confirmAction({
    verb: "Usuń", title: "Usunąć aliasy (" + aliases.length + ")?", target: aliases.map((alias) => alias.adres).join(", "), danger: true,
    risk: { level: "srednie", reason: "Poczta wysłana na te adresy przestanie dochodzić." }, reversible: { value: "yes", note: "Aliasy można dodać ponownie." },
    onConfirm: () => mailBatch(aliases, done, (alias) => mailChange("alias-usun", { id: account.id, nazwa: alias.nazwa, domena_id: alias.domena_id }), (alias) => alias.adres),
  }).then((ok) => {
    if (ok) powiadom("Usunięto " + mailCount(aliases.length, "alias", "aliasy", "aliasów") + ".", "ok");
    mailRefreshOverview();
    return ok;
  });
}

/* ----- domeny ----- */
export function mailDeleteDomain(row, after) {
  return mailAfter(confirmAction({
    verb: "Usuń", title: "Usunąć domenę?", target: row.name, danger: true,
    risk: { level: "wysokie", reason: "Domena przestanie przyjmować pocztę. Rekordów DNS nie zmieniamy." }, reversible: { value: "no", note: "Domeny nie da się przywrócić z tej strony; można ją dodać od nowa." },
    onConfirm: () => mailChange("domena-usun", { id: row.id }),
  }).then((ok) => {
    if (ok) { powiadom("Usunięto domenę " + row.name + ".", "ok"); mailRefreshOverview(); }
    return ok;
  }), after);
}

export function mailBulkDomains(rows) {
  const plan = mailBulkDomainPlan(rows);
  if (!plan.run.length) {
    powiadom("Nic do zrobienia: " + mailSkippedText(plan.skipped, (row) => row.name) + ".", "info");
    return Promise.resolve(false);
  }
  const done = new Set();
  return confirmAction({
    verb: "Usuń", title: "Usunąć domeny (" + plan.run.length + ")?", target: plan.run.map((row) => row.name).join(", "), danger: true,
    risk: { level: "wysokie", reason: "Domeny przestaną przyjmować pocztę. Rekordów DNS nie zmieniamy." }, reversible: { value: "no", note: "Domen nie da się przywrócić z tej strony; można je dodać od nowa." },
    facts: plan.skipped.length ? [["Pominięte", mailSkippedText(plan.skipped, (row) => row.name)]] : [],
    onConfirm: () => mailBatch(plan.run, done, (row) => mailChange("domena-usun", { id: row.id }), (row) => row.name),
  }).then((ok) => {
    if (ok) powiadom("Usunięto " + mailCount(plan.run.length, "domenę", "domeny", "domen") + ".", "ok");
    mailRefreshOverview();
    return ok;
  });
}

/* ----- przekazywanie (Cloudflare) ----- */
export function mailDeleteRule(row) {
  return confirmAction({
    verb: "Usuń", title: "Usunąć regułę?", target: row.address, danger: true,
    risk: { level: "srednie", reason: "Poczta na ten adres przestanie być przekazywana." }, reversible: { value: "partly", note: "Regułę można dodać ponownie z tymi samymi wartościami." },
    facts: [["Dokąd", row.target], ["Domena", row.zoneName]],
    onConfirm: () => mailChange("cloudflare/regula-usun", { strefa_id: row.zoneId, regula_id: row.id }),
  }).then((ok) => {
    if (ok) powiadom("Usunięto regułę.", "ok");
    mailRefreshCloudflare();
    return ok;
  });
}

export function mailBulkRules(rows) {
  const done = new Set();
  return confirmAction({
    verb: "Usuń", title: "Usunąć reguły (" + rows.length + ")?", target: rows.map((row) => row.address).join(", "), danger: true,
    risk: { level: "srednie", reason: "Poczta na te adresy przestanie być przekazywana." }, reversible: { value: "partly", note: "Reguły można dodać ponownie z tymi samymi wartościami." },
    onConfirm: () => mailBatch(rows, done, (row) => mailChange("cloudflare/regula-usun", { strefa_id: row.zoneId, regula_id: row.id }), (row) => row.address),
  }).then((ok) => {
    if (ok) powiadom("Usunięto " + mailCount(rows.length, "regułę", "reguły", "reguł") + ".", "ok");
    mailRefreshCloudflare();
    return ok;
  });
}

export function mailDeleteTarget(row) {
  return confirmAction({
    verb: "Usuń", title: "Usunąć adres docelowy?", target: row.email, danger: true,
    risk: { level: "srednie", reason: "Reguły, które go używają, przestaną przekazywać pocztę na ten adres." }, reversible: { value: "partly", note: "Adres można dodać ponownie, ale trzeba go znów potwierdzić." },
    onConfirm: () => mailChange("cloudflare/adres-usun", { konto_id: row.accountId, adres_id: row.id }),
  }).then((ok) => {
    if (ok) powiadom("Usunięto adres " + row.email + ".", "ok");
    mailRefreshCloudflare();
    return ok;
  });
}

export function mailBulkTargets(rows) {
  const done = new Set();
  return confirmAction({
    verb: "Usuń", title: "Usunąć adresy docelowe (" + rows.length + ")?", target: rows.map((row) => row.email).join(", "), danger: true,
    risk: { level: "srednie", reason: "Reguły, które ich używają, przestaną przekazywać pocztę na te adresy." }, reversible: { value: "partly", note: "Adresy można dodać ponownie, ale trzeba je znów potwierdzić." },
    onConfirm: () => mailBatch(rows, done, (row) => mailChange("cloudflare/adres-usun", { konto_id: row.accountId, adres_id: row.id }), (row) => row.email),
  }).then((ok) => {
    if (ok) powiadom("Usunięto " + mailCount(rows.length, "adres", "adresy", "adresów") + ".", "ok");
    mailRefreshCloudflare();
    return ok;
  });
}
