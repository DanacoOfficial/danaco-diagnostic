// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { pobierz } from "../../common/formatting.js";
import { adresPlikow, adresPulpitu } from "../../common/routes.js";
import { wylaczony } from "../../common/servers.js";
import { LABELS } from "../../common/labels.js";
import { adresTerminala, terminalSerwera } from "../terminal/terminal.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { cyklTeraz, zadanieJson } from "../../common/communication.js";
import { confirmAction } from "../confirm/confirm.js";

/* ---------- Serwery: warunek zmian i akcje strony serwera ----------
   Widok dodawania serwera (`#/dodaj-serwer`: formularz, postęp kroków, klucz publiczny) jest w pakiecie na żądanie „server-add” (`server-add.js`). Tu zostaje to, czego używa program główny:
   `moznaZmieniacSerwery` (warunek w menu, Pulpicie i obszarach) oraz `akcjeSerwera` (akcja główna „Pliki” i „Więcej ▾” strony serwera). Usunięcie serwera i zmiana kontroli idą przez okno potwierdzenia
   (`confirmAction`): ryzyko, „Czy da się cofnąć” i podgląd skutku; błąd wykonania zostaje w oknie z powodem, a ten sam przycisk próbuje jeszcze raz. */
const SERWERY_ETYKIETY = { files: "Pliki", terminal: "Terminal", terminalOpen: "Terminal (otwarty)", enable: "Włącz kontrolę", disable: "Wyłącz kontrolę", remove: "Usuń serwer", removeFromList: "Usuń z listy" };

export function moznaZmieniacSerwery() {
  return app.tryb === "na-zywo" && !!app.stan && app.stan.zrodlo === app.stan.serwer_akcji;
}

/* Odpowiedź usługi na zmianę serwera: powodzenie albo wyjątek z powodem dla okna potwierdzenia; wygaśnięcie sesji kończy się wylogowaniem. */
async function serwerZadanie(sciezka, cialo) {
  const r = await zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: CZAS.limitAkcja });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
    wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    throw new Error(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  }
  const blad = bladZOdpowiedzi(r);
  throw new Error(blad.komunikat + (r.dane && r.dane.kod === "odinstalowanie-nieudane" ? " Możesz usunąć serwer tylko z listy („Więcej ▾” → „" + SERWERY_ETYKIETY.removeFromList + "”)." : ""));
}

async function usunSerwer(nazwa, tylkoLista) {
  const sw = app.serwery;
  sw.zajete = true;
  odswiezWidok();
  try {
    await serwerZadanie("/api/serwery/usun", { nazwa, tylko_lista: !!tylkoLista });
  } finally {
    sw.zajete = false;
  }
  if (app.stan && app.stan.serwery) delete app.stan.serwery[nazwa];
  if (app.stan && Array.isArray(app.stan.kolejnosc)) app.stan.kolejnosc = app.stan.kolejnosc.filter((n) => n !== nazwa);
  location.hash = adresPulpitu();
  cyklTeraz();
}

async function przelaczWylaczenie(nazwa, wylacz) {
  const sw = app.serwery;
  sw.zajete = true;
  odswiezWidok();
  try {
    await serwerZadanie("/api/serwery/wylacz", { nazwa, wylaczony: wylacz });
  } finally {
    sw.zajete = false;
  }
  cyklTeraz();
}

function zapytajOUsuniecie(nazwa, tylkoLista) {
  confirmAction({
    verb: LABELS.delete, title: (tylkoLista ? "Usunąć z listy: " : "Usunąć serwer: ") + nazwa + "?", target: nazwa, danger: true,
    risk: { level: "wysokie", reason: tylkoLista ? "Serwer zniknie z Pulpitu i alarmów; program diagnostyki na nim zostaje." : "Program diagnostyki zostanie odinstalowany z serwera, a serwer zniknie z Pulpitu i alarmów." },
    reversible: { value: "partly", note: "Serwer można dodać ponownie, ale historia jego odczytów przepada." },
    preview: [{ label: "Serwer", before: "na liście", after: "usunięty" }],
    onConfirm: () => usunSerwer(nazwa, tylkoLista),
  });
}

