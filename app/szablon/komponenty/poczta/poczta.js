import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { komunikat } from "../komunikat/komunikat.js";
import { bajty } from "../../wspolne/formatowanie.js";
import { mailForwardingActions, mailForwardingTab } from "./mail-forwarding.js";
import { mailAccountsTab } from "./mail-accounts.js";
import { mailDomainsTab } from "./mail-domains.js";
import { mailAccountPage } from "./mail-account-page.js";
import { mailDomainPage } from "./mail-domain-page.js";
import { mailMailboxPage } from "./mail-mailbox.js";
import { mailCloudflare, mailOverview, mailRefreshAll } from "./mail-api.js";
import { mailOpenForm } from "./mail-forms.js";
import { MAIL_TABS, mailAddress, mailCount, mailRuleRows, mailSummary, mailTab } from "./mail-model.js";

/* ---------- Poczta: domeny, konta, skrzynki i przekazywanie ----------
   Strona #/poczta ma karty w adresie (?karta=): „Konta” (domyślna), „Domeny” i „Przekazywanie” (Cloudflare). Listy to `data-table` z `filter-list`, formularze to `form`,
   potwierdzenia to `confirm`, stany ładowania i błędu to `Resource`. Szczegóły i ustawienia kont: #/poczta/konto/<id>; rekordy DNS: #/poczta/domena/<id>;
   skrzynka tylko do odczytu: #/poczta/skrzynka/<konto>[/<folder>[/<wiadomość>]]. Kod jest w plikach mail-*.js tego katalogu. */
const MAIL_OFFLINE = "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.";

function mailLead(domains) {
  const summary = mailSummary(domains);
  return [mailCount(summary.domains, "domena", "domeny", "domen"), mailCount(summary.accounts, "konto", "konta", "kont"), "zajęte " + bajty(summary.size),
    summary.disabled ? "wyłączone: " + summary.disabled : null].filter(Boolean).join(" · ");
}

function mailTabs(overview, cloudflare) {
  const summary = overview.data ? mailSummary(overview.data) : null;
  const counts = { konta: summary ? summary.accounts : null, domeny: summary ? summary.domains : null, przekazywanie: cloudflare.data && cloudflare.data.dostepny ? mailRuleRows(cloudflare.data).length : null };
  return (active) => ({ label: "Karty strony Poczta", active, items: MAIL_TABS.map((tab) => ({ id: tab.id, label: tab.label, address: mailAddress(tab.id), count: counts[tab.id] })) });
}

/* Akcja główna zależy od karty; pozostałe „Dodaj…” są w menu „Więcej”. */
function mailActions(tab, overview, cloudflare) {
  const noDomains = !overview.data || !overview.data.length;
  const forwarding = mailForwardingActions(cloudflare.data);
  const account = { id: "add-account", label: "Dodaj konto", ikona: "plus", disabled: noDomains, reason: "Najpierw dodaj domenę.", opis: "Otwiera formularz nowego konta pocztowego.", onclick: () => mailOpenForm("account") };
  const domain = { id: "add-domain", label: "Dodaj domenę", ikona: "plus", opis: "Otwiera formularz nowej domeny pocztowej.", onclick: () => mailOpenForm("domain") };
  const rule = Object.assign({ ikona: "plus" }, forwarding.rule);
  const all = { konta: [account, domain, rule, forwarding.address], domeny: [domain, account, rule, forwarding.address], przekazywanie: [rule, forwarding.address, account, domain] }[tab];
  return { main: all[0], more: all.slice(1) };
}

export function widokPoczta(t) {
  const base = { tytul: "Poczta", kicker: "Serwer pocztowy", h1: "Poczta", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(base, { tresc: [komunikat("info", MAIL_OFFLINE)] });
  const tab = mailTab(t.parametry ? t.parametry.karta : null);
  const overview = mailOverview();
  const cloudflare = mailCloudflare();
  const content = { konta: mailAccountsTab, domeny: mailDomainsTab, przekazywanie: mailForwardingTab }[tab]();
  return Object.assign(base, {
    tytul: "Poczta" + (tab === "konta" ? "" : " · " + MAIL_TABS.find((item) => item.id === tab).label), lead: overview.data && overview.data.length ? mailLead(overview.data) : null,
    refresh: () => mailRefreshAll(), freshness: { at: overview.fetchedAt, source: "manual", connected: true },
    tabs: mailTabs(overview, cloudflare)(tab), actions: mailActions(tab, overview, cloudflare), tresc: content,
  });
}

export function widokKontaPoczty(t) {
  return mailAccountPage(t);
}

export function widokDomenyPoczty(t) {
  return mailDomainPage(t);
}

export function widokSkrzynki(t) {
  return mailMailboxPage(t);
}
