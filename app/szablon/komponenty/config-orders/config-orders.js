import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresZlecen, zmienParametryAdresu } from "../../wspolne/trasy.js";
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
import { LABELS, TEAM_LABELS } from "../../wspolne/labels.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";

/* ---------- Centrum zleceń: widok i sterowanie kolejką zespołu z części A (agenci w tle, zlecenia, sprawy). Panel nie ma własnego stanu zlecenia. ---------- */
/* Moduły strony są sklejane w jeden skrypt, więc nazwy najwyższego poziomu muszą być unikalne w całej stronie (stąd przyrostki „Zlec”). */
const OKRES_ODSWIEZANIA_ZLEC_MS = 5000;
const KARTY_ZLEC = [["zlecenia", "Zlecenia"], ["agenci", "Agenci"], ["decyzje", "Decyzje"], ["nowe", "Nowe zlecenie"]];
const TYPY_ZLEC = [["ogolny", "Ogólny"], ["rozpoznanie", "Rozpoznanie"], ["wykonawca", "Wykonawca"], ["planowanie", "Planowanie"], ["weryfikator", "Weryfikator"]];
const POZIOMY_ZLECEN = { pracuje: "ok", wstrzymane: "info", czeka: "uwaga", zakonczone: "neutralna", blad: "krytyczne", zatrzymane: "neutralna", nieznany: "neutralna" };
const POZIOMY_AGENTOW = { uruchamianie: "ok", pracuje: "ok", wstrzymany: "info", gotowy: "uwaga", zakonczony: "neutralna", blad: "krytyczne", zatrzymany: "neutralna" };
const PUSTY_FORMULARZ_ZLEC = { cel: "", role: ["wykonawca"], effort: "medium", budzet: "15", minuty: "120", tury: "", brakPostepu: "5", zakres: "", worktree: true };
const stanZlec = { dane: null, blad: null, trwa: false, pobrano: 0, karta: "zlecenia", wybrane: null, agent: null, tekst: "", slad: { agent: null, zdarzenia: [], przesuniecie: 0, blad: null, trwa: false }, formularz: Object.assign({}, PUSTY_FORMULARZ_ZLEC), pokazSprawe: null, polecenia: null, czasomierz: null };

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

function usdZlec(wartosc) {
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
  const lista = tablica(stanZlec.dane && stanZlec.dane.zlecenia);
  return lista.find((z) => z.id === stanZlec.wybrane) || lista[0] || null;
}

function agentPoIdZlec(id) {
  return tablica(stanZlec.dane && stanZlec.dane.agenci).find((a) => a.id === id) || null;
}

/* ---------- pobieranie ---------- */
async function pobierzStanZlec(wymus) {
  if (stanZlec.trwa || (!wymus && stanZlec.pobrano) || !polaczonyZlec()) return;
  stanZlec.trwa = true;
  const r = await zadanieJson(app.adres, "/api/orders/list", { limit: 30000 });
  stanZlec.trwa = false;
  stanZlec.pobrano = Date.now();
  if (r.siec && r.dane && r.dane.ok === true) {
    Object.assign(stanZlec, { dane: r.dane, blad: null });
    const wybrany = zespolWybranyZlec();
    if (wybrany && stanZlec.wybrane !== wybrany.id) stanZlec.wybrane = wybrany.id;
    odswiezSladZlec(wybrany);
  } else {
    stanZlec.blad = opisBleduZlec(r);
  }
  odswiezWidok();
  planujOdswiezenieZlec();
}

function planujOdswiezenieZlec() {
  clearTimeout(stanZlec.czasomierz);
  stanZlec.czasomierz = setTimeout(() => { if (naTrasieZlec() && polaczonyZlec()) pobierzStanZlec(true); }, OKRES_ODSWIEZANIA_ZLEC_MS);
}

/* Przebieg pierwszego pracującego agenta wybranego zespołu (albo agenta wskazanego w karcie Agenci); odczyt przyrostowy po przesunięciu w pliku. */
function odswiezSladZlec(zespol) {
  const id = stanZlec.agent || (zespol && (tablica(zespol.agenci).find((a) => { const x = agentPoIdZlec(a); return x && (x.stan === "pracuje" || x.stan === "uruchamianie"); }) || tablica(zespol.agenci)[0]));
  if (!id) return;
  pobierzSladZlec(id);
}

async function pobierzSladZlec(id) {
  const agent = agentPoIdZlec(id);
  if (!agent || stanZlec.slad.trwa) return;
  const nowy = stanZlec.slad.agent !== id;
  if (nowy) stanZlec.slad = { agent: id, zdarzenia: [], przesuniecie: 0, blad: null, trwa: false };
  stanZlec.slad.trwa = true;
  const r = await zadanieJson(app.adres, "/api/orders/trace?id=" + encodeURIComponent(agent.konto + ":" + agent.sesja) + "&nr=" + agent.nr + (nowy || !stanZlec.slad.przesuniecie ? "" : "&since=" + stanZlec.slad.przesuniecie), { limit: 15000 });
  stanZlec.slad.trwa = false;
  if (stanZlec.slad.agent !== id) return;
  if (r.siec && r.dane && r.dane.ok === true) {
    stanZlec.slad.zdarzenia = stanZlec.slad.zdarzenia.concat(tablica(r.dane.zdarzenia)).slice(-200);
    Object.assign(stanZlec.slad, { przesuniecie: r.dane.przesuniecie, blad: null });
  } else {
    stanZlec.slad.blad = opisBleduZlec(r);
  }
  odswiezWidok();
}

