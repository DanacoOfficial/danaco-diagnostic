import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { wynikPolecenia } from "../../wspolne/konfiguracja-model.js";
import { zmienKonfiguracje } from "../../wspolne/konfiguracja-dane.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";

const stany = new Map();

function stanKatalogu(serwer, nazwa) {
  const k = serwer + "|" + nazwa;
  if (!stany.has(k)) stany.set(k, { trwa: null, wynik: null, blad: null, pytanie: false, potwierdzam: false, wybrane: new Set() });
  return stany.get(k);
}

export function wynikWdrozenia(w, klucz) {
  const o = wynikPolecenia(w);
  return h("div", { klasa: "konfiguracja-wdrozenie-wynik", klucz },
    h("div", { klasa: "konfiguracja-wdrozenie-wiersz" }, plakietka(o.poziom, o.tekst, null),
      h("span", { klasa: "k-maly" }, (w.tryb === "wdroz" ? "Wdrożenie" : "Sprawdzenie zgodności") + (Number.isFinite(w.czas_s) ? " · " + liczba(w.czas_s, 1) + " s" : ""))),
    tablica(w.niezatwierdzone).length ? komunikat("uwaga", "Wdrożenie obejmuje niezatwierdzone zmiany plików: " + w.niezatwierdzone.join(", ") + ".", null) : null,
    w.wyjscie ? h("pre", { klasa: "konfiguracja-wdrozenie-wyjscie", tabindex: "0", "aria-label": "Wyjście narzędzia wdrożenia" }, w.wyjscie) : null,
    w.obcieto ? h("p", { klasa: "k-maly" }, "Wyjście obcięto do ostatnich 16 KiB.") : null);
}

/* Wynik testów w dwóch kształtach usługi: pojedynczy katalog (`uruchomienia`) albo kilka katalogów (`katalogi`). */
export function wynikTestow(t, klucz) {
  if (!t) return null;
  const katalogi = Array.isArray(t.katalogi) ? t.katalogi : [t];
  const uruchomienia = katalogi.flatMap((k) => tablica(k.uruchomienia));
  return h("div", { klasa: "konfiguracja-wdrozenie-wynik", klucz },
    h("div", { klasa: "konfiguracja-wdrozenie-wiersz" }, plakietka(t.ok ? "ok" : "krytyczne", t.ok ? "Testy zaliczone" : "Testy nie przeszły", null),
      h("span", { klasa: "k-maly" }, ilosc(uruchomienia.length, "test", "testy", "testów"))),
    uruchomienia.map((u, i) => rozwijanyBlok(klucz + "|u|" + i, [h("span", { klasa: "mono" }, u.polecenie || "test " + (i + 1)), plakietka(u.kod === 0 ? "ok" : "krytyczne", u.kod === 0 ? "OK" : "Kod " + u.kod, null)],
      h("pre", { klasa: "konfiguracja-wdrozenie-wyjscie", tabindex: "0", "aria-label": "Wyjście testu" }, u.wyjscie || "(bez wyjścia)"), !t.ok && u.kod !== 0)));
}

async function uruchomNarzedzie(serwer, katalog, rodzaj, s) {
  s.trwa = rodzaj;
  s.blad = null;
  s.wynik = null;
  odswiezWidok();
  const wdroz = rodzaj === "wdroz" || rodzaj === "sprawdz";
  const cialo = wdroz ? { katalog: katalog.nazwa, tryb: rodzaj } : Object.assign({ katalog: katalog.nazwa }, s.wybrane.size ? { nazwy: [...s.wybrane] } : {});
  const r = await zmienKonfiguracje(serwer, wdroz ? "wdroz" : "testy", cialo, true);
  s.trwa = null;
  s.pytanie = false;
  s.potwierdzam = false;
  if (r.ok) s.wynik = { rodzaj, dane: r.dane };
  else s.blad = r.blad;
  odswiezWidok();
}

function wyborTestow(serwer, katalog, s) {
  const nazwy = tablica(katalog.testy);
  if (nazwy.length < 2) return null;
  return h("fieldset", { klasa: "konfiguracja-wdrozenie-zestaw", klucz: "wdrozenie|testy|" + katalog.nazwa }, h("legend", null, "Które testy uruchomić"),
    h("p", { klasa: "k-maly" }, s.wybrane.size ? "Wybrane: " + [...s.wybrane].join(", ") + "." : "Bez zaznaczenia uruchomię wszystkie testy katalogu."),
    h("div", { klasa: "konfiguracja-wdrozenie-opcje" }, nazwy.map((n) => h("label", { klasa: "konfiguracja-wdrozenie-opcja", klucz: "wdrozenie|test|" + katalog.nazwa + "|" + n },
      h("input", { type: "checkbox", checked: s.wybrane.has(n) ? true : null, onchange: (e) => { if (e.target.checked) s.wybrane.add(n); else s.wybrane.delete(n); odswiezWidok(); } }), h("span", null, n)))));
}

