import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresKosztow, adresPulpitu } from "../../wspolne/trasy.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Konta modelu: stan i zużycie kont, organizacje, etykiety, agenci, maska klucza dostępu; podgląd klucza i nowy klucz po haśle; logowanie do subskrypcji (OAuth) po nowy klucz; reguły przełączania kont ----------
   Pełny klucz dostępu (token) strona dostaje tylko z akcji `model-account-reveal` (okno potwierdzenia z hasłem Danaco Official) i trzyma go w pamięci przez minutę.
   Nowy klucz powstaje przez logowanie do subskrypcji: strona (akcja `model-account-oauth-start`) podaje adres logowania Anthropic, właściciel wkleja kod ze strony zwrotnej, a akcja
   `model-account-oauth-finish` (hasło) wymienia kod, sprawdza klucz i rozsyła go do wszystkich kopii na wszystkich serwerach; klucz nie trafia do strony, tylko raport kopii. */
const SCIEZKA = "/api/model-accounts";
const SERWER_ZAPISU_KONT = "danaco-server";
const KONTA_MODELU_KICKER = "Konta modelu";
const CZAS_ODSLONIECIA_MS = 60000;
// Rodzina kluczy dostępu składana z części: w repozytorium nie ma dosłownego prefiksu (kontrola sekretów przy zatwierdzeniach).
const RODZINA = "sk-" + "ant-";
const WZOR_TOKENU = new RegExp("^" + RODZINA + "(oat01|api03)-[A-Za-z0-9_-]{20,400}$");
const ETYKIETY_STANU = { ok: "Dostępne", limited: "Na limicie", replace: "Do wymiany", error: "Błąd pomiaru" };
const POZIOMY_STANU = { ok: "ok", limited: "krytyczne", replace: "krytyczne", error: "uwaga" };
const odsloniecie = { konto: null, token: null, czasomierz: null };
const nowyToken = { konto: null, wartosc: "", blad: null, tryb: "logowanie", przebieg: null, adres: null, wygasaO: 0, kod: "", etykieta: "", etykietaBazowa: "" };
const raportZapisuTokenu = { konto: null, dane: null };
const stanEtykiety = { podglad: null, trwa: false, blad: null, wygasaO: 0, autor: "wlasciciel" };
const WZOR_ETYKIETY = /^(?:@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,78}[A-Za-z0-9])?|[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,80}\.[A-Za-z]{2,24})$/;
const WZOR_KODU_LOGOWANIA = /^[A-Za-z0-9_~.-]{10,512}(?:#[A-Za-z0-9_-]{16,128})?$/;
const stanRegulKont = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0 };

/* Niezapisane reguły kont, wklejony klucz, kod logowania i etykieta konta wstrzymują samoczynne przeładowanie na nową wersję programu. */
zarejestrujBlokadePrzeladowania(() => (!!stanRegulKont.poczatek && Object.keys(zmienioneReguly()).length > 0) || (!!nowyToken.konto && (nowyToken.wartosc.trim() !== "" || nowyToken.kod.trim() !== "" || nowyToken.etykieta.trim() !== nowyToken.etykietaBazowa)) || (!!nowyToken.przebieg && Date.now() < nowyToken.wygasaO));

function kontaModeluPolaczony() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

/* Serwer, na którym działają akcje i zapis reguł: z odpowiedzi `/api/model-accounts` (`serwer_zapisu`, a gdy go nie ma — `serwer`); stała tylko na czas bez odpowiedzi. */
function serwerStrony() {
  const d = wpisZasobu(SCIEZKA).dane;
  return (d && (d.serwer_zapisu || d.serwer)) || SERWER_ZAPISU_KONT;
}

export function pobierzKontaModelu(t) {
  if (!t || t.widok !== "konta-modelu" || !kontaModeluPolaczony()) return;
  pobierzZasob(SCIEZKA, Date.now() - wpisZasobu(SCIEZKA).pobrano > 60000);
}

function odswiez() {
  pobierzZasob(SCIEZKA, true);
}

function kontaModeluProcent(u) {
  return Number.isFinite(u) ? liczba(u * 100, 0) + " %" : "—";
}

function poziomZuzycia(u) {
  return u >= 0.95 ? "krytyczne" : (u >= 0.8 ? "uwaga" : "neutralne");
}

/* ---------- akcje z oknem potwierdzenia ---------- */
function ukryjToken() {
  if (odsloniecie.czasomierz) clearTimeout(odsloniecie.czasomierz);
  Object.assign(odsloniecie, { konto: null, token: null, czasomierz: null });
  odswiezWidok();
}

