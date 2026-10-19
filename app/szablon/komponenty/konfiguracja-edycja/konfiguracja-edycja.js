import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { adresKonfiguracji } from "../../wspolne/trasy.js";
import { czyZmieniona, opisRyzyka, proponowanyKomunikat, wymagaPotwierdzenia } from "../../wspolne/konfiguracja-model.js";
import { zmienKonfiguracje } from "../../wspolne/konfiguracja-dane.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { widokRoznic } from "../roznice/roznice.js";
import { wynikTestow, wynikWdrozenia } from "../konfiguracja-wdrozenie/konfiguracja-wdrozenie.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";

const edycje = new Map();

// Wynik udanego zapisu przeżywa wyczyszczenie stanu edycji, bo po zapisie formularz wczytuje świeży plik.
const wynikiZapisu = new Map();

let blokadaEdycjiZarejestrowana = false;

/* Niezapisana treść pliku repozytorium konfiguracji wstrzymuje samoczynne przeładowanie na nową wersję programu. Rejestracja następuje przy pierwszej edycji,
   a nie przy wczytaniu modułu: moduł jest w programie głównym, w cyklu importów z `nowa-wersja.js`, więc rejestr blokad jeszcze nie istnieje, gdy moduł się wykonuje. */
function zarejestrujBlokadeEdycji() {
  if (blokadaEdycjiZarejestrowana) return;
  blokadaEdycjiZarejestrowana = true;
  zarejestrujBlokadePrzeladowania(() => [...edycje.values()].some((s) => czyZmieniona(s.poczatek, s.tresc)));
}

function stanEdycji(serwer, sciezka, plik) {
  const k = serwer + "|" + sciezka;
  const biezacy = edycje.get(k);
  if (biezacy && biezacy.zmieniono_ns === plik.zmieniono_ns) return biezacy;
  const nowy = {
    poczatek: plik.tresc, tresc: plik.tresc, zmieniono_ns: plik.zmieniono_ns, komunikat: plik.nowy ? "Nowy plik " + sciezka : proponowanyKomunikat(sciezka), testy: false, wdroz: false, pomin: false,
    sprawdzenie: null, trwa: null, blad: null, kodBledu: null, ryzykaZapisu: null, wynik: null, usuwanie: false, nieaktualny: !!biezacy && czyZmieniona(biezacy.poczatek, biezacy.tresc),
  };
  zarejestrujBlokadeEdycji();
  edycje.set(k, nowy);
  return nowy;
}

function wymazWynikow(s) {
  s.sprawdzenie = null;
  s.ryzykaZapisu = null;
  s.blad = null;
  s.kodBledu = null;
  s.wynik = null;
  s.pomin = false;
}

/* Ryzyka zapisu, które właściciel widzi w oknie: z odpowiedzi usługi albo ze sprawdzenia zmiany. Zapis przy widocznej liście ryzyk jest potwierdzeniem przyciskiem. */
function ryzykaDoPotwierdzenia(s) {
  return s.ryzykaZapisu || (s.sprawdzenie && wymagaPotwierdzenia(s.sprawdzenie.ryzyka) ? s.sprawdzenie.ryzyka : null);
}

function listaRyzyk(ryzyka, klucz) {
  const lista = tablica(ryzyka);
  if (!lista.length) return null;
  return h("ul", { klasa: "konfiguracja-edycja-ryzyka", klucz }, lista.map((r, i) => h("li", { klucz: klucz + "|" + i },
    plakietka(opisRyzyka(r.rodzaj).poziom, opisRyzyka(r.rodzaj).tekst, null), " ", h("span", null, r.opis || ""))));
}

async function sprawdz(serwer, sciezka, s) {
  s.trwa = "sprawdz";
  wymazWynikow(s);
  odswiezWidok();
  const r = await zmienKonfiguracje(serwer, "sprawdz", { sciezka, tresc: s.tresc });
  s.trwa = null;
  if (r.ok) s.sprawdzenie = r.dane;
  else { s.blad = r.blad; s.kodBledu = r.kod; }
  odswiezWidok();
}

