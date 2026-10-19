import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresPulpitu } from "../../wspolne/trasy.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";

/* ---------- Centrum zleceń: widok i sterowanie zespołem agentów w tle (agenci, zlecenia, sprawy). Strona nie ma własnego stanu zlecenia. ---------- */
/* Moduły strony są sklejane w jeden skrypt, więc nazwy najwyższego poziomu muszą być unikalne w całej stronie (stąd przyrostki „Zlec”). */
const OKRES_ODSWIEZANIA_ZLEC_MS = 5000;
const KARTY_ZLEC = [["zlecenia", "Zlecenia"], ["agenci", "Agenci"], ["decyzje", "Decyzje"], ["nowe", "Nowe zlecenie"]];
const WYSILKI_ZLEC = [["low", "niski"], ["medium", "średni"], ["high", "wysoki"]];
const TYPY_ZLEC = [["ogolny", "Ogólny"], ["rozpoznanie", "Rozpoznanie"], ["wykonawca", "Wykonawca"], ["planowanie", "Planowanie"], ["weryfikator", "Weryfikator"]];
const POZIOMY_ZLECEN = { pracuje: "ok", wstrzymane: "info", czeka: "uwaga", zakonczone: "neutralna", blad: "krytyczne", zatrzymane: "neutralna", nieznany: "neutralna" };
const POZIOMY_AGENTOW = { uruchamianie: "ok", pracuje: "ok", wstrzymany: "info", gotowy: "uwaga", zakonczony: "neutralna", blad: "krytyczne", zatrzymany: "neutralna" };
const PUSTY_FORMULARZ_ZLECENIA = { cel: "", role: ["wykonawca"], wysilek: "medium", budzet: "15", minuty: "120", tury: "", brakPostepu: "5", zakres: "", osobnaKopia: true };
const stanZlecen = { dane: null, blad: null, trwa: false, pobrano: 0, karta: "zlecenia", wybrane: null, agent: null, tekst: "", slad: { agent: null, zdarzenia: [], przesuniecie: 0, blad: null, trwa: false }, formularz: Object.assign({}, PUSTY_FORMULARZ_ZLECENIA), pokazSprawe: null, polecenia: null, czasomierz: null };

/* Wpisany cel nowego zlecenia i niewysłana wiadomość do agenta wstrzymują samoczynne przeładowanie na nową wersję programu. */
zarejestrujBlokadePrzeladowania(() => JSON.stringify(stanZlecen.formularz) !== JSON.stringify(PUSTY_FORMULARZ_ZLECENIA) || stanZlecen.tekst.trim() !== "");

/* Czy na tym serwerze działa zespół agentów w tle. Pole `silnik` odpowiedzi `/api/orders/list` to kontrakt z zapleczem (zadłużenie §8). */
function zespolDziala(d) {
  return !!d.silnik;
}

function polaczonyZlec() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function naTrasieZlec() {
  return String(location.hash).startsWith("#/zlecenia");
}

function opisBleduZlec(r) {
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return b.komunikat + (b.pomoc ? " " + b.pomoc : "");
}

function kwotaZlecen(wartosc) {
  return Number.isFinite(wartosc) ? "$" + liczba(wartosc, 2) : "—";
}

function trwanieZlec(sekundy) {
  if (!Number.isFinite(sekundy)) return "—";
  const s = Math.max(0, Math.floor(sekundy));
  return s >= 3600 ? Math.floor(s / 3600) + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0") + " h" : Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") + " min";
}

function poziomBudzetuZlec(koszt, budzet) {
  const u = budzet > 0 ? koszt / budzet : 0;
  return u >= 1 ? "krytyczne" : (u >= 0.8 ? "uwaga" : "neutralne");
}

function zespolWybranyZlec() {
  const lista = tablica(stanZlecen.dane && stanZlecen.dane.zlecenia);
  return lista.find((z) => z.id === stanZlecen.wybrane) || lista[0] || null;
}

function agentPoIdZlec(id) {
  return tablica(stanZlecen.dane && stanZlecen.dane.agenci).find((a) => a.id === id) || null;
}

/* ---------- pobieranie ---------- */
async function pobierzStanZlec(wymus) {
  if (stanZlecen.trwa || (!wymus && stanZlecen.pobrano) || !polaczonyZlec()) return;
  stanZlecen.trwa = true;
  const r = await zadanieJson(app.adres, "/api/orders/list", { limit: 30000 });
  stanZlecen.trwa = false;
  stanZlecen.pobrano = Date.now();
  if (r.siec && r.dane && r.dane.ok === true) {
    Object.assign(stanZlecen, { dane: r.dane, blad: null });
    const wybrany = zespolWybranyZlec();
    if (wybrany && stanZlecen.wybrane !== wybrany.id) stanZlecen.wybrane = wybrany.id;
    odswiezSladZlec(wybrany);
  } else {
    stanZlecen.blad = opisBleduZlec(r);
  }
  odswiezWidok();
  planujOdswiezenieZlec();
}

function planujOdswiezenieZlec() {
  clearTimeout(stanZlecen.czasomierz);
  stanZlecen.czasomierz = setTimeout(() => { if (naTrasieZlec() && polaczonyZlec()) pobierzStanZlec(true); }, OKRES_ODSWIEZANIA_ZLEC_MS);
}