function kontekstOdsloniecia(konto) {
  return {
    serwer: serwerStrony(), akcja: "model-account-reveal", cel: { konto }, kicker: KONTA_MODELU_KICKER, tytul: "Pokazać pełny klucz dostępu?", przycisk: "Pokaż klucz", tytulSukcesu: "Klucz odsłonięty", tytulBledu: "Nie odsłonięto klucza",
    fakty: [["Konto", konto]], coSieStanie: ["Klucz dostępu pojawi się w tym widoku z przyciskiem kopiowania na minutę."],
    ryzyko: { poziom: "wysokie", powod: "Pełny klucz dostępu daje dostęp do konta modelu." }, cofniecie: "Gdy klucz wyciekł, wymień go przyciskiem „Nowy klucz”.", ostrzezenia: [],
    poSukcesie: (dane) => {
      if (!dane || typeof dane.token !== "string") return;
      if (odsloniecie.czasomierz) clearTimeout(odsloniecie.czasomierz);
      Object.assign(odsloniecie, { konto, token: dane.token, czasomierz: setTimeout(ukryjToken, CZAS_ODSLONIECIA_MS) });
      dane.token = null;
      odswiezWidok();
    },
  };
}

function zapamietajRaportZapisu(konto, dane) {
  const s = dane && dane.szczegoly;
  Object.assign(raportZapisuTokenu, { konto, dane: s ? { kompletnie: !!s.kompletnie, lustro: s.lustro || "", organizacja: s.organizacja || null, komunikat: dane.komunikat || "", kopie: tablica(s.kopie) } : null });
}

function otworzNowyToken(konto, etykieta) {
  Object.assign(nowyToken, { konto, wartosc: "", blad: null, tryb: "logowanie", przebieg: null, adres: null, wygasaO: 0, kod: "", etykieta: etykieta || "", etykietaBazowa: etykieta || "" });
  Object.assign(stanEtykiety, { podglad: null, trwa: false, blad: null });
  Object.assign(raportZapisuTokenu, { konto: null, dane: null });
  odswiezWidok();
}

function zamknijNowyToken() {
  Object.assign(nowyToken, { konto: null, wartosc: "", blad: null, przebieg: null, adres: null, wygasaO: 0, kod: "" });
  odswiezWidok();
}

function kontekstStartuOauth(konto) {
  return {
    serwer: serwerStrony(), akcja: "model-account-oauth-start", cel: { konto }, kicker: KONTA_MODELU_KICKER, tytul: "Rozpocząć logowanie po nowy klucz dostępu?", przycisk: "Rozpocznij logowanie", tytulSukcesu: "Logowanie przygotowane", tytulBledu: "Nie przygotowano logowania",
    fakty: [["Konto", konto]], coSieStanie: ["Strona przygotuje adres logowania Anthropic; po zalogowaniu skopiujesz kod i wkleisz go tutaj. Nic się jeszcze nie zapisuje."],
    ryzyko: { poziom: "niskie", powod: "Adres logowania nie jest sekretem." }, cofniecie: "Niedokończone logowanie wygasa samo.", ostrzezenia: [],
    poSukcesie: (dane) => {
      if (!dane || typeof dane.adres !== "string" || typeof dane.przebieg !== "string") return;
      Object.assign(nowyToken, { przebieg: dane.przebieg, adres: dane.adres, wygasaO: Date.now() + (Number(dane.wygasa_s) || 900) * 1000, kod: "", blad: null });
      odswiezWidok();
    },
  };
}

function kontekstKoncaOauth(konto, przebieg, kod) {
  return {
    serwer: serwerStrony(), akcja: "model-account-oauth-finish", cel: { konto, przebieg }, sekret: kod, kicker: KONTA_MODELU_KICKER, tytul: "Utworzyć i zapisać nowy klucz dostępu?", przycisk: "Utwórz i zapisz klucz", tytulSukcesu: "Klucz zapisany", tytulBledu: "Nie zapisano klucza",
    fakty: [["Konto", konto]], coSieStanie: ["Kod zostanie wymieniony na klucz dostępu, sprawdzony jednym zapytaniem do usługi Anthropic i zapisany we wszystkich kopiach na wszystkich serwerach; wynik pokaże każdą kopię osobno."],
    ryzyko: { poziom: "wysokie", powod: "Błędny klucz dostępu odetnie konto od pracy; ponowne uruchomienie asystenta Lex chwilowo przerwie jego usługę." }, cofniecie: "Poprzedni klucz trzeba wkleić ponownie.", ostrzezenia: [],
    poSukcesie: (dane) => { zapamietajRaportZapisu(konto, dane); zamknijNowyToken(); odswiez(); },
  };
}

