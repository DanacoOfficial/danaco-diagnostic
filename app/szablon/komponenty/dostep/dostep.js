import { app } from "../../wspolne/stale.js";
import { dataGodzina, pobierz, tablica, tekstLub, wiek } from "../../wspolne/formatowanie.js";
import { wylaczony } from "../../wspolne/serwery.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { sciezkaPoprawna } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { formularzZarzadzania, poleWyboru } from "../../wspolne/zarzadzanie.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, otworzOknoAkcji, zadanieUslugi } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";

/* ---------- Dostęp: klucze SSH, ustawienia SSH i tunel ---------- */
const POZIOMY_DOSTEPU = { ok: "W porządku", uwaga: "Uwaga", krytyczne: "Do naprawy", info: "Informacja" };

const STANY_KLUCZA = { ok: ["ok", "W porządku"], brakuje: ["krytyczne", "Brakuje"], obcy: ["uwaga", "Obcy"], zmienione: ["krytyczne", "Zmienione opcje"], "bez-wzorca": ["neutralna", "Bez wzorca"] };

const STANY_PLIKU_SSH = { ok: ["ok", "Zgodny"], brakuje: ["krytyczne", "Brakuje"], zmieniony: ["uwaga", "Zmieniony"], "spoza-wzorca": ["info", "Spoza wzorca"], "bez-wzorca": ["neutralna", "Bez wzorca"] };

const STANY_POLACZENIA_TUNELU = { ok: ["ok", "Działa"], stare: ["uwaga", "Stare"], brak: ["krytyczne", "Brak"] };

const NAZWY_CZESCI_DOSTEPU = { klucze: "klucze logowania", sshd: "ustawienia SSH", tunel: "tunel" };

const ODSWIEZANIE_DOSTEPU_MS = 60000;

const LIMIT_DOSTEPU_MS = 70000;

const KONTEKSTY_DOSTEPU = {
  "zapamietaj-wzorzec-dostepu": {
    tytul: "Zapamiętać obecny dostęp jako wzorzec?", przycisk: "Zapamiętaj wzorzec",
    ryzyko: { poziom: "srednie", powod: "Wzorzec decyduje o tym, co „Przywróć dostęp” uzna za poprawne; sam zapis niczego na serwerze nie zmienia." },
    cofniecie: "Poprzedni wzorzec zostaje zastąpiony; nowy można zapamiętać jeszcze raz z innego stanu.",
    coSieStanie: ["Zapisane zostaną klucze logowania, ustawienia SSH i lista połączeń tunelu widoczne teraz."],
  },
  "przywroc-dostep": {
    tytul: "Przywrócić dostęp?", przycisk: "Przywróć dostęp",
    ryzyko: { poziom: "srednie", powod: "Zmienia pliki kluczy i ustawień SSH, ale tylko do stanu zapamiętanego jako poprawny." },
    cofniecie: "Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie przywracania.",
    coSieStanie: ["Naprawione zostaną tylko różnice ze wzorcem. Obcych kluczy to nie usuwa."],
  },
  "przywroc-klucze-ssh": {
    tytul: "Przywrócić klucze logowania?", przycisk: "Przywróć klucze",
    ryzyko: { poziom: "srednie", powod: "Zmienia pliki kluczy logowania (authorized_keys), ale tylko do stanu zapamiętanego jako poprawny." },
    cofniecie: "Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie zapisu.",
    coSieStanie: ["Brakujące klucze zostaną dopisane, a opcje i prawa plików poprawione. Obcych kluczy to nie usuwa."],
  },
  "uruchom-ponownie-tunel": {
    tytul: "Uruchomić tunel ponownie?", przycisk: "Uruchom tunel ponownie",
    ryzyko: { poziom: "niskie", powod: "Przerywa połączenia przez tunel tylko na chwilę." },
    cofniecie: "Tunel odtwarza się z tych samych plików ustawień.",
    coSieStanie: ["Ustawienia sieci zostaną przeładowane, a gdy to nie wystarczy, interfejs tunelu powstanie od nowa."],
  },
  "usun-obcy-klucz": {
    tytul: "Usunąć obcy klucz?", przycisk: "Usuń klucz",
    ryzyko: { poziom: "wysokie", powod: "Odcina każdego, kto loguje się tym kluczem." },
    cofniecie: "Nie. Klucza nie da się odzyskać z tej strony.",
    coSieStanie: ["Klucz zniknie z pliku logowania konta."],
  },
};