/* Przebieg pierwszego pracującego agenta wybranego zespołu (albo agenta wskazanego w karcie Agenci); odczyt przyrostowy po przesunięciu w pliku. */
function odswiezSladZlec(zespol) {
  const id = stanZlecen.agent || (zespol && (tablica(zespol.agenci).find((a) => { const x = agentPoIdZlec(a); return x && (x.stan === "pracuje" || x.stan === "uruchamianie"); }) || tablica(zespol.agenci)[0]));
  if (!id) return;
  pobierzSladZlec(id);
}

async function pobierzSladZlec(id) {
  const agent = agentPoIdZlec(id);
  if (!agent || stanZlecen.slad.trwa) return;
  const nowy = stanZlecen.slad.agent !== id;
  if (nowy) stanZlecen.slad = { agent: id, zdarzenia: [], przesuniecie: 0, blad: null, trwa: false };
  stanZlecen.slad.trwa = true;
  const r = await zadanieJson(app.adres, "/api/orders/trace?id=" + encodeURIComponent(agent.konto + ":" + agent.sesja) + "&nr=" + agent.nr + (nowy || !stanZlecen.slad.przesuniecie ? "" : "&since=" + stanZlecen.slad.przesuniecie), { limit: 15000 });
  stanZlecen.slad.trwa = false;
  if (stanZlecen.slad.agent !== id) return;
  if (r.siec && r.dane && r.dane.ok === true) {
    stanZlecen.slad.zdarzenia = stanZlecen.slad.zdarzenia.concat(tablica(r.dane.zdarzenia)).slice(-200);
    Object.assign(stanZlecen.slad, { przesuniecie: r.dane.przesuniecie, blad: null });
  } else {
    stanZlecen.slad.blad = opisBleduZlec(r);
  }
  odswiezWidok();
}

export function pobierzZlecenia(t) {
  if (!t || t.widok !== "zlecenia" || !polaczonyZlec()) return;
  pobierzStanZlec(Date.now() - stanZlecen.pobrano > 20000);
}

/* ---------- okna potwierdzenia ---------- */
function poSukcesieZlec(odp) {
  const polecenia = odp && odp.szczegoly && odp.szczegoly.polecenia;
  stanZlecen.polecenia = Array.isArray(polecenia) ? polecenia : null;
  if (odp && odp.szczegoly && odp.szczegoly.kolejka) Object.assign(stanZlecen, { formularz: Object.assign({}, PUSTY_FORMULARZ_ZLECENIA), karta: "zlecenia" });
  pobierzStanZlec(true);
}

function kontekstZlec(akcja, cel, opisy) {
  return Object.assign({ serwer: stanZlecen.dane.serwer, akcja, cel, kicker: "Centrum zleceń", ostrzezenia: [], poSukcesie: poSukcesieZlec }, opisy);
}

function kontekstRuchuZlec(akcja, zespol, opisy) {
  const pracujacy = tablica(zespol.agenci).map(agentPoIdZlec).filter((a) => a && (a.stan === "pracuje" || a.stan === "uruchamianie"));
  return kontekstZlec(akcja, { id: zespol.id }, Object.assign({
    fakty: [["Zlecenie", zespol.tytul], ["Pracujących agentów", pracujacy.map((a) => a.nr + " " + a.typ).join(", ") || "brak"], ["Koszt dotychczas", kwotaZlecen(zespol.koszt_usd)]],
  }, opisy));
}

function kontekstWstrzymaniaZlec(zespol) {
  return kontekstRuchuZlec("pause-order", zespol, {
    tytul: "Wstrzymać pracę?", przycisk: "Wstrzymaj", tytulSukcesu: "Praca wstrzymana", tytulBledu: "Nie wstrzymano pracy",
    coSieStanie: ["Zespół agentów w tle zawiesza agentów tego zlecenia. Gdy zespół nie obsługuje jeszcze wstrzymywania, akcja zgłosi błąd i niczego nie zmieni."],
    ryzyko: { poziom: "niskie", powod: "agenci czekają na wznowienie, praca nie jest tracona." }, cofniecie: "Przycisk „Wznów” przywraca pracę.",
  });
}

function kontekstWznowieniaZlec(zespol) {
  return kontekstRuchuZlec("resume-order", zespol, {
    tytul: "Wznowić pracę?", przycisk: "Wznów", tytulSukcesu: "Praca wznowiona", tytulBledu: "Nie wznowiono pracy",
    coSieStanie: ["Zespół agentów w tle przywraca pracę wstrzymanych agentów tego zlecenia."], ryzyko: { poziom: "niskie", powod: "wznowienie przywraca pracę, która została wstrzymana." }, cofniecie: "Wstrzymanie ponownie zatrzymuje pracę.",
  });
}