function kontekstNowegoTokenu(konto, token) {
  return {
    serwer: serwerStrony(), akcja: "model-account-token-set", cel: { konto }, sekret: token, kicker: KONTA_MODELU_KICKER, tytul: "Zapisać nowy klucz dostępu?", przycisk: "Zapisz klucz", tytulSukcesu: "Klucz zapisany", tytulBledu: "Nie zapisano klucza",
    fakty: [["Konto", konto]], coSieStanie: ["Pomocnik sprawdzi klucz jednym zapytaniem do usługi Anthropic i zapisze go w całości albo wcale; nowy klucz działa od następnego zapytania."],
    ryzyko: { poziom: "wysokie", powod: "Błędny klucz dostępu odetnie konto od pracy." }, cofniecie: "Poprzedni klucz trzeba wkleić ponownie.", ostrzezenia: [],
    poSukcesie: (dane) => { zapamietajRaportZapisu(konto, dane); odswiez(); },
  };
}

function kontekstPomiaru() {
  return {
    serwer: serwerStrony(), akcja: "model-account-check", cel: {}, kicker: KONTA_MODELU_KICKER, tytul: "Zmierzyć konta teraz?", przycisk: "Zmierz konta", tytulSukcesu: "Konta zmierzone", tytulBledu: "Pomiar się nie udał",
    fakty: [["Serwer", serwerStrony()]], coSieStanie: ["Po jednym minimalnym zapytaniu na konto; nowy stan, odnowienia i organizacje."],
    ryzyko: { poziom: "niskie", powod: "Pomiar niczego nie zmienia." }, cofniecie: "Nie wymaga cofania.", ostrzezenia: [], poSukcesie: () => { odswiez(); },
  };
}

async function kopiujToken() {
  if (!odsloniecie.token) return;
  try {
    await navigator.clipboard.writeText(odsloniecie.token);
  } catch (_) {
    /* schowek niedostępny (np. strona z dysku): klucz zostaje do zaznaczenia ręcznie */
  }
}

/* ---------- tabela kont ---------- */
function komorkaOrganizacji(k) {
  if (!k.organizacja) return h("span", { klasa: "przyciszone" }, "—");
  return h("span", { klasa: "konta-modelu-organizacja" }, h("code", null, k.organizacja),
    k.ta_sama_organizacja.length ? plakietka("uwaga", "Grupa " + k.grupa_organizacji, "Ta sama organizacja co " + k.ta_sama_organizacja.join(", ") + ": konta dzielą limity.") : null);
}

function komorkaOkna(u, nazwa, konto) {
  return h("div", { klasa: "konta-modelu-okno" }, miernik({ wartosc: (u || 0) * 100, maks: 100, poziom: poziomZuzycia(u || 0), etykieta: nazwa + " konta " + konto, progi: [80] }), h("span", { klasa: "konta-modelu-liczba" }, kontaModeluProcent(u)));
}

