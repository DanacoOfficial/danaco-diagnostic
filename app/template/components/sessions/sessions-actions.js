// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { cyklTeraz } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { kontekstSerwera } from "../../common/servers.js";
import { ilosc } from "../../common/formatting.js";
import { adresTerminala } from "../terminal/terminal.js";
import { confirmAction } from "../confirm/confirm.js";
import { potwierdzAkcje, przygotujCzynnosc, wykonajPrzygotowana } from "../confirm-adapter/confirm-adapter.js";
import { powiadom } from "../notification/notification.js";
import { AKCJA_ZAKONCZ_SESJE, STANY_DO_ODZYSKANIA, kontekstUsunSesje, kontekstZakonczSesje, poleceniaPrzejecia } from "../code-cli-sessions/code-cli-sessions.js";
import { sessionsCost, sessionsDetailAddress } from "./sessions-model.js";
import { sessionsInvalidate } from "./sessions-data.js";

/* ---------- Czynności strony „Sesje”: tylko istniejące, każda przez okno potwierdzenia `confirm` (pojedynczo albo zbiorczo jednym oknem) ----------
   Sesja: `zakoncz-sesje-claude` (proces) i `usun-sesje-claude` (do kosza) — te same konteksty czynności, co w obszarze „Sesje Claude”. Podagent: `stop-order` z akcji zleceń.
   Strona nie dodaje żadnej nowej czynności i niczego nie wykonuje bez okna. */
const SESSIONS_STOP_AGENT = "stop-order";
const SESSIONS_REASON_NO_ENGINE = "Na tym serwerze nie ma programu do zarządzania agentami w tle, więc nie da się zatrzymać podagenta.";

export function sessionsAgentWorking(item) {
  return item.kind === "agent" && item.state === "active";
}

/* Program do zarządzania agentami w tle jest na każdym serwerze osobno: odczyt `sesje-dodatki` zgłasza jego brak w polu `engine`. */
export function sessionsEngine(extras, server) {
  const data = extras ? extras[server] : null;
  return !!data && data.engine === true;
}

export function sessionsStopAgentContext(item) {
  return {
    serwer: item.server, akcja: SESSIONS_STOP_AGENT, cel: { agent: item.id }, kicker: "Sesje", tytul: "Zatrzymać podagenta?", przycisk: "Zatrzymaj",
    tytulSukcesu: "Podagent zatrzymany", tytulBledu: "Nie zatrzymano podagenta",
    fakty: [["Serwer", item.server], ["Podagent", item.title], ["Konto", item.account], ["Koszt dotychczas", sessionsCost(item.costUsd)]],
    coSieStanie: ["Podagent dostaje sygnał zatrzymania (do 20 s). Częściowa praca zostaje w jego katalogu roboczym."],
    ryzyko: { poziom: "srednie", powod: "przerwana praca może być niepełna." }, cofniecie: "Zatrzymanego podagenta wznawia wiadomość albo nowe zlecenie w Centrum zleceń.", ostrzezenia: [],
  };
}

/* Kontekst czynności z odświeżeniem odczytów po wykonaniu (okno zeruje `pobrano`, a kolejne rysowanie pobiera listy od nowa). */
function sessionsAction(context) {
  return Object.assign({}, context, { poSukcesie: sessionsInvalidate });
}

function sessionsRowReason(item, extras) {
  const blocked = kontekstSerwera(item.server).blokada || null;
  if (blocked) return blocked;
  return sessionsEngine(extras, item.server) ? null : SESSIONS_REASON_NO_ENGINE;
}

function sessionsCanEnd(row) {
  return !!(row.proces && Array.isArray(row.proces.akcje) && row.proces.akcje.includes(AKCJA_ZAKONCZ_SESJE));
}

