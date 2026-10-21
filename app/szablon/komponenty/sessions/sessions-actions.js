import { h } from "../../wspolne/drzewo-dom.js";
import { kontekstSerwera } from "../../wspolne/serwery.js";
import { bajty } from "../../wspolne/formatowanie.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { AKCJA_ZAKONCZ_SESJE, akcjeHurtoweSesji, kontekstUsunSesje, kontekstZakonczSesje, przyciskiSesjiClaude } from "../sesje-claude/sesje-claude.js";
import { sessionsCost } from "./sessions-model.js";
import { sessionsInvalidate } from "./sessions-data.js";

/* ---------- Czynności strony „Sesje”: tylko istniejące, każda przez okno potwierdzenia (pojedynczo albo zbiorczo jednym oknem) ----------
   Sesja: `zakoncz-sesje-claude` (proces) i `usun-sesje-claude` (do kosza) — te same konteksty okna, co w obszarze „Sesje Claude”. Podagent: `stop-order` z akcji zleceń.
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

/* Czynność dla jednej sesji albo jednego podagenta: { id, label, danger, disabled, reason, hint, onclick } albo null, gdy nic nie dotyczy tego elementu (menu „Więcej”). */
export function sessionsItemActions(item, extras) {
  const ctx = kontekstSerwera(item.server);
  const blocked = ctx.blokada || null;
  if (item.kind === "agent") {
    if (!sessionsAgentWorking(item)) return [];
    const reason = blocked || (sessionsEngine(extras, item.server) ? null : SESSIONS_REASON_NO_ENGINE);
    return [{ id: "stop-agent", label: "Zatrzymaj podagenta", danger: true, disabled: !!reason, reason, hint: "Zatrzymuje pracę podagenta po potwierdzeniu.", opis: "Zatrzymuje podagenta (do 20 s). Częściowa praca zostaje w jego katalogu.",
      onclick: () => otworzOknoAkcji(sessionsStopAgentContext(item)) }];
  }
  const row = item.row;
  const running = row.proces && Array.isArray(row.proces.akcje) && row.proces.akcje.includes(AKCJA_ZAKONCZ_SESJE);
  const list = [];
  if (running) list.push({ id: "end-session", label: "Zakończ sesję", danger: true, disabled: !!blocked, reason: blocked, hint: "Kończy proces sesji; rozmowa zostaje zapisana.", opis: "Kończy proces sesji po potwierdzeniu: najpierw prośba o zakończenie, po 10 sekundach siła.", onclick: () => otworzOknoAkcji(kontekstZakonczSesje(row)) });
  else if (row.zapis) list.push({ id: "delete-session", label: "Usuń do kosza", danger: true, disabled: !!blocked, reason: blocked, hint: "Katalog sesji i transkrypt trafią do kosza serwera.", opis: "Przenosi katalog sesji i transkrypt do kosza po potwierdzeniu (tylko sesja bez działającego procesu).", onclick: () => otworzOknoAkcji(kontekstUsunSesje(row)) });
  return list;
}

/* Przyciski w wierszu tabeli: sesja ma te same przyciski co w obszarze „Sesje Claude” (Zakończ, Usuń, Przejmij, Kopiuj), podagent — „Zatrzymaj”. */
export function sessionsRowActions(item, extras) {
  if (item.kind === "session") return przyciskiSesjiClaude(item.row, { bezKatalogu: true });
  if (!sessionsAgentWorking(item)) return h("span", { klasa: "brak" }, "—");
  const ctx = kontekstSerwera(item.server);
  const reason = ctx.blokada || (sessionsEngine(extras, item.server) ? null : SESSIONS_REASON_NO_ENGINE);
  return h("span", { klasa: "przycisk-grupa tabela-grupa-akcji", klucz: "sessions|" + item.key + "|akcje" }, przyciskAkcji({
    klucz: "sessions|" + item.key + "|zatrzymaj", tekst: "Zatrzymaj", maly: true, wSiatce: true, dostepna: !reason, powodBlokady: reason, etykietaDostepna: "Zatrzymaj podagenta " + item.title,
    opis: reason ? "Niedostępne: " + reason : "Zatrzymuje podagenta po potwierdzeniu (do 20 s).", dziala: () => otworzOknoAkcji(sessionsStopAgentContext(item)),
  }));
}

