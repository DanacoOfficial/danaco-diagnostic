// Scenariusze okna „Ustawienia asystenta”: otwarcie z menu „+” paska i z tematu Narzędzia, zakładki z klawiatury, Esc i powrót fokusu, model tylko do odczytu,
// zapis ustawień (tempo trafia do żądania mowy, czytanie odpowiedzi tekstowych, odmowa wartości spoza zakresu), lista rozmów z otwarciem i usuwaniem pojedynczej
// i wszystkich (z potwierdzeniem, odmowa przy trwającej odpowiedzi), instrukcja z walidacją, historią wersji i przywróceniem domyślnej, mikrofon w localStorage,
// 400 px i axe-core. Dodatkowo blok kodu w odpowiedzi asystenta (asystMarkdown). Każdy scenariusz ustawia własny scenariusz mocka i otwiera własną kartę.
const p = require("./asystent-pomoce.cjs");

const { wynik, licznik, ustaw, pauza, zrzut, zrodloAxe, naruszeniaAxe, otworz, PLUS_PASKA } = p;
const OKNO = "#ustawienia-asystenta";
const KLUCZ_MIKROFONU = "danaco-diagnostic-asystent-mikrofon";
const KLUCZ_ROZMOWY = "danaco-diagnostic-asystent-rozmowa";

const pole = (strona, nazwa) => strona.locator(`${OKNO} [data-klucz="ua|pole|${nazwa}"]`);
const stanOkna = (strona) => strona.locator(`${OKNO} [data-klucz="ua|stan"]`).innerText();
const karta = (strona, nazwa) => strona.locator(`${OKNO} [role="tab"][data-zakladka="${nazwa}"]`);
// Suwak ustawiany jak przez użytkownika: wartość, potem „input” i „change”.
const ustawSuwak = (strona, nazwa, wartosc) => pole(strona, nazwa).evaluate((el, v) => {
  el.value = String(v);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}, wartosc);
const czekajNaStan = (strona, wzor, limit) => strona.waitForFunction(([s, w]) => new RegExp(w).test(document.querySelector(s).textContent), [`${OKNO} [data-klucz="ua|stan"]`, wzor.source], { timeout: limit || 5000 });

// Zdarzenie „close” okna przychodzi w osobnym zadaniu i dopiero wtedy fokus wraca tam, skąd okno otwarto; tekst wpisany wcześniej
// traciłby fokus, a Enter trafiałby w inny przycisk. Nasłuch dodany po nasłuchu strony działa po jej obsłudze zamknięcia.
async function zamknijOkno(strona, zamknij) {
  await strona.evaluate((s) => { window.__oknoZamkniete = false; document.querySelector(s).addEventListener("close", () => { window.__oknoZamkniete = true; }, { once: true }); }, OKNO);
  await zamknij();
  await strona.waitForFunction(() => window.__oknoZamkniete === true, null, { timeout: 5000 });
}

// Z menu „+” paska, a gdy pasek jest schowany (otwarty panel boczny) — z tematu Narzędzia w panelu stron.
async function otworzZMenu(strona) {
  if (!(await strona.locator(PLUS_PASKA).isVisible())) {
    await strona.locator("#przycisk-panelu").click();
    await strona.locator("#panel-nawigacji a", { hasText: "Ustawienia asystenta" }).click();
    await strona.locator(OKNO).waitFor({ state: "visible" });
    return;
  }
  await strona.locator(PLUS_PASKA).click();
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).click();
  await strona.locator(OKNO).waitFor({ state: "visible" });
}

