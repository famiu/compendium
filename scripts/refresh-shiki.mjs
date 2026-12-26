// Builds src/compendium/assets/js/shiki.min.js, which colours code: Shiki with the languages
// below and its licence on top. It gives one function,
// highlight(code, language), whose HTML has each token in a span with the classes that
// tokens.css colours, or null for a language it does not know. highlight.knows(language) tells. The grammars'
// own licences go in licenses/shiki-grammars.txt.
//
//   npm install --prefix <dir> --ignore-scripts shiki@<version> tm-grammars esbuild
//   node scripts/refresh-shiki.mjs <dir>/node_modules
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { basename, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const modules = resolve(process.argv[2]), { build } = createRequire(join(modules, 'x.js'))('esbuild');
const assets = join(import.meta.dirname, '..', 'src', 'compendium', 'assets');
const { version } = JSON.parse(readFileSync(join(modules, 'shiki', 'package.json'), 'utf8'));
const licence = readFileSync(join(modules, 'shiki', 'LICENSE'), 'utf8').trim();

// What courses use, of the grammars whose licence is clear and allows it here, which leaves out Ada, GLSL, Gnuplot,
// Racket, SPARQL and Tcl.
const LANGUAGES = `asm bat bibtex c clojure cmake cobol common-lisp cpp csharp css csv dart diff docker elixir erlang
  fortran-fixed-form fortran-free-form fsharp gdscript go graphql groovy haskell hlsl html http ini java
  javascript json jsx julia kotlin latex lean lua make markdown matlab mipsasm objective-c ocaml pascal perl php plsql
  powershell prolog python r riscv ruby rust sas scala scheme scss shellscript shellsession solidity sql
  stata swift system-verilog toml tsx typescript vb verilog vhdl wasm xml yaml`.split(/\s+/);
const HELPERS = ['cpp-macro', 'html-derivative', 'jsonc', 'regexp', 'tex', 'xsl'];  // grammars that those are made of
const ALIASES = { arduino: 'cpp', fortran: 'fortran-free-form', golang: 'go', nasm: 'asm', octave: 'matlab' };

// The class of a token, by the most specific scope of its grammar.
const CLASSES = {
  comment: ['comment', 'punctuation.definition.comment'],
  keyword: ['keyword', 'storage', 'punctuation.definition.directive', 'punctuation.definition.keyword', 'keyword.operator.new', 'keyword.operator.expression', 'keyword.operator.word', 'keyword.operator.wordlike', 'keyword.operator.logical.python', 'keyword.operator.sizeof', 'keyword.operator.instanceof'],
  string: ['string', 'punctuation.definition.string', 'constant.other.symbol', 'markup.inserted'],
  number: ['constant.numeric', 'constant.language', 'constant.character', 'constant.other', 'support.constant', 'keyword.other.unit', 'entity.other.attribute-name'],
  'class-name': ['entity.name.type', 'entity.name.class', 'entity.name.namespace', 'support.type', 'support.class', 'entity.other.inherited-class', 'storage.type.java', 'storage.type.generic.java', 'storage.type.cs'],
  function: ['entity.name.function', 'support.function', 'meta.function-call.generic', 'entity.name.function.decorator', 'punctuation.definition.decorator', 'entity.name.command'],
  variable: ['entity.name.tag', 'support.type.property-name', 'markup.deleted', 'variable.language', 'punctuation.definition.variable'],
  punctuation: ['punctuation', 'keyword.operator', 'meta.brace'],
};
const names = Object.keys(CLASSES), colour = n => '#0000' + (n + 16).toString(16);
const theme = { name: 'classes', type: 'dark', fg: '#000000', bg: '#ffffff', settings: names.map((name, n) => ({ scope: CLASSES[name], settings: { foreground: colour(n) } })) };

// Another language that one of these can hold, such as Haml in Ruby, is left without colours.
const wanted = new Set([...LANGUAGES, ...HELPERS]);
const others = {
  name: 'others',
  setup({ onLoad }) {
    onLoad({ filter: /@shikijs[\\/]langs[\\/]dist[\\/][^\\/]+\.mjs$/ }, async ({ path }) => {
      if (wanted.has(basename(path, '.mjs'))) return;
      const { name, scopeName } = (await import(pathToFileURL(path))).default.at(-1);
      return { contents: `export default [${JSON.stringify({ name, scopeName, patterns: [], repository: {} })}]` };
    });
  },
};

await build({
  plugins: [others],
  stdin: {
    resolveDir: join(modules, '..'),
    contents: `import { createHighlighterCoreSync } from 'shiki/core';
      import { createJavaScriptRegexEngine } from 'shiki/engine/javascript';
      ${LANGUAGES.map((l, n) => `import l${n} from '@shikijs/langs/${l}';`).join('\n')}
      const shiki = createHighlighterCoreSync({ engine: createJavaScriptRegexEngine({ forgiving: true }), themes: [${JSON.stringify(theme)}], langs: [${LANGUAGES.map((_, n) => 'l' + n)}], langAlias: ${JSON.stringify(ALIASES)} });
      const known = new Set(${JSON.stringify([...LANGUAGES, ...Object.keys(ALIASES)])}.concat(shiki.getLoadedLanguages().filter(l => ${JSON.stringify(LANGUAGES)}.includes(shiki.getLanguage(l).name)))), classes = ${JSON.stringify(Object.fromEntries(names.map((name, n) => [colour(n), name])))};
      const escaped = text => text.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
      // No time limit: the first line in a language can take longer than Shiki's, which leaves the rest of it uncoloured.
      globalThis.highlight = (code, lang) => !known.has(lang) ? null : shiki.codeToTokensBase(code, { lang, theme: 'classes', tokenizeTimeLimit: 0 }).map(line => {
        let out = '', text = '', is;
        const put = () => { if (text) out += is && text.trim() ? '<span class="token ' + is + '">' + escaped(text) + '</span>' : escaped(text); text = ''; };
        for (const t of line) {
          const next = classes[t.color?.toLowerCase()];
          if (next !== is && t.content.trim()) { put(); is = next; }
          text += t.content;
        }
        put();
        return out;
      }).join('\\n');
      highlight.knows = lang => known.has(lang);
      // As a worker it colours what it is sent, {code, lang, n}, without holding up the page.
      if (globalThis.WorkerGlobalScope) onmessage = ({ data: { code, lang, n } }) => postMessage({ n, html: highlight(code, lang) });`,
  },
  bundle: true, minify: true, format: 'iife', charset: 'utf8', legalComments: 'none',
  banner: { js: `/*! shiki ${version}, with its grammars\n\n${licence}\n*/` },
  outfile: join(assets, 'js', 'shiki.min.js'),
});

const notices = readFileSync(join(modules, 'tm-grammars', 'NOTICE'), 'utf8').split(/\n=+\n/), covered = new Set();
const kept = notices.filter(notice => {
  const files = [...(notice.match(/^Files:(.*)/m)?.[1] || '').matchAll(/([\w-]+)\.json/g)].map(m => m[1]).filter(f => wanted.has(f));
  files.forEach(f => covered.add(f));
  return files.length;
});
writeFileSync(join(assets, 'licenses', 'shiki-grammars.txt'), kept.map(n => n.trim()).join('\n\n' + '='.repeat(80) + '\n\n') + '\n');
console.log('Grammars whose licence THIRD-PARTY.md has to name:', [...wanted].filter(l => !covered.has(l)).join(', '));