/* Element listy wyboru: sesja albo podagent; `dane` niesie wiersz sesji (`r`, jak w obszarze „Sesje Claude”) albo sam element. */
export function sessionsSelectionElement(item, extras) {
  if (item.kind === "session") {
    const row = item.row;
    const canDelete = !row.proces && !!row.zapis;
    const canEnd = !!(row.proces && Array.isArray(row.proces.akcje) && row.proces.akcje.includes(AKCJA_ZAKONCZ_SESJE));
    return { id: item.key, etykieta: item.title + " · " + item.server + (item.account ? " · " + item.account : ""), dostepny: canDelete || canEnd, powod: "Tej sesji nie da się teraz ani usunąć, ani zakończyć.",
      dane: { r: row, item }, wiersz: [item.title, item.server, item.account, item.project, item.model, item.state, sessionsCost(item.costUsd), bajty(item.memoryB)] };
  }
  const reason = sessionsAgentWorking(item) ? (sessionsEngine(extras, item.server) ? null : SESSIONS_REASON_NO_ENGINE) : "Ten podagent już nie pracuje.";
  return { id: item.key, etykieta: "Podagent: " + item.title + " · " + item.server + (item.account ? " · " + item.account : ""), dostepny: !reason, powod: reason, dane: { item },
    wiersz: [item.title, item.server, item.account, item.project, item.model, item.state, sessionsCost(item.costUsd), null] };
}

/* Działania zbiorcze: te same dwa działania na sesjach co w obszarze „Sesje Claude” (definicje z `akcjeHurtoweSesji`, ograniczone do sesji) oraz zatrzymanie podagentów.
   Każde działanie otwiera jedno okno z listą „Obejmie” i „Pominie”, a potem wykonuje pozycje po kolei. */
export function sessionsBulkActions(extras) {
  const forSessions = akcjeHurtoweSesji().map((action) => Object.assign({}, action, {
    dostepnaDla: (element) => (element.dane.r ? action.dostepnaDla(element) : "To jest podagent, a nie sesja."), poZakonczeniu: sessionsInvalidate,
  }));
  const stopAgents = {
    id: "stop-agents", tekst: "Zatrzymaj podagentów", niszczaca: true, rownolegle: 2, tytul: "Zatrzymać zaznaczonych podagentów?", przycisk: "Zatrzymaj podagentów", pytanie: "Zatrzymanie podagentów",
    opis: "Zatrzymuje zaznaczonych podagentów, którzy pracują (do 20 s każdy). Częściowa praca zostaje w ich katalogach roboczych.", ryzyko: "srednie",
    coSieStanie: ["Każdy zaznaczony podagent dostaje sygnał zatrzymania.", "Częściowa praca zostaje w katalogu roboczym podagenta; zatrzymanego podagenta wznawia wiadomość albo nowe zlecenie."],
    cofniecie: "Zatrzymanego podagenta wznawia wiadomość w Centrum zleceń.",
    dostepnaDla: (element) => {
      if (!element.dane.item || element.dane.item.kind !== "agent") return "To jest sesja, a nie podagent.";
      if (!sessionsAgentWorking(element.dane.item)) return "Ten podagent już nie pracuje.";
      return sessionsEngine(extras, element.dane.item.server) ? true : SESSIONS_REASON_NO_ENGINE;
    },
    wykonaj: (element) => wykonajNaprawe(element.dane.item.server, SESSIONS_STOP_AGENT, { agent: element.dane.item.id }), poZakonczeniu: sessionsInvalidate,
  };
  return forSessions.concat([stopAgents]);
}