KONTEKSTY_DOSTEPU["dodaj-klucz-ssh"] = {
  tytul: "Dodać klucz SSH?", przycisk: "Dodaj klucz",
  ryzyko: { poziom: "wysokie", powod: "Klucz daje pełny dostęp do konta tym, którzy mają jego część prywatną." },
  cofniecie: "Klucz można usunąć w obszarze Dostęp, o ile nie należy do wzorca.",
  coSieStanie: ["Klucz zostanie dopisany do pliku logowania wybranego konta."],
};

const FORMULARZ_NOWEGO_KLUCZA = { konto: "", klucz: "" };

const WZOR_KLUCZA_PUBLICZNEGO = /(?:^|\s)(?:ssh-|ecdsa-|sk-)[a-z0-9@.-]+\s+[A-Za-z0-9+/]{20,}={0,3}(?:\s|$)/;

export function kontekstDostepu(akcja, serwer, cel, fakty) {
  return Object.assign({ serwer, akcja, cel: cel || {}, kicker: "Dostęp", tytulSukcesu: "Gotowe", tytulBledu: "Nie wykonano", fakty: fakty || [["Serwer", serwer]], ostrzezenia: [] }, KONTEKSTY_DOSTEPU[akcja]);
}

function wpisDostepu(serwer) {
  if (!app.dostep[serwer]) app.dostep[serwer] = { dane: null, blad: null, trwa: false, pobrano: 0 };
  return app.dostep[serwer];
}

