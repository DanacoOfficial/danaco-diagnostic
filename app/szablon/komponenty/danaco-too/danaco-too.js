import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { bajty, dataGodzina, tablica } from "../../wspolne/formatowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { pobierzZasob, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladZOdpowiedzi, kontekstAkcjiUslugi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";

/* ---------- Danaco Too: obszar serwera danaco-server — rdzeń, usługi, wydania, konta modelu, urządzenia, dziennik,
   akcje (ponowne uruchomienie przez okno akcji, wymiana klucza połączenia, pomiar kont) i rozmowa z asystentem Too.
   Dane: GET /api/danaco-too/stan, POST /api/danaco-too/akcja i /api/danaco-too/rozmowa (domeny/danaco_too/danaco_too.py).
   Szczegóły techniczne (podpisy, sumy kontrolne, klucze) są w dymkach; w wierszu stoi skutek (decyzja D-55).
   Klasy z przedrostkiem „danaco-too-” należą wyłącznie do tego komponentu. ---------- */
const SERWER_TOO = "danaco-server";
const STAN = "/api/danaco-too/stan";
const ODSWIEZANIE_MS = 30000;
const STANY_USLUG_TOO = { active: ["ok", "Działa"], activating: ["info", "Uruchamia się"], inactive: ["neutralna", "Zatrzymana"], failed: ["krytyczne", "Błąd"] };
const ETYKIETY_KONT = { ok: "Dostępne", limited: "Limit", invalid: "Błąd klucza dostępu", disabled: "Wyłączone", error: "Błąd", unknown: "Brak pomiaru" };
const formularz = { kod: "", nazwa: "Danaco Diagnostic", pytanie: "", trwa: null, blad: null, info: null };
const rozmowa = { id: null, wpisy: [] };

/** Data z czasu Unix (sekundy) w zapisie strony. */
function dataZUnixToo(sekundy) {
  return Number.isFinite(sekundy) ? dataGodzina(new Date(sekundy * 1000).toISOString()) : null;
}

function polaczonyToo() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function daneToo() {
  return wpisZasobu(STAN).dane;
}

/** Pobiera stan przy wejściu na obszar i co 30 s, gdy obszar jest otwarty. */
export function pobierzStanToo(wymus) {
  if (!polaczonyToo()) return;
  const wpis = wpisZasobu(STAN);
  pobierzZasob(STAN, wymus || Date.now() - wpis.pobrano > ODSWIEZANIE_MS);
}

async function wyslijToo(sciezka, cialo, rodzaj) {
  formularz.trwa = rodzaj;
  formularz.blad = null;
  formularz.info = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: rodzaj === "rozmowa" ? 130000 : 30000 });
  formularz.trwa = null;
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  const b = bladZOdpowiedzi(r);
  formularz.blad = b.komunikat || "Nie udało się wykonać działania.";
  odswiezWidok();
  return null;
}

async function akcjaToo(nazwa, dodatki) {
  const wynik = await wyslijToo("/api/danaco-too/akcja", { akcja: nazwa, ...(dodatki || {}) }, nazwa);
  if (wynik) {
    formularz.info = { "polacz": "Program połączony z Danaco Too.", "odlacz": "Program odłączony od Danaco Too; dostęp urządzenia odwołany.",
      "rotacja-klucza": "Klucz połączenia programu wymieniony.", "pomiar-kont": "Pomiar kont uruchomiony; wynik za około minutę." }[nazwa];
    if (nazwa === "polacz") formularz.kod = "";
    pobierzStanToo(true);
  }
  odswiezWidok();
}

async function zapytajToo() {
  const tekst = formularz.pytanie.trim();
  if (!tekst) { formularz.blad = "Wpisz pytanie do asystenta."; odswiezWidok(); return; }
  rozmowa.wpisy.push({ kto: "ty", tekst });
  formularz.pytanie = "";
  const wynik = await wyslijToo("/api/danaco-too/rozmowa", { tekst, rozmowa: rozmowa.id }, "rozmowa");
  if (wynik) {
    rozmowa.id = wynik.rozmowa;
    rozmowa.wpisy.push({ kto: "too", tekst: wynik.odpowiedz || (wynik.blad ? "" : "(pusta odpowiedź)"), blad: wynik.blad });
  }
  odswiezWidok();
}

