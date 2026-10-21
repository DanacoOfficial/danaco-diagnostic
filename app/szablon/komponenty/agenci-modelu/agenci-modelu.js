import { dataGodzina, ilosc, liczba, procent, tablica, tekstLub, wiek } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { wstepZarzadzania } from "../../wspolne/zarzadzanie.js";
import { ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";

/* ---------- Agenci i konta modelu (P5.c, nadzór): podagenci w tle, konta modelu, sesje miejsc i zakresy systemd (przedrostek klas „agenci-modelu-”) ---------- */
const ODCZYT_AGENTOW = "agenci-modelu";
ODCZYTY_OBSZAROW.agenci = ODCZYT_AGENTOW;

const MAKS_HISTORII_NA_EKRANIE = 60;

const STANY_AGENTA = {
  pracuje: { poziom: "ok", tekst: "Pracuje", opis: "Proces podagenta działa." },
  "bez-procesu": { poziom: "krytyczne", tekst: "Bez procesu", opis: "Stan mówi „pracuje”, ale procesu o zapisanym PID nie ma: podagent zakończył się bez zapisu stanu." },
  zakonczony: { poziom: "neutralna", tekst: "Zakończony", opis: "Podagent skończył pracę i oddał wynik." },
  zatrzymany: { poziom: "info", tekst: "Zatrzymany", opis: "Podagent został zatrzymany na polecenie." },
  blad: { poziom: "uwaga", tekst: "Błąd", opis: "Podagent zakończył się błędem." },
};

const POZIOMY_KONT = { ok: "ok", limited: "uwaga", replace: "krytyczne", error: "uwaga" };

OPISY.sekcje.agenci = "Podagenci uruchomieni w tle przez sesje Danaco Official, konta modelu, z których korzystają, oraz sesje miejsc Code CLI ze znacznikiem i zakresem systemd. Widok tylko do odczytu; tokenów kont modelu program nie czyta.";

OPISY.kolumny.agenci = {
  agent: "Rodzaj i numer podagenta w sesji zlecającej, a pod nim zlecenie w skrócie i miejsce Code CLI.",
  stan: "Pracuje, zakończony, zatrzymany albo błąd. „Bez procesu”: stan mówi o pracy, a procesu nie ma.",
  konta: "Konto systemowe, na którym działa proces, i konto modelu, z którego idą zapytania.",
  model: "Model podany w uruchomieniu podagenta.",
  czas: "Kiedy podagent wystartował i jak długo pracuje (albo pracował).",
  zuzycie: "Tury i tokeny z przebiegu: wyjście modelu, odczyt i zapis pamięci podręcznej, koszt podany przez Code CLI (suma przebiegów i wznowień).",
};
OPISY.kolumny.kontaModelu = {
  konto: "Nazwa konta modelu z rejestru serwera (tylko nazwa pliku i czas zmiany, bez treści).",
  stan: "Wynik ostatniego pomiaru zapasu: dostępne, na limicie, do wymiany albo błąd pomiaru.",
  okno5h: "Wykorzystanie limitu pięciogodzinnego i czas jego odnowienia.",
  okno7d: "Wykorzystanie limitu tygodniowego i czas jego odnowienia.",
  pracuja: "Ilu podagentów pracuje teraz na tym koncie modelu.",
};
OPISY.kolumny.znacznikiSesji = {
  zakres: "Zakres systemd sesji (danaco-agent-<projekt>-<miejsce>-<id>) i znacznik w /run/danaco-sessions.",
  konto: "Konto systemowe i miejsce Code CLI sesji.",
  pochodzenie: "Kto uruchomił sesję: usługa panelu, root albo inne konto. Miejsca „zawsze odblokowane” uruchamia tylko usługa panelu i root.",
  odblokowanie: "Czy sesja jest zawsze odblokowana, odblokowana hasłem do wskazanego czasu, czy zablokowana.",
  proces: "Czy proces sesji o zapisanym PID działa.",
};
OPISY.kolumny.historiaAgentow = {
  czas: "Kiedy proces podagenta wystartował albo został wznowiony.",
  agent: "Rodzaj i numer podagenta oraz konto systemowe.",
  konto: "Konto modelu przebiegu.",
  wynik: "Kod wyjścia procesu (0 — bez błędu) i czy był to wznowiony przebieg.",
};

function daneAgentow(ctx) {
  const { w, wstep } = wstepZarzadzania(ctx, ODCZYT_AGENTOW, { bezPolaczenia: "Agenci i konta modelu są dostępni, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram agentów i konta modelu…" });
  return { w, wstep, d: w.dane };
}

export function ocenaObszaruAgenci(ctx) {
  const { d } = daneAgentow(ctx);
  if (!d) return { poziom: "neutralna", fakt: "Podagenci, konta modelu i sesje miejsc" };
  const p = d.podsumowanie || {};
  if (p.bez_procesu) return { poziom: "uwaga", fakt: ilosc(p.bez_procesu, "podagent bez procesu", "podagentów bez procesu", "podagentów bez procesu") };
  return { poziom: "ok", fakt: ilosc(p.pracuje || 0, "podagent pracuje", "podagenci pracują", "podagentów pracuje") };
}

function tokeny(n) {
  return Number.isFinite(n) ? (n >= 1e6 ? liczba(n / 1e6, 1) + " mln" : n >= 1e3 ? liczba(n / 1e3, 1) + " tys." : String(n)) : "—";
}

function krotkaSesja(s) {
  return typeof s === "string" ? s.slice(0, 8) : "—";
}

function wierszeAgentow(agenci) {
  return agenci.map((a) => {
    const stan = STANY_AGENTA[a.stan_widoczny] || { poziom: "neutralna", tekst: tekstLub(a.stan_widoczny, "Nieznany") };
    const z = a.zuzycie || null;
    return {
      klucz: String(a.sesja) + "|" + String(a.nr), klasa: a.stan_widoczny === "bez-procesu" ? "tabela-problem" : null,
      komorki: {
        agent: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(a.typ, "podagent") + " #" + tekstLub(a.nr, "?")),
          drugaLinia(tekstLub(a.opis, ""), false, "Zlecenie podagenta w skrócie."),
          drugaLinia("sesja " + krotkaSesja(a.sesja) + " · " + tekstLub(a.miejsce, "bez miejsca"), true, "Sesja zlecająca i miejsce Code CLI.")] },
        stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis),
          a.zatrzymanie_zlecone ? drugaLinia("zatrzymanie zlecone", false, "W katalogu podagenta jest znacznik zatrzymania.") : null,
          a.blad ? drugaLinia(String(a.blad), false, "Błąd zapisany w stanie podagenta.") : null] },
        konta: { tresc: [h("span", { klasa: "mono" }, tekstLub(a.konto_systemowe, "—")), drugaLinia(tekstLub(a.konto_modelu, "konto modelu nieznane"), true, "Konto modelu podagenta.")] },
        model: tekstLub(a.model, "—"),
        czas: { tresc: [a.start ? dataGodzina(a.start) : "—", drugaLinia(tekstLub(wiek(a.czas_s), ""), false, a.koniec ? "Czas pracy do zakończenia." : "Czas od startu.")] },
        zuzycie: z ? { tresc: [ilosc(z.tury || 0, "tura", "tury", "tur"), drugaLinia("wyjście " + tokeny(z.wyjscie) + " · cache " + tokeny(z.cache_odczyt) + (z.koszt_usd ? " · $" + liczba(z.koszt_usd, 2) : ""), true, OPISY.kolumny.agenci.zuzycie)] } : "—",
      },
    };
  });
}

