// How dates and times are written, as dates.py does on the server: site.dates of the config, which
// the bar puts on the page. A page saved without one follows the browser.
//   dates.day(ms)      Wed 10 Feb, or Wed, Feb 10; with {weekday: 'long'} the weekday alone, with
//                      {year: true} the year too, with {weekday: ''} no weekday
//   dates.time(ms)     14:00, or 2:00 PM
//   dates.clock(hhmm)  the same of a time as a record has it, 14:00
window.dates ??= (() => {
  const set = () => document.documentElement.dataset.dates;
  const part = (on, options) => new Intl.DateTimeFormat('en', options).format(on);
  const clock = text => {
    const m = /^(\d\d):(\d\d)$/.exec(text);
    return m && set()?.endsWith('12-hour') ? `${m[1] % 12 || 12}:${m[2]} ${m[1] > 11 ? 'PM' : 'AM'}` : text;
  };
  return {
    day(ms, { weekday = 'short', year = false } = {}) {
      const on = new Date(ms);
      if (weekday === 'long') return part(on, { weekday });
      if (!set()) return on.toLocaleDateString(undefined, { weekday: weekday || undefined, day: 'numeric', month: 'short', year: year ? 'numeric' : undefined });
      const first = set().startsWith('month'), name = weekday && part(on, { weekday }) + (first ? ', ' : ' '), month = part(on, { month: 'short' });
      return name + (first ? `${month} ${on.getDate()}` : `${on.getDate()} ${month}`) + (year ? (first ? ', ' : ' ') + on.getFullYear() : '');
    },
    time(ms) {
      const on = new Date(ms);
      return set() ? clock([on.getHours(), on.getMinutes()].map(n => String(n).padStart(2, '0')).join(':')) : on.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
    },
    clock,
  };
})();