/* ---------- części widoku ---------- */
function plakietkaUslugiToo(j) {
  const [poziom, tekst] = STANY_USLUG_TOO[j.stan] || ["neutralna", j.stan];
  return plakietka(poziom, tekst);
}

function blokRdzeniaToo(d, ctx) {
  const glowna = tablica(d.jednostki).find((j) => j.jednostka === "danaco-too.service");
  return blok({ klucz: "danaco-too-rdzen", tytul: "Rdzeń i usługi", podtytul: d.zdrowie && d.zdrowie.ok ? "Rdzeń odpowiada (wersja " + d.zdrowie.version + ")." : "Rdzeń nie odpowiada: " + ((d.zdrowie && d.zdrowie.powod) || "brak odpowiedzi") + "." },
    h("ul", { klasa: "danaco-too-lista", klucz: "danaco-too-jednostki" }, tablica(d.jednostki).map((j) =>
      h("li", { klasa: "danaco-too-wiersz", klucz: "danaco-too-j|" + j.jednostka },
        h("span", { klasa: "danaco-too-nazwa" }, j.jednostka), plakietkaUslugiToo(j),
        h("span", { klasa: "danaco-too-meta" }, [j.od ? "od " + dataZUnixToo(j.od) : null, j.restarty ? "ponownych uruchomień: " + j.restarty : null, j.pamiec_b ? bajty(j.pamiec_b) : null].filter(Boolean).join(" · ")),
        j.jednostka.endsWith(".service") && ctx.nazwa === SERWER_TOO
          ? przyciskAkcji({ klucz: "danaco-too-restart|" + j.jednostka, tekst: "Uruchom ponownie", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
            etykietaDostepna: "Uruchom ponownie usługę " + j.jednostka, opis: "Otwiera okno potwierdzenia ponownego uruchomienia usługi " + j.jednostka + ".",
            dziala: () => otworzOknoAkcji(kontekstAkcjiUslugi("restart-uslugi", { jednostka: j.jednostka, stan: j.stan === "active" ? "dziala" : "zatrzymana", restarty: j.restarty }, SERWER_TOO)) })
          : null))),
    glowna ? null : komunikat("uwaga", "Nie znaleziono usługi danaco-too.service."));
}

function blokWydanToo(d) {
  const w = d.wydania || {};
  if (!w.dostepne) return blok({ klucz: "danaco-too-wydania", tytul: "Wydania aplikacji" }, komunikat("uwaga", w.powod || "Spis wydań aplikacji jest niedostępny."));
  return blok({ klucz: "danaco-too-wydania", tytul: "Wydania aplikacji", podtytul: "Wersja " + w.wersja + " z " + dataGodzina(w.data) + ". Strona pobierania: " + w.strona },
    h("ul", { klasa: "danaco-too-lista", klucz: "danaco-too-pliki" }, tablica(w.pliki).map((p) =>
      h("li", { klasa: "danaco-too-wiersz", klucz: "danaco-too-p|" + p.plik },
        h("a", { klasa: "danaco-too-nazwa", href: p.adres, rel: "noopener" }, p.nazwa),
        p.podpisany ? plakietka("ok", "Podpisany", "Plik ma podpis platformy, więc system uruchomi go bez ostrzeżenia.")
          : plakietka("neutralna", "Podpis kontrolny", "Plik ma tylko podpis kontrolny (minisign) w osobnym pliku; system może pokazać ostrzeżenie przy uruchomieniu."),
        h("span", { klasa: "danaco-too-meta danaco-too-skrot", opis: "Suma kontrolna SHA-256: " + String(p.sha256 || "—") + " (pozwala sprawdzić, że pobrany plik jest nienaruszony)." },
          bajty(p.rozmiar) + " · suma kontrolna " + String(p.sha256 || "").slice(0, 16) + "…")))));
}