async function scenariuszOknaUstawien(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(PLUS_PASKA).click();
  const pozycje = (await strona.locator("#asystent-pasek [data-asystent-menu] button").allInnerTexts()).map((t) => t.trim());
  wynik("ustawienia: menu „+” paska ma pozycję „Ustawienia asystenta” oznaczoną jako otwierającą okno",
    pozycje[pozycje.length - 1] === "Ustawienia asystenta" && (await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).getAttribute("aria-haspopup")) === "dialog", JSON.stringify(pozycje));
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).click();
  await strona.locator(OKNO).waitFor({ state: "visible" });
  await strona.waitForFunction((s) => !document.querySelector(s + " .ladowanie-kolko"), OKNO, { timeout: 5000 });
  const karty = (await strona.locator(`${OKNO} [role="tab"]`).allInnerTexts()).map((t) => t.trim());
  wynik("ustawienia: okno modalne z tytułem i sześcioma zakładkami", await strona.evaluate((s) => document.querySelector(s).matches(":modal"), OKNO)
    && JSON.stringify(karty) === JSON.stringify(["Historia i pamięć", "Głos", "Mikrofon", "Instrukcja", "Model", "Diagnoza"]) && /Ustawienia asystenta/.test(await strona.locator(`${OKNO} h2`).innerText()), JSON.stringify(karty));
  wynik("ustawienia: fokus trafia na wybraną zakładkę", await strona.evaluate(() => document.activeElement.getAttribute("role") === "tab" && document.activeElement.getAttribute("aria-selected") === "true"));
  wynik("ustawienia: historia pokazuje wartości z usługi i ostrzeżenie o niezamaskowanych transkryptach",
    (await pole(strona, "retencja_dni").inputValue()) === "30" && (await pole(strona, "maks_rozmow").inputValue()) === "8" && (await pole(strona, "pamiec_modelu_dni").inputValue()) === "30"
    && /niezamaskowane wyniki poleceń/.test(await strona.locator(OKNO).innerText()));
  wynik("ustawienia: pusta lista rozmów ma komunikat", /Nie ma zapamiętanych rozmów/.test(await strona.locator(OKNO).innerText()));
  await strona.keyboard.press("End");
  wynik("ustawienia: klawisz End przechodzi do ostatniej zakładki (Diagnoza) i przenosi na nią fokus",
    (await karta(strona, "diagnoza").getAttribute("aria-selected")) === "true" && await strona.evaluate(() => document.activeElement.getAttribute("data-zakladka") === "diagnoza"));
  await strona.keyboard.press("ArrowLeft");
  const model = await strona.locator(`${OKNO} [role="tabpanel"]`).innerText();
  wynik("ustawienia: model i wysiłek są tylko do podglądu z wyjaśnieniem, gdzie się je zmienia",
    /claude-opus-5-5/.test(model) && /wysoki/.test(model) && /plik miejsca Code CLI/.test(model) && /diagnostic\/asystent/.test(model) && (await strona.locator(`${OKNO} [role="tabpanel"] input, ${OKNO} [role="tabpanel"] select`).count()) === 0, model.slice(0, 200));
  await strona.keyboard.press("End");
  await strona.keyboard.press("ArrowRight");
  wynik("ustawienia: strzałka w prawo z ostatniej zakładki wraca do pierwszej", (await karta(strona, "historia").getAttribute("aria-selected")) === "true");
  const axe = zrodloAxe();
  if (axe) {
    for (const nazwa of ["historia", "glos", "mikrofon", "instrukcja", "model"]) {
      await karta(strona, nazwa).click();
      await strona.waitForFunction((s) => !document.querySelector(s + " .ladowanie-kolko"), OKNO, { timeout: 5000 });
      await zrzut(strona, "ustawienia-asystenta-1366-" + nazwa);
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`ustawienia: axe-core bez naruszeń w zakładce „${nazwa}”`, naruszenia.length === 0, naruszenia.join("; "));
    }
  }
  await strona.keyboard.press("Escape");
  await strona.locator(OKNO).waitFor({ state: "hidden" });
  // Zdarzenie „close” okna przychodzi w osobnym zadaniu, więc fokus wraca chwilę po schowaniu okna.
  const fokusNaPlus = await strona.waitForFunction(() => document.activeElement && document.activeElement.hasAttribute("data-asystent-plus"), null, { timeout: 2000 }).then(() => true, () => false);
  wynik("ustawienia: Esc zamyka okno, a fokus wraca na przycisk „+” paska", fokusNaPlus);
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator("#panel-nawigacji a", { hasText: "Ustawienia asystenta" });
  await pozycja.waitFor({ state: "visible" });
  const adresPrzed = await strona.evaluate(() => location.hash);
  await pozycja.click();
  await strona.locator(OKNO).waitFor({ state: "visible" });
  wynik("ustawienia: temat Narzędzia ma pozycję otwierającą to samo okno bez zmiany strony i zamyka panel",
    (await strona.evaluate(() => location.hash)) === adresPrzed && await strona.locator("#panel-nawigacji").isHidden() && (await pozycja.getAttribute("aria-haspopup")) === "dialog");
  await strona.locator(`${OKNO} [data-klucz="ua|zamknij"]`).click();
  await strona.setViewportSize({ width: 400, height: 800 });
  await otworzZMenu(strona);
  for (const nazwa of ["historia", "glos", "mikrofon", "instrukcja", "model"]) {
    await karta(strona, nazwa).click();
    await pauza(150);
    const uklad = await strona.evaluate((s) => {
      const okno = document.querySelector(s);
      const r = okno.getBoundingClientRect();
      const wystaje = Array.from(okno.querySelectorAll(".okno-tresc *")).filter((el) => { const b = el.getBoundingClientRect(); return b.width && (b.right > r.right + 1 || b.left < r.left - 1); }).map((el) => el.className || el.tagName);
      return { szerokosc: r.width, przewijanie: document.documentElement.scrollWidth > window.innerWidth, wystaje: wystaje.slice(0, 3) };
    }, OKNO);
    wynik(`ustawienia: 400 px — zakładka „${nazwa}” mieści się w oknie bez poziomego przewijania`, uklad.szerokosc <= 400 && !uklad.przewijanie && !uklad.wystaje.length, JSON.stringify(uklad));
    await zrzut(strona, "ustawienia-asystenta-400-" + nazwa);
  }
  wynik("ustawienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszUstawienGlosu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  await karta(strona, "glos").click();
  await pole(strona, "tempo").waitFor({ state: "visible", timeout: 5000 });
  wynik("głos: tempo ma suwak 0,75–1,5 z opisem wartości", (await pole(strona, "tempo").getAttribute("min")) === "0.75" && (await pole(strona, "tempo").getAttribute("max")) === "1.5"
    && (await pole(strona, "tempo").getAttribute("aria-valuetext")) === "1,00×");
  await ustawSuwak(strona, "tempo", 1.25);
  await czekajNaStan(strona, /Zapisano: tempo mowy/);
  let l = (await licznik()).asystent;
  wynik("głos: zmiana tempa zapisuje tylko to pole w usłudze", JSON.stringify(l.zapisyUstawien) === JSON.stringify([{ tempo: 1.25 }]), JSON.stringify(l.zapisyUstawien));
  wynik("głos: wartość obok suwaka pokazuje nowe tempo", (await pole(strona, "tempo-wartosc").innerText()) === "1,25×");
  await pole(strona, "czytaj_odpowiedzi").check();
  await czekajNaStan(strona, /Zapisano: czytanie odpowiedzi/);
  await pole(strona, "wypelniacz").uncheck();
  await czekajNaStan(strona, /Zapisano: wypełniacz/);
  await strona.locator(`${OKNO} [data-klucz="ua|pole|koniec-cisza"]`).check();
  await pole(strona, "koniec_po_ciszy_min").waitFor({ state: "visible" });
  await czekajNaStan(strona, /Zapisano: koniec rozmowy głosowej/);
  await pole(strona, "koniec_po_ciszy_min").fill("500");
  await pole(strona, "koniec_po_ciszy_min").press("Tab");
  await czekajNaStan(strona, /od 1 do 120/);
  l = (await licznik()).asystent;
  wynik("głos: „Kończy się sama po ciszy” zapisuje 10 min, a wartość spoza zakresu jest odrzucona na stronie i wraca do zapisanej",
    JSON.stringify(l.zapisyUstawien.slice(-1)) === JSON.stringify([{ koniec_po_ciszy_min: 10 }]) && (await pole(strona, "koniec_po_ciszy_min").inputValue()) === "10", JSON.stringify(l.zapisyUstawien));
  wynik("głos: stan zapisu jest w stopce okna", /od 1 do 120/.test(await stanOkna(strona)));
  await zamknijOkno(strona, () => strona.keyboard.press("Escape"));
  await strona.locator(p.POLE_PASKA).fill("Jak się ma Caddy?");
  await strona.keyboard.press("Enter");
  await p.czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.waitForFunction(() => window.__odtwarzanie.start.length >= 1, null, { timeout: 8000 }).catch(() => undefined);
  l = (await licznik()).asystent;
  wynik("głos: odpowiedź na pytanie pisane jest czytana na głos, a żądania mowy niosą tempo z ustawień",
    l.mowa.length >= 1 && l.tempoMowy.length === l.mowa.length && l.tempoMowy.every((t) => t === 1.25), JSON.stringify({ mowa: l.mowa, tempo: l.tempoMowy }));
  wynik("głos: czytanie odpowiedzi tekstowej nie przełącza strony w rozmowę głosową", await strona.evaluate(() => !document.querySelector("#asystent-okno").getAttribute("data-faza")));
  wynik("głos: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszRozmowWUstawieniach(przegladarka) {
  await ustaw({ asystent_rozmowy: "kilka" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  const wiersze = strona.locator(`${OKNO} .ustawienia-asystenta-rozmowa`);
  await strona.waitForFunction((s) => document.querySelectorAll(s + " .ustawienia-asystenta-rozmowa").length === 3, OKNO, { timeout: 5000 });
  const tytuly = await wiersze.locator(".ustawienia-asystenta-rozmowa-tytul").allInnerTexts();
  wynik("rozmowy: lista od najnowszej z pierwszym pytaniem, datą i liczbą wiadomości",
    /Sprawdź kopie zapasowe/.test(tytuly[0]) && /Dlaczego Caddy/.test(tytuly[2]) && /2 wiadomości/.test(await wiersze.first().innerText()), JSON.stringify(tytuly));
  wynik("rozmowy: rozmowy z trwającą odpowiedzią nie da się usunąć", /Trwa odpowiedź/.test(tytuly[0]) && await wiersze.first().locator("button", { hasText: "Usuń" }).isDisabled());
  const usun = wiersze.nth(1).locator("button", { hasText: "Usuń" });
  wynik("rozmowy: przycisk usuwania ma nazwę z pytaniem rozmowy", (await usun.getAttribute("aria-label")) === "Usuń rozmowę: Ile miejsca zostało na dysku?");
  await usun.click();
  const potwierdzenie = strona.locator(`${OKNO} .ustawienia-asystenta-potwierdzenie`);
  await potwierdzenie.waitFor({ state: "visible" });
  // Potwierdzenie nazywa rozmowę i opisuje skutek usunięcia (wiadomości i załączniki znikają); fokus na „Anuluj”, nic nie usunięto przed potwierdzeniem.
  wynik("rozmowy: usunięcie wymaga potwierdzenia, a fokus trafia na „Anuluj”", /Ile miejsca zostało na dysku\?.*Znikną jej wiadomości i załączniki/s.test(await potwierdzenie.innerText())
    && await strona.evaluate(() => document.activeElement.textContent === "Anuluj") && (await licznik()).asystent.usunieteRozmowy.length === 0,
    (await potwierdzenie.innerText()).replace(/\s+/g, " ").slice(0, 160));
  await strona.keyboard.press("Escape");
  wynik("rozmowy: Esc zamyka samo potwierdzenie, okno zostaje, a fokus wraca na „Usuń”",
    await potwierdzenie.count() === 0 && await strona.locator(OKNO).isVisible() && await strona.evaluate(() => /^Usuń rozmowę: Ile miejsca/.test(document.activeElement.getAttribute("aria-label") || "")));
  await usun.click();
  await potwierdzenie.locator("button", { hasText: "Usuń rozmowę" }).click();
  await strona.waitForFunction((s) => document.querySelectorAll(s + " .ustawienia-asystenta-rozmowa").length === 2, OKNO, { timeout: 5000 });
  let l = (await licznik()).asystent;
  wynik("rozmowy: po potwierdzeniu znika tylko ta jedna rozmowa", JSON.stringify(l.usunieteRozmowy) === JSON.stringify(["2222222222222222"]) && Object.keys(l.historia).sort().join() === "1111111111111111,3333333333333333",
    JSON.stringify(l.usunieteRozmowy));
  wynik("rozmowy: komunikat mówi, że zniknęła też pamięć modelu i załączniki", /pamięcią modelu i załącznikami/.test(await stanOkna(strona)));
  await strona.locator(`${OKNO} [data-klucz="ua|usun-wszystkie"]`).waitFor({ state: "visible" });
  wynik("rozmowy: „Usuń wszystkie” jest nieaktywne, dopóki trwa odpowiedź w jednej z rozmów", await strona.locator(`${OKNO} [data-klucz="ua|usun-wszystkie"]`).isDisabled());
  await wiersze.nth(1).locator("button", { hasText: "Otwórz" }).click();
  await strona.locator(OKNO).waitFor({ state: "hidden" });
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await strona.waitForFunction(() => /Odpowiedź na: Dlaczego Caddy/.test(document.querySelector("#asystent-rozmowa").textContent), null, { timeout: 5000 });
  wynik("rozmowy: „Otwórz” pokazuje rozmowę w panelu i zapamiętuje ją w przeglądarce", (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY)) === "1111111111111111");
  await otworzZMenu(strona);
  await strona.waitForFunction((s) => /Otwarta/.test(document.querySelector(s).textContent), OKNO, { timeout: 5000 });
  const otwarta = strona.locator(`${OKNO} .ustawienia-asystenta-rozmowa`, { hasText: "Dlaczego Caddy" });
  wynik("rozmowy: otwarta rozmowa ma znacznik „Otwarta”", /Otwarta/.test(await otwarta.innerText()));
  await otwarta.locator("button", { hasText: "Usuń" }).click();
  await strona.locator(`${OKNO} .ustawienia-asystenta-potwierdzenie button`, { hasText: "Usuń rozmowę" }).click();
  await strona.waitForFunction((s) => document.querySelectorAll(s + " .ustawienia-asystenta-rozmowa").length === 1, OKNO, { timeout: 5000 });
  wynik("rozmowy: usunięcie otwartej rozmowy czyści panel i identyfikator w przeglądarce",
    (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY)) === null && !/Dlaczego Caddy/.test(await strona.locator("#asystent-rozmowa").innerText()));
  // Mock od nowa, bez zapisanych rozmów i bez trwającej odpowiedzi: usługa pozwala teraz usunąć wszystkie.
  await ustaw();
  await zamknijOkno(strona, () => strona.locator(`${OKNO} [data-klucz="ua|zamknij"]`).click());
  // Panel boczny jest otwarty od „Otwórz”, więc pytanie idzie z jego pola.
  await strona.locator("#asystent-pole").fill("Pierwsze pytanie");
  await strona.keyboard.press("Enter");
  await p.czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await otworzZMenu(strona);
  // Lista z poprzedniego otwarcia zostaje do czasu odświeżenia, więc test czeka na nową rozmowę.
  await strona.waitForFunction((s) => { const w = document.querySelectorAll(s + " .ustawienia-asystenta-rozmowa"); return w.length === 1 && /Pierwsze pytanie/.test(w[0].textContent); }, OKNO, { timeout: 5000 });
  await strona.locator(`${OKNO} [data-klucz="ua|usun-wszystkie"]`).click();
  await strona.locator(`${OKNO} .ustawienia-asystenta-potwierdzenie button`, { hasText: "Usuń wszystkie" }).click();
  await strona.locator(`${OKNO} [data-klucz="ua|rozmowy-pusto"]`).waitFor({ state: "visible", timeout: 5000 });
  l = (await licznik()).asystent;
  wynik("rozmowy: „Usuń wszystkie” po potwierdzeniu czyści listę i panel", JSON.stringify(l.usunieteRozmowy) === JSON.stringify(["wszystkie"]) && !Object.keys(l.historia).length
    && /Usunięto 1 rozmowę/.test(await stanOkna(strona)) && (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY)) === null, JSON.stringify(l.usunieteRozmowy));
  wynik("rozmowy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszInstrukcjiWUstawieniach(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  await karta(strona, "instrukcja").click();
  const tekst = pole(strona, "instrukcja");
  await tekst.waitFor({ state: "visible", timeout: 5000 });
  const domyslna = await tekst.inputValue();
  wynik("instrukcja: pole pokazuje obecną instrukcję, ostrzeżenie o uprawnieniach i wymaganych polach",
    /__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__/.test(domyslna) && /pełnymi uprawnieniami na serwerach/.test(await strona.locator(OKNO).innerText()) && /\{lista_napraw\}/.test(await strona.locator(OKNO).innerText()));
  wynik("instrukcja: bez zmian „Zapisz” i „Przywróć domyślną” są nieaktywne, a historia wersji jest pusta",
    await strona.locator(`${OKNO} [data-klucz="ua|ins-zapisz"]`).isDisabled() && await strona.locator(`${OKNO} [data-klucz="ua|ins-domyslna"]`).isDisabled()
    && /Nie ma jeszcze poprzednich wersji/.test(await strona.locator(OKNO).innerText()));
  await tekst.fill(domyslna.replace("__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__\n", "").replace("{lista_napraw}", ""));
  wynik("instrukcja: edycja pokazuje niezapisane zmiany i licznik znaków", /niezapisane zmiany/.test(await strona.locator(OKNO).innerText()) && /z 24\s000 znaków/.test(await strona.locator("#ustawienia-asystenta-licznik").innerText()));
  await strona.locator(`${OKNO} [data-klucz="ua|ins-zapisz"]`).click();
  await strona.locator(`${OKNO} .ustawienia-asystenta-bledy`).waitFor({ state: "visible", timeout: 5000 });
  const bledyInstrukcji = await strona.locator(`${OKNO} .ustawienia-asystenta-bledy li`).allInnerTexts();
  wynik("instrukcja: usługa odrzuca instrukcję bez znacznika i pól, a okno wymienia wszystkie braki i oznacza pole",
    bledyInstrukcji.length === 2 && /znacznik/.test(bledyInstrukcji[0]) && /\{lista_napraw\}/.test(bledyInstrukcji[1]) && (await tekst.getAttribute("aria-invalid")) === "true"
    && /ustawienia-asystenta-bledy/.test(await tekst.getAttribute("aria-describedby")), JSON.stringify(bledyInstrukcji));
  await tekst.fill("Odpowiadaj krótko.\n" + domyslna);
  await strona.locator(`${OKNO} [data-klucz="ua|ins-zapisz"]`).click();
  await czekajNaStan(strona, /Zapisano instrukcję/);
  let l = (await licznik()).asystent;
  wynik("instrukcja: poprawna instrukcja zapisuje się z wersją, którą właściciel edytował",
    l.zapisyInstrukcji.length === 2 && l.zapisyInstrukcji[1].wersja === "w000000000000000" && l.instrukcja.tekst.startsWith("Odpowiadaj krótko.") && !(await strona.locator(`${OKNO} .ustawienia-asystenta-bledy`).count()));
  const wersje = strona.locator(`${OKNO} [data-klucz="ua|wersje"] > li`);
  wynik("instrukcja: poprzednia treść trafia do historii wersji (domyślna)", (await wersje.count()) === 1 && /domyślna/.test(await wersje.first().innerText()));
  await wersje.first().locator("button", { hasText: "Podgląd" }).click();
  const podglad = strona.locator(`${OKNO} [data-klucz="ua|podglad-tekst"]`);
  await podglad.waitFor({ state: "visible", timeout: 5000 });
  wynik("instrukcja: podgląd wersji jest tylko do odczytu i ma jej treść", (await podglad.getAttribute("readonly")) !== null && (await podglad.inputValue()) === domyslna);
  // Ktoś zmienił instrukcję w innym oknie: zapis starej wersji jest odrzucony z możliwością wczytania obecnej.
  await tekst.fill("Odpowiadaj bardzo krótko.\n" + domyslna);
  // Ktoś zapisał instrukcję w innym oknie: wersja, którą edytuje to okno, jest już nieaktualna.
  await fetch(p.STUB + "/api/asystent/instrukcja", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tekst: "Z innego okna.\n" + domyslna, wersja: "w000000000000001" }) });
  await strona.locator(`${OKNO} [data-klucz="ua|ins-zapisz"]`).click();
  await strona.locator(`${OKNO} [data-klucz="ua|ins-wczytaj"]`).waitFor({ state: "visible", timeout: 5000 });
  wynik("instrukcja: konflikt wersji jest opisany, a szkic zostaje w polu", /zmienił instrukcję w międzyczasie/.test(await strona.locator(OKNO).innerText()) && /bardzo krótko/.test(await tekst.inputValue()));
  await strona.locator(`${OKNO} [data-klucz="ua|ins-wczytaj"]`).click();
  await strona.waitForFunction((s) => document.querySelector(s).value.startsWith("Z innego okna."), `${OKNO} [data-klucz="ua|pole|instrukcja"]`, { timeout: 5000 });
  wynik("instrukcja: „Wczytaj obecną instrukcję” pokazuje treść z serwera", /^Z innego okna\./.test(await tekst.inputValue()));
  await strona.locator(`${OKNO} [data-klucz="ua|ins-domyslna"]`).click();
  await strona.locator(`${OKNO} .ustawienia-asystenta-potwierdzenie button`, { hasText: "Przywróć domyślną" }).click();
  await czekajNaStan(strona, /Przywrócono instrukcję domyślną/);
  l = (await licznik()).asystent;
  wynik("instrukcja: przywrócenie domyślnej po potwierdzeniu wraca do treści z programu i dopisuje wersję do historii",
    l.zapisyInstrukcji[l.zapisyInstrukcji.length - 1].rodzaj === "przywroc:domyslna" && (await tekst.inputValue()) === domyslna && (await wersje.count()) === 3);
  // Wersje od najnowszej: „Z innego okna.”, „Odpowiadaj krótko.”, domyślna.
  await wersje.nth(1).locator("button", { hasText: "Przywróć" }).click();
  await strona.locator(`${OKNO} .ustawienia-asystenta-potwierdzenie button`, { hasText: "Przywróć wersję" }).click();
  await czekajNaStan(strona, /Przywrócono wersję/);
  wynik("instrukcja: przywrócenie dowolnej wersji z historii", /^Odpowiadaj krótko\./.test(await tekst.inputValue()), (await tekst.inputValue()).slice(0, 40));
  wynik("instrukcja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszMikrofonuWUstawieniach(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  await karta(strona, "mikrofon").click();
  await pole(strona, "czulosc").waitFor({ state: "visible" });
  wynik("mikrofon: domyślnie średnia czułość i koniec wypowiedzi po 1,4 s ciszy (suwak 0,6–3 s)",
    (await pole(strona, "czulosc").inputValue()) === "3" && (await pole(strona, "cisza").inputValue()) === "1400" && (await pole(strona, "cisza").getAttribute("min")) === "600"
    && (await pole(strona, "cisza").getAttribute("max")) === "3000" && (await pole(strona, "cisza-wartosc").innerText()) === "1,4 s");
  const opcje = await pole(strona, "urzadzenie").locator("option").allInnerTexts();
  wynik("mikrofon: wybór mikrofonu ma mikrofon domyślny i wyjaśnienie o nazwach po zgodzie", opcje[0] === "Domyślny mikrofon systemu" && /po zgodzie na mikrofon/.test(await strona.locator(OKNO).innerText()), JSON.stringify(opcje));
  await ustawSuwak(strona, "czulosc", 5);
  await ustawSuwak(strona, "cisza", 2000);
  const zapis = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_MIKROFONU);
  wynik("mikrofon: czułość i czas ciszy zapisują się w tej przeglądarce, a nie w usłudze",
    zapis && zapis.czulosc === 5 && zapis.ciszaMs === 2000 && zapis.urzadzenie === "" && !((await licznik()).asystent || { zapisyUstawien: [] }).zapisyUstawien.length, JSON.stringify(zapis));
  await strona.reload();
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await otworzZMenu(strona);
  await karta(strona, "mikrofon").click();
  wynik("mikrofon: po przeładowaniu okno pokazuje zapisane wartości", (await pole(strona, "czulosc").inputValue()) === "5" && (await pole(strona, "cisza-wartosc").innerText()) === "2,0 s"
    && (await pole(strona, "czulosc").getAttribute("aria-valuetext")) === "bardzo wysoka");
  await strona.locator(`${OKNO} [data-klucz="ua|mikrofon-domyslne"]`).click();
  const poPrzywroceniu = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_MIKROFONU);
  wynik("mikrofon: „Przywróć domyślne” wraca do średniej czułości i 1,4 s", poPrzywroceniu.czulosc === 3 && poPrzywroceniu.ciszaMs === 1400 && (await pole(strona, "cisza").inputValue()) === "1400");
  await strona.evaluate((k) => localStorage.setItem(k, JSON.stringify({ czulosc: 99, ciszaMs: 50, urzadzenie: 7 })), KLUCZ_MIKROFONU);
  await strona.reload();
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await otworzZMenu(strona);
  await karta(strona, "mikrofon").click();
  wynik("mikrofon: uszkodzony zapis w przeglądarce daje wartości domyślne, a czas spoza zakresu najbliższą dozwoloną",
    (await pole(strona, "czulosc").inputValue()) === "3" && (await pole(strona, "cisza").inputValue()) === "600" && (await pole(strona, "urzadzenie").inputValue()) === "");
  wynik("mikrofon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszBlokuKodu(przegladarka) {
  await ustaw({ asystent_odpowiedz: "dluga-tresc" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(p.POLE_PASKA).fill("Zrób pełną diagnozę");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  await strona.waitForFunction(() => /usługa działa\./.test(document.querySelector("#asystent-rozmowa").textContent) && !Array.from(document.querySelectorAll("[data-asystent-zatrzymaj]")).some((b) => !b.hidden), null, { timeout: 10000 });
  const blok = await strona.evaluate(() => {
    const kody = Array.from(document.querySelectorAll("#asystent-rozmowa pre.asystent-kod"));
    const k = kody[0];
    return k && { liczba: kody.length, tekst: k.querySelector("code").textContent, wAkapicie: !!k.closest("p"), fokus: k.getAttribute("tabindex"), nazwa: k.getAttribute("aria-label"), bialeZnaki: getComputedStyle(k).whiteSpace };
  });
  wynik("markdown: blok kodu z odpowiedzi jest blokiem <pre><code> z zachowanymi wierszami, poza akapitem, dostępny z klawiatury",
    blok && blok.liczba === 1 && blok.tekst === "sudo systemctl restart danaco-caddy.service\njournalctl -u danaco-caddy -n 20 --no-pager" && !blok.wAkapicie && blok.fokus === "0" && /kodu/.test(blok.nazwa) && /pre/.test(blok.bialeZnaki), JSON.stringify(blok));
  const tekst = await strona.locator("#asystent-rozmowa").innerText();
  wynik("markdown: znaczniki bloku (```), nagłówka (##) i blok akcji nie są widoczne", !/```|##|"akcja"/.test(tekst) && /Podsumowanie/.test(tekst));
  wynik("markdown: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

module.exports = { scenariusze: { scenariuszOknaUstawien, scenariuszUstawienGlosu, scenariuszRozmowWUstawieniach, scenariuszInstrukcjiWUstawieniach, scenariuszMikrofonuWUstawieniach, scenariuszBlokuKodu } };