export function pobierzDostepGdyPotrzebny(t, wymus) {
  const potrzebny = t && (t.widok === "serwer" || (t.widok === "obszar" && t.obszar === "dostep"));
  if (!potrzebny || !app.sesja || app.tryb !== "na-zywo" || !app.adres) return;
  if (wylaczony(pobierz(app.stan, "serwery", t.serwer))) return;
  const wpis = wpisDostepu(t.serwer);
  if (wpis.trwa || (!wymus && Date.now() - wpis.pobrano < ODSWIEZANIE_DOSTEPU_MS)) return;
  wpis.trwa = true;
  zadanieUslugi("/api/dostep/sprawdz", { serwer: t.serwer }, LIMIT_DOSTEPU_MS).then((r) => {
    wpis.trwa = false;
    wpis.pobrano = Date.now();
    if (r.siec && r.dane && r.dane.ok === true && r.dane.dostep && typeof r.dane.dostep === "object") {
      wpis.dane = r.dane.dostep;
      wpis.blad = null;
    } else {
      const b = bladZOdpowiedzi(r);
      if (b.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
      wpis.blad = b.komunikat || "Nie udało się sprawdzić dostępu.";
    }
    if (app.dostep[t.serwer] === wpis) odswiezWidok();
  });
}

export function ocenaObszaruDostep(ctx) {
  const w = app.dostep[ctx.nazwa];
  if (!w || !w.dane) return { poziom: "neutralna", fakt: w && w.blad ? "Nie udało się sprawdzić dostępu" : "Klucze, SSH i tunel" };
  const zle = tablica(w.dane.wiersze).filter((x) => x && (x.poziom === "krytyczne" || x.poziom === "uwaga"));
  if (!zle.length) return { poziom: "ok", fakt: "Klucze, SSH i tunel w porządku" };
  return { poziom: zle.some((x) => x.poziom === "krytyczne") ? "krytyczne" : "uwaga", fakt: zle.map((x) => x.nazwa + ": " + x.tekst).join("; ") };
}

function skrotOdcisku(odcisk) {
  const t = String(odcisk || "");
  return t.length > 24 ? t.slice(0, 14) + "…" + t.slice(-6) : t;
}

function tabelaKluczyDostepu(konto, ctx) {
  const klucze = tablica(konto.klucze);
  if (!klucze.length) return pustyKomunikat(konto.jest ? "Plik kluczy tego konta jest pusty." : "Konto nie ma pliku kluczy.", "info");
  return h("div", { klasa: "tabela-plikow-ramka", klucz: "dostep|klucze|" + konto.konto }, h("table", { klasa: "tabela-plikow" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Klucz"), h("th", { scope: "col" }, "Stan"))),
    h("tbody", null, klucze.map((k, i) => {
      const [poziom, tekst] = STANY_KLUCZA[k.stan] || ["neutralna", String(k.stan)];
      const usun = k.stan === "obcy"
        ? h("button", {
          type: "button", klasa: "link-akcji link-akcji-niebezpieczny", opis: OPISY.przyciski.dostepUsunKlucz, "aria-disabled": ctx.blokada ? "true" : null,
          "aria-label": "Usuń obcy klucz " + k.etykieta + " z konta " + konto.konto,
          onclick: () => { if (ctx.blokada) powiadom(ctx.blokada, "info"); else otworzOknoAkcji(kontekstDostepu("usun-obcy-klucz", ctx.nazwa, { konto: konto.konto, odcisk: k.odcisk })); },
        }, "Usuń obcy klucz")
        : null;
      return h("tr", { klucz: "dostep|klucz|" + konto.konto + "|" + k.odcisk + "|" + i },
        h("td", null, h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(k.etykieta, "—")),
          h("span", { klasa: "tabela-plikow-cel-dowiazania", opis: String(k.odcisk || "") }, (k.ogranicza_adres ? "Tylko z wybranych adresów" : "Z każdego adresu") + " · " + skrotOdcisku(k.odcisk))),
        h("td", null, plakietka(poziom, tekst), usun ? h("div", null, usun) : null));
    }))));
}

function blokKluczyDostepu(d, ctx) {
  const konta = tablica(d.klucze && d.klucze.konta);
  return blok({ klucz: "dostep-klucze", kicker: "Klucze logowania", tytul: "Kto może się zalogować", opis: "Klucze z plików kluczy logowania (authorized_keys) kont root, danaco-official i danaco-agent, porównane ze wzorcem." },
    konta.length ? konta.map((konto) => h("div", { klasa: "dostep-konto", klucz: "dostep|konto|" + konto.konto },
      h("h3", { klasa: "k-tytul-karty" }, "Konto " + konto.konto),
      sciezkiKluczyKonta(ctx, konto),
      tablica(konto.prawa).map((p, i) => komunikat("krytyczne", p, null)),
      tabelaKluczyDostepu(konto, ctx))) : pustyKomunikat("Na tym serwerze nie ma kont root, danaco-official ani danaco-agent.", "info"));
}

function sciezkiKluczyKonta(ctx, konto) {
  if (!sciezkaPoprawna(konto.plik)) return null;
  return h("div", { klasa: "formularz-zarzadzania-sciezka-pliku", klucz: "dostep|sciezki|" + konto.konto },
    h("span", { klasa: "k-maly formularz-zarzadzania-k-maly" }, "Plik kluczy:"),
    elementSciezki(ctx.nazwa, konto.plik, { rodzaj: "plik", zwarty: true, etykieta: "plik kluczy konta " + konto.konto, klucz: "dostep-klucze" }),
    sciezkaPoprawna(konto.katalog_ssh) ? elementSciezki(ctx.nazwa, konto.katalog_ssh, { zwarty: true, etykieta: "katalog .ssh konta " + konto.konto, klucz: "dostep-ssh" }) : null);
}

function blokDodaniaKlucza(d, ctx) {
  const konta = tablica(d.klucze && d.klucze.konta).map((x) => x.konto);
  const f = formularzZarzadzania("nowy-klucz|" + ctx.nazwa, FORMULARZ_NOWEGO_KLUCZA);
  if (!konta.includes(f.konto)) f.konto = konta.length ? konta[0] : "";
  const klucz = f.klucz.trim();
  let powod = ctx.blokada;
  if (!powod && !konta.length) powod = "Na tym serwerze nie ma kont root, danaco-official ani danaco-agent.";
  if (!powod && !klucz) powod = "Wklej wiersz klucza publicznego.";
  if (!powod && /[\r\n]/.test(klucz)) powod = "Wklej dokładnie jeden wiersz klucza publicznego.";
  if (!powod && !WZOR_KLUCZA_PUBLICZNEGO.test(klucz)) powod = "To nie wygląda na klucz publiczny SSH (np. ssh-ed25519 AAAA… komentarz).";
  const idPola = "zarz-klucz-ssh";
  return blok({ klucz: "dostep-nowy-klucz", kicker: "Nowy klucz", tytul: "Dodaj klucz SSH", podtytul: "Klucz publiczny trafia na koniec pliku kluczy logowania (authorized_keys) wybranego konta. Kto ma pasujący klucz prywatny, zaloguje się na to konto bez hasła." },
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "dostep|formularz-klucza", onsubmit: (e) => { e.preventDefault(); } },
      poleWyboru({ klucz: "konto-klucza", etykieta: "Konto", wartosc: f.konto, opis: OPISY.zarzadzanie.pola.kontoKlucza, opcje: konta.length ? konta.map((n) => [n, n]) : [["", "brak kont"]], zmiana: (v) => { f.konto = v; odswiezWidok(); } }),
      h("div", { klasa: "formularz-zarzadzania-pole-klucza", klucz: "dostep|pole-klucza" },
        h("label", { for: idPola }, "Klucz publiczny"),
        h("textarea", { id: idPola, klucz: "dostep|wejscie-klucza", rows: "4", spellcheck: "false", autocomplete: "off", autocapitalize: "off", wartosc: f.klucz, opis: OPISY.zarzadzanie.pola.kluczPubliczny, oninput: (e) => { f.klucz = e.target.value; odswiezWidok(); } })),
      przyciskAkcji({
        klucz: "dostep|klucz|dodaj", tekst: "Dodaj klucz", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Dodaj klucz SSH do konta " + f.konto + " na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.przyciski.dostepDodajKlucz,
        dziala: () => otworzOknoAkcji(kontekstDostepu("dodaj-klucz-ssh", ctx.nazwa, { konto: f.konto, klucz }, [["Serwer", ctx.nazwa], ["Konto", f.konto]])),
      })));
}