function blokKontToo(d, ctx) {
  const zRdzenia = d.rdzen && d.rdzen.modelAccounts;
  const zrodlo = zRdzenia || d.konta_pomiar || {};
  const kolejka = tablica(zrodlo.queue);
  return blok({ klucz: "danaco-too-konta", tytul: "Konta modelu i rotacja",
    podtytul: zRdzenia
      ? (zRdzenia.mode === "zdegradowany" ? "Tryb awaryjny: żadne konto modelu nie jest dostępne" : "Tryb normalny") + " · dostępne " + zRdzenia.available + " z " + zRdzenia.total + " · przełączeń w ciągu doby: " + zRdzenia.switches24h
      : "Kolejka z pomiaru kont (połącz program z Too, aby zobaczyć przełączenia w rdzeniu).",
    akcja: przyciskAkcji({ klucz: "danaco-too-pomiar", tekst: "Zmierz konta teraz", dostepna: ctx.nazwa === SERWER_TOO && !formularz.trwa, powodBlokady: "Trwa inne działanie.",
      opis: "Uruchamia pomiar wykorzystania kont; przełączanie kont w rdzeniu i w usłudze kont modelu od razu korzysta ze świeżego stanu.", dziala: () => akcjaToo("pomiar-kont") }) },
    kolejka.length ? h("ul", { klasa: "danaco-too-lista", klucz: "danaco-too-kolejka" }, kolejka.map((k, i) =>
      h("li", { klasa: "danaco-too-wiersz", klucz: "danaco-too-k|" + k.account },
        h("span", { klasa: "danaco-too-nazwa" }, (i + 1) + ". " + k.account), plakietka(k.state === "ok" ? "ok" : (k.state === "limited" ? "uwaga" : "neutralna"), ETYKIETY_KONT[k.state] || k.state),
        h("span", { klasa: "danaco-too-meta" }, "wykorzystano w 5 h: " + procentToo(k.util5h) + " · w 7 dniach: " + procentToo(k.util7d) + (k.resetAt ? " · odnowienie " + dataZUnixToo(k.resetAt) : ""))))) : pustyKomunikat("Brak pomiaru kont.", "info"),
    zRdzenia && tablica(zRdzenia.recent).length ? h("p", { klasa: "danaco-too-meta", klucz: "danaco-too-ostatnie" }, "Ostatnie zdarzenia rotacji: " + tablica(zRdzenia.recent).slice(0, 5).map((z) => dataZUnixToo(z.czas) + " " + z.rodzaj + " (" + z.klasa + ")").join(", ")) : null);
}

function procentToo(u) {
  return Number.isFinite(u) ? Math.round(u * 100) + " %" : "—";
}

