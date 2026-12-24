// Every number on the page comes from the results file. Nothing is typed by hand.
import { readFileSync } from 'node:fs';

const cells = line => line.split('|').slice(1, -1).map(c => c.replaceAll('**', '').trim());
const must = (text, what) => { if (!text) throw new Error(`no ${what} in the results file`); return text; };

function open(file) {
  const text = readFileSync(file, 'utf8'), lines = text.split('\n');
  const table = start => {
    const at = lines.findIndex(l => l.startsWith(start));
    if (at < 0) throw new Error(`no table starting with ${start}`);
    const out = [];
    for (let i = at + 2; lines[i]?.startsWith('|'); i++) out.push(cells(lines[i]));
    return out;
  };
  return { text, table };
}

export function readResults(file) {
  const { text, table } = open(file);
  const flights = table('| Flight | Checked by').map(([flight, checked, log, photos, near, lost, fine, wrong, noticed, back]) => ({ flight, checked, log, photos, near, lost, fine, wrong, noticed, back }));
  const [, fine, wrong, noticed] = table('| Judge |').find(r => r[0] === 'network');
  const scores = table('| | Flight').map(r => ({ name: r[0], mean: +r[r.length - 2] }));
  const count = (key, k) => flights.reduce((s, f) => s + +f[key].split(' of ')[k], 0);
  const lost = flights.filter(f => +f.lost.split(' of ')[0] > 0), sum = k => lost.reduce((s, f) => s + +f.wrong.split(' of ')[k], 0);
  return {
    flights,
    words: {
      fine, wrong, noticed,
      wrongLost: `${Math.round(100 * sum(0) / sum(1))}%`,
      lostFlights: ['no flights', 'one', 'two', 'three', 'four', 'five'][lost.length] ?? String(lost.length),
      back: `${Math.round(100 * count('back', 0) / count('back', 1))}%`,
      auc: scores.find(s => s.name === 'network').mean.toFixed(2),
      simple: Math.max(...scores.filter(s => s.name !== 'network').map(s => s.mean)).toFixed(2),
      gap: must(text.match(/repeat to within ([\d.]+ m)/)?.[1], 'marking error'),
    },
  };
}

export function tableHtml(flights) {
  const heads = ['Flight', 'Off at the end, log only', 'Off at the end, with photos', 'Photos within 5&nbsp;m', 'Photos lost', '“Not lost” but it was', 'Pushes noticed', 'Back after a push', 'Checked by'];
  const bad = (text, is) => `<td${is ? ' class="bad"' : ''}>${text}</td>`;
  const row = f => {
    const first = t => +t.split(' of ')[0];
    return `<tr><td>${f.flight}</td><td>${f.log}</td>${bad(f.photos, parseFloat(f.photos) > 10)}<td>${f.near}</td>${bad(f.lost, first(f.lost) > 0)}${bad(f.wrong, first(f.wrong) > 0)}<td>${f.noticed}</td><td>${f.back}</td><td>${f.checked === 'corrected path' ? 'hand marks' : f.checked.replace("'", '’')}</td></tr>`;
  };
  return `<table><thead><tr>${heads.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${flights.map(row).join('')}</tbody></table>`;
}

/** docs/results/final.md: the one run on the four flights that were set aside. */
export function readFinal(file) {
  const { text, table } = open(file), pick = (rows, name) => must(rows.find(r => r[0] === name), name);
  const methods = table('| Method |'), judges = table('| Judge |'), pushes = table('| Flight | Noticed'), near = table('| Flight | Photos placed'), ends = table('| Flight | the log alone');
  const [, placed, shown] = must(text.match(/place (\d+) of (\d+) photos/), 'count of marks'), [, fine, , wrong] = pick(judges, 'network'), match = pick(judges, 'plain match score'), all = pick(pushes, 'all');
  const flights = near.map(([flight, , log, , , program]) => {
    const end = pick(ends, flight), push = pick(pushes, flight), lost = pick(table('| Flight | Marked photos lost'), flight), short = t => t.replace(/ \(.*/, '');
    return { flight, log: short(log), program: short(program), endLog: end[1], endProgram: end[4], lost: short(lost[1]), wrong: short(lost[3]), noticed: short(push[1]), back: short(push[4]) };
  });
  const words = {
    finalPlaced: placed, finalShown: shown, finalNear: pick(methods, 'the program')[1], finalLogNear: pick(methods, 'the log alone')[1], finalFullNear: pick(methods, 'the filter with full votes')[1],
    finalFine: fine, finalWrong: wrong, finalMatchFine: match[1], finalMatchWrong: match[3], finalNoticed: all[1], finalClean: all[3], finalBack: all[4],
  };
  for (const f of flights) for (const [k, v] of [['end', f.endProgram], ['log', f.endLog]]) words[k + f.flight] = `${Math.round(parseFloat(v))} m`;
  return { flights, words };
}

export function finalTableHtml(flights) {
  const heads = ['Flight', 'Within 5&nbsp;m, log only', 'Within 5&nbsp;m, with photos', 'Off at the end, log only', 'Off at the end, with photos', 'Marked photos lost', '“Not lost” but it was', 'Pushes noticed', 'Back after a push'];
  const bad = (text, is) => `<td${is ? ' class="bad"' : ''}>${text}</td>`;
  const row = f => `<tr><td>${f.flight}</td><td>${f.log}</td><td>${f.program}</td><td>${f.endLog}</td>${bad(f.endProgram, parseFloat(f.endProgram) > 10)}${bad(f.lost, parseInt(f.lost) > 0)}${bad(f.wrong, parseInt(f.wrong) > 0)}<td>${f.noticed}</td><td>${f.back}</td></tr>`;
  return `<table class="plain"><thead><tr>${heads.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${flights.map(row).join('')}</tbody></table>`;
}