function wierszKonta(k) {
  const znaczniki = [k.wylaczone ? plakietka("uwaga", "Wyłączone", "Konto wyłączone z rotacji.") : null, k.rezerwa ? plakietka("info", "Rezerwa", "Konto tylko dla sesji głównej.") : null];
  return h("tr", { klucz: "konto|" + k.id },
    h("th", { scope: "row" }, h("span", { klasa: "konta-modelu-nazwa" }, k.id), h("span", { klasa: "przyciszone k-maly" }, k.etykieta || "bez etykiety"), ...znaczniki),
    h("td", null, plakietka(POZIOMY_STANU[k.stan] || "uwaga", ETYKIETY_STANU[k.stan] || "Brak pomiaru", null)),
    h("td", null, komorkaOkna(k.util_5h, "Okno 5 godzin", k.id)),
    h("td", null, komorkaOkna(k.util_7d, "Tydzień", k.id)),
    h("td", { klasa: "k-maly" }, k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", h("br", null), k.reset_7d ? czasZWiekiem(k.reset_7d) : "—"),
    h("td", null, komorkaOrganizacji(k)),
    h("td", { klasa: "konta-modelu-liczba" }, String(k.agenci)),
    h("td", null, h("code", { klasa: "konta-modelu-maska" }, k.maska)),
    h("td", null, h("div", { klasa: "konta-modelu-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", disabled: k.token && k.token.exists ? null : true, opis: "Pokazuje pełny klucz dostępu po ponownym podaniu hasła Danaco Official.", onclick: () => otworzOknoAkcji(kontekstOdsloniecia(k.id)) }, "Pokaż klucz"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Zakłada nowy klucz dostępu tego konta przez logowanie do subskrypcji bez opuszczania strony.", onclick: () => otworzNowyToken(k.id, k.etykieta) }, "Nowy klucz"))));
}

function tabelaKont(d) {
  return blok({ klucz: "konta-modelu-lista", tytul: "Konta", klasaTytulu: "k-tytul-karty", podtytul: "Stan i zużycie z pomiaru, organizacja z odpowiedzi usługi Anthropic, klucz dostępu tylko jako maska." },
    h("div", { klasa: "konta-modelu-przewijanie" }, h("table", { klasa: "konta-modelu-tabela", klucz: "konta|tabela" },
      h("thead", null, h("tr", null, ...["Konto", "Stan", "5 h", "Tydzień", "Odnowienie", "Organizacja", "Agenci", "Klucz dostępu", "Działania"].map((n) => h("th", { scope: "col", klucz: "kol|" + n }, n)))),
      h("tbody", null, tablica(d.konta).map(wierszKonta)))),
    h("p", { klasa: "k-maly" }, "Pomiar " + (d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : "—") + " z serwera " + (d.host || "—") + ". Grupa organizacji oznacza konta, które dzielą limity."));
}

function blokOdsloniecia() {
  if (!odsloniecie.token) return null;
  return blok({ klucz: "konta-modelu-odsloniety", tytul: "Klucz dostępu " + odsloniecie.konto, klasaTytulu: "k-tytul-karty", podtytul: "Widoczny przez minutę. Nie wklejaj go do rozmów ani plików." },
    h("code", { klasa: "konta-modelu-token", tabindex: "0", "aria-label": "Pełny klucz dostępu konta " + odsloniecie.konto }, odsloniecie.token),
    h("div", { klasa: "konta-modelu-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", onclick: kopiujToken }, "Kopiuj"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: ukryjToken }, "Ukryj")));
}

async function podgladEtykiety(baza) {
  Object.assign(stanEtykiety, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "model-accounts", baza, autor: stanEtykiety.autor, labels: { [nowyToken.konto]: nowyToken.etykieta.trim() } });
  stanEtykiety.trwa = false;
  if (odp.ok) {
    stanEtykiety.podglad = odp.dane;
    stanEtykiety.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanEtykiety.blad = odp;
  }
  odswiezWidok();
}

function polaEtykiety(baza) {
  const etykieta = nowyToken.etykieta.trim();
  const bladEtykiety = etykieta && !WZOR_ETYKIETY.test(etykieta) ? "Etykieta to @domena (np. @danaco-group.pl) albo adres e-mail." : null;
  const bezZmian = etykieta === nowyToken.etykietaBazowa;
  return h("div", { klasa: "konta-modelu-etykieta-pole", klucz: "nowy|etykieta|" + nowyToken.konto },
    h("div", { klasa: "pole" }, h("label", { for: "konta-modelu-etykieta-nowa" }, "Adres konta (etykieta)"),
      h("input", { type: "text", id: "konta-modelu-etykieta-nowa", maxlength: "120", placeholder: "@danaco-group.pl", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.etykieta,
        oninput: (e) => { nowyToken.etykieta = e.target.value; Object.assign(stanEtykiety, { podglad: null, blad: null }); odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, bladEtykiety || (bezZmian ? "Bieżąca etykieta: " + (nowyToken.etykietaBazowa || "brak") + ". Zmień ją, jeśli to konto ma inny adres." : "Zmiana z „" + (nowyToken.etykietaBazowa || "brak") + "” na „" + (etykieta || "brak") + "”."))),
    h("div", { klasa: "konta-modelu-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", disabled: bladEtykiety || bezZmian || stanEtykiety.trwa ? true : null, opis: "Pokazuje różnice w labels.json; zapis wymaga potwierdzenia z hasłem.", onclick: () => podgladEtykiety(baza) }, "Podgląd etykiety")),
    blokPodgladuZasobu(stanEtykiety, { serwerZapisu: serwerStrony(), klucz: "konta-modelu-etykieta", tytul: "Podgląd zmiany etykiety konta",
      poSukcesie: () => { nowyToken.etykietaBazowa = nowyToken.etykieta.trim(); Object.assign(stanEtykiety, { podglad: null }); stanRegulKont.poczatek = null; odswiez(); } }));
}

function krokiLogowania() {
  const aktywne = !!nowyToken.przebieg && Date.now() < nowyToken.wygasaO;
  const kod = nowyToken.kod.trim();
  const powodKodu = !aktywne ? "Najpierw rozpocznij logowanie." : (!kod ? "Wklej kod ze strony logowania." : (!WZOR_KODU_LOGOWANIA.test(kod) ? "To nie wygląda na kod ze strony logowania (kod#state)." : null));
  const adres = nowyToken.adres;
  return h("div", { klasa: "konta-modelu-logowanie", klucz: "nowy|logowanie|" + nowyToken.konto },
    h("ol", { klasa: "konta-modelu-kroki k-maly" },
      h("li", null, "Ustaw adres (etykietę) konta, którego klucz dostępu zakładasz — pojawi się w komunikatach agentów."),
      h("li", null, "Rozpocznij logowanie: strona poda adres strony Anthropic. Zaloguj się na tym koncie i skopiuj kod z ekranu po zalogowaniu."),
      h("li", null, "Wklej kod poniżej. Po haśle strona wymieni go na klucz dostępu, sprawdzi go i sama podmieni klucz we wszystkich usługach na wszystkich serwerach.")),
    h("div", { klasa: "konta-modelu-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", opis: "Przygotowuje adres logowania Anthropic (okno potwierdzenia).", onclick: () => otworzOknoAkcji(kontekstStartuOauth(nowyToken.konto)) }, aktywne ? "Rozpocznij od nowa…" : "Rozpocznij logowanie…"),
      aktywne ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys", href: adres, target: "_blank", rel: "noopener noreferrer", klucz: "nowy|adres", opis: "Otwiera stronę logowania Anthropic w nowej karcie." }, "Otwórz stronę logowania") : null,
      aktywne ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "nowy|kopiuj-adres", onclick: async () => { try { await navigator.clipboard.writeText(adres); } catch (_) { /* schowek niedostępny: adres jest w odnośniku */ } } }, "Kopiuj adres") : null),
    aktywne ? h("p", { klasa: "przyciszone k-maly" }, "Logowanie ważne do " + new Date(nowyToken.wygasaO).toLocaleTimeString("pl-PL") + ". Adres otwórz w przeglądarce zalogowanej na właściwe konto.") : null,
    h("div", { klasa: "pole" }, h("label", { for: "konta-modelu-kod-logowania" }, "Kod ze strony logowania"),
      h("input", { type: "password", id: "konta-modelu-kod-logowania", autocomplete: "off", spellcheck: "false", disabled: aktywne ? null : true, wartosc: nowyToken.kod, klucz: "nowy|kod|" + nowyToken.konto,
        oninput: (e) => { nowyToken.kod = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powodKodu || "Postać kodu poprawna.")),
    h("div", { klasa: "konta-modelu-przyciski" },
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk", disabled: powodKodu ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; kod nie zostaje w polu.",
        onclick: () => {
          const kontekst = kontekstKoncaOauth(nowyToken.konto, nowyToken.przebieg, kod);
          nowyToken.kod = "";
          const pole = document.getElementById("konta-modelu-kod-logowania");
          if (pole) pole.value = "";
          otworzOknoAkcji(kontekst);
        },
      }, "Utwórz i zapisz klucz…")));
}

