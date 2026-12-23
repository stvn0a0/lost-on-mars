// The marking tool's arithmetic, kept apart from the page so it can be tested.
const SLOW_SECONDS = 150;

/** Where the photo's center sits after dragging it `drag` map pixels from the start. */
function toMeters(item, drag) {
  return { e: item.e0 + drag.x * item.sx, n: item.n0 - drag.y * item.sy };
}

function nextOpen(items, marks) {
  return items.findIndex(item => !(item.id in marks));
}

function tooSlow(marks) {
  const times = Object.values(marks).map(m => m.seconds);
  return times.length >= 10 && times.reduce((a, b) => a + b, 0) / times.length > SLOW_SECONDS;
}

function exportText(items, marks) {
  return JSON.stringify(items.filter(i => i.id in marks).map(i => ({ id: i.id, ...marks[i.id] })), null, 1);
}

if (typeof module !== 'undefined') module.exports = { toMeters, nextOpen, tooSlow, exportText };
