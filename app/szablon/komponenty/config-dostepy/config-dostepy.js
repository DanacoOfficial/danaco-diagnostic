import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { adresPomocy, adresPulpitu } from "../../wspolne/trasy.js";
import { pobierzZasob, podgladZasobu, uniewaznijZasoby, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { pokazWartosc } from "../../wspolne/config-model.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Dostępy: terminal panelu, asystent panelu i konta techniczne automatów ustawiane polami wyboru ----------
   Model leży w danaco-config (danaco-server-config/diagnostic/dostepy.json); strona zmienia tylko pola wyboru. Podgląd (rodzaj `dostepy`) pokazuje skutki
   w plikach konfiguracji, zapis (`zapisz-dostepy`, hasło Danaco Official) zakłada brakujące klucze na serwerach źródłowych i zatwierdza wszystko jednym
   zatwierdzeniem, a `wdroz-dostepy` wdraża skutki na każdym serwerze osobno. Nazwy kont, kluczy i konsol pochodzą wyłącznie z odczytu. */
const SCIEZKA_DOSTEPOW = "/api/dostepy";
const KICKER_DOSTEPOW = "Dostępy";
const OCENY_RYZYKA_DOSTEPOW = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };
const stanDostepow = { baza: null, poczatek: null, biezace: null, polecenia: [], poleceniaPoczatek: "[]", konta: {}, kontaPoczatek: {}, numer: 0, podglad: null, trwa: false, blad: null, wygasaO: 0, nastepne: [] };

function dostepyPolaczone() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

export function pobierzDostepy(t) {
  if (!t || t.widok !== "dostepy" || !dostepyPolaczone()) return;
  pobierzZasob(SCIEZKA_DOSTEPOW, Date.now() - wpisZasobu(SCIEZKA_DOSTEPOW).pobrano > 60000);
}

function dostepyOdswiez() {
  pobierzZasob(SCIEZKA_DOSTEPOW, true);
}

function dostepyKopia(x) {
  return JSON.parse(JSON.stringify(x));
}

function dostepyPrzygotuj(d) {
  if (stanDostepow.baza === d.baza && stanDostepow.poczatek) return;
  Object.assign(stanDostepow, { baza: d.baza, poczatek: dostepyKopia(d.wybory), biezace: dostepyKopia(d.wybory), polecenia: dostepyKopia(tablica(d.polecenia)),
    poleceniaPoczatek: JSON.stringify(tablica(d.polecenia)), konta: dostepyKontaKomputera(d), kontaPoczatek: dostepyKontaKomputera(d), numer: stanDostepow.numer + 1,
    podglad: null, blad: null, trwa: false });
}

function dostepyKontaKomputera(d) {
  const wynik = {};
  // Konto bez wiersza w pc-access.tsv z dostępem domyślnym (D12) ma „tak”: wiersz powstanie przy pierwszym zapisie; bez wiersza i bez domyślnego — „nie”.
  for (const k of tablica(d.konta_komputera && d.konta_komputera.konta)) if (!k.asystent) wynik[k.serwer + "/" + k.konto] = k.dostep || (k.domyslnie ? "tak" : "nie");
  return wynik;
}

function dostepyKontaZmienione() {
  const wynik = {};
  for (const [klucz, wartosc] of Object.entries(stanDostepow.konta)) if (stanDostepow.kontaPoczatek[klucz] !== wartosc) wynik[klucz] = wartosc;
  return wynik;
}

function dostepyZmiany() {
  const wynik = {};
  for (const sekcja of ["terminal", "asystent", "automaty"]) {
    const przed = stanDostepow.poczatek[sekcja];
    const po = stanDostepow.biezace[sekcja];
    const roznica = {};
    for (const pole of Object.keys(po)) if (JSON.stringify(po[pole]) !== JSON.stringify(przed[pole])) roznica[pole] = po[pole];
    if (Object.keys(roznica).length) wynik[sekcja] = roznica;
  }
  return wynik;
}