function blokUstawienDostepu(d, ctx) {
  const sshd = d.sshd || {};
  const pliki = tablica(sshd.pliki);
  const katalog = sciezkaPoprawna(sshd.katalog) ? sshd.katalog : null;
  return blok({ klucz: "dostep-sshd", kicker: "Usługa SSH", tytul: "Ustawienia SSH" },
    katalog ? h("div", { klasa: "formularz-zarzadzania-sciezka-pliku", klucz: "dostep|katalog-sshd" },
      h("span", { klasa: "k-maly formularz-zarzadzania-k-maly" }, "Katalog ustawień:"),
      elementSciezki(ctx.nazwa, katalog, { zwarty: true, etykieta: "katalog ustawień SSH", klucz: "dostep-sshd" })) : null,
    sshd.skladnia_ok === false ? komunikat("krytyczne", "Ustawienia SSH mają błąd składni: " + tekstLub(sshd.blad_skladni, "sprawdzenie ustawień SSH zgłosiło błąd") + ".") : null,
    sshd.nasluchuje === false ? komunikat("krytyczne", "Usługa SSH nie odpowiada na porcie 22.") : null,
    pliki.length
      ? h("div", { klasa: "tabela-plikow-ramka", klucz: "dostep|pliki-sshd" }, h("table", { klasa: "tabela-plikow" },
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Plik ustawień"), h("th", { scope: "col" }, "Stan"))),
        h("tbody", null, pliki.map((p) => {
          const [poziom, tekst] = STANY_PLIKU_SSH[p.stan] || ["neutralna", String(p.stan)];
          const sciezka = katalog ? katalog + "/" + p.nazwa : null;
          return h("tr", { klucz: "dostep|plik|" + p.nazwa },
            h("td", null, h("span", { klasa: "mono tabela-mono" }, p.nazwa), sciezka && p.stan !== "brakuje" ? elementSciezki(ctx.nazwa, sciezka, { rodzaj: "plik", zwarty: true, etykieta: "plik ustawień SSH " + p.nazwa, klucz: "dostep-sshd" }) : null),
            h("td", null, plakietka(poziom, tekst)));
        }))))
      : pustyKomunikat("Nie ma plików ustawień SSH zarządzanych przez Danaco.", "info"));
}