function potwierdzenieWdrozenia(serwer, katalog, s) {
  return h("div", { klasa: "konfiguracja-wdrozenie-pytanie", klucz: "wdrozenie|pytanie|" + katalog.nazwa, rola: "group", "aria-label": "Potwierdzenie wdrożenia" },
    h("p", null, h("strong", null, "Wdrożenie zmienia działający system na serwerze " + serwer + "."), " Narzędzie katalogu " + katalog.nazwa + " przeniesie zatwierdzone pliki tam, gdzie system ich używa."),
    h("label", { klasa: "konfiguracja-wdrozenie-opcja" }, h("input", { type: "checkbox", checked: s.potwierdzam ? true : null, onchange: (e) => { s.potwierdzam = e.target.checked; odswiezWidok(); } }), h("span", null, "Rozumiem skutki i chcę wdrożyć katalog " + katalog.nazwa)),
    h("div", { klasa: "konfiguracja-wdrozenie-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: s.potwierdzam && !s.trwa ? null : true, opis: "Uruchamia wdrożenie katalogu narzędziem z repozytorium.", onclick: () => uruchomNarzedzie(serwer, katalog, "wdroz", s) }, "Wdróż teraz"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Zamyka pytanie bez wdrażania.", onclick: () => { s.pytanie = false; s.potwierdzam = false; odswiezWidok(); } }, "Anuluj")));
}

function blokKatalogu(serwer, katalog) {
  const s = stanKatalogu(serwer, katalog.nazwa);
  const maWdrozenie = !!katalog.wdrozenie;
  const maTesty = tablica(katalog.testy).length > 0;
  const zajety = s.trwa !== null;
  const przycisk = (tekst, rodzaj, opis, obrys) => h("button", { type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", obrys && "przycisk-obrys"], disabled: zajety ? true : null, klucz: "wdrozenie|" + rodzaj + "|" + katalog.nazwa, opis, onclick: () => uruchomNarzedzie(serwer, katalog, rodzaj, s) }, s.trwa === rodzaj ? "Trwa…" : tekst);
  return h("section", { klasa: "konfiguracja-wdrozenie-katalog", klucz: "wdrozenie|katalog|" + katalog.nazwa, "aria-label": "Katalog " + katalog.nazwa },
    h("h3", { klasa: "konfiguracja-wdrozenie-nazwa" }, katalog.nazwa),
    h("p", { klasa: "k-maly" }, [maWdrozenie ? "Ma narzędzie wdrożenia" : "Bez narzędzia wdrożenia", maTesty ? ilosc(katalog.testy.length, "test", "testy", "testów") : "bez testów"].join(" · ")),
    maTesty ? wyborTestow(serwer, katalog, s) : null,
    h("div", { klasa: "konfiguracja-wdrozenie-przyciski", klucz: "wdrozenie|przyciski|" + katalog.nazwa },
      maWdrozenie ? przycisk("Sprawdź zgodność", "sprawdz", "Porównuje pliki katalogu z tym, co jest wdrożone w systemie. Niczego nie zmienia.", true) : null,
      maTesty ? przycisk("Uruchom testy", "testy", "Uruchamia testy katalogu na serwerze. Nie zmienia repozytorium ani systemu.", true) : null,
      maWdrozenie ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", disabled: zajety ? true : null, klucz: "wdrozenie|wdroz|" + katalog.nazwa, "aria-expanded": s.pytanie ? "true" : "false", opis: "Pyta o potwierdzenie i wdraża katalog narzędziem z repozytorium.", onclick: () => { s.pytanie = !s.pytanie; odswiezWidok(); } }, "Wdróż…") : null),
    s.pytanie ? potwierdzenieWdrozenia(serwer, katalog, s) : null,
    s.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "wdrozenie|trwa|" + katalog.nazwa }, h("span", { klasa: "ladowanie-kolko" }), "Narzędzie pracuje na serwerze. To może potrwać kilka minut.") : null,
    s.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "wdrozenie|blad|" + katalog.nazwa }, s.blad) : null,
    s.wynik ? (s.wynik.rodzaj === "testy" ? wynikTestow(s.wynik.dane, "wdrozenie|wynik-testow|" + katalog.nazwa) : wynikWdrozenia(s.wynik.dane, "wdrozenie|wynik|" + katalog.nazwa)) : null);
}

export function widokWdrozen(serwer, stan) {
  const katalogi = tablica(stan.katalogi);
  return blok({ klucz: "konfiguracja-wdrozenie", tytul: "Wdrożenie i testy", klasaTytulu: "k-tytul-karty", podtytul: "Każdy katalog repozytorium ma własne narzędzie wdrożenia i testy. Zapis pliku może uruchomić je od razu; tu uruchamiasz je osobno." },
    katalogi.length ? h("div", { klasa: "konfiguracja-wdrozenie-lista" }, katalogi.map((k) => blokKatalogu(serwer, k))) : komunikat("info", "Repozytorium nie ma katalogów z narzędziami wdrożenia i testów.", null));
}