function dostepyPoleceniaZmienione() {
  return JSON.stringify(stanDostepow.polecenia) !== stanDostepow.poleceniaPoczatek;
}

function dostepyZmieniono() {
  Object.assign(stanDostepow, { podglad: null, blad: null });
  odswiezWidok();
}

async function dostepyPodglad() {
  Object.assign(stanDostepow, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu(Object.assign({ rodzaj: "dostepy", baza: stanDostepow.baza, zmiany: dostepyZmiany() },
    dostepyPoleceniaZmienione() ? { polecenia: stanDostepow.polecenia } : {}, Object.keys(dostepyKontaZmienione()).length ? { konta_komputera: dostepyKontaZmienione() } : {}));
  stanDostepow.trwa = false;
  if (odp.ok) Object.assign(stanDostepow, { podglad: odp.dane, wygasaO: Date.now() + (odp.dane.wygasa_s || 1800) * 1000 });
  else stanDostepow.blad = odp;
  odswiezWidok();
}

/* ---------- okna potwierdzenia ---------- */
function kontekstWdrozeniaDostepow(serwer) {
  return {
    serwer, akcja: "wdroz-dostepy", cel: {}, kicker: KICKER_DOSTEPOW, tytul: "Wdrożyć dostępy na serwerze " + serwer + "?", przycisk: "Wdróż dostępy", tytulSukcesu: "Dostępy wdrożone", tytulBledu: "Nie wdrożono dostępów",
    fakty: [["Serwer", serwer]],
    coSieStanie: ["Serwer pobierze konfigurację, założy konta techniczne, wdroży pliki z manifestu (sudoers, sshd, ustawienia, straże) i wpisy authorized_keys.",
      "Wdrażaj jeden serwer naraz i sprawdź połączenia, zanim przejdziesz do drugiego."],
    ryzyko: { poziom: "wysokie", powod: "Zmienia konta, sudo i klucze SSH serwera." }, cofniecie: "Cofnięcie zmiany dostępów w historii Danaco Config i ponowne wdrożenie.", ostrzezenia: [],
    poSukcesie: () => { uniewaznijZasoby(); dostepyOdswiez(); },
  };
}

function kontekstZapisuDostepow(d, p) {
  return {
    serwer: d.serwer_zapisu, akcja: "zapisz-dostepy", cel: { propozycja: p.propozycja }, kicker: KICKER_DOSTEPOW, tytul: "Zapisać konfigurację dostępów?", przycisk: "Zapisz dostępy",
    tytulSukcesu: "Dostępy zapisane", tytulBledu: "Nie zapisano dostępów",
    fakty: [["Pliki", tablica(p.pliki_zmienione).length + " w danaco-config"], ...tablica(p.roznice).slice(0, 12).map((r) => [r.etykieta, pokazWartosc(r.bylo) + " → " + pokazWartosc(r.jest)])],
    coSieStanie: ["Brakujące klucze powstaną na swoich serwerach źródłowych (klucz prywatny nie opuszcza serwera).",
      "Zmiana trafi do danaco-config jednym zatwierdzeniem i zostanie wysłana do repozytorium zdalnego. Na serwerach nic się jeszcze nie zmienia."],
    ryzyko: p.ryzyko || { poziom: "wysokie", powod: "Dostęp z uprawnieniami roota." }, cofniecie: "Danaco Config › Historia zmian: „Cofnij” przy tej zmianie.", ostrzezenia: tablica(p.uwagi),
    poSukcesie: (dane) => {
      stanDostepow.nastepne = tablica(dane && dane.szczegoly && dane.szczegoly.nastepne).filter((n) => n && n.akcja === "wdroz-dostepy" && typeof n.serwer === "string");
      Object.assign(stanDostepow, { poczatek: null, podglad: null });
      uniewaznijZasoby();
      dostepyOdswiez();
    },
  };
}

/* ---------- pola wyboru ---------- */
function dostepyWybor(etykieta, opis, wartosc, ustaw, klucz) {
  return h("label", { klasa: "config-dostepy-wybor", klucz },
    h("input", { type: "checkbox", checked: wartosc ? true : null, onchange: (e) => { ustaw(e.target.checked); dostepyZmieniono(); } }),
    h("span", null, h("span", { klasa: "config-dostepy-etykieta" }, etykieta), opis ? h("span", { klasa: "przyciszone k-maly" }, opis) : null));
}

function dostepyPoleKonta(id, etykieta, wartosc, ustaw, podpowiedzi, opis) {
  return h("div", { klasa: "pole", klucz: "pole|" + id + "|" + stanDostepow.numer },
    h("label", { for: id }, etykieta),
    h("input", { type: "text", id, wartosc, maxlength: "32", spellcheck: "false", autocomplete: "off", list: id + "-lista", oninput: (e) => { ustaw(e.target.value.trim()); Object.assign(stanDostepow, { podglad: null, blad: null }); } }),
    h("datalist", { id: id + "-lista" }, podpowiedzi.map((p) => h("option", { value: p, klucz: "opcja|" + p }))),
    opis ? h("span", { klasa: "przyciszone k-maly" }, opis) : null);
}

function dostepyBlokTerminala(d) {
  const t = stanDostepow.biezace.terminal;
  const wlaczone = tablica(d.konsole).filter((k) => t.konsole[k.id]);
  return blok({ klucz: "config-dostepy-terminal", tytul: "Terminal panelu", klasaTytulu: "k-tytul-karty", podtytul: "Konsole w przeglądarce na tym serwerze i na drugim. Na drugi serwer terminal łączy się kluczem konta terminala (to samo konto celu, tylko vRack)." },
    h("div", { klasa: "config-dostepy-wybory", klucz: "terminal|wybory|" + stanDostepow.numer },
      dostepyWybor("Terminal na tym serwerze", "Konsola w jednostce przejściowej systemd na koncie terminala.", t.lokalny, (v) => { t.lokalny = v; }, "t|lokalny"),
      dostepyWybor("Terminal na drugim serwerze", "ssh na to samo konto drugiego serwera kluczem konta terminala, uruchamiany w jednostce tego konta.", t.zdalny, (v) => { t.zdalny = v; }, "t|zdalny")),
    dostepyPoleKonta("config-dostepy-konto-terminala", "Konto terminala na tym serwerze", t.konto, (v) => { t.konto = v; }, [d.wlasciciel.konto], d.wlasciciel.nazwa + " = " + d.wlasciciel.konto + " (pełne uprawnienia, bez /haslo)."),
    h("div", { klasa: "config-dostepy-przewijanie" }, h("table", { klasa: "config-dostepy-tabela", klucz: "terminal|konsole" },
      h("thead", null, h("tr", null, ...["Konsola", "Polecenie", "Tutaj", "Włączona"].map((n) => h("th", { scope: "col", klucz: "k|" + n }, n)))),
      h("tbody", null, tablica(d.konsole).map((k) => h("tr", { klucz: "konsola|" + k.id + "|" + stanDostepow.numer },
        h("th", { scope: "row" }, k.etykieta),
        h("td", null, h("code", null, k.polecenie.join(" "))),
        h("td", null, k.dostepna_tutaj ? plakietka("ok", "Jest", "Program jest na tym serwerze.") : plakietka("uwaga", "Brak", "Programu nie ma na tym serwerze; konsola nie wystartuje, dopóki go nie zainstalujesz.")),
        h("td", null, h("input", { type: "checkbox", "aria-label": "Konsola " + k.etykieta + " włączona", checked: t.konsole[k.id] ? true : null,
          onchange: (e) => { t.konsole[k.id] = e.target.checked; dostepyZmieniono(); } }))))))),
    h("div", { klasa: "pole", klucz: "terminal|domyslna|" + stanDostepow.numer }, h("label", { for: "config-dostepy-konsola-domyslna" }, "Konsola domyślna"),
      h("select", { id: "config-dostepy-konsola-domyslna", onchange: (e) => { t.konsola_domyslna = e.target.value; dostepyZmieniono(); } },
        wlaczone.map((k) => h("option", { value: k.id, selected: k.id === t.konsola_domyslna ? true : null, klucz: "dom|" + k.id }, k.etykieta)))));
}

function dostepyBlokAsystenta(d) {
  const a = stanDostepow.biezace.asystent;
  return blok({ klucz: "config-dostepy-asystent", tytul: "Asystent panelu", klasaTytulu: "k-tytul-karty", podtytul: "Asystent działa na własnym koncie (D13). Klucz na drugi serwer czyta tylko to konto; do komputera łączy się wspólnym kluczem." },
    dostepyPoleKonta("config-dostepy-konto-asystenta", "Konto asystenta", a.konto, (v) => { a.konto = v; }, [d.wlasciciel.konto], "Konto miejsca asystenta w Danaco Config i w ustawieniach panelu."),
    h("div", { klasa: "config-dostepy-wybory", klucz: "asystent|wybory|" + stanDostepow.numer },
      dostepyWybor("Pełne uprawnienia bez /haslo", "Miejsce asystenta „zawsze odblokowane”.", a.bez_hasla, (v) => { a.bez_hasla = v; }, "a|bez-hasla"),
      dostepyWybor("Dostęp do drugiego serwera", "Klucz konta asystenta z tego serwera na to samo konto drugiego (from = adres vRack).", a.drugi_serwer, (v) => { a.drugi_serwer = v; }, "a|drugi"),
      dostepyWybor("Stały dostęp do komputera właściciela", "Wspólny klucz komputera przez tunel danaco-vrack; wpis konta asystenta w pc-access.tsv.", a.komputer, (v) => { a.komputer = v; }, "a|komputer")));
}

function dostepyBlokAutomatow(d) {
  const konta = tablica(d.konta_techniczne);
  return blok({ klucz: "config-dostepy-automaty", tytul: "Automaty", klasaTytulu: "k-tytul-karty", podtytul: "Każde połączenie automatu idzie kontem technicznym z grupy danaco-runtime i kluczem z poleceniem wymuszonym (command=) i from = adres vRack źródła." },
    h("div", { klasa: "config-dostepy-przewijanie" }, h("table", { klasa: "config-dostepy-tabela", klucz: "automaty|tabela" },
      h("thead", null, h("tr", null, ...["Automat", "Konto źródłowe", "Kierunki", "Konto techniczne"].map((n) => h("th", { scope: "col", klucz: "a|" + n }, n)))),
      h("tbody", null, tablica(d.automaty).map((a) => h("tr", { klucz: "automat|" + a.id + "|" + stanDostepow.numer },
        h("th", { scope: "row" }, h("span", { klasa: "config-dostepy-etykieta" }, a.etykieta), a.opis ? h("span", { klasa: "przyciszone k-maly" }, a.opis) : null),
        h("td", null, h("code", null, a.konto_zrodla)),
        h("td", { klasa: "k-maly" }, tablica(a.kierunki).map((k) => k.join(" → ")).join(", ")),
        h("td", null, h("select", { "aria-label": "Konto techniczne: " + a.etykieta, onchange: (e) => { stanDostepow.biezace.automaty[a.id] = e.target.value; dostepyZmieniono(); } },
          h("option", { value: "", selected: stanDostepow.biezace.automaty[a.id] ? null : true }, "bez konta (ustawienia programu bez zmian)"),
          konta.map((k) => h("option", { value: k.nazwa, selected: stanDostepow.biezace.automaty[a.id] === k.nazwa ? true : null, klucz: "konto|" + k.nazwa }, k.nazwa + " (" + k.serwery.join(", ") + ")"))))))))),
    h("details", { klasa: "config-dostepy-konta", klucz: "automaty|konta" }, h("summary", null, "Konta techniczne (" + konta.length + ")"),
      h("ul", null, konta.map((k) => h("li", { klucz: "kt|" + k.nazwa }, h("code", null, k.nazwa), " — UID " + k.uid + ", " + k.serwery.join(", ") + ". " + k.opis,
        k.sudo.length ? h("span", { klasa: "przyciszone k-maly" }, " sudo: " + k.sudo.join(", ")) : null)))));
}

function dostepyBlokKluczy(d) {
  const klucze = tablica(d.klucze);
  const brak = klucze.filter((k) => k.stan !== "jest").length;
  return blok({ klucz: "config-dostepy-klucze", tytul: "Klucze SSH z modelu", klasaTytulu: "k-tytul-karty", podtytul: brak ? brak + " kluczy powstanie przy zapisie na swoich serwerach źródłowych." : "Wszystkie klucze są w rejestrze." },
    h("div", { klasa: "config-dostepy-przewijanie" }, h("table", { klasa: "config-dostepy-tabela", klucz: "klucze|tabela" },
      h("thead", null, h("tr", null, ...["Klucz", "Z → do", "Konto celu", "Stan"].map((n) => h("th", { scope: "col", klucz: "kl|" + n }, n)))),
      h("tbody", null, klucze.map((k) => h("tr", { klucz: "klucz|" + k.id },
        h("th", { scope: "row" }, h("code", null, k.id)), h("td", { klasa: "k-maly" }, k.zrodlo + " → " + k.cel), h("td", null, h("code", null, k.konto)),
        h("td", null, k.stan === "jest" ? plakietka("ok", "W rejestrze", null) : plakietka("info", "Do wygenerowania", "Powstanie przy zapisie na " + k.zrodlo + "."))))))));
}

function dostepyBlokPodgladu(d) {
  if (stanDostepow.blad) return komunikat("krytyczne", stanDostepow.blad.blad || "Nie udało się przygotować podglądu.", null);
  const p = stanDostepow.podglad;
  if (!p) return null;
  const wygaslo = Date.now() > stanDostepow.wygasaO;
  return blok({ klucz: "config-dostepy-podglad", tytul: "Podgląd zmiany dostępów", klasaTytulu: "k-tytul-karty", podtytul: "Skutki w plikach danaco-config. Nic nie jest jeszcze zapisane." },
    h("p", null, plakietka(OCENY_RYZYKA_DOSTEPOW[p.ryzyko && p.ryzyko.poziom] || "uwaga", "Ryzyko: " + ((p.ryzyko && p.ryzyko.poziom) || "nieznane"), null), " ", h("span", { klasa: "k-maly" }, (p.ryzyko && p.ryzyko.powod) || "")),
    h("dl", { klasa: "config-dostepy-roznice", klucz: "podglad|roznice" }, tablica(p.roznice).map((r, i) => [
      h("dt", { klucz: "dt|" + i }, r.etykieta), h("dd", { klucz: "dd|" + i }, pokazWartosc(r.bylo), " → ", h("strong", null, pokazWartosc(r.jest)))])),
    tablica(p.uwagi).length ? h("ul", { klasa: "k-maly", klucz: "podglad|uwagi" }, tablica(p.uwagi).map((u, i) => h("li", { klucz: "u|" + i }, u))) : null,
    h("details", { klucz: "podglad|pliki" }, h("summary", null, "Zmienione pliki (" + tablica(p.pliki_zmienione).length + ")"),
      h("ul", { klasa: "k-maly" }, tablica(p.pliki_zmienione).map((s) => h("li", { klucz: "plik|" + s }, h("code", null, s))))),
    !d.ten_serwer_zapisuje ? komunikat("uwaga", "Dostępy zapisuje się w panelu serwera " + d.serwer_zapisu + ", który prowadzi historię konfiguracji.", null) : null,
    h("div", { klasa: "config-dostepy-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: wygaslo || !d.ten_serwer_zapisuje ? true : null, opis: "Okno potwierdzenia z hasłem Danaco Official.",
        onclick: () => otworzOknoAkcji(kontekstZapisuDostepow(d, p)) }, wygaslo ? "Podgląd wygasł — przygotuj go ponownie" : "Zapisz dostępy…")));
}