async function zapisz(serwer, sciezka, s) {
  s.trwa = "zapisz";
  s.blad = null;
  s.kodBledu = null;
  odswiezWidok();
  const cialo = { sciezka, tresc: s.tresc, komunikat: s.komunikat.trim(), testy: s.testy, wdroz: s.wdroz };
  if (s.zmieniono_ns) cialo.zmieniono_ns = s.zmieniono_ns;
  const widoczneRyzyka = ryzykaDoPotwierdzenia(s);
  if (widoczneRyzyka && wymagaPotwierdzenia(widoczneRyzyka)) cialo.potwierdzam = sciezka;
  if (s.pomin) cialo.pomin_kontrole = true;
  const r = await zmienKonfiguracje(serwer, "zapisz", cialo, s.testy || s.wdroz);
  s.trwa = null;
  // Zapis mimo błędu składni obowiązuje tylko do odpowiedzi usługi z ryzykiem (potwierdza go kolejne naciśnięcie zapisu); inny wynik go kończy.
  if (!(r.ok && r.dane.status === "wymaga-potwierdzenia")) s.pomin = false;
  if (!r.ok) {
    s.blad = r.blad;
    s.kodBledu = r.kod;
  } else if (r.dane.status === "wymaga-potwierdzenia") {
    s.ryzykaZapisu = r.dane.ryzyka || [];
  } else if (r.dane.status === "testy-nieudane") {
    s.wynik = r.dane;
  } else {
    wynikiZapisu.set(serwer + "|" + sciezka, r.dane);
    edycje.delete(serwer + "|" + sciezka);
    powiadom("Zapisano plik " + sciezka + " (zatwierdzenie " + String(r.dane.rewizja).slice(0, 7) + ").", "ok");
    // Nowy plik istnieje już w repozytorium: dalej widać go jak każdy inny, a nie pusty formularz „nowego” pliku.
    if (!cialo.zmieniono_ns) location.hash = adresKonfiguracji(serwer, sciezka);
  }
  odswiezWidok();
}

/* Usunięcie pliku: okno z opisem skutków i przyciskiem, bez wpisywania i bez blokady; sam przycisk jest potwierdzeniem ryzyka pliku. */
async function usunPlikRepozytorium(serwer, sciezka, s) {
  s.trwa = "usun";
  s.blad = null;
  s.kodBledu = null;
  odswiezWidok();
  const r = await zmienKonfiguracje(serwer, "usun", { sciezka, komunikat: "Usunięcie pliku " + sciezka, zmieniono_ns: s.zmieniono_ns, potwierdzam: sciezka });
  s.trwa = null;
  if (!r.ok) {
    s.blad = r.blad;
    s.kodBledu = r.kod;
  } else if (r.dane.status === "usunieto") {
    edycje.delete(serwer + "|" + sciezka);
    powiadom("Usunięto plik " + sciezka + " (zatwierdzenie " + String(r.dane.rewizja).slice(0, 7) + ").", "ok");
    location.hash = adresKonfiguracji(serwer);
  } else {
    s.blad = "Usługa nie usunęła pliku: " + (r.dane.komunikat || "odpowiedź bez stanu usunięcia") + ".";
  }
  odswiezWidok();
}

function oknoUsuniecia(serwer, sciezka, s, plik) {
  if (!s.usuwanie) return null;
  return h("div", { klasa: "konfiguracja-edycja-ostrzezenie", klucz: "edytor|usuniecie", rola: "alert" },
    h("p", null, h("strong", null, "Usunąć plik " + sciezka + "?")),
    h("p", { klasa: "k-maly" }, "Plik zniknie z repozytorium, a usunięcie zostanie zatwierdzone w jego historii (lokalnie, bez wysyłania do GitHuba). Cofniesz je w historii pliku. Plik trafia do kosza serwera, a gdy kosz nie obejmuje tego miejsca, jego treść zostaje tylko w historii git."),
    plik.niezatwierdzony ? komunikat("krytyczne", "Plik ma niezatwierdzone zmiany, które przepadłyby razem z nim. Usługa odmówi usunięcia, dopóki ich nie zatwierdzisz albo nie odrzucisz.", null) : null,
    listaRyzyk(plik.ryzyka, "edytor|ryzyka-usuniecia"),
    h("div", { klasa: "konfiguracja-edycja-przyciski", klucz: "edytor|przyciski-usuniecia" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: s.trwa ? true : null, opis: "Usuwa plik z repozytorium konfiguracji i zatwierdza usunięcie.", onclick: () => usunPlikRepozytorium(serwer, sciezka, s) }, "Usuń plik"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: s.trwa ? true : null, onclick: () => { s.usuwanie = false; odswiezWidok(); } }, "Anuluj")));
}