export function pobierzZlecenia(t) {
  if (!t || t.widok !== "zlecenia" || !polaczonyZlec()) return;
  pobierzStanZlec(Date.now() - stanZlec.pobrano > 20000);
}

/* ---------- okna potwierdzenia ---------- */
function poSukcesieZlec(odp) {
  const polecenia = odp && odp.szczegoly && odp.szczegoly.polecenia;
  stanZlec.polecenia = Array.isArray(polecenia) ? polecenia : null;
  if (odp && odp.szczegoly && odp.szczegoly.kolejka) {
    Object.assign(stanZlec, { formularz: Object.assign({}, PUSTY_FORMULARZ_ZLEC), karta: "zlecenia" });
    zmienParametryAdresu({ karta: null });
  }
  pobierzStanZlec(true);
}

function kontekstZlec(akcja, cel, opisy) {
  return Object.assign({ serwer: stanZlec.dane.serwer, akcja, cel, kicker: "Centrum zleceń", ostrzezenia: [], poSukcesie: poSukcesieZlec }, opisy);
}

function kontekstRuchuZlec(akcja, zespol, opisy) {
  const pracujacy = tablica(zespol.agenci).map(agentPoIdZlec).filter((a) => a && (a.stan === "pracuje" || a.stan === "uruchamianie"));
  return kontekstZlec(akcja, { id: zespol.id }, Object.assign({
    fakty: [["Zlecenie", zespol.tytul], ["Pracujących agentów", pracujacy.map((a) => a.nr + " " + a.typ).join(", ") || "brak"], ["Koszt dotychczas", usdZlec(zespol.koszt_usd)]],
  }, opisy));
}

function kontekstWstrzymaniaZlec(zespol) {
  return kontekstRuchuZlec("pause-order", zespol, {
    tytul: "Wstrzymać pracę?", przycisk: "Wstrzymaj", tytulSukcesu: "Praca wstrzymana", tytulBledu: "Nie wstrzymano pracy",
    coSieStanie: ["Kolejka zespołu zawiesza agentów tego zlecenia. Gdy nie ma jeszcze wstrzymywania (faza A), akcja zgłosi błąd i niczego nie zmieni."],
    ryzyko: { poziom: "niskie", powod: "agenci czekają na wznowienie, praca nie jest tracona." }, cofniecie: "Przycisk „Wznów” przywraca pracę.",
  });
}