/* Polecenie przejęcia rozmowy (sesja urwana, osierocona, przerwana limitem albo błąd tokenu): adres terminala z wstawionym poleceniem i tekst do skopiowania. */
function sessionsTakeover(item) {
  if (item.kind !== "session" || !item.row.zapis || !STANY_DO_ODZYSKANIA.includes(item.row.stan)) return null;
  const takeover = poleceniaPrzejecia(item.row.zapis).find((x) => x.klucz === "przejmij");
  return takeover ? { href: adresTerminala(item.server, { katalog: takeover.katalog, wstaw: takeover.wstaw }), command: takeover.polecenie } : null;
}

/* Czynności jednej sesji albo jednego podagenta jako pozycje menu „Więcej” ({ id, label, danger, disabled, reason, hint, opis, onclick }); pusta lista, gdy nic nie dotyczy elementu. */
export function sessionsItemActions(item, extras) {
  const ctx = kontekstSerwera(item.server);
  const blocked = ctx.blokada || null;
  if (item.kind === "agent") {
    if (!sessionsAgentWorking(item)) return [];
    const reason = sessionsRowReason(item, extras);
    return [{ id: "stop-agent", label: "Zatrzymaj podagenta", danger: true, disabled: !!reason, reason, hint: "Zatrzymuje pracę podagenta po potwierdzeniu.", opis: "Zatrzymuje podagenta (do 20 s). Częściowa praca zostaje w jego katalogu.",
      onclick: () => potwierdzAkcje(sessionsAction(sessionsStopAgentContext(item))) }];
  }
  const row = item.row;
  const list = [];
  if (sessionsCanEnd(row)) list.push({ id: "end-session", label: "Zakończ sesję", danger: true, disabled: !!blocked, reason: blocked, hint: "Kończy proces sesji; rozmowa zostaje zapisana.", opis: "Kończy proces sesji po potwierdzeniu: najpierw prośba o zakończenie, po 10 sekundach siła.", onclick: () => potwierdzAkcje(sessionsAction(kontekstZakonczSesje(row))) });
  else if (!row.proces && row.zapis) list.push({ id: "delete-session", label: "Usuń do kosza", danger: true, disabled: !!blocked, reason: blocked, hint: "Katalog sesji i transkrypt trafią do kosza serwera.", opis: "Przenosi katalog sesji i transkrypt do kosza po potwierdzeniu (tylko sesja bez działającego procesu).", onclick: () => potwierdzAkcje(sessionsAction(kontekstUsunSesje(row))) });
  return list;
}

/* „Działania” wiersza tabeli: przycisk główny (sesja do odzyskania: „Przejmij”, w innych przypadkach „Szczegóły”) i menu „Więcej” z czynnościami elementu, kopiowaniem polecenia przejęcia i stroną elementu. */
export function sessionsTableActions(item, extras) {
  const takeover = sessionsTakeover(item);
  const details = { id: "session-page", label: "Strona sesji", href: sessionsDetailAddress(item) };
  const more = sessionsItemActions(item, extras);
  if (takeover) more.push({ id: "session-copy", label: "Kopiuj polecenie przejęcia", opis: "Kopiuje do schowka: " + takeover.command, onclick: () => { if (navigator.clipboard) navigator.clipboard.writeText(takeover.command); } });
  more.push(details);
  const main = takeover
    ? { label: "Przejmij", icon: "strzalka", href: takeover.href, attrs: { "data-akcja": "table-action", "data-przejmij": "" }, opis: "Otwiera terminal serwera " + item.server + " i wstawia polecenie przejęcia bez wykonania; uruchamiasz je klawiszem Enter." }
    : { label: "Szczegóły", icon: "szewron", rowClick: true, href: sessionsDetailAddress(item), opis: "Otwiera stronę " + (item.kind === "agent" ? "podagenta" : "sesji") + "." };
  return { main, more };
}