function kontekstZatrzymaniaZlec(zespol) {
  return kontekstRuchuZlec("stop-order", zespol, {
    tytul: "Zatrzymać pracę?", przycisk: "Zatrzymaj", tytulSukcesu: "Praca zatrzymana", tytulBledu: "Nie zatrzymano pracy",
    coSieStanie: ["Agenci tego zlecenia dostają sygnał zatrzymania (do 20 s). Częściowa praca zostaje w ich katalogach roboczych."],
    ryzyko: { poziom: "srednie", powod: "przerwana praca może być niepełna." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość albo nowe zlecenie.",
  });
}

function kontekstPrzejeciaZlec(zespol) {
  return kontekstRuchuZlec("takeover-order", zespol, {
    tytul: "Przejąć pracę do sesji?", przycisk: "Przejmij", tytulSukcesu: "Agenci zatrzymani", tytulBledu: "Nie przejęto pracy",
    coSieStanie: ["Agenci zostaną zatrzymani, a strona pokaże polecenie przejęcia sesji. Strona nie uruchamia go sama: wklej je w terminalu."],
    ryzyko: { poziom: "srednie", powod: "przejęcie przerywa pracę agentów, by człowiek mógł ją kontynuować." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość.",
  });
}

function kontekstWiadomosciZlec(agent, tekst) {
  return kontekstZlec("message-agent", { agent: agent.id, text: tekst }, {
    tytul: "Wysłać wiadomość do agenta?", przycisk: "Wyślij", tytulSukcesu: "Wiadomość wysłana", tytulBledu: "Nie wysłano wiadomości",
    fakty: [["Agent", agent.nr + " · " + agent.typ + " · " + agent.stan_nazwa], ["Treść", tekst.length > 300 ? tekst.slice(0, 300) + "…" : tekst]],
    coSieStanie: ["Agent odbierze wiadomość przy najbliższym kroku; zakończony agent zostanie wznowiony (koszt rośnie)."],
    ryzyko: { poziom: "niskie", powod: "wiadomość zmienia kierunek pracy agenta, ale niczego nie usuwa." }, cofniecie: "Wysłanej wiadomości nie da się cofnąć; kolejna wiadomość albo zatrzymanie koryguje kierunek.",
    poSukcesie: () => { stanZlecen.tekst = ""; pobierzStanZlec(true); },
  });
}

function kontekstStopWszystkoZlec() {
  const pracujacy = tablica(stanZlecen.dane.agenci).filter((a) => a.stan === "pracuje" || a.stan === "uruchamianie");
  return kontekstZlec("stop-all-agents", {}, {
    tytul: "Zatrzymać wszystkich agentów?", przycisk: "Zatrzymaj wszystko", tytulSukcesu: "Agenci zatrzymani", tytulBledu: "Nie zatrzymano agentów",
    fakty: [["Agenci", pracujacy.map((a) => a.nr + " " + a.typ).join(", ") || "brak"], ["Koszt dotychczas", kwotaZlecen(pracujacy.reduce((s, a) => s + a.koszt_usd, 0))], ["Czas zatrzymania", "do 20 s"]],
    ostrzezenia: ["To wyłącznik awaryjny: wynik pracy w toku może być niepełny."],
    coSieStanie: ["Wszyscy pracujący agenci na wszystkich kontach dostają sygnał zatrzymania równocześnie. Częściowa praca zostaje w ich katalogach roboczych."],
    ryzyko: { poziom: "wysokie", powod: "przerywa pracę wszystkich zespołów jednocześnie." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość albo nowe zlecenie.",
  });
}

function celNowegoZlecenia() {
  const f = stanZlecen.formularz;
  const cel = { goal: f.cel.trim(), roles: f.role.slice(), budget_usd: Number(f.budzet), effort: f.wysilek, worktree: !!f.osobnaKopia };
  for (const [pole, klucz] of [["max_minutes", "minuty"], ["max_turns", "tury"], ["no_progress_turns", "brakPostepu"]]) if (String(f[klucz]).trim() !== "") cel[pole] = Number(f[klucz]);
  const zakres = f.zakres.split("\n").map((s) => s.trim()).filter(Boolean);
  if (zakres.length) cel.write_scope = zakres;
  return cel;
}

function kontekstNowegoZlecenia(cel) {
  return kontekstZlec("run-order", cel, {
    tytul: "Zapisać zlecenie dla zespołu agentów?", przycisk: "Zapisz zlecenie", tytulSukcesu: "Zlecenie zapisane", tytulBledu: "Nie zapisano zlecenia",
    fakty: [["Cel", cel.goal.length > 160 ? cel.goal.slice(0, 160) + "…" : cel.goal], ["Role", cel.roles.join(", ")], ["Budżet", kwotaZlecen(cel.budget_usd)], ["Zakres zapisu", tablica(cel.write_scope).join(", ") || "bez zakresu"]],
    coSieStanie: ["Strona nie uruchamia podagenta sama: uruchomienie wymaga sesji zlecającej. Zlecenie trafia do kolejki zleceń, z której zespół agentów podejmie je w sesji i sam pilnuje budżetu oraz tur."],
    ryzyko: { poziom: "srednie", powod: "zlecenie zużywa budżet konta modelu do wskazanego limitu." }, cofniecie: "Po podjęciu zlecenia zatrzymuje je „Zatrzymaj”.",
  });
}

/* ---------- widok: wspólne elementy ---------- */
function plakietkaZespoluZlec(z) {
  return plakietka(POZIOMY_ZLECEN[z.stan] || "neutralna", z.stan_nazwa, null);
}

function plakietkaAgentaZlec(a) {
  return plakietka(POZIOMY_AGENTOW[a.stan] || "neutralna", a.stan_nazwa, a.blad || null);
}

function statystykiZlec(d) {
  const s = d.statystyki;
  const pozycje = [["Aktywne", s.aktywne], ["Wstrzymane", s.wstrzymane], ["Czeka na decyzję", s.czeka_na_decyzje], ["Agenci pracujący", s.agenci_pracujacy], ["Koszt dziś", kwotaZlecen(s.koszt_dzis_usd)]];
  return h("div", { klasa: "zlecenia-statystyki", klucz: "zlec|statystyki", etykieta: "Statystyki zleceń" }, pozycje.map(([nazwa, wartosc]) => h("div", { klasa: "zlecenia-stat", klucz: "stat|" + nazwa }, h("span", null, nazwa), h("b", null, String(wartosc)))));
}

function kartyZlec(d) {
  const liczniki = { zlecenia: tablica(d.zlecenia).length, agenci: tablica(d.agenci).length, decyzje: tablica(d.sprawy).filter((s) => s.otwarta).length };
  return h("nav", { klasa: "zlecenia-rzad", "aria-label": "Karty centrum zleceń", klucz: "zlec|karty" },
    KARTY_ZLEC.map(([id, etykieta]) => h("button", { type: "button", klasa: ["przycisk", "przycisk-maly", stanZlecen.karta === id ? null : "przycisk-obrys"], klucz: "karta|" + id, "aria-current": stanZlecen.karta === id ? "page" : null,
      onclick: () => { stanZlecen.karta = id; odswiezWidok(); } }, etykieta + (liczniki[id] !== undefined ? " (" + liczniki[id] + ")" : ""))),
    h("span", { klasa: "zlecenia-wyl", klucz: "karta|stop" },
      przyciskAkcji({ klucz: "zlecenia|stop-wszystko", tekst: "Zatrzymaj wszystko", dostepna: zespolDziala(d) && d.statystyki.agenci_pracujacy > 0, maly: true, wariant: "przycisk-niebezpieczny",
        powodBlokady: zespolDziala(d) ? "Żaden agent nie pracuje." : "Na tym serwerze nie działa zespół agentów w tle.", opis: "Wyłącznik awaryjny: zatrzymuje wszystkich pracujących agentów (do 20 s). Częściowa praca zostaje w ich katalogach.", dziala: () => otworzOknoAkcji(kontekstStopWszystkoZlec()) })));
}

/* ---------- widok: zlecenia ---------- */
function tabelaZlecen(d) {
  const lista = tablica(d.zlecenia);
  const wybrany = zespolWybranyZlec();
  if (!lista.length) return h("p", { klasa: "przyciszone", klucz: "zlec|brak" }, "Brak zleceń ani agentów w tle na tym serwerze.");
  return h("table", { klasa: "tabela", klucz: "zlec|tabela", "aria-label": "Zlecenia zespołów; zaznacz wiersz, by zobaczyć szczegóły" },
    h("thead", null, h("tr", null, ["Zlecenie", "Stan", "Agenci", "Postęp", "Koszt / budżet"].map((n, i) => h("th", { scope: "col", klucz: "zlec|th|" + i, klasa: i === 4 ? "tabela-liczba" : null }, n)))),
    h("tbody", null, lista.map((z) => h("tr", { klasa: "zlecenia-wiersz", klucz: "zlec|" + z.id, "aria-current": wybrany && wybrany.id === z.id ? "true" : null, tabindex: "0",
      onclick: () => { stanZlecen.wybrane = z.id; stanZlecen.agent = null; odswiezSladZlec(z); odswiezWidok(); },
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); stanZlecen.wybrane = z.id; stanZlecen.agent = null; odswiezSladZlec(z); odswiezWidok(); } } },
    h("td", null, h("div", { klasa: "zlecenia-nazwa" }, z.tytul), h("div", { klasa: "zlecenia-male" }, (z.zrodlo === "work-orders" ? "eksport zespołu" : "agenci sesji") + " · " + z.konto + " · " + String(z.sesja).slice(0, 8))),
    h("td", null, plakietkaZespoluZlec(z)),
    h("td", null, z.pracujacych + " / " + tablica(z.agenci).length),
    h("td", null, z.budzet_usd ? miernik({ wartosc: z.koszt_usd / z.budzet_usd * 100, maks: 100, poziom: poziomBudzetuZlec(z.koszt_usd, z.budzet_usd), etykieta: "Zużycie budżetu zlecenia", progi: [80] }) : h("span", { klasa: "przyciszone" }, "bez budżetu")),
    h("td", { klasa: "tabela-liczba" }, kwotaZlecen(z.koszt_usd) + (z.budzet_usd ? " / " + kwotaZlecen(z.budzet_usd) : ""))))));
}