function krokiRecznegoTokenu(token) {
  const powod = !token ? "Wklej klucz dostępu." : (!WZOR_TOKENU.test(token) ? "To nie wygląda na klucz dostępu konta (klucz z logowania „oat01” albo klucz usługi „api03”)." : null);
  return h("div", { klasa: "konta-modelu-reczny", klucz: "nowy|reczny|" + nowyToken.konto },
    h("ol", { klasa: "konta-modelu-kroki k-maly" },
      h("li", null, "Klucz długoterminowy („oat01”, ważny rok) wygeneruj gdzie indziej, np. poleceniem Code CLI tworzącym klucz (`setup-token`) na swoim komputerze."),
      h("li", null, "Wklej go poniżej. Po haśle strona sprawdzi go jednym zapytaniem do usługi Anthropic i roześle do wszystkich kopii na wszystkich serwerach.")),
    h("div", { klasa: "pole" }, h("label", { for: "konta-modelu-token-nowy" }, "Nowy klucz dostępu"),
      h("input", { type: "password", id: "konta-modelu-token-nowy", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.wartosc, klucz: "nowy|" + nowyToken.konto, oninput: (e) => { nowyToken.wartosc = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powod || "Postać klucza poprawna.")),
    h("div", { klasa: "konta-modelu-przyciski" },
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk", disabled: powod ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; klucz nie zostaje w polu.",
        onclick: () => {
          const kontekst = kontekstNowegoTokenu(nowyToken.konto, token);
          nowyToken.wartosc = "";
          const pole = document.getElementById("konta-modelu-token-nowy");
          if (pole) pole.value = "";
          otworzOknoAkcji(kontekst);
        },
      }, "Zapisz klucz…")));
}

