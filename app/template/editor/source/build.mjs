// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { build } from "esbuild";
import { readFileSync, readdirSync, existsSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const katalog = dirname(fileURLToPath(import.meta.url));
const wynik = join(process.env.DANACO_EDYTOR_WYNIK || join(katalog, ".."), "editor.js");

await build({
  entryPoints: [join(katalog, "input.js")],
  outfile: wynik,
  bundle: true,
  minify: true,
  format: "iife",
  globalName: "DanacoEdytor",
  target: "es2020",
  legalComments: "none",
  banner: { js: "/* Danaco Diagnostic: edytor kodu oparty na CodeMirror 6 (MIT) i pakietach Lezer. Teksty licencji: /edytor-licencje.txt */" },
  logLevel: "info",
});

// Licencje pakietów, które trafiły do pakietu: nazwa, wersja i pełny tekst licencji każdego z nich.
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