function wierszWarunkuZlec(nazwa, wartosc, maks, tekst, poziom) {
  return h("li", { klucz: "warunek|" + nazwa }, h("span", null, nazwa), miernik({ wartosc: maks > 0 ? wartosc / maks * 100 : 0, maks: 100, poziom: poziom || "neutralne", etykieta: nazwa, progi: [80] }), h("span", { klasa: "zlecenia-mono" }, tekst));
}

function szczegolyZespoluZlec(z, d) {
  const agenci = tablica(z.agenci).map(agentPoIdZlec).filter(Boolean);
  const pracuje = agenci.some((a) => a.stan === "pracuje" || a.stan === "uruchamianie");
  const wstrzymane = agenci.some((a) => a.stan === "wstrzymany");
  const dost = zespolDziala(d);
  const powod = dost ? "Nikt w tym zleceniu nie pracuje." : "Na tym serwerze nie działa zespół agentów w tle.";
  const maxTur = agenci.reduce((s, a) => s + (a.max_tur || 0), 0);
  const warunki = [
    z.budzet_usd ? wierszWarunkuZlec("Budżet", z.koszt_usd, z.budzet_usd, kwotaZlecen(z.koszt_usd) + " / " + kwotaZlecen(z.budzet_usd), poziomBudzetuZlec(z.koszt_usd, z.budzet_usd)) : null,
    z.limit_minut && Number.isFinite(z.czas_s) ? wierszWarunkuZlec("Czas", z.czas_s / 60, z.limit_minut, Math.floor(z.czas_s / 60) + " / " + z.limit_minut + " min", "neutralne") : null,
    maxTur ? wierszWarunkuZlec("Tury", z.tury, maxTur, z.tury + " / " + maxTur, "neutralne") : null,
    z.warunki && z.warunki.brak_postepu_tur ? h("li", { klucz: "warunek|brak-postepu" }, h("span", null, "Brak postępu"), h("span"), h("span", { klasa: "zlecenia-mono" }, "po " + z.warunki.brak_postepu_tur + " turach")) : null,
  ].filter(Boolean);
  return blok({ klucz: "zlecenia-szczegoly", tytul: z.tytul, klasaTytulu: "k-tytul-karty", podtytul: "Zespół " + String(z.sesja).slice(0, 8) + " · " + z.konto + " · trwa " + trwanieZlec(z.czas_s) + (z.zlecajacy ? " · zlecił " + z.zlecajacy : ""), akcja: plakietkaZespoluZlec(z) },
    h("div", { klasa: "zlecenia-rzad", klucz: "szczegoly|przyciski" },
      przyciskAkcji({ klucz: "zlecenia|wstrzymaj", tekst: "Wstrzymaj", dostepna: dost && pracuje, wariant: "przycisk-obrys", powodBlokady: powod, opis: "Wstrzymuje agentów tego zlecenia (wymaga, by zespół agentów w tle obsługiwał wstrzymywanie).", dziala: () => otworzOknoAkcji(kontekstWstrzymaniaZlec(z)) }),
      przyciskAkcji({ klucz: "zlecenia|wznow", tekst: "Wznów", dostepna: dost && wstrzymane, wariant: "przycisk-obrys", powodBlokady: dost ? "Nikt w tym zleceniu nie jest wstrzymany." : powod, opis: "Wznawia wstrzymanych agentów tego zlecenia.", dziala: () => otworzOknoAkcji(kontekstWznowieniaZlec(z)) }),
      przyciskAkcji({ klucz: "zlecenia|przejmij", tekst: "Przejmij", dostepna: dost, wariant: "przycisk-obrys", powodBlokady: powod, opis: "Zatrzymuje agentów i pokazuje polecenie przejęcia sesji do wklejenia w terminalu.", dziala: () => otworzOknoAkcji(kontekstPrzejeciaZlec(z)) }),
      przyciskAkcji({ klucz: "zlecenia|zatrzymaj", tekst: "Zatrzymaj", dostepna: dost && pracuje, wariant: "przycisk-niebezpieczny", powodBlokady: powod, opis: "Zatrzymuje agentów tego zlecenia (do 20 s). Częściowa praca zostaje w katalogu roboczym.", dziala: () => otworzOknoAkcji(kontekstZatrzymaniaZlec(z)) })),
    stanZlecen.polecenia ? komunikat("info", "Polecenie przejęcia (wklej w terminalu, strona go nie uruchamia): " + stanZlecen.polecenia.join("  ·  "), null) : null,
    warunki.length ? [h("h3", { klasa: "k-etykieta", klucz: "szczegoly|warunki-tytul" }, "Warunki stopu"), h("ul", { klasa: "zlecenia-warunki", klucz: "szczegoly|warunki" }, warunki)] : null);
}

