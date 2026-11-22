// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { bajty, dataGodzina } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { powiadom } from "../notification/notification.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { mailFolders, mailMessage, mailMessageList, mailOverview, mailRedraw, mailRequest, mailStore } from "./mail-api.js";
import {
  MAIL_OFFLINE, mailAccountById, mailFolderName, mailMailboxAddress, mailMessageDimensions, mailMessageRows, mailPageRange, mailPersons, mailPickFolder,
} from "./mail-model.js";

/* ---------- Poczta, skrzynka (#/poczta/skrzynka/<konto>[/<folder>[/<wiadomość>]]): foldery jako karty, lista wiadomości na `data-table` + `filter-list`, wiadomość w `detail-panel` ----------
   Skrzynka jest tylko do odczytu. Szukanie w folderze (`?q=`) idzie do usługi (nadawca, temat i treść), a chipy „Stan” i „Załącznik” zawężają wiadomości wczytanej strony.
   Treść HTML jest w ramce sandbox bez skryptów, a ramka dziedziczy politykę strony (obrazy tylko z data:). */
const MAIL_FRAME_HEADER = "<!doctype html><meta charset=\"utf-8\"><meta name=\"referrer\" content=\"no-referrer\"><base target=\"_blank\">" +
  "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">";
const MAIL_SEARCH_DELAY = 350;

async function mailDownloadAttachment(account, attachment) {
  try {
    const data = await mailRequest("zalacznik", { konto: account, blob: attachment.blob, nazwa: attachment.nazwa, typ: attachment.typ });
    const link = document.createElement("a");
    link.href = app.adres + "/api/poczta/zalacznik/plik?t=" + encodeURIComponent(data.token);
    link.rel = "noopener";
    document.body.appendChild(link);
    link.click();
    link.remove();
  } catch (error) {
    powiadom("Nie udało się pobrać załącznika: " + (error && error.message ? error.message : "brak odpowiedzi") + ".", "blad");
  }
}

function mailFrame(html) {
  return h("iframe", { klasa: "poczta-message-frame", klucz: "ramka", sandbox: "allow-popups allow-popups-to-escape-sandbox", referrerpolicy: "no-referrer", title: "Treść wiadomości", srcdoc: MAIL_FRAME_HEADER + html });
}

/* Treść wiadomości: ramka HTML albo zwykły tekst z przełącznikiem, gdy są oba warianty. */
function mailMessageBody(account, message) {
  const store = mailStore();
  const html = message.html !== null && message.html !== undefined ? message.html : null;
  const text = message.tekst !== null && message.tekst !== undefined ? message.tekst : null;
  const asText = store.asTextKey === account + "|" + message.id;
  const showHtml = html !== null && !(asText && text !== null);
  return h("div", { klasa: "poczta-message-body", klucz: "tresc|" + message.id },
    message.obciete ? komunikat("info", "Wiadomość jest bardzo długa, pokazano jej początek.") : null,
    html !== null && text !== null
      ? h("p", { klasa: "poczta-actions-row", klucz: "tryb" }, h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-message-mode",
        opis: showHtml ? "Pokazuje treść jako zwykły tekst." : "Pokazuje treść z formatowaniem. Skrypty i obrazy z internetu są zablokowane.",
        onclick: () => { store.asTextKey = showHtml ? account + "|" + message.id : null; odswiezWidok(); } }, showHtml ? "Pokaż jako tekst" : "Pokaż z formatowaniem"))
      : null,
    showHtml ? mailFrame(html)
      : (text !== null ? h("pre", { klasa: "poczta-message-text", klucz: "tekst", tabindex: "0", "aria-label": "Treść wiadomości" }, text) : pustyKomunikat("Wiadomość nie ma treści.", "info")));
}

function mailMessageFacts(message, id) {
  return [
    { id: "from", label: "Od", value: mailPersons(message.od) || null },
    { id: "to", label: "Do", value: mailPersons(message.do) || null },
    { id: "cc", label: "Kopia", value: mailPersons(message.kopia) || null },
    { id: "date", label: "Odebrano", value: dataGodzina(message.data) || null },
    { id: "size", label: "Rozmiar", value: bajty(message.rozmiar_b) },
  ].filter((item) => item.id !== "cc" || item.value).map((item) => Object.assign(item, { id: id + "-" + item.id }));
}