/* Wykonanie czynności bez własnego okna (okno zbiorcze już pyta): przygotuj → wykonaj; wynik w kształcie { ok, komunikat }, a odmowa usługi nie przerywa pozostałych pozycji. */
async function sessionsRun(context) {
  try {
    const prepared = await przygotujCzynnosc(context);
    if (!prepared.ok) return { ok: false, komunikat: prepared.blad.tekst };
    if (prepared.dane.wymaga_hasla === true) return { ok: false, komunikat: "Ta czynność wymaga hasła, więc nie da się jej wykonać zbiorczo." };
    await wykonajPrzygotowana(context, prepared);
    return { ok: true };
  } catch (error) {
    return { ok: false, komunikat: String(error && error.message ? error.message : error) };
  }
}

const SESSIONS_BULK = [
  {
    id: "delete", label: "Usuń do kosza", verb: "Usuń do kosza", danger: true, parallel: 3, title: (n) => "Usunąć do kosza " + ilosc(n, "sesję", "sesje", "sesji") + "?",
    effects: ["Katalog sesji i transkrypt rozmowy każdej sesji trafią do kosza serwera.", "Przed usunięciem usługa sprawdzi, że proces sesji nie działa i że sesja niczego nie zapisuje."],
    risk: { level: "niskie", reason: "Sesje nie działają, a pliki trafiają do kosza, z którego można je przywrócić." }, reversible: { value: "yes", note: "Przed najbliższym czyszczeniem kosza: przywróć wpisy w obszarze Kosz." },
    eligible: (item) => {
      if (item.kind !== "session") return "To jest podagent, a nie sesja.";
      return !item.row.proces && item.row.zapis ? true : "Proces sesji działa — najpierw ją zakończ.";
    },
    context: (item) => kontekstUsunSesje(item.row), doneText: (n) => "Usunięto do kosza: " + ilosc(n, "sesja", "sesje", "sesji"),
  },
  {
    id: "end", label: "Zakończ", verb: "Zakończ sesje", danger: true, parallel: 4, title: (n) => "Zakończyć " + ilosc(n, "sesję", "sesje", "sesji") + "?",
    effects: ["Proces każdej sesji dostanie prośbę o zakończenie, a po 10 sekundach — jeśli nadal działa — zostanie zakończony siłą.", "Rozmowy zostają zapisane na dysku i można je wznowić."],
    risk: { level: "srednie", reason: "Zakończenie przerwie oczekiwanie sesji; sesje w użyciu są pomijane." }, reversible: { value: "partly", note: "Proces się zakończy, a rozmowę wznawia się z karty sesji (Przejmij sesję)." },
    eligible: (item) => {
      if (item.kind !== "session") return "To jest podagent, a nie sesja.";
      if (!sessionsCanEnd(item.row)) return "Proces tej sesji nie działa albo nie da się go zakończyć.";
      return item.row.proces.w_uzyciu === true ? "Sesja w użyciu — zakończ ją pojedynczo, z opisem skutku." : true;
    },
    context: (item) => kontekstZakonczSesje(item.row), doneText: (n) => "Zakończono sesje: " + n,
  },
  {
    id: "stop-agents", label: "Zatrzymaj podagentów", verb: "Zatrzymaj podagentów", danger: true, parallel: 2, title: (n) => "Zatrzymać " + ilosc(n, "podagenta", "podagentów", "podagentów") + "?",
    effects: ["Każdy zaznaczony podagent dostaje sygnał zatrzymania (do 20 s).", "Częściowa praca zostaje w katalogu roboczym podagenta; zatrzymanego podagenta wznawia wiadomość albo nowe zlecenie."],
    risk: { level: "srednie", reason: "Przerwana praca może być niepełna." }, reversible: { value: "partly", note: "Zatrzymanego podagenta wznawia wiadomość w Centrum zleceń." },
    context: (item) => sessionsStopAgentContext(item), doneText: (n) => "Zatrzymano podagentów: " + n,
  },
];

function sessionsEligible(spec, item, extras) {
  if (spec.id === "stop-agents") {
    if (item.kind !== "agent") return "To jest sesja, a nie podagent.";
    if (!sessionsAgentWorking(item)) return "Ten podagent już nie pracuje.";
    return sessionsEngine(extras, item.server) ? true : SESSIONS_REASON_NO_ENGINE;
  }
  return spec.eligible(item);
}