function dostepyBlokWdrozenia(d) {
  const serwery = stanDostepow.nastepne.length ? stanDostepow.nastepne.map((n) => n.serwer) : tablica(d.serwery).map((s) => s.nazwa);
  return blok({ klucz: "config-dostepy-wdrozenie", tytul: "Wdrożenie na serwerach", klasaTytulu: "k-tytul-karty",
    podtytul: stanDostepow.nastepne.length ? "Zapis gotowy. Wdróż teraz każdy serwer osobno, zaczynając od tego." : "Skutki zapisanego modelu wdraża każdy serwer osobno (jeden serwer naraz)." },
    h("div", { klasa: "config-dostepy-przyciski" }, serwery.map((s) => h("button", { type: "button", klasa: "przycisk przycisk-maly" + (stanDostepow.nastepne.length ? "" : " przycisk-obrys"), klucz: "wdroz|" + s,
      disabled: d.zapisany ? null : true, opis: "Okno potwierdzenia z hasłem; kroki wdrożenia pochodzą z modelu.", onclick: () => otworzOknoAkcji(kontekstWdrozeniaDostepow(s)) }, "Wdróż dostępy na " + s + "…"))));
}

/* ---------- polecenia kont technicznych (remote-commands.tsv) ---------- */
function dostepyBlokPolecen(d) {
  if (!d.plik_polecen) return null;
  const konta = tablica(d.konta_techniczne).map((k) => k.nazwa);
  const serwery = ["oba", ...tablica(d.serwery).map((s) => s.nazwa)];
  const lista = stanDostepow.polecenia;
  const zmien = (i, pole, wartosc) => { lista[i][pole] = wartosc; Object.assign(stanDostepow, { podglad: null, blad: null }); };
  return blok({ klucz: "config-dostepy-polecenia", tytul: "Polecenia kont technicznych", klasaTytulu: "k-tytul-karty",
    podtytul: "Lista ForceCommand (" + d.plik_polecen + "): co konto techniczne może wykonać po zalogowaniu z drugiego serwera. Wiersze „sudo -n …” tworzą sudoers konta." },
    h("div", { klasa: "config-dostepy-przewijanie" }, h("table", { klasa: "config-dostepy-tabela", klucz: "polecenia|tabela|" + stanDostepow.numer },
      h("thead", null, h("tr", null, ...["Serwer", "Konto", "Wzorzec", "Opis", "Akcje"].map((n, i) => h("th", { scope: "col", klucz: "p|" + i }, n)))),
      h("tbody", null, lista.map((w, i) => h("tr", { klucz: "polecenie|" + i + "|" + lista.length },
        h("td", null, h("select", { "aria-label": "Serwer polecenia " + (i + 1), onchange: (e) => zmien(i, "serwer", e.target.value) },
          serwery.map((s) => h("option", { value: s, selected: s === w.serwer ? true : null, klucz: "s|" + s }, s)))),
        h("td", null, h("select", { "aria-label": "Konto polecenia " + (i + 1), onchange: (e) => zmien(i, "konto", e.target.value) },
          konta.map((k) => h("option", { value: k, selected: k === w.konto ? true : null, klucz: "k|" + k }, k)))),
        h("td", null, h("input", { type: "text", "aria-label": "Wzorzec polecenia " + (i + 1), wartosc: w.wzorzec, spellcheck: "false", maxlength: "400", oninput: (e) => zmien(i, "wzorzec", e.target.value) })),
        h("td", null, h("input", { type: "text", "aria-label": "Opis polecenia " + (i + 1), wartosc: w.opis, maxlength: "200", oninput: (e) => zmien(i, "opis", e.target.value) })),
        h("td", null, h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", "aria-label": "Usuń polecenie " + (i + 1),
          onclick: () => { lista.splice(i, 1); dostepyZmieniono(); } }, "Usuń"))))))),
    h("p", { klasa: "k-maly przyciszone" }, "Wzorzec: słowa jak w poleceniu; „*” na końcu = dowolne dalsze argumenty; „re:<wyrażenie>” = jedno słowo pasujące do wyrażenia."),
    h("div", { klasa: "config-dostepy-przyciski" }, h("button", { type: "button", klasa: "przycisk przycisk-maly", disabled: konta.length ? null : true,
      onclick: () => { lista.push({ serwer: "oba", konto: konta[0], wzorzec: "", opis: "" }); dostepyZmieniono(); } }, "Dodaj polecenie")));
}

