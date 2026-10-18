// Testy pamięci odczytów Danaco Config (config-dane.js) z podmienionymi zależnościami przeglądarkowymi: brak pętli żądań po błędzie katalogu i zasada „ostatnie żądanie wygrywa” w historii.
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

const stan = { app: { sesja: "s", tryb: "na-zywo", adres: "http://probny" }, zadania: [], odswiezenia: 0, poOdswiezeniu: null };
globalThis.__zaslepkiConfig = stan;

const MODULY = {
  "./stale.js": "export const app = globalThis.__zaslepkiConfig.app;",
  "./komunikacja.js": "export const zadanieJson = (adres, sciezka, opcje) => new Promise((rozwiaz) => globalThis.__zaslepkiConfig.zadania.push({ sciezka, rozwiaz }));",
  "./rysowanie-widoku.js": "export const odswiezWidok = () => { const s = globalThis.__zaslepkiConfig; s.odswiezenia += 1; if (s.poOdswiezeniu) s.poOdswiezeniu(); };",
  "../komponenty/okno-naprawy/okno-naprawy.js": "export const KOMUNIKATY_BLEDOW = { 'sesja-wygasla': 'Sesja wygasła.' }; export const bladZOdpowiedzi = (r) => ({ komunikat: 'Błąd ' + r.status, pomoc: null, kod: null });",
  "../komponenty/logowanie/logowanie.js": "export const wylogujLokalnie = () => {};",
};

registerHooks({
  resolve(specyfikator, kontekst, dalej) {
    if (/\/config-dane\.js\?/.test(kontekst.parentURL || "") && MODULY[specyfikator]) {
      return { url: "data:text/javascript," + encodeURIComponent(MODULY[specyfikator]), shortCircuit: true };
    }
    return dalej(specyfikator, kontekst);
  },
});

let numerModulu = 0;
const nowyModul = () => import("../../szablon/wspolne/config-dane.js?proba=" + ++numerModulu);
const po = () => new Promise((rozwiaz) => setImmediate(rozwiaz));
const BLAD = { status: 503, dane: null, siec: true };
const dobra = (dane) => ({ status: 200, dane: Object.assign({ ok: true }, dane), siec: true });

function wyzeruj() {
  stan.zadania.length = 0;
  stan.odswiezenia = 0;
  stan.poOdswiezeniu = null;
}

function odpowiedz(sciezkaCzesc, odp) {
  const nr = stan.zadania.findIndex((z) => z.sciezka.includes(sciezkaCzesc) && !z.rozwiazane);
  assert.notEqual(nr, -1, "brak oczekującego żądania " + sciezkaCzesc);
  stan.zadania[nr].rozwiazane = true;
  stan.zadania[nr].rozwiaz(odp);
}

const liczbaZadan = (czesc) => stan.zadania.filter((z) => z.sciezka.includes(czesc)).length;

test("błąd odczytu katalogu: jedno żądanie mimo ponownego rysowania widoku, ponowienie tylko z wymuszeniem", async () => {
  wyzeruj();
  const d = await nowyModul();
  const trasa = { widok: "danaco-config-miejsce", id: "a/b" };
  let rysowania = 0;
  stan.poOdswiezeniu = () => { if (++rysowania < 30) d.pobierzDaneConfig(trasa); };
  d.pobierzDaneConfig(trasa);
  odpowiedz("/miejsce?", dobra({ miejsce: {} }));
  odpowiedz("/raport", dobra({}));
  odpowiedz("/katalog", BLAD);
  await po();
  await po();
  assert.equal(liczbaZadan("/katalog"), 1, "katalog pobrano więcej niż raz");
  assert.equal(liczbaZadan("/miejsce?"), 1);
  assert.equal(d.katalogConfig().dane, null);
  assert.match(d.katalogConfig().blad, /503/);
  assert.equal(d.katalogConfig().trwa, false);

  d.pobierzKatalog(true);
  assert.equal(liczbaZadan("/katalog"), 2);
  odpowiedz("/katalog", dobra({ pola: [] }));
  await po();
  assert.equal(d.katalogConfig().blad, null);
  assert.deepEqual(d.katalogConfig().dane.pola, []);
  d.pobierzDaneConfig(trasa);
  assert.equal(liczbaZadan("/katalog"), 2, "udany odczyt nie jest powtarzany");
});

test("unieważnienie danych Config zeruje też katalog opcji: następny odczyt pobiera go ponownie (A09-19)", async () => {
  wyzeruj();
  const d = await nowyModul();
  d.pobierzKatalog(false);
  odpowiedz("/katalog", dobra({ pola: [{ pole: "model" }] }));
  await po();
  d.pobierzKatalog(false);
  assert.equal(liczbaZadan("/katalog"), 1, "dopóki nic się nie zmieniło, katalog jest z pamięci");
  d.uniewaznijDaneConfig();
  d.pobierzKatalog(false);
  assert.equal(liczbaZadan("/katalog"), 2, "po zapisie katalog (pliki opcji repozytorium) trzeba pobrać jeszcze raz");
  assert.deepEqual(d.katalogConfig().dane.pola, [{ pole: "model" }], "do czasu nowej odpowiedzi widok ma poprzedni katalog");
});