function mailAttachmentList(account, message) {
  const attachments = Array.isArray(message.zalaczniki) ? message.zalaczniki : [];
  if (!attachments.length) return null;
  return h("ul", { klasa: "poczta-attachments", klucz: "zalaczniki", "aria-label": "Załączniki" }, attachments.map((attachment, index) => h("li", { klucz: "zalacznik|" + index },
    h("span", null, attachment.nazwa, " ", h("span", { klasa: "przyciszone" }, "(" + bajty(attachment.rozmiar_b) + ")")),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-attachment", opis: "Pobiera załącznik " + attachment.nazwa + ". Plik nie jest otwierany na stronie.", onclick: () => mailDownloadAttachment(account, attachment) }, "Pobierz"))));
}

/* ----- lista wiadomości folderu ----- */
function mailMessageTable(account, folder, visible) {
  return dataTable({
    key: "mail-messages", label: "Wiadomości", rows: visible, rowLabel: (row) => row.subject, emptyText: "Ten folder jest pusty.",
    columns: [
      { id: "subject", label: "Temat", priority: 1, sortable: true, main: true, value: (row) => row.subject,
        render: (row) => h("button", { type: "button", klasa: ["link-akcji poczta-subject", row.unread && "poczta-unread"], "data-panel-opener": row.id, "data-akcja": "mail-open-message", opis: "Pokazuje wiadomość w panelu obok listy, tylko do odczytu.", onclick: () => openDetailPanel(row.id) },
          row.subject, row.attachment ? h("span", { klasa: "przyciszone" }, " · załącznik") : null) },
      { id: "from", label: "Od", priority: 2, sortable: true, value: (row) => row.from },
      { id: "date", label: "Data", priority: 1, sortable: true, value: (row) => row.date, render: (row) => dataGodzina(row.date) || "—" },
      { id: "size", label: "Rozmiar", priority: 3, sortable: true, numeric: true, value: (row) => row.size, render: (row) => bajty(row.size) },
    ],
    actions: (row) => ({ main: { label: "Podgląd", icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id), opis: "Pokazuje wiadomość w panelu obok listy." } }),
  });
}

function mailPagination(page) {
  const store = mailStore();
  const range = mailPageRange(page);
  return h("p", { klasa: "poczta-pagination", klucz: "stronicowanie", "data-zakres": range.from + "-" + range.to + "/" + range.total },
    h("span", { klasa: "przyciszone" }, "Wiadomości " + range.from + "–" + range.to + " z " + range.total),
    range.newer !== null ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-newer", opis: "Pokazuje nowsze wiadomości.", onclick: () => { store.position = range.newer; mailRedraw(); } }, "Nowsze") : null,
    range.older !== null ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-older", opis: "Pokazuje starsze wiadomości.", onclick: () => { store.position = range.older; mailRedraw(); } }, "Starsze") : null);
}

function mailPanelFor(account, folder, rows) {
  return detailPanel({
    key: "mail-message", items: rows, getId: (row) => row.id,
    render: (row) => {
      const resource = mailMessage(account, row.id);
      const message = resource.data;
      const body = resourceView(resource, { key: "mail-wiadomosc-panel", what: "wiadomość", emptyWhat: "treści", height: 240, render: (data) => mailMessageBody(account, data) });
      const attachments = message && Array.isArray(message.zalaczniki) ? message.zalaczniki : [];
      return {
        title: row.subject, kicker: mailFolderName(folder), pageHref: mailMailboxAddress(account, folder.id, row.id),
        actions: attachments.map((attachment, index) => ({ id: "mail-attachment-" + index, label: "Pobierz: " + attachment.nazwa, onclick: () => mailDownloadAttachment(account, attachment) })),
        facts: (message ? mailMessageFacts(message, row.id) : [{ id: row.id + "-from", label: "Od", value: row.from || null }, { id: row.id + "-date", label: "Odebrano", value: dataGodzina(row.date) || null }, { id: row.id + "-size", label: "Rozmiar", value: bajty(row.size) }])
          .concat([{ id: row.id + "-body", label: "Treść", value: body }]),
      };
    },
  });
}

function mailMessageListView(t, folder, query) {
  const store = mailStore();
  const resource = mailMessageList(t.konto, folder.id, store.position, store.appliedQuery);
  const view = resourceView(resource, {
    key: "mail-wiadomosci", what: "listę wiadomości", emptyWhat: "wiadomości", height: 240,
    render: (page) => {
      const rows = mailMessageRows(page);
      const list = filterList({
        key: "mail-messages", label: "Szukaj w folderze", items: rows, text: () => query, dimensions: mailMessageDimensions(), step: 50,
        emptyText: store.appliedQuery ? "Żadna wiadomość nie pasuje do wyszukiwania." : "Ten folder jest pusty.", render: (visible) => mailMessageTable(t.konto, folder, visible),
      });
      return [detailLayout(list, mailPanelFor(t.konto, folder, rows)), mailPagination(page)];
    },
  });
  return { resource, view };
}

/* ----- strona wiadomości ----- */
function mailMessagePage(t, folder) {
  const resource = mailMessage(t.konto, t.wiadomosc);
  const view = resourceView(resource, {
    key: "mail-wiadomosc", what: "wiadomość", emptyWhat: "treści", height: 320,
    render: (message) => section({ key: "mail-wiadomosc-" + message.id, title: message.temat || "(bez tematu)", subtitle: mailFolderName(folder) },
      factList({ key: "wiadomosc-" + message.id, label: "Nagłówki wiadomości", items: mailMessageFacts(message, message.id) }), mailAttachmentList(t.konto, message), mailMessageBody(t.konto, message)),
  });
  return { resource, view };
}

function mailSyncSearch(t, folder) {
  const store = mailStore();
  const wanted = (t.parametry && t.parametry.q) || "";
  const boxKey = t.konto + "|" + folder.id;
  if (store.mailboxKey !== boxKey) {
    clearTimeout(store.searchTimer);
    store.mailboxKey = boxKey;
    store.appliedQuery = wanted;
    store.position = 0;
  } else if (store.appliedQuery !== wanted) {
    clearTimeout(store.searchTimer);
    store.searchTimer = setTimeout(() => { store.appliedQuery = wanted; store.position = 0; mailRedraw(); }, MAIL_SEARCH_DELAY);
  }
  return wanted;
}

function mailFolderTabs(t, folders, current) {
  return {
    label: "Foldery skrzynki", active: current.id,
    items: folders.map((folder) => ({ id: folder.id, label: mailFolderName(folder), address: mailMailboxAddress(t.konto, folder.id), count: folder.nieprzeczytane || null,
      opis: folder.nieprzeczytane ? "Nieprzeczytane: " + folder.nieprzeczytane : "Pokazuje wiadomości z folderu " + mailFolderName(folder) + "." })),
  };
}

export function mailMailboxPage(t) {
  const overview = mailOverview();
  const account = overview.data ? mailAccountById(overview.data, t.konto) : null;
  const address = account ? account.address : "Skrzynka";
  const base = { tytul: "Skrzynka · " + address, kicker: topicLabelOfState(t), h1: address, h1Dlugi: true, lead: "Tylko do odczytu: wiadomości nie są oznaczane jako przeczytane." };
  if (!moznaZmieniacSerwery()) return Object.assign(base, { tresc: [komunikat("info", MAIL_OFFLINE)] });
  const folders = mailFolders(t.konto);
  let tabs = false;
  let refresh = () => folders.reload();
  let at = folders.fetchedAt;
  const content = resourceView(folders, {
    key: "mail-foldery", what: "listę folderów", emptyWhat: "folderów", height: 160,
    render: (list) => {
      const folder = mailPickFolder(list, t.folder);
      if (!folder) return pustyKomunikat("Skrzynka nie ma folderów.", "info");
      tabs = mailFolderTabs(t, list, folder);
      if (t.wiadomosc) {
        const page = mailMessagePage(t, folder);
        refresh = () => { folders.reload(); page.resource.reload(); };
        at = page.resource.fetchedAt || at;
        return page.view;
      }
      const wanted = mailSyncSearch(t, folder);
      const listing = mailMessageListView(t, folder, wanted);
      refresh = () => { folders.reload(); listing.resource.reload(); };
      at = listing.resource.fetchedAt || at;
      return listing.view;
    },
  });
  const back = t.wiadomosc && folders.data ? { address: mailMailboxAddress(t.konto, (mailPickFolder(folders.data, t.folder) || {}).id) } : undefined;
  return Object.assign(base, { tabs, refresh, freshness: { at, source: "manual", connected: true }, back, tresc: [content] });
}
