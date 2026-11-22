// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { build } from "esbuild";
import { readFileSync, readdirSync, existsSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const katalog = dirname(fileURLToPath(import.meta.url));
const wynik = join(process.env.DANACO_TERMINAL_WYNIK || join(katalog, ".."), "terminal.js");
const OCZEKIWANA_LICZBA_ELEMENTOW_STYLE = 3;
const WZORZEC_ATRYBUTU_STYLE = /([\w$]+)\.setAttribute\("style",`\$\{\1\.getAttribute\("style"\)\|\|""\}\$\{([\w$]+)\};`\)/g;

// Polityka treści strony blokuje elementy <style> i atrybut style ustawiany przez setAttribute, więc xterm.js dostaje ich odpowiedniki:
// arkusze konstruowane zamiast elementów oraz style.cssText zamiast atrybutu. Liczby zamian są sprawdzane, bo zależą od wersji pakietu.
const poprawkaPolitykiTresci = {
  name: "xterm-polityka-tresci",
  setup(budowa) {
    budowa.onLoad({ filter: /@xterm[\\/]xterm[\\/]lib[\\/]xterm\.mjs$/ }, (argumenty) => {
      let elementy = 0;
      let atrybuty = 0;
      const tekst = readFileSync(argumenty.path, "utf8")
        .replace(/[\w$.]+\.createElement\("style"\)/g, () => {
          elementy += 1;
          return "__utworzStyl()";
        })
        .replace(WZORZEC_ATRYBUTU_STYLE, (_, element, wartosc) => {
          atrybuty += 1;
          return `${element}.style.cssText=(${element}.style.cssText||"")+${wartosc}+";"`;
        });
      if (elementy !== OCZEKIWANA_LICZBA_ELEMENTOW_STYLE || atrybuty !== 1) {
        throw new Error(`xterm.js: ${elementy} elementów style (oczekiwano ${OCZEKIWANA_LICZBA_ELEMENTOW_STYLE}) i ${atrybuty} atrybutów style (oczekiwano 1): sprawdź poprawki w build.mjs po zmianie wersji.`);
      }
      const wstawkaImportu = `import { utworzStyl as __utworzStyl } from ${JSON.stringify(join(katalog, "csp-style.js"))};\n`;
      return { contents: wstawkaImportu + tekst, loader: "js", resolveDir: dirname(argumenty.path) };
    });
  },
};

await build({
  entryPoints: [join(katalog, "input.js")],
  outfile: wynik,
  bundle: true,
  minify: true,
  format: "iife",
  globalName: "DanacoTerminal",
  target: "es2022",
  legalComments: "none",
  loader: { ".css": "text" },
  plugins: [poprawkaPolitykiTresci],
  banner: { js: "/* Danaco Diagnostic: terminal w przeglądarce oparty na xterm.js (MIT). Teksty licencji: /terminal-licencje.txt */" },
  logLevel: "info",
});

const pakiety = [];
function zbierz(korzen) {
  for (const wpis of readdirSync(korzen, { withFileTypes: true })) {
    if (!wpis.isDirectory()) continue;
    if (wpis.name.startsWith("@")) { zbierz(join(korzen, wpis.name)); continue; }
    const opis = join(korzen, wpis.name, "package.json");
    if (existsSync(opis)) pakiety.push(join(korzen, wpis.name));
  }
}
zbierz(join(katalog, "node_modules"));
const bloki = [];
for (const sciezka of pakiety.sort()) {
  const opis = JSON.parse(readFileSync(join(sciezka, "package.json"), "utf8"));
  if (opis.name === "esbuild" || opis.name.startsWith("@esbuild/")) continue;
  const plikLicencji = readdirSync(sciezka).find((n) => /^licen[cs]e(\.md|\.txt)?$/i.test(n));
  const tekst = plikLicencji ? readFileSync(join(sciezka, plikLicencji), "utf8").trim() : `Licencja: ${opis.license}`;
  bloki.push(`${opis.name} ${opis.version} (${opis.license})\n${"-".repeat(60)}\n${tekst}`);
}
writeFileSync(join(dirname(wynik), "licenses.txt"), bloki.join("\n\n\n") + "\n");