function zapytajOKontrole(nazwa, wylacz) {
  confirmAction({
    verb: wylacz ? "Wyłącz" : "Włącz", title: (wylacz ? "Wyłączyć kontrolę: " : "Włączyć kontrolę: ") + nazwa + "?", target: nazwa,
    risk: { level: wylacz ? "srednie" : "niskie", reason: wylacz ? "Serwer zostaje na liście, ale diagnostyka go nie sprawdza i nie zgłasza alarmów." : "Diagnostyka znów będzie sprawdzać ten serwer." },
    reversible: { value: "yes", note: wylacz ? "„" + SERWERY_ETYKIETY.enable + "” przywraca sprawdzanie." : "„" + SERWERY_ETYKIETY.disable + "” je zatrzymuje." },
    preview: [{ label: "Kontrola serwera", before: wylacz ? "włączona" : "wyłączona", after: wylacz ? "wyłączona" : "włączona" }],
    onConfirm: () => przelaczWylaczenie(nazwa, wylacz),
  });
}

/* Akcje strony serwera dla szkieletu strony: główna „Pliki”; w menu „Więcej ▾” Terminal, wyłączenie kontroli i — czerwone — usunięcie serwera. Wszystkie zmiany idą przez okno potwierdzenia,
   więc `notice` (dawny wiersz potwierdzenia nad treścią strony) jest zawsze pusty; pole zostaje, bo czyta je strona serwera. */
export function akcjeSerwera(nazwa) {
  const sw = app.serwery;
  if (!moznaZmieniacSerwery()) return { actions: {}, notice: null };
  const filesAction = { id: "files", label: SERWERY_ETYKIETY.files, ikona: "katalog", href: adresPlikow(nazwa, "/"), opis: "Otwiera eksplorator plików serwera " + nazwa + "." };
  const openTerminal = terminalSerwera(nazwa);
  const terminalItem = { id: "terminal", label: openTerminal && !openTerminal.zakonczony ? SERWERY_ETYKIETY.terminalOpen : SERWERY_ETYKIETY.terminal, href: adresTerminala(nazwa),
    opis: "Otwiera terminal na serwerze " + nazwa + " (konto z ekranu Dostępy) i samouczek podstawowych poleceń." };
  if (nazwa === app.stan.zrodlo || nazwa === app.stan.serwer_akcji) return { actions: { main: filesAction, more: [terminalItem] }, notice: null };
  const jestWylaczony = wylaczony(pobierz(app.stan, "serwery", nazwa));
  const toggleItem = { id: "toggle-monitoring", label: jestWylaczony ? SERWERY_ETYKIETY.enable : SERWERY_ETYKIETY.disable, disabled: !!sw.zajete,
    opis: jestWylaczony ? "Diagnostyka znów będzie sprawdzać ten serwer." : "Serwer zostaje na liście, ale diagnostyka go nie sprawdza i nie zgłasza alarmów.", onclick: () => zapytajOKontrole(nazwa, !jestWylaczony) };
  const removeItem = { id: "remove-server", label: jestWylaczony ? SERWERY_ETYKIETY.removeFromList : SERWERY_ETYKIETY.remove, danger: true, disabled: !!sw.zajete,
    opis: jestWylaczony ? "Zdejmuje wyłączony serwer z listy; potwierdzenie pokaże skutki." : "Usuwa program diagnostyki z serwera i zdejmuje serwer z listy; potwierdzenie pokaże skutki.", onclick: () => zapytajOUsuniecie(nazwa, jestWylaczony) };
  const listItem = jestWylaczony ? null : { id: "remove-from-list", label: SERWERY_ETYKIETY.removeFromList, danger: true, disabled: !!sw.zajete,
    opis: "Zdejmuje serwer z listy bez odinstalowania programu na nim; potwierdzenie pokaże skutki.", onclick: () => zapytajOUsuniecie(nazwa, true) };
  return { actions: { main: jestWylaczony ? null : filesAction, more: [jestWylaczony ? null : terminalItem, toggleItem, removeItem, listItem] }, notice: null };
}