function dostepyPrzelacznikKont(d) {
  const kk = d.konta_komputera;
  if (!kk || !tablica(kk.konta).length) return null;
  return [h("p", { klucz: "komputer|konta-opis" }, "Dostęp kont do komputera wspólnym kluczem " + kk.klucz + ": stały, tylko po /haslo (doraźnie) albo żaden. Zapis zmienia pc-access.tsv; ACL na pliku klucza ustawia generator kluczy przy wdrożeniu."),
    h("div", { klasa: "config-dostepy-przewijanie", klucz: "komputer|konta" }, h("table", { klasa: "config-dostepy-tabela" },
      h("thead", null, h("tr", null, ...["Serwer", "Konto", "Rodzaj", "Dostęp", "ACL na dysku"].map((n) => h("th", { scope: "col", klucz: "kk|" + n }, n)))),
      h("tbody", null, tablica(kk.konta).map((k) => {
        const klucz = k.serwer + "/" + k.konto;
        const zapisany = k.dostep === "tak";
        const rozbieznosc = k.acl !== null && k.acl !== undefined && k.acl !== zapisany;
        return h("tr", { klucz: "konto-pc|" + klucz + "|" + stanDostepow.numer },
          h("td", null, k.serwer), h("th", { scope: "row" }, h("code", null, k.konto)), h("td", { klasa: "k-maly" }, k.rodzaj),
          h("td", null, k.asystent ? h("span", { klasa: "k-maly" }, "z pola asystenta") : h("select", { "aria-label": "Dostęp do komputera: " + k.konto + " na " + k.serwer,
            onchange: (e) => { stanDostepow.konta[klucz] = e.target.value; dostepyZmieniono(); } },
            ...[["tak", "stały"], ["haslo", "po /haslo"], ["nie", "brak"]].map(([w, n]) => h("option", { value: w, selected: stanDostepow.konta[klucz] === w ? true : null, klucz: "opc|" + w }, n))),
            tablica(k.dorazne).map((x, i) => h("span", { klasa: "k-maly", klucz: "dor|" + i }, " ", plakietka("info", "doraźnie", "Dostęp po /haslo w sesji " + x.sesja + (x.wygasa ? " do " + x.wygasa : "") + "."),
              " sesja " + x.sesja + (x.wygasa ? ", do " + x.wygasa : "")))),
          h("td", null, k.acl === null || k.acl === undefined ? plakietka("info", "nie sprawdzono", "ACL sprawdza się tylko na serwerze panelu, gdy usługa może ją odczytać.")
            : rozbieznosc ? plakietka("uwaga", "rozbieżność", "ACL na dysku różni się od pc-access.tsv; wyrówna ją wdrożenie kluczy.") : plakietka("ok", k.acl ? "odczyt" : "brak", null)));
      }))))];
}