function blokTuneluDostepu(d, ctx) {
  const t = d.tunel || {};
  const peery = tablica(t.peery);
  return blok({ klucz: "dostep-tunel", kicker: "Sieć prywatna", tytul: "Tunel " + tekstLub(t.interfejs, "danaco-vrack") },
    tablica(t.problemy).map((p) => komunikat("krytyczne", p, null)),
    peery.length
      ? h("div", { klasa: "tabela-plikow-ramka", klucz: "dostep|peery" }, h("table", { klasa: "tabela-plikow tabela-plikow-zawijana" },
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Połączenie z"), h("th", { scope: "col" }, "Ostatnie uzgodnienie"), h("th", { scope: "col" }, "Stan"))),
        h("tbody", null, peery.map((p, i) => {
          const [poziom0, tekst] = STANY_POLACZENIA_TUNELU[p.stan] || ["neutralna", String(p.stan)];
          const poziom = p.nazwa === "komputer" && poziom0 !== "ok" ? "info" : poziom0;
          return h("tr", { klucz: "dostep|peer|" + (p.nazwa || p.adres) + "|" + i },
            h("td", null, tekstLub(p.nazwa, tekstLub(p.adres, "nieznany węzeł"))),
            h("td", null, p.wiek_s === null || p.wiek_s === undefined ? "Brak" : wiek(p.wiek_s) + " temu"),
            h("td", null, plakietka(poziom, tekst)));
        }))))
      : null,
    h("div", { klasa: "dostep-przyciski", klucz: "dostep|tunel|przyciski" }, przyciskAkcji({
      klucz: "dostep|tunel|restart", tekst: "Uruchom tunel ponownie", maly: false, wariant: "przycisk-obrys",
      dostepna: !ctx.blokada && t.skonfigurowany !== false, powodBlokady: ctx.blokada || "Na tym serwerze nie ma tunelu prywatnego.", opis: OPISY.przyciski.dostepTunel,
      etykietaDostepna: "Uruchom tunel ponownie na serwerze " + ctx.nazwa,
      dziala: () => otworzOknoAkcji(kontekstDostepu("uruchom-ponownie-tunel", ctx.nazwa)),
    })));
}