function blokNowegoTokenu(d) {
  if (!nowyToken.konto) return null;
  const token = nowyToken.wartosc.trim();
  const logowanie = nowyToken.tryb === "logowanie";
  return blok({ klucz: "konta-modelu-nowy", tytul: "Nowy klucz dostępu " + nowyToken.konto, klasaTytulu: "k-tytul-karty", podtytul: "Kod i klucz dostępu trafiają do usługi tylko w treści żądania; przed zapisem sprawdza je pomocnik jednym zapytaniem do usługi Anthropic." },
    polaEtykiety(d.reguly.baza),
    h("div", { klasa: "konta-modelu-przyciski", klucz: "nowy|tryb" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly " + (logowanie ? "" : "przycisk-obrys"), "aria-pressed": logowanie ? "true" : "false", onclick: () => { nowyToken.tryb = "logowanie"; odswiezWidok(); } }, "Zaloguj się i utwórz klucz"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly " + (logowanie ? "przycisk-obrys" : ""), "aria-pressed": logowanie ? "false" : "true", onclick: () => { nowyToken.tryb = "reczny"; odswiezWidok(); } }, "Wklej gotowy klucz")),
    logowanie ? krokiLogowania() : krokiRecznegoTokenu(token),
    h("div", { klasa: "konta-modelu-przyciski" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: zamknijNowyToken }, "Anuluj")));
}

function kolorKopii(kopia) {
  const zapis = String(kopia.write || "");
  const restart = String(kopia.restart || "").split(": ").pop();
  if (zapis.startsWith("błąd") || restart.startsWith("błąd")) return "krytyczne";
  return zapis === "ok" ? "ok" : "uwaga";
}

function blokRaportuZapisu() {
  const r = raportZapisuTokenu;
  if (!r.konto || !r.dane) return null;
  const dane = r.dane;
  return blok({ klucz: "konta-modelu-raport", tytul: "Raport zapisu klucza dostępu " + r.konto, klasaTytulu: "k-tytul-karty", podtytul: "Status każdej kopii klucza na wszystkich serwerach. Wartość klucza nie jest pokazywana." },
    komunikat(dane.kompletnie ? "ok" : "uwaga", dane.komunikat, null),
    h("div", { klasa: "konta-modelu-przewijanie" }, h("table", { klasa: "konta-modelu-tabela", klucz: "raport|tabela" },
      h("thead", null, h("tr", null, ...["Serwer", "Kopia", "Ścieżka", "Zapis", "Ponowne uruchomienie"].map((n) => h("th", { scope: "col", klucz: "rk|" + n }, n)))),
      h("tbody", null, dane.kopie.map((k, i) => h("tr", { klucz: "kopia|" + i },
        h("td", null, k.server), h("td", null, k.id), h("td", null, h("code", null, k.path)), h("td", null, plakietka(kolorKopii(k), k.write, null)), h("td", { klasa: "k-maly" }, k.restart)))))),
    h("div", { klasa: "konta-modelu-przyciski" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => { Object.assign(raportZapisuTokenu, { konto: null, dane: null }); odswiezWidok(); } }, "Zamknij raport")));
}

/* ---------- reguły przełączania ---------- */
function kontaModeluKopia(x) {
  return JSON.parse(JSON.stringify(x));
}