function dostepyBlokKomputera(d) {
  const dostep = tablica(d.dostep_komputera);
  const dopisz = tablica(d.komputer_dopisz);
  if (!dostep.length && !dopisz.length && !d.konta_komputera) return null;
  return blok({ klucz: "config-dostepy-komputer", tytul: "Komputer właściciela", klasaTytulu: "k-tytul-karty",
    podtytul: "Dostęp asystenta zapisuje się w pc-access.tsv i jest sprawdzany przed każdym połączeniem. Serwer nie pisze na komputerze." },
    dostepyPrzelacznikKont(d),
    dostep.length ? h("ul", { klucz: "komputer|dostep" }, dostep.map((x) => h("li", { klucz: "pc|" + x.serwer }, "Asystent panelu na " + x.serwer + " (" + x.pozycja + ") — ",
      x.dostep === "tak" ? plakietka("ok", "dostęp", null) : x.dostep === "nie" ? plakietka("uwaga", "bez dostępu", null) : plakietka("info", "brak wpisu", "Wpis powstanie przy zapisie.")))) : null,
    dopisz.length ? [h("p", { klucz: "komputer|opis" }, "Dopisz na komputerze (PowerShell jako administrator) do C:\\ProgramData\\ssh\\administrators_authorized_keys:"),
      h("pre", { klasa: "config-dostepy-dopisz", klucz: "komputer|dopisz", tabindex: "0" }, dopisz.join("\n"))] : null);
}