function blokPolaczeniaToo(d, ctx) {
  const p = d.polaczenie || {};
  const naSerwerze = ctx.nazwa === SERWER_TOO;
  if (!p.polaczony) {
    return blok({ klucz: "danaco-too-polaczenie", tytul: "Połączenie z Danaco Too", podtytul: "Program łączy się z rdzeniem jak urządzenie: kod parowania (10 znaków, ważny 10 minut) wystawia Danaco Official na zaufanym urządzeniu (Ustawienia → Urządzenia → Dodaj urządzenie)." },
      h("form", { klasa: "danaco-too-formularz", klucz: "danaco-too-form-kod", onsubmit: (e) => { e.preventDefault(); akcjaToo("polacz", { kod: formularz.kod, nazwa: formularz.nazwa }); } },
        h("label", { klasa: "danaco-too-pole" }, h("span", null, "Kod parowania"),
          h("input", { klucz: "danaco-too-kod", wartosc: formularz.kod, autocomplete: "off", spellcheck: "false", maxlength: "14", required: true, oninput: (e) => { formularz.kod = e.target.value.toUpperCase(); } })),
        h("label", { klasa: "danaco-too-pole" }, h("span", null, "Nazwa urządzenia"),
          h("input", { klucz: "danaco-too-nazwa", wartosc: formularz.nazwa, maxlength: "60", oninput: (e) => { formularz.nazwa = e.target.value; } })),
        h("button", { type: "submit", klasa: ["przycisk", "przycisk-maly"], disabled: !naSerwerze || !!formularz.trwa }, formularz.trwa === "polacz" ? "Łączę…" : "Połącz z Danaco Too")));
  }
  return blok({ klucz: "danaco-too-polaczenie", tytul: "Połączenie z Danaco Too",
    podtytul: "Program jest urządzeniem „" + (p.nazwa || "Danaco Diagnostic") + "” (" + String(p.deviceId || "").slice(0, 8) + ")" + (p.od ? ", od " + dataZUnixToo(p.od) : "") + ".",
    akcja: h("div", { klasa: "danaco-too-akcje" },
      przyciskAkcji({ klucz: "danaco-too-rotacja", tekst: "Wymień klucz", dostepna: naSerwerze && !formularz.trwa, powodBlokady: "Trwa inne działanie.", opis: "Wymienia klucz, którym program potwierdza w Danaco Too swoją tożsamość; stary klucz przestaje działać (technicznie: nowy klucz Ed25519 z dowodem posiadania).", dziala: () => akcjaToo("rotacja-klucza") }),
      przyciskAkcji({ klucz: "danaco-too-odlacz", tekst: "Odłącz", dostepna: naSerwerze && !formularz.trwa, powodBlokady: "Trwa inne działanie.", opis: "Odwołuje dostęp tego programu w Danaco Too i usuwa jego klucz.", dziala: () => akcjaToo("odlacz") })) },
    p.blad ? komunikat("uwaga", p.blad) : null,
    blokUrzadzenToo(d));
}

function blokUrzadzenToo(d) {
  const lista = tablica(d.urzadzenia);
  const r = d.rdzen || {};
  return h("div", { klasa: "danaco-too-urzadzenia", klucz: "danaco-too-urzadzenia" },
    h("p", { klasa: "danaco-too-meta" }, "Urządzenia: " + lista.filter((u) => !u.revokedAt).length + " aktywne, " + lista.filter((u) => u.revokedAt).length + " odwołane · rozmowy w Too: " + (r.conversations ?? "—") + " · decyzje do podjęcia: " + (r.pendingDecisions ?? "—") + " · aktywni agenci: " + (r.activeAgents ?? "—")),
    lista.length ? h("ul", { klasa: "danaco-too-lista" }, lista.filter((u) => !u.revokedAt).map((u) =>
      h("li", { klasa: "danaco-too-wiersz", klucz: "danaco-too-u|" + u.id },
        h("span", { klasa: "danaco-too-nazwa" }, u.name || u.id), plakietka("neutralna", (u.type || "") + " · " + (u.level || "")),
        h("span", { klasa: "danaco-too-meta" }, u.lastSeenAt ? "ostatnio " + dataGodzina(u.lastSeenAt) : "")))) : null);
}