function kontekstWznowieniaZlec(zespol) {
  return kontekstRuchuZlec("resume-order", zespol, {
    tytul: "Wznowić pracę?", przycisk: "Wznów", tytulSukcesu: "Praca wznowiona", tytulBledu: "Nie wznowiono pracy",
    coSieStanie: ["Kolejka zespołu przywraca pracę wstrzymanych agentów tego zlecenia."], ryzyko: { poziom: "niskie", powod: "wznowienie przywraca pracę, która została wstrzymana." }, cofniecie: "Wstrzymanie ponownie zatrzymuje pracę.",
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
    coSieStanie: ["Agenci zostaną zatrzymani, a panel pokaże polecenie przejęcia sesji. Panel nie uruchamia go sam: wklej je w terminalu."],
    ryzyko: { poziom: "srednie", powod: "przejęcie przerywa pracę agentów, by człowiek mógł ją kontynuować." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość.",
  });
}

function kontekstWiadomosciZlec(agent, tekst) {
  return kontekstZlec("message-agent", { agent: agent.id, text: tekst }, {
    tytul: "Wysłać wiadomość do agenta?", przycisk: "Wyślij", tytulSukcesu: "Wiadomość wysłana", tytulBledu: "Nie wysłano wiadomości",
    fakty: [["Agent", agent.nr + " · " + agent.typ + " · " + agent.stan_nazwa], ["Treść", tekst.length > 300 ? tekst.slice(0, 300) + "…" : tekst]],
    coSieStanie: ["Agent odbierze wiadomość przy najbliższym kroku; zakończony agent zostanie wznowiony (koszt rośnie)."],
    ryzyko: { poziom: "niskie", powod: "wiadomość zmienia kierunek pracy agenta, ale niczego nie usuwa." }, cofniecie: "Wysłanej wiadomości nie da się cofnąć; kolejna wiadomość albo zatrzymanie koryguje kierunek.",
    poSukcesie: () => { stanZlec.tekst = ""; pobierzStanZlec(true); },
  });
}

function kontekstStopWszystkoZlec() {
  const pracujacy = tablica(stanZlec.dane.agenci).filter((a) => a.stan === "pracuje" || a.stan === "uruchamianie");
  return kontekstZlec("stop-all-agents", {}, {
    tytul: "Zatrzymać wszystkich agentów?", przycisk: "Zatrzymaj wszystko", tytulSukcesu: "Agenci zatrzymani", tytulBledu: "Nie zatrzymano agentów",
    fakty: [["Agenci", pracujacy.map((a) => a.nr + " " + a.typ).join(", ") || "brak"], ["Koszt dotychczas", usdZlec(pracujacy.reduce((s, a) => s + a.koszt_usd, 0))], ["Czas zatrzymania", "do 20 s"]],
    ostrzezenia: ["To wyłącznik awaryjny: wynik pracy w toku może być niepełny."],
    coSieStanie: ["Wszyscy pracujący agenci na wszystkich kontach dostają sygnał zatrzymania równocześnie. Częściowa praca zostaje w ich katalogach roboczych."],
    ryzyko: { poziom: "wysokie", powod: "przerywa pracę wszystkich zespołów jednocześnie." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość albo nowe zlecenie.",
  });
}

function celNowegoZlecenia() {
  const f = stanZlec.formularz;
  const cel = { goal: f.cel.trim(), roles: f.role.slice(), budget_usd: Number(f.budzet), effort: f.effort, worktree: !!f.worktree };
  for (const [pole, klucz] of [["max_minutes", "minuty"], ["max_turns", "tury"], ["no_progress_turns", "brakPostepu"]]) if (String(f[klucz]).trim() !== "") cel[pole] = Number(f[klucz]);
  const zakres = f.zakres.split("\n").map((s) => s.trim()).filter(Boolean);
  if (zakres.length) cel.write_scope = zakres;
  return cel;
}

function kontekstNowegoZlecenia(cel) {
  return kontekstZlec("run-order", cel, {
    tytul: "Zapisać zlecenie w kolejce zespołu?", przycisk: "Zapisz zlecenie", tytulSukcesu: "Zlecenie zapisane", tytulBledu: "Nie zapisano zlecenia",
    fakty: [["Cel", cel.goal.length > 160 ? cel.goal.slice(0, 160) + "…" : cel.goal], ["Role", cel.roles.join(", ")], ["Budżet", usdZlec(cel.budget_usd)], ["Zakres zapisu", tablica(cel.write_scope).join(", ") || "bez zakresu"]],
    coSieStanie: ["Panel nie uruchamia podagenta sam: uruchomienie wymaga sesji zlecającej. Zlecenie trafia do kolejki zespołu, która podejmie je w sesji i sprawdza budżet oraz liczbę tur."],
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
  const pozycje = [["Aktywne", s.aktywne], ["Wstrzymane", s.wstrzymane], ["Czeka na decyzję", s.czeka_na_decyzje], ["Agenci pracujący", s.agenci_pracujacy], ["Koszt dziś", usdZlec(s.koszt_dzis_usd)]];
  return h("div", { klasa: "config-orders-statystyki", klucz: "zlec|statystyki", etykieta: "Statystyki zleceń" }, pozycje.map(([nazwa, wartosc]) => h("div", { klasa: "config-orders-stat", klucz: "stat|" + nazwa }, h("span", null, nazwa), h("b", null, String(wartosc)))));
}

/* Karty centrum zleceń rysuje szkielet strony; bieżąca karta jest w adresie (`?karta=agenci`), więc „wstecz” przeglądarki i link działają. Karta „nowe” (formularz) nie ma zakładki:
   wchodzi się do niej akcją główną „Nowe zlecenie”. */
function kartyZlec(d) {
  const liczniki = { zlecenia: tablica(d.zlecenia).length, agenci: tablica(d.agenci).length, decyzje: tablica(d.sprawy).filter((s) => s.otwarta).length };
  return {
    label: "Karty centrum zleceń", active: stanZlec.karta,
    items: KARTY_ZLEC.filter(([id]) => id !== "nowe").map(([id, etykieta]) => ({ id, label: etykieta, address: adresZlecen(id), count: liczniki[id] })),
  };
}

/* Akcje szkieletu: główna „Nowe zlecenie”, a wyłącznik awaryjny („Zatrzymaj wszystko”) tylko w menu „Więcej”, czerwony i przez okno potwierdzenia. */
function akcjeZlec(d) {
  return {
    main: stanZlec.karta === "nowe" ? null : { id: "new-order", label: "Nowe zlecenie", href: adresZlecen("nowe"), opis: "Otwiera formularz nowego zlecenia dla zespołu agentów." },
    more: [{ id: "stop-all", label: "Zatrzymaj wszystko", danger: true, disabled: !(d.silnik && d.statystyki.agenci_pracujacy > 0), reason: d.silnik ? "Żaden agent nie pracuje." : "Na tym serwerze nie ma kolejki agentów w tle.",
      hint: "Wyłącznik awaryjny: zatrzymuje wszystkich pracujących agentów.", opis: "Zatrzymuje wszystkich pracujących agentów (do 20 s). Częściowa praca zostaje w ich katalogach.", onclick: () => otworzOknoAkcji(kontekstStopWszystkoZlec()) }],
  };
}

/* ---------- widok: zlecenia ---------- */
function tabelaZlecen(d) {
  const lista = tablica(d.zlecenia);
  const wybrany = zespolWybranyZlec();
  if (!lista.length) return h("p", { klasa: "przyciszone", klucz: "zlec|brak" }, "Brak zleceń ani agentów w tle na tym serwerze.");
  return h("table", { klasa: "tabela", klucz: "zlec|tabela", "aria-label": "Zlecenia zespołów; zaznacz wiersz, by zobaczyć szczegóły" },
    h("thead", null, h("tr", null, ["Zlecenie", "Stan", "Agenci", "Postęp", "Koszt / budżet"].map((n, i) => h("th", { scope: "col", klucz: "zlec|th|" + i, klasa: i === 4 ? "tabela-liczba" : null }, n)))),
    h("tbody", null, lista.map((z) => h("tr", { klasa: "config-orders-wiersz", klucz: "zlec|" + z.id, "aria-selected": wybrany && wybrany.id === z.id ? "true" : "false", tabindex: "0",
      onclick: () => { stanZlec.wybrane = z.id; stanZlec.agent = null; odswiezSladZlec(z); odswiezWidok(); },
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); stanZlec.wybrane = z.id; stanZlec.agent = null; odswiezSladZlec(z); odswiezWidok(); } } },
    h("td", null, h("div", { klasa: "config-orders-nazwa" }, z.tytul), h("div", { klasa: "config-orders-male" }, (z.zrodlo === "work-orders" ? "eksport zespołu" : "agenci sesji") + " · " + z.konto + " · " + String(z.sesja).slice(0, 8))),
    h("td", null, plakietkaZespoluZlec(z)),
    h("td", null, z.pracujacych + " / " + tablica(z.agenci).length),
    h("td", null, z.budzet_usd ? miernik({ wartosc: z.koszt_usd / z.budzet_usd * 100, maks: 100, poziom: poziomBudzetuZlec(z.koszt_usd, z.budzet_usd), etykieta: "Zużycie budżetu zlecenia", progi: [80] }) : h("span", { klasa: "przyciszone" }, "bez budżetu")),
    h("td", { klasa: "tabela-liczba" }, usdZlec(z.koszt_usd) + (z.budzet_usd ? " / " + usdZlec(z.budzet_usd) : ""))))));
}

function wierszWarunkuZlec(nazwa, wartosc, maks, tekst, poziom) {
  return h("li", { klucz: "warunek|" + nazwa }, h("span", null, nazwa), miernik({ wartosc: maks > 0 ? wartosc / maks * 100 : 0, maks: 100, poziom: poziom || "neutralne", etykieta: nazwa, progi: [80] }), h("span", { klasa: "config-orders-mono" }, tekst));
}

function szczegolyZespoluZlec(z, d) {
  const agenci = tablica(z.agenci).map(agentPoIdZlec).filter(Boolean);
  const pracuje = agenci.some((a) => a.stan === "pracuje" || a.stan === "uruchamianie");
  const wstrzymane = agenci.some((a) => a.stan === "wstrzymany");
  const dost = !!d.silnik;
  const powod = d.silnik ? "Nikt w tym zleceniu nie pracuje." : "Na tym serwerze nie ma kolejki agentów w tle.";
  const maxTur = agenci.reduce((s, a) => s + (a.max_tur || 0), 0);
  const warunki = [
    z.budzet_usd ? wierszWarunkuZlec("Budżet", z.koszt_usd, z.budzet_usd, usdZlec(z.koszt_usd) + " / " + usdZlec(z.budzet_usd), poziomBudzetuZlec(z.koszt_usd, z.budzet_usd)) : null,
    z.limit_minut && Number.isFinite(z.czas_s) ? wierszWarunkuZlec("Czas", z.czas_s / 60, z.limit_minut, Math.floor(z.czas_s / 60) + " / " + z.limit_minut + " min", "neutralne") : null,
    maxTur ? wierszWarunkuZlec("Tury", z.tury, maxTur, z.tury + " / " + maxTur, "neutralne") : null,
    z.warunki && z.warunki.brak_postepu_tur ? h("li", { klucz: "warunek|brak-postepu" }, h("span", null, "Brak postępu"), h("span"), h("span", { klasa: "config-orders-mono" }, "po " + z.warunki.brak_postepu_tur + " turach")) : null,
  ].filter(Boolean);
  return blok({ klucz: "config-orders-szczegoly", tytul: z.tytul, klasaTytulu: "k-tytul-karty", podtytul: "Zespół " + String(z.sesja).slice(0, 8) + " · " + z.konto + " · trwa " + trwanieZlec(z.czas_s) + (z.zlecajacy ? " · zlecił " + z.zlecajacy : ""), akcja: plakietkaZespoluZlec(z) },
    h("div", { klasa: "config-orders-rzad", klucz: "szczegoly|przyciski" },
      przyciskAkcji({ klucz: "config-orders|wstrzymaj", tekst: "Wstrzymaj", dostepna: dost && pracuje, wariant: "przycisk-obrys", powodBlokady: powod, opis: "Wstrzymuje agentów tego zlecenia (wymaga funkcji wstrzymania w silniku zespołu).", dziala: () => otworzOknoAkcji(kontekstWstrzymaniaZlec(z)) }),
      przyciskAkcji({ klucz: "config-orders|wznow", tekst: "Wznów", dostepna: dost && wstrzymane, wariant: "przycisk-obrys", powodBlokady: dost ? "Nikt w tym zleceniu nie jest wstrzymany." : powod, opis: "Wznawia wstrzymanych agentów tego zlecenia.", dziala: () => otworzOknoAkcji(kontekstWznowieniaZlec(z)) }),
      przyciskAkcji({ klucz: "config-orders|przejmij", tekst: "Przejmij", dostepna: dost, wariant: "przycisk-obrys", powodBlokady: powod, opis: "Zatrzymuje agentów i pokazuje polecenie przejęcia sesji do wklejenia w terminalu.", dziala: () => otworzOknoAkcji(kontekstPrzejeciaZlec(z)) }),
      przyciskAkcji({ klucz: "config-orders|zatrzymaj", tekst: "Zatrzymaj", dostepna: dost && pracuje, wariant: "przycisk-niebezpieczny", powodBlokady: powod, opis: "Zatrzymuje agentów tego zlecenia (do 20 s). Częściowa praca zostaje w katalogu roboczym.", dziala: () => otworzOknoAkcji(kontekstZatrzymaniaZlec(z)) })),
    stanZlec.polecenia ? komunikat("info", "Polecenie przejęcia (wklej w terminalu, panel go nie uruchamia): " + stanZlec.polecenia.join("  ·  "), null) : null,
    warunki.length ? [h("h3", { klasa: "k-etykieta", klucz: "szczegoly|warunki-tytul" }, "Warunki stopu"), h("ul", { klasa: "config-orders-warunki", klucz: "szczegoly|warunki" }, warunki)] : null);
}

function tabelaRoliZlec(z) {
  const role = tablica(z.role);
  return blok({ klucz: "config-orders-role", tytul: "Role zespołu", klasaTytulu: "k-tytul-karty", podtytul: ilosc(role.length, "agent", "agentów", "agentów") + " z " + stanZlec.dane.limit_agentow + " dozwolonych na sesję." },
    !role.length ? h("p", { klasa: "przyciszone" }, "Zespół nie ma jeszcze agentów.") : h("table", { klasa: "tabela", klucz: "role|tabela" },
      h("thead", null, h("tr", null, ["Rola", "Typ", "Model", "Stan", "Tury", "Koszt", "Ostatni krok", ""].map((n, i) => h("th", { scope: "col", klucz: "role|th|" + i, klasa: i === 4 || i === 5 ? "tabela-liczba" : null }, n)))),
      h("tbody", null, role.map((r, i) => {
        const a = r.agent ? agentPoIdZlec(r.agent) : null;
        return h("tr", { klucz: "role|" + (r.agent || i) },
          h("td", { klasa: "config-orders-nazwa" }, r.rola || (a && a.typ) || "—"), h("td", null, r.typ || (a && a.typ) || "—"), h("td", { klasa: "config-orders-mono" }, a ? a.model.replace("claude-", "") : "—"),
          h("td", null, a ? plakietkaAgentaZlec(a) : (r.stan || "—")), h("td", { klasa: "tabela-liczba" }, a ? String(a.tur) : "—"), h("td", { klasa: "tabela-liczba" }, a ? usdZlec(a.koszt_usd) : "—"),
          h("td", { klasa: "config-orders-male" }, a ? (a.ostatni_krok || a.blad || "—") : "—"),
          h("td", null, a ? h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Pokazuje przebieg tego agenta poniżej.", onclick: () => { stanZlec.agent = a.id; odswiezSladZlec(z); odswiezWidok(); } }, "Przebieg") : null));
      }))));
}

function blokPrzebieguZlec() {
  const sl = stanZlec.slad;
  const agent = sl.agent ? agentPoIdZlec(sl.agent) : null;
  return blok({ klucz: "config-orders-przebieg", tytul: "Przebieg", klasaTytulu: "k-tytul-karty", podtytul: agent ? "Agent " + agent.nr + " · " + agent.typ + " · ostatnie " + sl.zdarzenia.length + " zdarzeń, sekrety zredagowane." : "Wybierz zlecenie z agentem." },
    sl.blad ? komunikat("uwaga", sl.blad, null) : null,
    sl.zdarzenia.length ? h("pre", { klasa: "config-orders-przebieg", tabindex: "0", "aria-label": "Ostatnie zdarzenia agenta", klucz: "przebieg|pre" }, sl.zdarzenia.map((z) => z.rodzaj.padEnd(10) + " " + z.tekst).join("\n"))
      : h("p", { klasa: "przyciszone", klucz: "przebieg|brak" }, agent ? "Agent nie zapisał jeszcze zdarzeń." : "Brak wybranego agenta."));
}

function trescZlecen(d) {
  const z = zespolWybranyZlec();
  return [
    h("div", { klasa: "config-orders-uklad", klucz: "zlec|uklad" },
      blok({ klucz: "config-orders-lista", tytul: "Zlecenia", klasaTytulu: "k-tytul-karty", podtytul: "Odświeżane co 5 s · stan z agent.json i eksportu zespołu", akcja: plakietka("info", LABELS.current.toLowerCase(), null) }, tabelaZlecen(d), kolejkaZlec(d)),
      z ? szczegolyZespoluZlec(z, d) : null),
    z ? tabelaRoliZlec(z) : null,
    z ? blokPrzebieguZlec() : null,
  ];
}

function kolejkaZlec(d) {
  const kolejka = tablica(d.kolejka);
  if (!kolejka.length) return null;
  return h("div", { klucz: "zlec|kolejka" }, h("h3", { klasa: "k-etykieta" }, TEAM_LABELS.inQueue), h("ul", { klasa: "config-orders-warunki" }, kolejka.map((k) => h("li", { klucz: "kolejka|" + k.id }, h("span", null, k.cel), plakietka("info", "Czeka na silnik", null)))));
}

/* ---------- widok: agenci ---------- */
function trescAgentow(d) {
  const agenci = tablica(d.agenci);
  const wybrany = stanZlec.agent ? agentPoIdZlec(stanZlec.agent) : null;
  return [
    blok({ klucz: "config-orders-agenci", tytul: "Agenci", klasaTytulu: "k-tytul-karty", podtytul: "agent.json · 3 konta · " + ilosc(agenci.length, "agent", "agentów", "agentów") },
      !agenci.length ? h("p", { klasa: "przyciszone" }, "Brak agentów w tle.") : h("table", { klasa: "tabela", klucz: "agenci|tabela" },
        h("thead", null, h("tr", null, ["Nr", "Typ", "Sesja", "Konto", "Konto modelu", "Stan", "Koszt", ""].map((n, i) => h("th", { scope: "col", klucz: "agenci|th|" + i, klasa: i === 6 ? "tabela-liczba" : null }, n)))),
        h("tbody", null, agenci.slice(0, 80).map((a) => h("tr", { klucz: "agent|" + a.id, "aria-selected": wybrany && wybrany.id === a.id ? "true" : "false" },
          h("td", null, "#" + a.nr), h("td", null, a.typ), h("td", { klasa: "config-orders-mono" }, String(a.sesja).slice(0, 8)), h("td", null, a.konto), h("td", null, a.konto_modelu || "—"),
          h("td", null, plakietkaAgentaZlec(a)), h("td", { klasa: "tabela-liczba" }, usdZlec(a.koszt_usd)),
          h("td", null, h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Wybiera agenta do wiadomości i podglądu przebiegu.", onclick: () => { stanZlec.agent = a.id; pobierzSladZlec(a.id); odswiezWidok(); } }, "Wybierz"))))))),
    wybrany ? formularzWiadomosciZlec(wybrany, d) : null,
    wybrany ? blokPrzebieguZlec() : null,
  ];
}

function formularzWiadomosciZlec(agent, d) {
  const tekst = stanZlec.tekst.trim();
  return blok({ klucz: "config-orders-wiadomosc", tytul: "Wiadomość do agenta " + agent.nr + " (" + agent.typ + ")", klasaTytulu: "k-tytul-karty", podtytul: agent.opis || null, akcja: plakietkaAgentaZlec(agent) },
    h("label", { klasa: "k-etykieta", "for": "config-orders-tekst", klucz: "wiadomosc|etykieta" }, "Treść wiadomości"),
    h("textarea", { id: "config-orders-tekst", klasa: "config-orders-pole-tekstu", rows: "4", maxlength: "4000", klucz: "wiadomosc|tekst", wartosc: stanZlec.tekst, oninput: (e) => { stanZlec.tekst = e.target.value; } }),
    h("div", { klasa: "config-orders-rzad", klucz: "wiadomosc|przyciski" },
      przyciskAkcji({ klucz: "config-orders|wyslij", tekst: "Wyślij", dostepna: !!d.silnik && !!tekst, maly: false, wariant: "przycisk", powodBlokady: d.silnik ? "Wpisz treść wiadomości." : "Na tym serwerze nie ma kolejki agentów w tle.", opis: "Wysyła wiadomość do agenta po potwierdzeniu; zakończony agent zostanie wznowiony.", dziala: () => otworzOknoAkcji(kontekstWiadomosciZlec(agent, tekst)) }),
      przyciskAkcji({ klucz: "config-orders|zatrzymaj-agenta", tekst: "Zatrzymaj agenta", dostepna: !!d.silnik && (agent.stan === "pracuje" || agent.stan === "uruchamianie"), maly: false, wariant: "przycisk-niebezpieczny", powodBlokady: "Ten agent nie pracuje.", opis: "Zatrzymuje tego agenta (do 20 s).",
        dziala: () => otworzOknoAkcji(kontekstZlec("stop-order", { agent: agent.id }, { tytul: "Zatrzymać agenta " + agent.nr + "?", przycisk: "Zatrzymaj", tytulSukcesu: "Agent zatrzymany", tytulBledu: "Nie zatrzymano agenta",
          fakty: [["Agent", agent.nr + " · " + agent.typ], ["Koszt dotychczas", usdZlec(agent.koszt_usd)]], coSieStanie: ["Agent dostaje sygnał zatrzymania (do 20 s). Częściowa praca zostaje w jego katalogu roboczym."],
          ryzyko: { poziom: "srednie", powod: "przerwana praca może być niepełna." }, cofniecie: "Zatrzymanego agenta wznawia wiadomość." })) })));
}

/* ---------- widok: decyzje ---------- */
function trescDecyzji(d) {
  const sprawy = tablica(d.sprawy);
  const otwarte = sprawy.filter((s) => s.otwarta).length;
  return blok({ klucz: "config-orders-decyzje", tytul: "Do rozstrzygnięcia", klasaTytulu: "k-tytul-karty", podtytul: "Sprawy z /nadzor-decyzje. Wersja 1: panel je pokazuje i powiadamia; rozstrzygnięcie wpisuje Danaco Official w oknie sesji.", akcja: plakietka(otwarte ? "uwaga" : "ok", otwarte ? ilosc(otwarte, "oczekuje", "oczekują", "oczekuje") : "Nic nie czeka", null) },
    !sprawy.length ? h("p", { klasa: "przyciszone" }, "Brak spraw do rozstrzygnięcia.") : h("div", { klasa: "config-orders-decyzje", klucz: "decyzje|lista" }, sprawy.map((s) => h("div", { klasa: "config-orders-decyzja", klucz: "sprawa|" + s.plik + "|" + s.id },
      h("div", null, h("b", null, s.tytul), " ", plakietka(s.otwarta ? "uwaga" : "neutralna", s.otwarta ? "Czeka" : s.stan, null)),
      s.tresc ? h("div", null, s.tresc) : null,
      h("div", { klasa: "config-orders-male" }, [s.sesja ? "sesja " + String(s.sesja).slice(0, 8) : null, s.agent, s.rodzaj, s.utworzono ? String(s.utworzono) : null].filter(Boolean).join(" · ")),
      h("div", { klasa: "config-orders-rzad" }, h("button", { type: "button", klasa: "przycisk przycisk-maly", opis: "Pokazuje, gdzie i jak rozstrzygnąć tę sprawę (w oknie sesji).", onclick: () => { stanZlec.pokazSprawe = stanZlec.pokazSprawe === s.plik + "|" + s.id ? null : s.plik + "|" + s.id; odswiezWidok(); } }, "Pokaż w sesji")),
      stanZlec.pokazSprawe === s.plik + "|" + s.id ? komunikat("info", "W oknie sesji" + (s.sesja ? " " + String(s.sesja).slice(0, 8) : "") + " wpisz /nadzor-decyzje, a potem /nadzor-akceptuj albo /nadzor-odrzuc. Odpowiedź z panelu będzie w wersji 2.", null) : null))));
}

/* ---------- widok: nowe zlecenie ---------- */
function poleZlec(etykieta, id, wejscie, opis) {
  return h("div", { klasa: "pole", klucz: "pole|" + id }, h("label", { "for": id }, etykieta), wejscie, opis ? h("span", { klasa: "pole-podpowiedz" }, opis) : null);
}

function liczbaZlec(id, pole, min, max) {
  return h("input", { type: "number", id, min: String(min), max: String(max), step: "any", klucz: "nowe|" + pole, wartosc: stanZlec.formularz[pole], oninput: (e) => { stanZlec.formularz[pole] = e.target.value; } });
}

function trescNowegoZlec(d) {
  const f = stanZlec.formularz;
  const gotowe = f.cel.trim().length >= 3 && f.role.length > 0 && Number(f.budzet) > 0;
  return blok({ klucz: "config-orders-nowe", tytul: "Nowe zlecenie", klasaTytulu: "k-tytul-karty", podtytul: "Panel zapisuje zlecenie w kolejce zespołu; podagenta uruchamia zespół w sesji zlecającej, a budżet i tury egzekwuje sam." },
    h("form", { klasa: "config-orders-formularz", klucz: "nowe|formularz", onsubmit: (e) => e.preventDefault() },
      poleZlec("Cel", "config-orders-cel", h("textarea", { id: "config-orders-cel", rows: "3", maxlength: "2000", klucz: "nowe|cel", wartosc: f.cel, oninput: (e) => { f.cel = e.target.value; } }), "Pełny zakres, zakazy i oczekiwany wynik (agent nie widzi rozmowy)."),
      h("div", { klasa: "config-orders-siatka", klucz: "nowe|siatka" },
        poleZlec("Budżet (USD)", "config-orders-budzet", liczbaZlec("config-orders-budzet", "budzet", 0.1, 500)),
        poleZlec("Czas (min)", "config-orders-minuty", liczbaZlec("config-orders-minuty", "minuty", 5, 1440)),
        poleZlec("Tury (łącznie)", "config-orders-tury", liczbaZlec("config-orders-tury", "tury", 1, 1000), "Puste = domyślne."),
        poleZlec("Brak postępu (tury)", "config-orders-brak-postepu", liczbaZlec("config-orders-brak-postepu", "brakPostepu", 1, 50)),
        poleZlec("Effort", "config-orders-effort", h("select", { id: "config-orders-effort", klucz: "nowe|effort", onchange: (e) => { f.effort = e.target.value; } }, ["low", "medium", "high"].map((w) => h("option", { value: w, selected: f.effort === w ? true : null }, w))))),
      h("fieldset", { klasa: "pole-wyboru", klucz: "nowe|role" }, h("legend", null, "Role (do " + d.limit_agentow + ")"),
        TYPY_ZLEC.map(([id, etykieta]) => h("label", { klasa: "config-orders-wybor", klucz: "rola|" + id }, h("input", { type: "checkbox", checked: f.role.includes(id) ? true : null, onchange: (e) => { f.role = e.target.checked ? f.role.concat(id) : f.role.filter((r) => r !== id); odswiezWidok(); } }), etykieta))),
      poleZlec("Zakres zapisu (jedna bezwzględna ścieżka w wierszu)", "config-orders-zakres", h("textarea", { id: "config-orders-zakres", rows: "3", klucz: "nowe|zakres", wartosc: f.zakres, oninput: (e) => { f.zakres = e.target.value; } }), "Rozłączne zakresy zapisu agentów; puste = bez zakresu."),
      h("label", { klasa: "config-orders-wybor", klucz: "nowe|worktree" }, h("input", { type: "checkbox", checked: f.worktree ? true : null, onchange: (e) => { f.worktree = e.target.checked; } }), "Praca w osobnym worktree"),
      h("div", { klasa: "config-orders-rzad", klucz: "nowe|przyciski" },
        przyciskAkcji({ klucz: "config-orders|zapisz", tekst: "Zapisz zlecenie", dostepna: gotowe, maly: false, wariant: "przycisk", powodBlokady: "Wpisz cel (co najmniej 3 znaki), wybierz rolę i podaj budżet.", opis: "Zapisuje zlecenie w kolejce silnika zespołu po potwierdzeniu.", dziala: () => otworzOknoAkcji(kontekstNowegoZlecenia(celNowegoZlecenia())) }),
        przyciskAkcji({ klucz: "config-orders|wyczysc", tekst: "Wyczyść", dostepna: true, maly: false, wariant: "przycisk-obrys", opis: "Przywraca wartości domyślne formularza.", dziala: () => { stanZlec.formularz = Object.assign({}, PUSTY_FORMULARZ_ZLEC); odswiezWidok(); } }))));
}

/* ---------- widok ---------- */
export function widokZlecen(t) {
  // Bieżąca karta pochodzi z adresu (`?karta=`); nieznana wartość daje kartę „Zlecenia”.
  const zadana = t && t.parametry ? t.parametry.karta : null;
  stanZlec.karta = KARTY_ZLEC.some(([id]) => id === zadana) ? zadana : "zlecenia";
  const naglowek = {
    tytul: "Centrum zleceń", kicker: "Agenci i Config", h1: "Centrum zleceń",
    lead: "Agenci w tle i zespoły: stan, koszt bieżący, wiadomości, zatrzymanie i sprawy czekające na Danaco Official.",
    refresh: () => pobierzStanZlec(true), freshness: { at: stanZlec.pobrano || null, source: "auto", connected: polaczonyZlec() }, tabs: false,
  };
  if (!polaczonyZlec()) return Object.assign(naglowek, { tresc: [komunikat("info", "Centrum zleceń jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!stanZlec.dane) return Object.assign(naglowek, { tresc: [stanZlec.blad ? bladPobierania(stanZlec.blad, () => pobierzStanZlec(true), "zlecenia|blad") : ladowanie("Wczytuję zlecenia i agentów…", "zlecenia|ladowanie")] });
  const d = stanZlec.dane;
  if (!d.dostepne) return Object.assign(naglowek, { tresc: [komunikat("info", d.powod || "Na tym serwerze nie ma stanu agentów w tle.", null)] });
  const s = d.statystyki;
  return Object.assign(naglowek, {
    tabs: kartyZlec(d), actions: akcjeZlec(d),
    skrot: kartaSkrotu([["Serwer", d.serwer], ["Agenci", s.agenci_pracujacy + " pracuje z " + tablica(d.agenci).length], ["Koszt dziś", usdZlec(s.koszt_dzis_usd)], [TEAM_LABELS.queue, d.silnik ? "dostępna" : "brak na tym serwerze"], ["Odczyt", d.zmierzono ? czasZWiekiem(d.zmierzono) : null]], "Skrót"),
    tresc: [
      stanZlec.blad ? komunikat("uwaga", stanZlec.blad + " Pokazuję dane sprzed chwili.", null) : null,
      !d.silnik ? komunikat("info", "Na tym serwerze nie ma kolejki agentów w tle: widok jest tylko do odczytu.", null) : null,
      statystykiZlec(d),
      h("div", { klasa: "config-orders-tresc", klucz: "zlec|tresc|" + stanZlec.karta }, stanZlec.karta === "agenci" ? trescAgentow(d) : (stanZlec.karta === "decyzje" ? trescDecyzji(d) : (stanZlec.karta === "nowe" ? trescNowegoZlec(d) : trescZlecen(d)))),
    ],
  });
}