function sessionsNames(names, limit) {
  const max = limit || 12;
  return names.slice(0, max).join(", ") + (names.length > max ? " … i " + (names.length - max) + " kolejnych" : "");
}

function sessionsConfirmSeries(spec, picked, skipped, total) {
  let remaining = picked.slice();
  const nameOf = (item) => item.title + " · " + item.server;
  const facts = [["Obejmie (" + picked.length + ")", sessionsNames(picked.map(nameOf))]];
  if (skipped.length) facts.push(["Pominie (" + skipped.length + ")", sessionsNames(skipped.map((entry) => nameOf(entry.item) + " — " + entry.reason), 6)]);
  confirmAction({
    verb: spec.verb, title: spec.title(picked.length, total), target: ilosc(picked.length, "pozycja", "pozycje", "pozycji"), facts, danger: spec.danger === true,
    risk: { level: spec.risk.level, reason: [spec.risk.reason].concat(spec.effects).filter(Boolean).join(" ") }, reversible: spec.reversible,
    onConfirm: async () => {
      const failures = [];
      const queue = remaining.slice();
      const worker = async () => {
        while (queue.length) {
          const item = queue.shift();
          const result = await sessionsRun(spec.context(item));
          if (!result.ok) failures.push({ item, message: result.komunikat || "błąd" });
        }
      };
      await Promise.all(Array.from({ length: spec.parallel }, worker));
      remaining = failures.map((failure) => failure.item);
      sessionsInvalidate();
      cyklTeraz();
      odswiezWidok();
      if (failures.length) throw new Error(sessionsNames(failures.map((failure) => nameOf(failure.item) + ": " + failure.message), 4) + ". Ponowienie obejmie tylko nieudane (" + failures.length + ")");
    },
  }).then((ok) => {
    if (!ok) return;
    powiadom(spec.doneText(picked.length) + ".", "ok");
    const clear = document.querySelector('[data-table="sessions-table"] [data-akcja="table-clear-selection"]');
    if (clear) clear.click();
  });
}

/* Przyciski paska zbiorczego `data-table`: te same dwa działania na sesjach co w obszarze „Sesje Claude” oraz zatrzymanie podagentów. Każdy otwiera jedno okno z listą „Obejmie” i „Pominie”,
   a po błędach zostaje otwarte (ponowienie obejmuje tylko nieudane). `chosen` to zaznaczone wiersze tabeli (`{ id, item }`). */
export function sessionsBulkActions(chosen, extras) {
  return SESSIONS_BULK.map((spec) => {
    const picked = [];
    const skipped = [];
    for (const row of chosen) {
      const verdict = sessionsEligible(spec, row.item, extras);
      if (verdict === true) picked.push(row.item); else skipped.push({ item: row.item, reason: typeof verdict === "string" ? verdict : "Ta czynność nie dotyczy tej pozycji." });
    }
    const label = spec.label + (picked.length && picked.length < chosen.length ? " (" + picked.length + ")" : "");
    return h("button", {
      type: "button", klasa: ["przycisk button-maly", spec.danger ? "button-niebezpieczny" : "button-obrys"], klucz: "zbiorczo|" + spec.id, "data-akcja": "bulk-" + spec.id,
      "aria-disabled": picked.length ? null : "true", opis: picked.length ? "Dotyczy " + picked.length + " z " + chosen.length + " zaznaczonych. Pyta o potwierdzenie." : "Żadna z zaznaczonych pozycji nie pozwala na tę czynność.",
      onclick: () => {
        if (!picked.length) { powiadom("Żadna z zaznaczonych pozycji nie pozwala na: " + spec.label.toLowerCase() + ".", "info"); return; }
        const blocked = picked.map((item) => kontekstSerwera(item.server).blokada).find(Boolean);
        if (blocked) { powiadom(blocked, "info"); return; }
        sessionsConfirmSeries(spec, picked, skipped, chosen.length);
      },
    }, label);
  });
}
