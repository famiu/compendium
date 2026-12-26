const PREFIX = "mcq-studio:v3:";

// 32-bit FNV-1a.
function hashString(text) {
  let hash = 2166136261;
  for (let index = 0; index < text.length; index += 1) {
    hash ^= text.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(36);
}

function shuffle(items, random = Math.random) {
  const result = items.slice();
  for (let index = result.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(random() * (index + 1));
    [result[index], result[swapIndex]] = [result[swapIndex], result[index]];
  }
  return result;
}

function readStore(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

function writeStore(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

function cloneJson(value) {
  return JSON.parse(JSON.stringify(value));
}

function plural(count, singular, pluralForm) {
  return `${count} ${count === 1 ? singular : pluralForm || singular + "s"}`;
}

function percent(part, total) {
  return total ? Math.round((part / total) * 100) : 0;
}

function localDateKey(timestamp) {
  const date = new Date(timestamp);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function startOfDay(timestamp) {
  const date = new Date(timestamp);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
}

function daysBetween(from, to) {
  return Math.round((startOfDay(to) - startOfDay(from)) / 864e5);
}

function whenText(timestamp) {
  const days = daysBetween(timestamp, Date.now());
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return `${days} days ago`;
  return dates.day(timestamp, { weekday: "", year: days > 300 });
}

function timeOfDay(timestamp) {
  return dates.time(timestamp);
}

function isToday(timestamp) {
  return daysBetween(timestamp, Date.now()) <= 0;
}

function agoText(timestamp) {
  const minutes = Math.floor((Date.now() - timestamp) / 6e4);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${plural(minutes, "minute")} ago`;
  if (minutes < 1440 && isToday(timestamp))
    return `${plural(Math.floor(minutes / 60), "hour")} ago`;
  return whenText(timestamp).toLowerCase();
}

function formatClock(seconds) {
  const total = Math.max(0, Math.round(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secondsPart = String(total % 60).padStart(2, "0");
  return hours
    ? `${hours}:${String(minutes).padStart(2, "0")}:${secondsPart}`
    : `${minutes}:${secondsPart}`;
}

function renderClock(element, seconds) {
  const parts = formatClock(seconds).split(":");
  element.classList.add("clock");
  element.replaceChildren(
    ...parts.flatMap((part, index) =>
      index ? [h("i", { text: ":" }), part] : [part],
    ),
  );
  return element;
}

function durationText(milliseconds) {
  const minutes = Math.round(milliseconds / 6e4);
  if (minutes < 1) return "under a minute";
  if (minutes < 60) return plural(minutes, "minute");
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function safeName(title) {
  return (
    title
      .replace(/[^\p{L}\p{N}._-]+/gu, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 90) || "mcq-practice"
  );
}

function download(content, filename, mimeType) {
  const url = URL.createObjectURL(new Blob([content], { type: mimeType }));
  const link = h("a", { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function debounce(callback, delay) {
  let timer = 0;
  const debounced = (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => callback(...args), delay);
  };
  debounced.cancel = () => clearTimeout(timer);
  return debounced;
}

function clip(text, maxLength) {
  const collapsed = String(text).replace(/\s+/g, " ").trim();
  return collapsed.length > maxLength
    ? `${collapsed.slice(0, maxLength - 1)}…`
    : collapsed;
}