function wierszeKontModelu(konta, pracujace) {
  return konta.map((k) => ({
    klucz: k.nazwa, klasa: k.w_rejestrze ? null : "tabela-problem",
    komorki: {
      konto: { tresc: [h("span", { klasa: "mono tabela-nazwa-wiersza" }, k.nazwa), drugaLinia(k.w_rejestrze ? "w rejestrze od " + dataGodzina(k.zmieniono) : "brak pliku w rejestrze", true)] },
      stan: plakietka(POZIOMY_KONT[k.state] || "neutralna", tekstLub(k.stan_opis, "—")),
      okno5h: { tresc: [tekstLub(procent(Number.isFinite(k.util_5h) ? k.util_5h * 100 : NaN, 0), "—"), Number.isFinite(k.reset_5h) ? drugaLinia("odnowienie " + dataGodzina(new Date(k.reset_5h * 1000).toISOString()), true) : null] },
      okno7d: { tresc: [tekstLub(procent(Number.isFinite(k.util_7d) ? k.util_7d * 100 : NaN, 0), "—"), Number.isFinite(k.reset_7d) ? drugaLinia("odnowienie " + dataGodzina(new Date(k.reset_7d * 1000).toISOString()), true) : null] },
      pracuja: String(pracujace[k.nazwa] || 0),
    },
  }));
}