test("katalog w trakcie pobierania nie jest pobierany drugi raz, także z wymuszeniem", async () => {
  wyzeruj();
  const d = await nowyModul();
  d.pobierzKatalog(false);
  d.pobierzKatalog(true);
  d.pobierzKatalog(false);
  assert.equal(liczbaZadan("/katalog"), 1);
});

test("historia: zmiana filtra miejsca w trakcie pobierania uruchamia nowe żądanie, a późna odpowiedź starego nie nadpisuje wyniku", async () => {
  wyzeruj();
  const d = await nowyModul();
  d.pobierzHistorie(null, false);
  d.pobierzHistorie(null, false);
  assert.equal(stan.zadania.length, 1, "to samo zapytanie w toku nie jest dublowane");
  d.pobierzHistorie("a/b", false);
  assert.equal(stan.zadania.length, 2);
  assert.match(stan.zadania[1].sciezka, /miejsce=a%2Fb/);
  odpowiedz("miejsce=a%2Fb", dobra({ zmiany: [{ commit: "nowa" }], dalej: null }));
  await po();
  odpowiedz("historia?limit=30", dobra({ zmiany: [{ commit: "stara" }], dalej: "x" }));
  await po();
  const h = d.historiaConfig();
  assert.deepEqual(h.zmiany.map((z) => z.commit), ["nowa"]);
  assert.equal(h.miejsce, "a/b");
  assert.equal(h.dalej, null);
  assert.equal(h.trwa, false);
});

test("historia: odpowiedź starszego żądania, która przyszła przed nowszą, też nie zostaje", async () => {
  wyzeruj();
  const d = await nowyModul();
  d.pobierzHistorie(null, false);
  d.pobierzHistorie("a/b", false);
  odpowiedz("historia?limit=30", dobra({ zmiany: [{ commit: "stara" }] }));
  await po();
  assert.equal(d.historiaConfig().trwa, true, "stara odpowiedź nie kończy trwającego nowego żądania");
  assert.deepEqual(d.historiaConfig().zmiany, []);
  odpowiedz("miejsce=a%2Fb", dobra({ zmiany: [{ commit: "nowa" }] }));
  await po();
  assert.deepEqual(d.historiaConfig().zmiany.map((z) => z.commit), ["nowa"]);
});

test("historia: błąd starego filtra nie zostaje po zmianie filtra, a błąd po odczycie nie powoduje ponownego pobierania", async () => {
  wyzeruj();
  const d = await nowyModul();
  d.pobierzHistorie(null, false);
  odpowiedz("historia?limit=30", BLAD);
  await po();
  assert.match(d.historiaConfig().blad, /503/);
  d.pobierzHistorie(null, false);
  assert.equal(stan.zadania.length, 1, "po błędzie ponowienie tylko z wymuszeniem");
  d.pobierzHistorie("a/b", false);
  assert.equal(d.historiaConfig().blad, null);
  d.pobierzHistorie(null, true);
  assert.equal(stan.zadania.length, 3);
});

test("historia: starsze zmiany pobrane dla porzuconego filtra są odrzucane", async () => {
  wyzeruj();
  const d = await nowyModul();
  d.pobierzHistorie(null, false);
  odpowiedz("historia?limit=30", dobra({ zmiany: [{ commit: "a" }], dalej: "kursor" }));
  await po();
  const dalej = d.pobierzDalejHistorii();
  assert.equal(d.historiaConfig().trwaDalej, true);
  d.pobierzHistorie("a/b", false);
  assert.equal(d.historiaConfig().trwaDalej, false);
  odpowiedz("po=kursor", dobra({ zmiany: [{ commit: "stary-filtr" }], dalej: null }));
  await dalej;
  odpowiedz("miejsce=a%2Fb", dobra({ zmiany: [{ commit: "b" }], dalej: null }));
  await po();
  assert.deepEqual(d.historiaConfig().zmiany.map((z) => z.commit), ["b"]);
});

test("unieważnienie w trakcie pobierania historii: spóźniona odpowiedź nie wraca do pamięci, następne rysowanie pobiera od nowa", async () => {
  wyzeruj();
  const d = await nowyModul();
  const trasa = { widok: "danaco-config", karta: "historia" };
  d.pobierzHistorie(null, false);
  d.uniewaznijDaneConfig();
  odpowiedz("historia?limit=30", dobra({ zmiany: [{ commit: "przed-zapisem" }] }));
  await po();
  assert.deepEqual(d.historiaConfig().zmiany, []);
  d.pobierzDaneConfig(trasa);
  assert.equal(liczbaZadan("historia?limit=30"), 2);
});