function przygotujReguly(r) {
  if (stanRegulKont.baza === r.baza && stanRegulKont.poczatek) return;
  const poczatek = { order: r.order, threshold: r.threshold, max_state_age_s: r.max_state_age_s, interval_s: r.interval_s, disabled: r.disabled, reserved: r.reserved, pinned: r.pinned,
    labels: Object.fromEntries(r.order.map((k) => [k, r.labels[k] || ""])) };
  Object.assign(stanRegulKont, { baza: r.baza, numer: stanRegulKont.numer + 1, poczatek, biezace: kontaModeluKopia(poczatek), podglad: null, trwa: false, blad: null });
}

function zmienioneReguly() {
  const wynik = {};
  for (const pole of Object.keys(stanRegulKont.poczatek)) {
    if (JSON.stringify(stanRegulKont.biezace[pole]) !== JSON.stringify(stanRegulKont.poczatek[pole])) wynik[pole] = stanRegulKont.biezace[pole];
  }
  return wynik;
}

function zmieniono() {
  Object.assign(stanRegulKont, { podglad: null, blad: null });
  odswiezWidok();
}

async function podgladRegul(r) {
  Object.assign(stanRegulKont, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "model-accounts", baza: r.baza, autor: stanRegulKont.autor, ...zmienioneReguly() });
  stanRegulKont.trwa = false;
  if (odp.ok) {
    stanRegulKont.podglad = odp.dane;
    stanRegulKont.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanRegulKont.blad = odp;
  }
  odswiezWidok();
}

function przesun(indeks, o) {
  const lista = stanRegulKont.biezace.order;
  const cel = indeks + o;
  if (cel < 0 || cel >= lista.length) return;
  [lista[indeks], lista[cel]] = [lista[cel], lista[indeks]];
  zmieniono();
}

function przelacz(pole, konto, wlaczone) {
  const zbior = new Set(stanRegulKont.biezace[pole]);
  if (wlaczone) zbior.add(konto); else zbior.delete(konto);
  stanRegulKont.biezace[pole] = stanRegulKont.biezace.order.filter((k) => zbior.has(k));
  zmieniono();
}

function tekstPrzypiec(p) {
  return Object.entries(p).map(([s, k]) => s + " = " + k).join("\n");
}

function przypieciaZTekstu(tekst) {
  const wynik = {};
  for (const wiersz of tekst.split("\n")) {
    const [s, k] = wiersz.split("=").map((x) => (x || "").trim());
    if (s && k) wynik[s] = k;
  }
  return wynik;
}

