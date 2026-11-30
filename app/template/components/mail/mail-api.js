// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { bindResource, createResource } from "../../common/resource-model.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { MAIL_PAGE_SIZE } from "./mail-model.js";

/* ---------- Poczta: zapytania do usługi i zasoby widoków (`Resource`) ----------
   Stan Poczty leży w `app.poczta.mail` (tworzony przy pierwszym użyciu), więc wylogowanie, które podmienia `app.poczta`, wyrzuca też dane skrzynek i haseł.
   Zasoby: przegląd domen i kont, strefy Cloudflare, rekordy DNS domeny, foldery skrzynki, lista wiadomości folderu (jeden zasób na folder; zmiana strony lub szukania
   odświeża go ze starą listą na ekranie) i pojedyncza wiadomość. */
const MAIL_KEEP = 30;

export function mailRedraw() {
  if (app.trasa && String(app.trasa.widok).startsWith("poczta")) odswiezWidok();
}

/* Zapytanie do usługi: dane przy powodzeniu, wyjątek z komunikatem usługi przy błędzie (komunikat trafia do okna potwierdzenia albo do stanu błędu zasobu). */
export async function mailRequest(path, body, limit) {
  const response = await zapytaniePlikow("/api/poczta/" + path, body || {}, limit);
  if (!response.ok) throw new Error(response.blad || "");
  return response.dane;
}

export function mailStore() {
  const pc = app.poczta;
  if (!pc.mail) {
    pc.mail = {
      overview: null, cloudflare: null, dns: new Map(), folders: new Map(), lists: new Map(), messages: new Map(),
      password: null, newForm: null, forms: {}, formSerial: 0, showPassword: false, asTextKey: null, mailboxKey: null, appliedQuery: "", position: 0, searchTimer: null,
    };
  }
  return pc.mail;
}

/* Zasób w stanie „idle” pobiera dane po zakończeniu bieżącego rysowania (mikrozadanie, jeszcze przed malowaniem ekranu), żeby rysowanie nie zagnieżdżało się. */
export function mailEnsure(resource) {
  if (resource.state !== "idle" || resource.scheduled) return resource;
  resource.scheduled = true;
  queueMicrotask(() => { resource.scheduled = false; resource.reload(); });
  return resource;
}

function mailNewResource(fetcher) {
  return bindResource(createResource({ source: "manual" }), fetcher, { onChange: mailRedraw });
}

function mailKeep(map) {
  while (map.size > MAIL_KEEP) map.delete(map.keys().next().value);
}

export function mailOverview() {
  const store = mailStore();
  if (!store.overview) store.overview = mailNewResource(() => mailRequest("przeglad", {}, CZAS.limitStan * 10).then((data) => data.domeny));
  return mailEnsure(store.overview);
}

export function mailCloudflare() {
  const store = mailStore();
  if (!store.cloudflare) store.cloudflare = mailNewResource(() => mailRequest("cloudflare", {}, CZAS.limitStan * 10));
  return mailEnsure(store.cloudflare);
}

export function mailDns(domainId) {
  const store = mailStore();
  if (!store.dns.has(domainId)) { store.dns.set(domainId, mailNewResource(() => mailRequest("domena-dns", { id: domainId }))); mailKeep(store.dns); }
  return mailEnsure(store.dns.get(domainId));
}

export function mailFolders(account) {
  const store = mailStore();
  if (!store.folders.has(account)) { store.folders.set(account, mailNewResource(() => mailRequest("foldery", { konto: account }, CZAS.limitStan * 10).then((data) => data.foldery))); mailKeep(store.folders); }
  return mailEnsure(store.folders.get(account));
}

export function mailMessage(account, id) {
  const store = mailStore();
  const key = account + "|" + id;
  if (!store.messages.has(key)) { store.messages.set(key, mailNewResource(() => mailRequest("wiadomosc", { konto: account, id }, CZAS.limitStan * 10))); mailKeep(store.messages); }
  return mailEnsure(store.messages.get(key));
}

/* Lista wiadomości folderu: jeden zasób na folder, parametry (strona, szukanie) zmieniają się w jego pobraniu. */
export function mailMessageList(account, folder, position, query) {
  const store = mailStore();
  const key = account + "|" + folder;
  const params = { konto: account, folder, pozycja: position, limit: MAIL_PAGE_SIZE, szukaj: query || null };
  let resource = store.lists.get(key);
  if (!resource) {
    resource = mailNewResource(() => mailRequest("wiadomosci", resource.params, CZAS.limitStan * 10));
    resource.params = params;
    resource.paramsKey = JSON.stringify(params);
    store.lists.set(key, resource);
    mailKeep(store.lists);
    return mailEnsure(resource);
  }
  const paramsKey = JSON.stringify(params);
  if (resource.paramsKey !== paramsKey) {
    resource.params = params;
    resource.paramsKey = paramsKey;
    queueMicrotask(() => resource.reload());
  }
  return resource;
}

/* Odświeżenie ręczne (⟳ szkieletu): przegląd i Cloudflare od nowa. */
export function mailRefreshAll() {
  const store = mailStore();
  if (store.overview) store.overview.reload();
  if (store.cloudflare) store.cloudflare.reload();
}

export function mailRefreshOverview() {
  const store = mailStore();
  if (store.overview) store.overview.reload();
}

export function mailRefreshCloudflare() {
  const store = mailStore();
  if (store.cloudflare) store.cloudflare.reload();
}

/* Zmiana na serwerze pocztowym albo w Cloudflare: strona nie przeładowuje się w trakcie (`app.poczta.zajete`). Błąd wraca jako wyjątek z komunikatem usługi. */
export async function mailChange(path, body) {
  const pc = app.poczta;
  pc.zajete = path;
  try {
    return await mailRequest(path, body);
  } finally {
    pc.zajete = null;
  }
}

/* Seria zmian jednym potwierdzeniem: kolejne elementy po kolei; wykonane zostają zapamiętane (`done`), więc ponowienie po błędzie pomija je i dokańcza resztę. */
export async function mailBatch(items, done, call, describe) {
  const pc = app.poczta;
  pc.zajete = "batch";
  try {
    for (const item of items) {
      if (done.has(item.id)) continue;
      try {
        await call(item);
      } catch (error) {
        const reason = error && error.message ? error.message : "brak odpowiedzi";
        throw new Error(describe(item) + ": " + reason + (done.size ? " (wykonano " + done.size + " z " + items.length + ")" : ""));
      }
      done.add(item.id);
    }
  } finally {
    pc.zajete = null;
  }
}