function blokWyniku(w) {
  if (!w) return null;
  if (w.status === "testy-nieudane") {
    return h("div", { klasa: "konfiguracja-edycja-wynik", klucz: "edytor|wynik" }, komunikat("krytyczne", "Testy katalogu nie przeszły. Plik wrócił do poprzedniej treści i nie powstało zatwierdzenie.", null), wynikTestow(w.testy, "edytor|testy"));
  }
  return h("div", { klasa: "konfiguracja-edycja-wynik", klucz: "edytor|wynik" },
    komunikat("info", "Zapisano plik i zatwierdzono zmianę " + String(w.rewizja).slice(0, 7) + " na gałęzi " + w.galaz + ". Zatwierdzenie jest lokalne: nic nie wysłano do GitHuba.", null),
    w.testy ? wynikTestow(w.testy, "edytor|testy") : null,
    tablica(w.wdrozenie).map((d, i) => wynikWdrozenia(Object.assign({ tryb: d.tryb || "wdroz" }, d), "edytor|wdrozenie|" + i)),
    tablica(w.wdrozenie).some((d) => d.ok === false) ? komunikat("uwaga", "Wdrożenie się nie powiodło, a zatwierdzenie zostało. Cofnij je w historii pliku, jeśli to potrzebne.", null) : null);
}

function blokSprawdzenia(sp, sciezka) {
  const kontrola = sp.kontrola || {};
  return h("div", { klasa: "konfiguracja-edycja-sprawdzenie", klucz: "edytor|sprawdzenie" },
    h("h3", { klasa: "k-etykieta" }, "Wynik sprawdzenia"),
    kontrola.pominieta || !kontrola.rodzaj ? h("p", { klasa: "k-maly" }, "Dla tego rodzaju pliku nie ma kontroli składni.")
      : komunikat(kontrola.ok === false ? "krytyczne" : "info", kontrola.ok === false ? "Kontrola składni (" + kontrola.rodzaj + ") odrzuca treść" + (kontrola.wiersz ? " w wierszu " + kontrola.wiersz : "") + ": " + kontrola.komunikat : "Kontrola składni (" + kontrola.rodzaj + ") nie zgłasza błędów.", null),
    tablica(sp.miejsca).length ? h("ul", { klasa: "konfiguracja-edycja-ryzyka", klucz: "edytor|miejsca" }, sp.miejsca.map((m, i) => h("li", { klucz: "edytor|miejsce|" + i },
      m.tryb === "dowiazanie" ? "Plik na serwerze jest dowiązaniem: zmiana działa od razu " : "Plik jest kopiowany przy wdrożeniu ", h("span", { klasa: "mono" }, m.plik_na_serwerze)))) : null,
    sp.roznica ? widokRoznic({ klucz: "edytor-sprawdzenie-" + sciezka, etykieta: "Zmiany w pliku " + sciezka, wiersze: tablica(sp.roznica.wiersze), pusty: "Treść jest taka sama jak w pliku." }) : null);
}

function zestawOpcji(plik, s) {
  const opcje = [];
  if (tablica(plik.testy).length) {
    opcje.push(h("label", { klasa: "konfiguracja-edycja-opcja", klucz: "edytor|testy-opcja" }, h("input", { type: "checkbox", checked: s.testy ? true : null, onchange: (e) => { s.testy = e.target.checked; odswiezWidok(); } }),
      h("span", null, "Uruchom testy katalogu " + plik.katalog + " przed zatwierdzeniem (przy niepowodzeniu plik wraca do poprzedniej treści)")));
  }
  if (plik.wdrozenie) {
    opcje.push(h("label", { klasa: "konfiguracja-edycja-opcja", klucz: "edytor|wdroz-opcja" }, h("input", { type: "checkbox", checked: s.wdroz ? true : null, onchange: (e) => { s.wdroz = e.target.checked; odswiezWidok(); } }),
      h("span", null, "Wdróż po zapisie katalog " + plik.katalog + " (zmienia działający system)")));
  }
  return opcje.length ? h("div", { klasa: "konfiguracja-edycja-opcje", klucz: "edytor|opcje" }, opcje) : null;
}

function potwierdzenieRyzyka(sciezka, ryzyka) {
  const pokaz = tablica(ryzyka);
  if (!pokaz.length) return null;
  return h("div", { klasa: "konfiguracja-edycja-ostrzezenie", klucz: "edytor|potwierdzenie", rola: "alert" },
    h("p", null, h("strong", null, "Ta zmiana wymaga potwierdzenia:")), listaRyzyk(pokaz, "edytor|ryzyka-potwierdzenia"),
    h("p", { klasa: "k-maly" }, "Przycisk „Zapisz i zatwierdź” zapisze plik " + sciezka + " mimo tych ryzyk."));
}