function blokRozmowyToo(d, ctx) {
  const p = d.polaczenie || {};
  return blok({ klucz: "danaco-too-rozmowa", tytul: "Asystent Too", podtytul: "Rozmowa z asystentem Too przez połączenie programu z Danaco Too. Asystent nie wykonuje poleceń na serwerze — proponuje, a działania uruchamiasz przyciskami na tej stronie." },
    rozmowa.wpisy.length ? h("ol", { klasa: "danaco-too-rozmowa", klucz: "danaco-too-wpisy", "aria-live": "polite" }, rozmowa.wpisy.map((w, i) =>
      h("li", { klasa: ["danaco-too-wpis", w.kto === "ty" ? "danaco-too-wpis-ty" : "danaco-too-wpis-too"], klucz: "danaco-too-w|" + i },
        h("span", { klasa: "danaco-too-meta" }, w.kto === "ty" ? "Ty" : "Too"), h("p", null, w.tekst), w.blad ? komunikat("uwaga", w.blad) : null))) : null,
    h("form", { klasa: "danaco-too-formularz", klucz: "danaco-too-form-rozmowa", onsubmit: (e) => { e.preventDefault(); zapytajToo(); } },
      h("label", { klasa: "danaco-too-pole danaco-too-pole-szerokie" }, h("span", null, "Pytanie do asystenta"),
        h("textarea", { klucz: "danaco-too-pytanie", rows: "2", maxlength: "4000", wartosc: formularz.pytanie, disabled: !p.polaczony, oninput: (e) => { formularz.pytanie = e.target.value; } })),
      h("button", { type: "submit", klasa: ["przycisk", "przycisk-maly"], disabled: !p.polaczony || ctx.nazwa !== SERWER_TOO || !!formularz.trwa }, formularz.trwa === "rozmowa" ? "Too odpowiada…" : "Wyślij")),
    p.polaczony ? null : pustyKomunikat("Połącz program z Danaco Too, aby rozmawiać z asystentem.", "info"));
}

function blokDziennikaToo(d) {
  const w = tablica(d.dziennik);
  return blok({ klucz: "danaco-too-dziennik", tytul: "Dziennik Danaco Too", podtytul: "Ostatnie " + w.length + " wpisów usług Danaco Too (bez treści rozmów)." },
    w.length ? h("pre", { klasa: "danaco-too-dziennik", klucz: "danaco-too-dziennik-tresc", tabindex: "0" }, w.join("\n")) : pustyKomunikat("Brak wpisów dziennika albo brak dostępu do dziennika.", "info"));
}

/* ---------- treść obszaru ---------- */
export function trescDanacoToo(ctx) {
  if (ctx.nazwa !== SERWER_TOO) return { statystyki: [], tresc: [komunikat("info", "Danaco Too działa na serwerze danaco-server — otwórz ten obszar na danaco-server.")] };
  pobierzStanToo(false);
  const wpis = wpisZasobu(STAN);
  const d = wpis.dane;
  if (!d) return { statystyki: [], tresc: [wpis.blad ? komunikat("uwaga", wpis.blad) : pustyKomunikat("Wczytuję stan Danaco Too…", "info")] };
  const glowna = tablica(d.jednostki).find((j) => j.jednostka === "danaco-too.service") || {};
  const konta = (d.rdzen && d.rdzen.modelAccounts) || null;
  return {
    statystyki: [
      { etykieta: "Rdzeń", wartosc: d.zdrowie && d.zdrowie.ok ? "Działa" : "Nie odpowiada", slowna: true, kontekst: d.zdrowie && d.zdrowie.version ? "wersja " + d.zdrowie.version : null },
      { etykieta: "Wydanie aplikacji", wartosc: (d.wydania && d.wydania.wersja) || "—", slowna: true, kontekst: tablica(d.wydania && d.wydania.pliki).length + " plików" },
      { etykieta: "Konta modelu", wartosc: konta ? konta.available + " z " + konta.total : ((d.konta_pomiar && d.konta_pomiar.available) ?? "—") + "", slowna: true, kontekst: konta ? (konta.mode === "zdegradowany" ? "tryb awaryjny" : "przełączanie aktywne") : "pomiar" },
      { etykieta: "Usługa", wartosc: (STANY_USLUG_TOO[glowna.stan] || [null, "—"])[1], slowna: true, kontekst: glowna.od ? "od " + dataZUnixToo(glowna.od) : null },
    ],
    tresc: [
      formularz.blad ? komunikat("uwaga", formularz.blad) : null,
      formularz.info ? komunikat("info", formularz.info) : null,
      blokRdzeniaToo(d, ctx), blokPolaczeniaToo(d, ctx), blokRozmowyToo(d, ctx), blokKontToo(d, ctx), blokWydanToo(d), blokDziennikaToo(d),
    ],
  };
}