function tabelaRoliZlec(z) {
  const role = tablica(z.role);
  return blok({ klucz: "zlecenia-role", tytul: "Role zespołu", klasaTytulu: "k-tytul-karty", podtytul: ilosc(role.length, "agent", "agentów", "agentów") + " z " + stanZlecen.dane.limit_agentow + " dozwolonych na sesję." },
    !role.length ? h("p", { klasa: "przyciszone" }, "Zespół nie ma jeszcze agentów.") : h("table", { klasa: "tabela", klucz: "role|tabela" },
      h("thead", null, h("tr", null, ["Rola", "Typ", "Model", "Stan", "Tury", "Koszt", "Ostatni krok", ""].map((n, i) => h("th", { scope: "col", klucz: "role|th|" + i, klasa: i === 4 || i === 5 ? "tabela-liczba" : null }, n)))),
      h("tbody", null, role.map((r, i) => {
        const a = r.agent ? agentPoIdZlec(r.agent) : null;
        return h("tr", { klucz: "role|" + (r.agent || i) },
          h("td", { klasa: "zlecenia-nazwa" }, r.rola || (a && a.typ) || "—"), h("td", null, r.typ || (a && a.typ) || "—"), h("td", { klasa: "zlecenia-mono" }, a ? a.model.replace("claude-", "") : "—"),
          h("td", null, a ? plakietkaAgentaZlec(a) : (r.stan || "—")), h("td", { klasa: "tabela-liczba" }, a ? String(a.tur) : "—"), h("td", { klasa: "tabela-liczba" }, a ? kwotaZlecen(a.koszt_usd) : "—"),
          h("td", { klasa: "zlecenia-male" }, a ? (a.ostatni_krok || a.blad || "—") : "—"),
          h("td", null, a ? h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Pokazuje przebieg tego agenta poniżej.", onclick: () => { stanZlecen.agent = a.id; odswiezSladZlec(z); odswiezWidok(); } }, "Przebieg") : null));
      }))));
}

function blokPrzebieguZlec() {
  const sl = stanZlecen.slad;
  const agent = sl.agent ? agentPoIdZlec(sl.agent) : null;
  return blok({ klucz: "zlecenia-przebieg", tytul: "Przebieg", klasaTytulu: "k-tytul-karty", podtytul: agent ? "Agent " + agent.nr + " · " + agent.typ + " · ostatnie " + sl.zdarzenia.length + " zdarzeń, sekrety zredagowane." : "Wybierz zlecenie z agentem." },
    sl.blad ? komunikat("uwaga", sl.blad, null) : null,
    sl.zdarzenia.length ? h("pre", { klasa: "zlecenia-przebieg", tabindex: "0", "aria-label": "Ostatnie zdarzenia agenta", klucz: "przebieg|pre" }, sl.zdarzenia.map((z) => z.rodzaj.padEnd(10) + " " + z.tekst).join("\n"))
      : h("p", { klasa: "przyciszone", klucz: "przebieg|brak" }, agent ? "Agent nie zapisał jeszcze zdarzeń." : "Brak wybranego agenta."));
}

function trescZlecen(d) {
  const z = zespolWybranyZlec();
  return [
    h("div", { klasa: "zlecenia-uklad", klucz: "zlec|uklad" },
      blok({ klucz: "zlecenia-lista", tytul: "Zlecenia", klasaTytulu: "k-tytul-karty", podtytul: "Odświeżane co 5 s · stan agentów i zespołu z plików usługi", akcja: plakietka("info", "na żywo", null) }, tabelaZlecen(d), kolejkaZlec(d)),
      z ? szczegolyZespoluZlec(z, d) : null),
    z ? tabelaRoliZlec(z) : null,
    z ? blokPrzebieguZlec() : null,
  ];
}

function kolejkaZlec(d) {
  const kolejka = tablica(d.kolejka);
  if (!kolejka.length) return null;
  return h("div", { klucz: "zlec|kolejka" }, h("h3", { klasa: "k-etykieta" }, "W kolejce zleceń"), h("ul", { klasa: "zlecenia-warunki" }, kolejka.map((k) => h("li", { klucz: "kolejka|" + k.id }, h("span", null, k.cel), plakietka("info", "Czeka na zespół agentów", null)))));
}

/* ---------- widok: agenci ---------- */
function trescAgentow(d) {
  const agenci = tablica(d.agenci);
  const wybrany = stanZlecen.agent ? agentPoIdZlec(stanZlecen.agent) : null;
  return [
    blok({ klucz: "zlecenia-agenci", tytul: "Agenci", klasaTytulu: "k-tytul-karty", podtytul: "stan agentów · 3 konta · " + ilosc(agenci.length, "agent", "agentów", "agentów") },
      !agenci.length ? h("p", { klasa: "przyciszone" }, "Brak agentów w tle.") : h("table", { klasa: "tabela", klucz: "agenci|tabela" },
        h("thead", null, h("tr", null, ["Nr", "Typ", "Sesja", "Konto", "Konto modelu", "Stan", "Koszt", ""].map((n, i) => h("th", { scope: "col", klucz: "agenci|th|" + i, klasa: i === 6 ? "tabela-liczba" : null }, n)))),
        h("tbody", null, agenci.slice(0, 80).map((a) => h("tr", { klucz: "agent|" + a.id, "aria-current": wybrany && wybrany.id === a.id ? "true" : null },
          h("td", null, "#" + a.nr), h("td", null, a.typ), h("td", { klasa: "zlecenia-mono" }, String(a.sesja).slice(0, 8)), h("td", null, a.konto), h("td", null, a.konto_modelu || "—"),
          h("td", null, plakietkaAgentaZlec(a)), h("td", { klasa: "tabela-liczba" }, kwotaZlecen(a.koszt_usd)),
          h("td", null, h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Wybiera agenta do wiadomości i podglądu przebiegu.", onclick: () => { stanZlecen.agent = a.id; pobierzSladZlec(a.id); odswiezWidok(); } }, "Wybierz"))))))),
    wybrany ? formularzWiadomosciZlec(wybrany, d) : null,
    wybrany ? blokPrzebieguZlec() : null,
  ];
}

function formularzWiadomosciZlec(agent, d) {
  const tekst = stanZlecen.tekst.trim();
  return blok({ klucz: "zlecenia-wiadomosc", tytul: "Wiadomość do agenta " + agent.nr + " (" + agent.typ + ")", klasaTytulu: "k-tytul-karty", podtytul: agent.opis || null, akcja: plakietkaAgentaZlec(agent) },
    h("label", { klasa: "k-etykieta", "for": "zlecenia-tekst", klucz: "wiadomosc|etykieta" }, "Treść wiadomości"),
    h("textarea", { id: "zlecenia-tekst", klasa: "zlecenia-pole-tekstu", rows: "4", maxlength: "4000", klucz: "wiadomosc|tekst", wartosc: stanZlecen.tekst, oninput: (e) => { stanZlecen.tekst = e.target.value; odswiezWidok(); } }),
    h("div", { klasa: "zlecenia-rzad", klucz: "wiadomosc|przyciski" },
      przyciskAkcji({ klucz: "zlecenia|wyslij", tekst: "Wyślij", dostepna: zespolDziala(d) && !!tekst, maly: false, wariant: "przycisk", powodBlokady: zespolDziala(d) ? "Wpisz treść wiadomości." : "Na tym serwerze nie działa zespół agentów w tle.", opis: "Wysyła wiadomość do agenta po potwierdzeniu; zakończony agent zostanie wznowiony.", dziala: () => otworzOknoAkcji(kontekstWiadomosciZlec(agent, tekst)) }),
      przyciskAkcji({ klucz: "zlecenia|zatrzymaj-agenta", tekst: "Zatrzymaj agenta", dostepna: zespolDziala(d) && (agent.stan === "pracuje" || agent.stan === "uruchamianie"), maly: false, wariant: "przycisk-niebezpieczny", powodBlokady: "Ten agent nie pracuje.", opis: "Zatrzymuje tego agenta (do 20 s).",
        dziala: () => otworzOknoAkcji(kontekstZlec("stop-order", { agent: agent.id }, { tytul: "Zatrzymać agenta " + agent.nr + "?", przycisk: "Zatrzymaj", tytulSukcesu: "Agent zatrzymany", tytulBledu: "Nie zatrzymano agenta",
          fakty: [["Agent", agent.nr + " · " + agent.typ], ["Koszt dotychczas", kwotaZlecen(agent.koszt_usd)]], coSieStanie: ["Agent dostaje sygnał zatrzymania (do 20 s). Częściowa praca zostaje w jego katalogu roboczym."],
          ryzyko: { poziom: "srednie", powod: "przerwana praca może być niepełna." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość." })) })));
}

/* ---------- widok: decyzje ---------- */
function trescDecyzji(d) {
  const sprawy = tablica(d.sprawy);
  const otwarte = sprawy.filter((s) => s.otwarta).length;
  return blok({ klucz: "zlecenia-decyzje", tytul: "Do rozstrzygnięcia", klasaTytulu: "k-tytul-karty", podtytul: "Sprawy z polecenia /nadzor-decyzje. Strona je pokazuje i powiadamia; rozstrzygnięcie wpisuje Danaco Official w oknie sesji.", akcja: plakietka(otwarte ? "uwaga" : "ok", otwarte ? ilosc(otwarte, "oczekuje", "oczekują", "oczekuje") : "Nic nie czeka", null) },
    !sprawy.length ? h("p", { klasa: "przyciszone" }, "Brak spraw do rozstrzygnięcia.") : h("div", { klasa: "zlecenia-decyzje", klucz: "decyzje|lista" }, sprawy.map((s) => h("div", { klasa: "zlecenia-decyzja", klucz: "sprawa|" + s.plik + "|" + s.id },
      h("div", null, h("b", null, s.tytul), " ", plakietka(s.otwarta ? "uwaga" : "neutralna", s.otwarta ? "Czeka" : s.stan, null)),
      s.tresc ? h("div", null, s.tresc) : null,
      h("div", { klasa: "zlecenia-male" }, [s.sesja ? "sesja " + String(s.sesja).slice(0, 8) : null, s.agent, s.rodzaj, s.utworzono ? String(s.utworzono) : null].filter(Boolean).join(" · ")),
      h("div", { klasa: "zlecenia-rzad" }, h("button", { type: "button", klasa: "przycisk przycisk-maly", opis: "Pokazuje, gdzie i jak rozstrzygnąć tę sprawę (w oknie sesji).", onclick: () => { stanZlecen.pokazSprawe = stanZlecen.pokazSprawe === s.plik + "|" + s.id ? null : s.plik + "|" + s.id; odswiezWidok(); } }, "Pokaż w sesji")),
      stanZlecen.pokazSprawe === s.plik + "|" + s.id ? komunikat("info", "W oknie sesji" + (s.sesja ? " " + String(s.sesja).slice(0, 8) : "") + " wpisz /nadzor-decyzje, a potem /nadzor-akceptuj albo /nadzor-odrzuc. Odpowiedź ze strony nie jest jeszcze możliwa.", null) : null))));
}

/* ---------- widok: nowe zlecenie ---------- */
function poleZlecenia(etykieta, id, wejscie, opis) {
  return h("div", { klasa: "pole", klucz: "pole|" + id }, h("label", { "for": id }, etykieta), wejscie, opis ? h("span", { klasa: "pole-podpowiedz" }, opis) : null);
}

function liczbaZlec(id, pole, min, max) {
  return h("input", { type: "number", id, min: String(min), max: String(max), step: "any", klucz: "nowe|" + pole, wartosc: stanZlecen.formularz[pole], oninput: (e) => { stanZlecen.formularz[pole] = e.target.value; odswiezWidok(); } });
}

function trescNowegoZlec(d) {
  const f = stanZlecen.formularz;
  const gotowe = f.cel.trim().length >= 3 && f.role.length > 0 && Number(f.budzet) > 0;
  return blok({ klucz: "zlecenia-nowe", tytul: "Nowe zlecenie", klasaTytulu: "k-tytul-karty", podtytul: "Strona zapisuje zlecenie w kolejce zleceń; podagenta uruchamia zespół agentów w sesji zlecającej, a budżet i tury pilnuje sam." },
    h("form", { klasa: "zlecenia-formularz", klucz: "nowe|formularz", onsubmit: (e) => e.preventDefault() },
      poleZlecenia("Cel", "zlecenia-cel", h("textarea", { id: "zlecenia-cel", rows: "3", maxlength: "2000", klucz: "nowe|cel", wartosc: f.cel, oninput: (e) => { f.cel = e.target.value; odswiezWidok(); } }), "Pełny zakres, zakazy i oczekiwany wynik (agent nie widzi rozmowy)."),
      h("div", { klasa: "zlecenia-siatka", klucz: "nowe|siatka" },
        poleZlecenia("Budżet (USD)", "zlecenia-budzet", liczbaZlec("zlecenia-budzet", "budzet", 0.1, 500)),
        poleZlecenia("Czas (min)", "zlecenia-minuty", liczbaZlec("zlecenia-minuty", "minuty", 5, 1440)),
        poleZlecenia("Tury (łącznie)", "zlecenia-tury", liczbaZlec("zlecenia-tury", "tury", 1, 1000), "Puste = domyślne."),
        poleZlecenia("Brak postępu (tury)", "zlecenia-brak-postepu", liczbaZlec("zlecenia-brak-postepu", "brakPostepu", 1, 50)),
        poleZlecenia("Wysiłek", "zlecenia-wysilek", h("select", { id: "zlecenia-wysilek", klucz: "nowe|wysilek", onchange: (e) => { f.wysilek = e.target.value; } }, WYSILKI_ZLEC.map(([w, etykieta]) => h("option", { value: w, selected: f.wysilek === w ? true : null }, etykieta))))),
      h("fieldset", { klasa: "pole-wyboru", klucz: "nowe|role" }, h("legend", null, "Role (do " + d.limit_agentow + ")"),
        TYPY_ZLEC.map(([id, etykieta]) => h("label", { klasa: "zlecenia-wybor", klucz: "rola|" + id }, h("input", { type: "checkbox", checked: f.role.includes(id) ? true : null, onchange: (e) => { f.role = e.target.checked ? f.role.concat(id) : f.role.filter((r) => r !== id); odswiezWidok(); } }), etykieta))),
      poleZlecenia("Zakres zapisu (jedna bezwzględna ścieżka w wierszu)", "zlecenia-zakres", h("textarea", { id: "zlecenia-zakres", rows: "3", klucz: "nowe|zakres", wartosc: f.zakres, oninput: (e) => { f.zakres = e.target.value; odswiezWidok(); } }), "Rozłączne zakresy zapisu agentów; puste = bez zakresu."),
      h("label", { klasa: "zlecenia-wybor", klucz: "nowe|osobna-kopia" }, h("input", { type: "checkbox", checked: f.osobnaKopia ? true : null, onchange: (e) => { f.osobnaKopia = e.target.checked; } }), "Praca w osobnej kopii roboczej repozytorium"),
      h("div", { klasa: "zlecenia-rzad", klucz: "nowe|przyciski" },
        przyciskAkcji({ klucz: "zlecenia|zapisz", tekst: "Zapisz zlecenie", dostepna: gotowe, maly: false, wariant: "przycisk", powodBlokady: "Wpisz cel (co najmniej 3 znaki), wybierz rolę i podaj budżet.", opis: "Zapisuje zlecenie w kolejce zleceń po potwierdzeniu.", dziala: () => otworzOknoAkcji(kontekstNowegoZlecenia(celNowegoZlecenia())) }),
        przyciskAkcji({ klucz: "zlecenia|wyczysc", tekst: "Wyczyść", dostepna: true, maly: false, wariant: "przycisk-obrys", opis: "Przywraca wartości domyślne formularza.", dziala: () => { stanZlecen.formularz = Object.assign({}, PUSTY_FORMULARZ_ZLECENIA); odswiezWidok(); } }))));
}

/* ---------- widok ---------- */
export function widokZlecen() {
  const naglowek = {
    tytul: "Centrum zleceń", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Zlecenia" }], kicker: "Narzędzia · Agenci", h1: "Centrum zleceń",
    lead: "Agenci w tle i zespoły: stan, koszt na żywo, wiadomości, zatrzymanie i sprawy czekające na Danaco Official.",
    akcjePasma: [h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "zlecenia|odswiez", etykieta: "Odśwież zlecenia", opis: "Pobiera stan agentów i zleceń od nowa. Niczego nie zmienia.", onclick: () => pobierzStanZlec(true) }, ikona("odswiez"))],
  };
  if (!polaczonyZlec()) return Object.assign(naglowek, { tresc: [komunikat("info", "Centrum zleceń jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!stanZlecen.dane) return Object.assign(naglowek, { tresc: [stanZlecen.blad ? bladPobierania(stanZlecen.blad, () => pobierzStanZlec(true), "zlecenia|blad") : ladowanie("Wczytuję zlecenia i agentów…", "zlecenia|ladowanie")] });
  const d = stanZlecen.dane;
  if (!d.dostepne) return Object.assign(naglowek, { tresc: [komunikat("info", d.powod || "Na tym serwerze nie ma stanu agentów w tle.", null)] });
  const s = d.statystyki;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Serwer", d.serwer], ["Agenci", s.agenci_pracujacy + " pracuje z " + tablica(d.agenci).length], ["Koszt dziś", kwotaZlecen(s.koszt_dzis_usd)], ["Zespół agentów", zespolDziala(d) ? "działa" : "brak na tym serwerze"], ["Odczyt", d.zmierzono ? czasZWiekiem(d.zmierzono) : null]], "Skrót"),
    tresc: [
      stanZlecen.blad ? komunikat("uwaga", stanZlecen.blad + " Pokazuję dane sprzed chwili.", null) : null,
      !zespolDziala(d) ? komunikat("info", "Na tym serwerze nie działa zespół agentów w tle: widok jest tylko do odczytu.", null) : null,
      statystykiZlec(d), kartyZlec(d),
      h("div", { klasa: "zlecenia-tresc", klucz: "zlec|tresc|" + stanZlecen.karta }, stanZlecen.karta === "agenci" ? trescAgentow(d) : (stanZlecen.karta === "decyzje" ? trescDecyzji(d) : (stanZlecen.karta === "nowe" ? trescNowegoZlec(d) : trescZlecen(d)))),
    ],
  });
}