export function edytorPliku(serwer, sciezka, plik) {
  const s = stanEdycji(serwer, sciezka, plik);
  const zmieniona = czyZmieniona(s.poczatek, s.tresc);
  const mozna = zmieniona && s.komunikat.trim() && !s.trwa;
  const id = "konfiguracja-edytor";
  return h("div", { klasa: "konfiguracja-edycja", klucz: "edytor|" + sciezka },
    s.nieaktualny ? komunikat("uwaga", "Plik zmienił się na serwerze od chwili, gdy zaczynałeś edycję. Pokazuję aktualną treść, a Twoje niezapisane zmiany zostały odrzucone.", null) : null,
    listaRyzyk(plik.ryzyka, "edytor|ryzyka-pliku"),
    plik.niezatwierdzony ? komunikat("uwaga", "Plik ma niezatwierdzone zmiany. Zapis zatwierdzi cały jego bieżący stan razem z Twoją zmianą.", null) : null,
    h("div", { klasa: "pole konfiguracja-edycja-pole", klucz: "edytor|pole-tresci" }, h("label", { for: id }, "Treść pliku"),
      h("textarea", { id, klasa: "konfiguracja-edycja-tekst", rows: String(Math.min(22, Math.max(8, s.tresc.split("\n").length + 2))), klucz: "edytor|tresc|" + sciezka, spellcheck: "false", wrap: "off", wartosc: s.tresc, "aria-describedby": id + "-stan",
        oninput: (e) => { s.tresc = e.target.value; wymazWynikow(s); wynikiZapisu.delete(serwer + "|" + sciezka); odswiezWidok(); } }),
      h("p", { klasa: "pole-podpowiedz", id: id + "-stan", "aria-live": "polite" }, zmieniona ? "Niezapisane zmiany · " + ilosc(s.tresc.split("\n").length, "wiersz", "wiersze", "wierszy") : "Bez zmian względem odczytu.")),
    h("div", { klasa: "pole", klucz: "edytor|pole-komunikatu" }, h("label", { for: id + "-komunikat" }, "Opis zatwierdzenia"),
      h("input", { id: id + "-komunikat", type: "text", klucz: "edytor|komunikat|" + sciezka, wartosc: s.komunikat, maxlength: "200", autocomplete: "off", "aria-required": "true", oninput: (e) => { s.komunikat = e.target.value; odswiezWidok(); } }),
      h("p", { klasa: "pole-podpowiedz" }, "Krótko: co i dlaczego zmieniasz. Trafi do historii gita.")),
    zestawOpcji(plik, s),
    s.sprawdzenie ? blokSprawdzenia(s.sprawdzenie, sciezka) : null,
    potwierdzenieRyzyka(sciezka, ryzykaDoPotwierdzenia(s)),
    oknoUsuniecia(serwer, sciezka, s, plik),
    s.blad ? h("div", { klucz: "edytor|blad" }, h("p", { klasa: "pole-blad", rola: "alert" }, s.blad),
      s.kodBledu === "walidacja-nieudana" ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: mozna ? null : true, klucz: "edytor|zapisz-mimo-bledu", opis: "Zapisuje plik mimo błędu kontroli składni; usługa najpierw pokaże ryzyko, a ten sam przycisk w ostrzeżeniu je potwierdza.", onclick: () => { s.pomin = true; zapisz(serwer, sciezka, s); } }, "Zapisz mimo błędu składni") : null) : null,
    s.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "edytor|trwa" }, h("span", { klasa: "ladowanie-kolko" }), s.trwa === "sprawdz" ? "Sprawdzam zmianę…" : s.trwa === "usun" ? "Usuwam plik i zatwierdzam usunięcie…" : "Zapisuję i zatwierdzam zmianę…") : null,
    h("div", { klasa: "konfiguracja-edycja-przyciski", klucz: "edytor|przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: zmieniona && !s.trwa ? null : true, opis: "Sprawdza składnię, ocenia ryzyko i pokazuje różnice. Niczego nie zapisuje.", onclick: () => sprawdz(serwer, sciezka, s) }, "Sprawdź zmianę"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", disabled: mozna ? null : true, opis: "Zapisuje plik i zatwierdza zmianę w repozytorium konfiguracji, bez wysyłania do GitHuba.", onclick: () => zapisz(serwer, sciezka, s) }, "Zapisz i zatwierdź"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: zmieniona && !s.trwa ? null : true, opis: "Przywraca treść z odczytu i odrzuca wpisane zmiany.", onclick: () => { edycje.delete(serwer + "|" + sciezka); wynikiZapisu.delete(serwer + "|" + sciezka); odswiezWidok(); } }, "Odrzuć zmiany"),
      plik.nowy ? null : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: s.trwa ? true : null, opis: "Pokazuje skutki usunięcia pliku z repozytorium i prosi o zatwierdzenie przyciskiem.", onclick: () => { s.usuwanie = true; odswiezWidok(); } }, "Usuń plik")),
    blokWyniku(s.wynik || wynikiZapisu.get(serwer + "|" + sciezka)));
}
