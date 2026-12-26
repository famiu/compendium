# Third-party files

Files in this folder that come from other projects, unmodified unless noted. The licence
texts, with their copyright notices, are in `licenses/`.

| File | Project | Licence |
|---|---|---|
| `js/katex.min.js` | [KaTeX](https://katex.org) 0.19.0, Khan Academy and other contributors | [MIT](licenses/katex-MIT.txt) |
| `js/mathlive.min.js` | [MathLive](https://mathlive.io) 0.111.4, Arno Gourdol | [MIT](licenses/mathlive-MIT.txt) |
| `js/shiki.min.js` | [Shiki](https://shiki.style) 4.8.2, Pine Wu, Anthony Fu and other contributors, joined with the grammars below by `scripts/refresh-shiki.mjs` | [MIT](licenses/shiki-MIT.txt) |
| in `js/shiki.min.js` | Grammars of programming languages, from [tm-grammars](https://github.com/shikijs/textmate-grammars-themes) | [MIT, Apache 2.0 and BSD](licenses/shiki-grammars.txt), by grammar |
| in `js/shiki.min.js` | The grammar of [MATLAB](https://github.com/mathworks/MATLAB-Language-grammar), The MathWorks, Inc. | [BSD](licenses/matlab-grammar-BSD.txt) |
| in `js/shiki.min.js` | The grammars of MIPS assembly, TOML and YAML, from [TextMate's bundles](https://github.com/textmate) | [Permissive](licenses/textmate-bundles.txt) |
| `js/viz-standalone.js` | [Viz.js](https://viz-js.com) 3.11.0, Michael Daines, which contains the programs below | [MIT](licenses/viz.js-MIT.txt) |
| in `js/viz-standalone.js` | [Graphviz](https://graphviz.org) 12.2.0, AT&T and other contributors, compiled to WebAssembly | [EPL 1.0](licenses/graphviz-EPL-1.0.txt) |
| in `js/viz-standalone.js` | [Expat](https://libexpat.github.io), Thai Open Source Software Center, Clark Cooper and the Expat maintainers, compiled to WebAssembly | [MIT](licenses/expat-MIT.txt) |
| in `js/viz-standalone.js` | Runtime code of [Emscripten](https://emscripten.org), which compiled them, and its C library, [musl](https://musl.libc.org) | [MIT](licenses/emscripten-MIT.txt), [MIT](licenses/musl-MIT.txt) |
| `fonts/ibm-plex-sans-*.woff2` | [IBM Plex Sans](https://github.com/IBM/plex), from `@fontsource-variable/ibm-plex-sans` | [SIL OFL 1.1](licenses/ibm-plex-OFL-1.1.txt) |
| `fonts/jetbrains-mono-*.woff2` | [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono), from `@fontsource-variable/jetbrains-mono`; `jetbrains-mono-symbols-wght-normal.woff2` is a subset holding the arrows, box-drawing and other symbols outside the Latin and Greek files | [SIL OFL 1.1](licenses/jetbrains-mono-OFL-1.1.txt) |
| `fonts/stix-two-math.woff2` | [STIX Two Math](https://github.com/stipub/stixfonts), from CTAN `stix2-otf`, converted to WOFF2 | [SIL OFL 1.1](licenses/stix-two-OFL-1.1.txt) |
| `fonts/reenie-beanie.woff2` | [Reenie Beanie](https://fonts.google.com/specimen/Reenie+Beanie), James Grieshaber, converted to WOFF2: the handwriting of the welcome and Help pages | [SIL OFL 1.1](licenses/reenie-beanie-OFL-1.1.txt) |
| `fonts/KaTeX_*.woff2` | The fonts of [KaTeX](https://katex.org), from MathLive, which draws formulas with them as they are written | [SIL OFL 1.1](licenses/katex-fonts-OFL-1.1.txt) |
| `icons/*.svg` | [Lobe Icons](https://github.com/lobehub/lobe-icons) 1.107.0, LobeHub: the logos of the companies, models and agents named by each file, which are their owners' trademarks, shown beside a model's or an agent's name to say whose it is | [MIT](licenses/lobe-icons-MIT.txt) |

`fonts.py` embeds a subset of the other fonts in the pages it builds.

## Graphviz

The source code of Graphviz 12.2.0 is available under the Eclipse Public License 1.0 at
<https://gitlab.com/graphviz/graphviz/-/tree/12.2.0>, and the build that turns it into
`viz-standalone.js` at <https://github.com/mdaines/viz-js>. Its contributors give no warranty
and accept no liability for it, as sections 5 and 6 of that licence say. The terms of
Compendium that differ from that licence are offered by the authors of Compendium alone.
Combining the two is allowed by the first additional permission in Compendium's
`LICENSE-EXCEPTIONS.md`.