function odblokowanie(z) {
  if (z.zawsze_odblokowane) return plakietka("info", "Zawsze odblokowana");
  if (z.odblokowana_do) return plakietka("ok", "Do " + dataGodzina(typeof z.odblokowana_do === "number" ? new Date(z.odblokowana_do * 1000).toISOString() : z.odblokowana_do));
  return plakietka("neutralna", "Zablokowana");
}

function wierszeZnacznikow(znaczniki) {
  return znaczniki.map((z) => ({
    klucz: String(z.zakres),
    komorki: {
      zakres: { tresc: [h("span", { klasa: "mono tabela-nazwa-wiersza" }, tekstLub(z.zakres, "—")), drugaLinia(z.czas ? "od " + dataGodzina(z.czas) : "", true)] },
      konto: { tresc: [h("span", { klasa: "mono" }, tekstLub(z.konto, "—")), drugaLinia(tekstLub(z.miejsce, ""), true)] },
      pochodzenie: z.pochodzenie === "panel" ? "usługa panelu" : z.pochodzenie === "root" ? "root" : "konto sesji",
      odblokowanie: odblokowanie(z),
      proces: z.proces_dziala ? plakietka("ok", "Działa") : plakietka("neutralna", "Nie działa"),
    },
  }));
}

function wierszeHistorii(historia) {
  return historia.slice(0, MAKS_HISTORII_NA_EKRANIE).map((w, i) => ({
    klucz: String(w.czas) + "|" + String(w.sesja) + "|" + String(w.nr) + "|" + i,
    komorki: {
      czas: w.czas ? dataGodzina(w.czas) : "—",
      agent: { tresc: [tekstLub(w.typ, "podagent") + " #" + tekstLub(w.nr, "?"), drugaLinia("sesja " + krotkaSesja(w.sesja) + " · " + tekstLub(w.konto_systemowe, ""), true)] },
      konto: tekstLub(w.konto_modelu, "—"),
      wynik: { tresc: [w.kod === 0 ? plakietka("ok", "Kod 0") : Number.isFinite(w.kod) ? plakietka("uwaga", "Kod " + w.kod) : plakietka("neutralna", "W toku"),
        w.wznowienie ? drugaLinia("wznowienie", false) : null] },
    },
  }));
}