function dostepyTresc(d) {
  dostepyPrzygotuj(d);
  const liczba = Object.keys(dostepyZmiany()).length + (dostepyPoleceniaZmienione() ? 1 : 0) + Object.keys(dostepyKontaZmienione()).length;
  return [
    d.zrodlo === "wartosci-startowe" ? komunikat("info", "W repozytorium konfiguracji nie ma jeszcze modelu dostępów (" + d.plik + "). Ekran pokazuje wartości startowe programu; pierwszy zapis utworzy model.", null) : null,
    dostepyBlokTerminala(d), dostepyBlokAsystenta(d), dostepyBlokAutomatow(d), dostepyBlokPolecen(d), dostepyBlokKluczy(d), dostepyBlokKomputera(d),
    h("div", { klasa: "config-dostepy-przyciski", klucz: "przyciski|" + stanDostepow.numer },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: stanDostepow.trwa ? true : null,
        opis: "Pokazuje skutki w plikach danaco-config i ryzyko; niczego nie zapisuje.", onclick: dostepyPodglad }, stanDostepow.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu.", onclick: () => { stanDostepow.poczatek = null; dostepyZmieniono(); } }, "Odrzuć zmiany")),
    dostepyBlokPodgladu(d), dostepyBlokWdrozenia(d),
  ];
}