export function trescDostep(ctx) {
  const w = wpisDostepu(ctx.nazwa);
  const d = w.dane;
  const wzorzec = !!(d && d.wzorzec && d.wzorzec.jest);
  const doNaprawy = d ? tablica(d.do_naprawy) : [];
  let powodPrzywracania = ctx.blokada;
  if (!powodPrzywracania && !d) powodPrzywracania = "Najpierw sprawdź dostęp.";
  if (!powodPrzywracania && !wzorzec) powodPrzywracania = "Najpierw zapamiętaj obecny dostęp jako wzorzec.";
  if (!powodPrzywracania && !doNaprawy.length) powodPrzywracania = "Dostęp zgadza się ze wzorcem — nie ma czego przywracać.";
  const przyciski = h("div", { klasa: "dostep-przyciski", klucz: "dostep|przyciski" },
    przyciskAkcji({
      klucz: "dostep|przywroc", tekst: "Przywróć dostęp", maly: false, wariant: "przycisk-duzy", dostepna: !powodPrzywracania, powodBlokady: powodPrzywracania,
      opis: powodPrzywracania ? "Niedostępne: " + powodPrzywracania : OPISY.przyciski.dostepPrzywroc, etykietaDostepna: "Przywróć dostęp na serwerze " + ctx.nazwa,
      dziala: () => otworzOknoAkcji(kontekstDostepu("przywroc-dostep", ctx.nazwa)),
    }),
    przyciskAkcji({
      klucz: "dostep|sprawdz", tekst: w.trwa ? "Sprawdzam…" : "Sprawdź dostęp", maly: false, wariant: "przycisk-obrys", dostepna: !w.trwa && !ctx.niedostepny,
      powodBlokady: w.trwa ? "Sprawdzanie już trwa." : ctx.blokada, opis: OPISY.przyciski.dostepSprawdz, etykietaDostepna: "Sprawdź dostęp serwera " + ctx.nazwa,
      dziala: () => { pobierzDostepGdyPotrzebny(app.trasa, true); odswiezWidok(); },
    }),
    przyciskAkcji({
      klucz: "dostep|zapamietaj", tekst: "Zapamiętaj obecny dostęp jako wzorzec", maly: false, wariant: "przycisk-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.przyciski.dostepZapamietaj, etykietaDostepna: "Zapamiętaj obecny dostęp serwera " + ctx.nazwa + " jako wzorzec",
      dziala: () => otworzOknoAkcji(kontekstDostepu("zapamietaj-wzorzec-dostepu", ctx.nazwa)),
    }));
  if (!d) {
    return {
      statystyki: [],
      tresc: [blok({ klucz: "dostep-stan", kicker: "Stan", tytul: "Dostęp serwera " + ctx.nazwa },
        w.blad ? komunikat("uwaga", w.blad) : h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Sprawdzam dostęp…"), przyciski)],
    };
  }
  const wiersze = tablica(d.wiersze);
  const wiersz = (id0) => wiersze.find((x) => x.id === id0) || null;
  const statystykaWiersza = (id0, etykieta) => {
    const x = wiersz(id0);
    return { etykieta, wartosc: x ? POZIOMY_DOSTEPU[x.poziom] || "—" : "—", slowna: true };
  };
  return {
    statystyki: [
      statystykaWiersza("klucze", "Klucze logowania"), statystykaWiersza("sshd", "Usługa SSH"), statystykaWiersza("tunel", "Tunel"),
      { etykieta: "Wzorzec", wartosc: wzorzec ? "Zapamiętany" : "Brak", slowna: true, kontekst: wzorzec ? dataGodzina(d.wzorzec.zapisano) : null },
    ],
    tresc: [
      blok({ klucz: "dostep-stan", kicker: "Stan", tytul: "Dostęp serwera " + ctx.nazwa },
        w.blad ? komunikat("uwaga", w.blad) : null,
        h("dl", { klasa: "fakty-wiersze" }, wiersze.map((x) => h("div", { klucz: "dostep|wiersz|" + x.id },
          h("dt", null, x.nazwa), h("dd", null, plakietka(x.poziom, POZIOMY_DOSTEPU[x.poziom] || "Informacja"), " ", x.tekst)))),
        doNaprawy.length ? h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "dostep|do-naprawy" }, "Do przywrócenia: " + doNaprawy.map((c) => NAZWY_CZESCI_DOSTEPU[c] || c).join(", ") + ".") : null,
        przyciski,
        d.sprawdzono ? h("p", { klasa: "przyciszone", klucz: "dostep|sprawdzono" }, "Sprawdzono " + dataGodzina(d.sprawdzono)) : null),
      blokKluczyDostepu(d, ctx),
      blokDodaniaKlucza(d, ctx),
      blokUstawienDostepu(d, ctx),
      blokTuneluDostepu(d, ctx),
    ],
  };
}