export function trescAgenci(ctx) {
  const { w, wstep, d } = daneAgentow(ctx);
  if (!d) return { statystyki: [], tresc: [wstep] };
  const agenci = tablica(d.agenci);
  const p = d.podsumowanie || {};
  const km = d.konta_modelu || {};
  const konta = tablica(km.konta);
  const zakresy = tablica((d.systemd || {}).zakresy);
  const dostepne = konta.filter((k) => k.state === "ok").length;
  return {
    statystyki: [
      { etykieta: "Pracują", wartosc: String(p.pracuje || 0), kontekst: "podagenci z procesem" },
      { etykieta: "Bez procesu", wartosc: String(p.bez_procesu || 0), plakietka: p.bez_procesu ? plakietka("uwaga", "Sprawdź") : null },
      { etykieta: "Konta modelu", wartosc: dostepne + " z " + konta.length, kontekst: "dostępne" + (km.nastepne ? " · następne " + km.nastepne : "") },
      { etykieta: "Zakresy sesji", wartosc: String(zakresy.length), kontekst: "danaco-agent-*" },
    ],
    tresc: [
      wstep,
      blok({ klucz: "agenci-lista", kicker: "Podagenci", tytul: "Agenci w tle", link: { tekst: "Wszystkie sesje", adres: "#/sesje?karta=podagenci" }, podtytul: ilosc(agenci.length, "podagent", "podagentów", "podagentów") + " z ostatnich 14 dni, najnowsi najpierw; koszt łącznie $" + tekstLub(liczba(p.koszt_usd || 0, 2), "0") + "." },
        tabela({
          id: "tabela-agenci", rejestr: "agenci", etykieta: "Podagenci w tle",
          kolumny: [
            { id: "agent", naglowek: "Agent", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "konta", naglowek: "Konta", priorytet: 2 },
            { id: "model", naglowek: "Model", priorytet: 3 }, { id: "czas", naglowek: "Czas", priorytet: 2 }, { id: "zuzycie", naglowek: "Zużycie", priorytet: 3 },
          ],
          wiersze: wierszeAgentow(agenci), pusty: "Na tym serwerze nie ma podagentów z ostatnich dni.",
        })),
      blok({ klucz: "agenci-konta-modelu", kicker: "Konta modelu", tytul: "Zapas kont modelu", podtytul: km.zmierzono ? "Pomiar " + dataGodzina(new Date(km.zmierzono * 1000).toISOString()) + (km.nieaktualny ? " (nieaktualny)" : "") + "." : "Brak pomiaru zapasu." },
        tabela({
          id: "tabela-konta-modelu", rejestr: "kontaModelu", etykieta: "Konta modelu serwera",
          kolumny: [{ id: "konto", naglowek: "Konto", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "okno5h", naglowek: "5 godzin" }, { id: "okno7d", naglowek: "7 dni" }, { id: "pracuja", naglowek: "Pracuje", liczba: true }],
          wiersze: wierszeKontModelu(konta, p.pracuja_na_kontach_modelu || {}), pusty: km.rejestr_dostepny === false ? "Rejestr kont modelu jest niedostępny dla usługi." : "Brak kont modelu.",
        })),
      blok({ klucz: "agenci-znaczniki", kicker: "Sesje miejsc", tytul: "Znaczniki sesji i zakresy systemd" },
        tabela({
          id: "tabela-znaczniki-sesji", rejestr: "znacznikiSesji", etykieta: "Znaczniki sesji miejsc",
          kolumny: [{ id: "zakres", naglowek: "Zakres", glowna: true }, { id: "konto", naglowek: "Konto i miejsce" }, { id: "pochodzenie", naglowek: "Pochodzenie", priorytet: 2 },
            { id: "odblokowanie", naglowek: "Odblokowanie" }, { id: "proces", naglowek: "Proces", priorytet: 2 }],
          wiersze: wierszeZnacznikow(tablica(d.znaczniki)), pusty: "Brak znaczników sesji w /run/danaco-sessions.",
        }),
        (d.systemd || {}).dostepne === false ? h("p", { klasa: "przyciszone", klucz: "agenci|systemd" }, "Zakresy systemd niedostępne: " + tekstLub(d.systemd.powod, "brak odpowiedzi")) : null),
      blok({ klucz: "agenci-historia", kicker: "Historia", tytul: "Uruchomienia i wznowienia" },
        tabela({
          id: "tabela-historia-agentow", rejestr: "historiaAgentow", etykieta: "Historia uruchomień podagentów",
          kolumny: [{ id: "czas", naglowek: "Czas", glowna: true }, { id: "agent", naglowek: "Agent" }, { id: "konto", naglowek: "Konto modelu", priorytet: 2 }, { id: "wynik", naglowek: "Wynik" }],
          wiersze: wierszeHistorii(tablica(d.historia)), pusty: "Dziennik uruchomień jest pusty.",
        })),
      w.pobrano ? h("p", { klasa: "przyciszone", klucz: "agenci|pobrano" }, "Pobrano " + dataGodzina(d.pobrano)) : null,
    ],
  };
}