export function widokDostepow() {
  const naglowek = {
    tytul: "Dostępy", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Pomoc", adres: adresPomocy() }, { tekst: "Dostępy" }], kicker: "Narzędzia · Program", h1: "Dostępy",
    lead: "Terminal i asystent panelu (Danaco Official) oraz konta techniczne automatów — polami wyboru, ze skutkami w danaco-config.",
    akcjePasma: [h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "dostepy|odswiez", etykieta: "Odśwież dostępy", opis: "Pobiera model od nowa. Niczego nie zmienia.", onclick: dostepyOdswiez }, ikona("odswiez"))],
  };
  if (!dostepyPolaczone()) return Object.assign(naglowek, { tresc: [komunikat("info", "Dostępy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA_DOSTEPOW);
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, dostepyOdswiez, "dostepy|blad") : ladowanie("Wczytuję model dostępów…", "dostepy|ladowanie")] });
  const d = wpis.dane;
  const brak = tablica(d.klucze).filter((k) => k.stan !== "jest").length;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Model", d.zrodlo === "repozytorium" ? "w danaco-config" : "wartości startowe"], ["Klucze do wygenerowania", String(brak)]], "Dostępy"),
    tresc: [h("div", { klasa: "config-dostepy-tresc", klucz: "dostepy|tresc" }, dostepyTresc(d))],
  });
}
