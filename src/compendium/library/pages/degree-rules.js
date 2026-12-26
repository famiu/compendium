// What grades picked for the courses in progress, and a plan of terms, come to. No
// part of it reads the page: the Degree page (degree.js) and the planner (plan.html)
// give it the facts degree_pages.py puts in them, and show what it returns.
const degreeRules = (() => {
  const fmt = (n) => String(Math.round(n * 100) / 100);
  const either = (xs) => xs.length === 1 ? xs[0] : xs.slice(0, -1).join(', ') + ' or ' + xs[xs.length - 1];

  // The term's GPA and the CGPA with the grades picked by term and course: a picked grade
  // counts as a graded retake does, by data.retakes. Grades without points count toward neither.
  function project(data, picked, number) {
    const points = (grade) => grade ? data.points[grade] ?? (data.numeric && !(grade in data.points) && !isNaN(grade) ? grade : null) : null;
    const avg = (pairs) => {
      let pts = 0, cr = 0;
      for (const [code, grade] of pairs) {
        const p = points(grade);
        if (p == null) continue;
        const c = Number(data.credits[code]);
        pts += Number(p) * c; cr += c;
      }
      return cr ? (Math.round(pts / cr * 100 + 1e-9) / 100).toFixed(2) : '—';
    };
    const counted = (grades) => {  // those of a course's grades, the earliest first, that count (grades.py)
      if (data.retakes === 'all') return grades;
      const known = data.retakes === 'best' ? grades.filter((g) => points(g) != null) : [];
      if (!known.length) return grades.slice(-1);
      return [known.reduce((a, b) => (points(b) - points(a)) * (data.lower ? -1 : 1) > 0 ? b : a)];
    };
    const all = new Map();
    for (const t of data.terms) {
      const term = t.attempts.map(([c, g]) => [c, g || picked[t.number]?.[c]]);
      for (const [code, grade] of term) if (grade) all.set(code, [...(all.get(code) || []), grade]);
      if (t.number === number) return {gpa: avg(term), cgpa: avg([...all].flatMap(([c, gs]) => counted(gs).map((g) => [c, g])))};
    }
  }

  // The rules of a plan, a list of terms each a list of course codes, for the facts F
  // of degree_pages.plan_page. A course's conditions are checked against what is passed or
  // in progress and what earlier terms of the plan hold, as compendium degree status
  // checks them now.
  function planner(F) {
    const C = F.courses, now = new Set([...F.passed, ...F.pending]);
    const credits = (codes) => [...codes].reduce((s, c) => s + (C[c] ? Number(C[c].credits) : 0), 0);
    const nth = (i) => `${F.term[0].toUpperCase()}${F.term.slice(1)} ${F.next.number + i}`;
    // Term i of the plan: its name, as the records' names go on, and its number in the degree.
    const name = (i) => F.next.names[i] || nth(i);
    const numbered = (i) => F.next.names[i] ? nth(i) : '';

    // A saved plan as it can still stand, and what was taken out of it.
    function clean(saved) {
      const dropped = [], seen = new Set();
      const terms = (Array.isArray(saved) ? saved : []).filter(Array.isArray).map((t) => t.filter((c) => {
        if (typeof c !== 'string' || seen.has(c)) return false;
        if (!C[c]) dropped.push(`${c}, no longer in the curriculum`);
        else if (F.passed.includes(c)) dropped.push(`${c}, passed`);
        else if (F.pending.includes(c)) dropped.push(`${c}, in progress`);
        else { seen.add(c); return true; }
        return false;
      }));
      return {terms: terms.length ? terms : [[]], dropped};
    }

    // What keeps course c from being taken in term i of the plan: [kind, text]
    // pairs, kind 'no' for a condition that does not hold, 'ask' for one that cannot be checked.
    function issues(terms, c, i) {
      const before = new Set(now);
      terms.slice(0, i).forEach((t) => t.forEach((x) => before.add(x)));
      const out = [];
      for (const r of C[c].requires) {
        if (r.courses) {
          const miss = r.courses.filter((x) => !before.has(x));
          if (miss.length) out.push(['no', `needs ${miss.join(', ')} first`]);
        } else if (r.credits) {
          const have = credits(before);
          if (have < Number(r.credits)) out.push(['no', `needs ${fmt(Number(r.credits))} credits first; the plan has ${fmt(have)} by then`]);
        } else if (r.other) {
          out.push(['ask', r.other]);
        } else {
          const kind = r.major ? 'major' : 'minor', names = r[kind], declared = F.declared[kind];
          if (!names.some((n) => declared.includes(n))) out.push(['no', `${either(names)} ${kind} only` + (declared.length ? '' : ` (no ${kind} declared)`)]);
        }
      }
      return out;
    }
    const state = (is) => is.some((x) => x[0] === 'no') ? 'no' : is.length ? 'ask' : 'ok';

    // The courses that can be added to term i, by state, those more courses need first.
    function choices(terms, i) {
      const planned = new Set(terms.flat()), groups = {ok: [], ask: [], no: []};
      Object.keys(C).filter((c) => !now.has(c) && !planned.has(c))
        .sort((a, b) => C[b].opens - C[a].opens || C[b].core - C[a].core || a.localeCompare(b))
        .forEach((c) => groups[state(issues(terms, c, i))].push(c));
      return groups;
    }

    // The degree as it would stand with every planned course passed.
    function after(terms) {
      const planned = terms.flat(), all = new Set([...now, ...planned]);
      const cores = Object.keys(C).filter((c) => C[c].core);
      return {
        planned: credits(planned), credits: credits(all), need: Number(F.need),
        blocked: terms.reduce((n, t, i) => n + t.filter((c) => state(issues(terms, c, i)) === 'no').length, 0),
        cores: cores.length, coreLeft: cores.filter((c) => !all.has(c)),
        pools: F.pools.map((p) => ({kind: p.kind, name: p.name, need: Number(p.need), done: credits(p.courses.filter((c) => all.has(c)))})),
      };
    }

    function text(terms) {
      const out = [`Plan for the ${F.term}s after ${F.after || `this ${F.term}`}`, ''];
      terms.forEach((t, i) => {
        out.push(`${name(i)}${numbered(i) ? `, ${numbered(i).toLowerCase()}` : ''} (${fmt(credits(t))} credits)`);
        for (const c of t) {
          const is = issues(terms, c, i);
          out.push(`  ${c}  ${C[c].name}  ${fmt(Number(C[c].credits))}` + (is.length ? `  [${is.map((x) => x[1]).join('; ')}]` : ''));
        }
        if (!t.length) out.push('  (none)');
        out.push('');
      });
      const a = after(terms);
      out.push(`After this plan, with every current and planned course passed: ${fmt(a.credits)} of ${fmt(a.need)} credits`);
      for (const p of a.pools) out.push(`  ${p.kind} ${p.name}: ${fmt(p.done)} of ${fmt(p.need)} credits`);
      out.push(a.coreLeft.length ? `  core courses not in the plan: ${a.coreLeft.join(', ')}` : '  every core course is passed, in progress or in the plan');
      return out.join('\n') + '\n';
    }

    return {credits, name, numbered, clean, issues, state, choices, after, text};
  }

  // Where a plan is kept: in store, under a name with the compendium folder's id, so that each
  // folder served at one address has its own. A plan under the bare name belongs to no
  // folder until the first whose curriculum has one of its courses takes a copy and marks it.
  const PLAN = 'compendium.plan';
  function plans(store, id, courses) {
    const key = id ? `${PLAN}.${id}` : PLAN;
    const read = (k) => { try { return JSON.parse(store.getItem(k) || 'null'); } catch (e) { return null; } };
    const write = (k, v) => { try { store.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } };
    return {
      load() {
        const own = read(key);
        if (own || !id) return own && own.terms;
        const bare = read(PLAN);
        if (!bare || bare.dataset || !Array.isArray(bare.terms) || !bare.terms.flat().some((c) => Object.hasOwn(courses, c))) return null;
        if (write(key, {terms: bare.terms})) write(PLAN, {...bare, dataset: id});
        return bare.terms;
      },
      save: (terms) => write(key, {terms}),
    };
  }

  return {fmt, project, planner, plans};
})();