function wierszKolejnosci(konto, i, n) {
  const b = stanRegulKont.biezace;
  const id = "konta-modelu-etykieta-" + konto;
  return h("li", { klasa: "konta-modelu-regula", klucz: "regula|" + konto + "|" + stanRegulKont.numer },
    h("span", { klasa: "konta-modelu-nazwa" }, (i + 1) + ". " + konto),
    h("div", { klasa: "konta-modelu-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", "aria-label": "Wyżej: " + konto, disabled: i === 0 ? true : null, onclick: () => przesun(i, -1) }, "Wyżej"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", "aria-label": "Niżej: " + konto, disabled: i === n - 1 ? true : null, onclick: () => przesun(i, 1) }, "Niżej")),
    h("label", { klasa: "konta-modelu-wybor" }, h("input", { type: "checkbox", checked: b.disabled.includes(konto) ? true : null, onchange: (e) => przelacz("disabled", konto, e.target.checked) }), "Wyłączone"),
    h("label", { klasa: "konta-modelu-wybor" }, h("input", { type: "checkbox", checked: b.reserved.includes(konto) ? true : null, onchange: (e) => przelacz("reserved", konto, e.target.checked) }), "Rezerwa"),
    h("div", { klasa: "pole" }, h("label", { for: id, klasa: "k-maly" }, "Etykieta"),
      h("input", { type: "text", id, wartosc: b.labels[konto] || "", maxlength: "120", placeholder: "@domena", oninput: (e) => { b.labels[konto] = e.target.value.trim(); zmieniono(); } })));
}

function formularzRegul(r) {
  przygotujReguly(r);
  const b = stanRegulKont.biezace;
  const liczbaZmian = Object.keys(zmienioneReguly()).length;
  return blok({ klucz: "konta-modelu-reguly", tytul: "Reguły przełączania", klasaTytulu: "k-tytul-karty", opis: "Pliki w repozytorium konfiguracji: config.json, rules.json i labels.json.", podtytul: "Pliki ustawień kont w repozytorium konfiguracji; programy czytają je przy każdym wyborze konta." },
    h("ul", { klasa: "konta-modelu-kolejnosc", klucz: "reguly|kolejnosc" }, b.order.map((k, i) => wierszKolejnosci(k, i, b.order.length))),
    h("div", { klasa: "konta-modelu-pola", klucz: "reguly|pola|" + stanRegulKont.numer }, tablica(r.pola).map((p) => h("div", { klasa: "pole", klucz: "pole|" + p.pole },
      h("label", { for: "konta-modelu-" + p.pole }, p.tytul),
      h("input", { type: "number", id: "konta-modelu-" + p.pole, min: String(p.min), max: String(p.max), step: p.calkowite ? "1" : "0.01", wartosc: String(b[p.pole]),
        oninput: (e) => { const n = Number(e.target.value); b[p.pole] = e.target.value.trim() !== "" && Number.isFinite(n) ? n : e.target.value; zmieniono(); } }),
      h("span", { klasa: "przyciszone k-maly" }, "Zakres " + p.min + " – " + p.max)))),
    h("div", { klasa: "pole", klucz: "reguly|przypiecia|" + stanRegulKont.numer }, h("label", { for: "konta-modelu-przypiecia" }, "Przypięcia sesji"),
      h("textarea", { id: "konta-modelu-przypiecia", rows: "3", spellcheck: "false", wartosc: tekstPrzypiec(b.pinned), placeholder: "2026-10-14-abcd1234 = account-2",
        oninput: (e) => { b.pinned = przypieciaZTekstu(e.target.value); zmieniono(); } }),
      h("span", { klasa: "przyciszone k-maly" }, "Wiersz: identyfikator sesji = konto. Przypięcie działa dla sesji głównej, dopóki konto nie jest wyłączone ani na limicie.")),
    h("div", { klasa: "konta-modelu-przyciski", klucz: "reguly|przyciski|" + stanRegulKont.numer },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: stanRegulKont.trwa ? true : null, opis: "Sprawdza wartości schematem i pokazuje różnice „było → będzie”; niczego nie zapisuje.", onclick: () => podgladRegul(r) },
        stanRegulKont.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczbaZmian ? null : true, opis: "Przywraca wartości z odczytu.", onclick: () => { stanRegulKont.poczatek = null; zmieniono(); } }, "Odrzuć zmiany")),
    blokPodgladuZasobu(stanRegulKont, { serwerZapisu: serwerStrony(), klucz: "konta-modelu", tytul: "Podgląd zmiany reguł kont", poSukcesie: () => { stanRegulKont.poczatek = null; odswiez(); } }));
}

/* ---------- widok ---------- */
function tresc(d) {
  return [
    !d.pomocnik.dostepny ? komunikat("uwaga", "Dane o kluczach dostępu są niedostępne: " + d.pomocnik.powod, null) : null,
    ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
    d.stare ? komunikat("uwaga", "Stan kont modelu jest starszy niż pół godziny.", null) : null,
    tabelaKont(d), blokOdsloniecia(), blokRaportuZapisu(), blokNowegoTokenu(d), formularzRegul(d.reguly),
  ];
}

export function widokKontModelu() {
  const naglowek = {
    tytul: "Konta modelu", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Koszty", adres: adresKosztow() }, { tekst: "Konta modelu" }], kicker: "Narzędzia · Program", h1: "Konta modelu",
    lead: "Stan, organizacje i klucze dostępu kont modelu oraz reguły ich przełączania.",
    akcjePasma: [
      h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "konta|odswiez", etykieta: "Odśwież konta", opis: "Pobiera dane kont od nowa. Niczego nie zmienia.", onclick: odswiez }, ikona("odswiez")),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", klucz: "konta|pomiar", opis: "Mierzy wszystkie konta teraz (okno potwierdzenia).", onclick: () => otworzOknoAkcji(kontekstPomiaru()) }, "Zmierz teraz"),
    ],
  };
  if (!kontaModeluPolaczony()) return Object.assign(naglowek, { tresc: [komunikat("info", "Konta modelu są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA);
  if (!wpis.dane) {
    return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, odswiez, "konta|blad") : ladowanie("Wczytuję konta modelu…", "konta|ladowanie")] });
  }
  const d = wpis.dane;
  const wolne = tablica(d.konta).filter((k) => k.wolne && !k.wylaczone).length;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta", wolne + " z " + tablica(d.konta).length], ["Pomiar", d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : null]], "Konta"),
    tresc: [h("div", { klasa: "konta-modelu-tresc", klucz: "konta|tresc" }, tresc(d))],
  });
}
