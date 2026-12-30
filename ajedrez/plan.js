import { CONFIG } from './config.js';

export function parseISODate(iso) {
  const [y, m, d] = String(iso).split('-').map(Number);
  return new Date(y, m - 1, d);
}

export function formatISODate(date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function addDays(iso, n) {
  const date = parseISODate(iso);
  date.setDate(date.getDate() + n);
  return formatISODate(date);
}

export function todayISO() {
  return formatISODate(new Date());
}

/** Parte el set en `days` tandas; las primeras usan `perDay` y la última se queda con el resto. */
export function splitPuzzleIndexes(total, days, perDay) {
  const chunks = [];
  let start = 0;
  for (let day = 0; day < days; day++) {
    const remainingDays = days - day;
    const remaining = total - start;
    const take = day === days - 1 ? remaining : Math.min(perDay, Math.max(0, remaining - (remainingDays - 1)));
    chunks.push({ start, count: Math.max(0, take) });
    start += Math.max(0, take);
  }
  return chunks;
}

export function buildSchedule(startDate, puzzleCount, config = CONFIG) {
  const days = [];
  let cursor = startDate;
  config.cycles.forEach((cycle, index) => {
    const chunks = splitPuzzleIndexes(puzzleCount, cycle.days, cycle.puzzlesPerDay);
    chunks.forEach((chunk, dayIndex) => {
      days.push({
        date: cursor,
        type: 'train',
        cycle: cycle.number,
        cycleDay: dayIndex + 1,
        cycleDays: cycle.days,
        puzzleStart: chunk.start,
        puzzleCount: chunk.count,
        puzzlesPerDay: cycle.puzzlesPerDay,
      });
      cursor = addDays(cursor, 1);
    });
    if (index < config.cycles.length - 1 && config.restDaysBetweenCycles > 0) {
      for (let r = 0; r < config.restDaysBetweenCycles; r++) {
        days.push({
          date: cursor,
          type: 'rest',
          cycle: cycle.number,
          afterCycle: cycle.number,
          beforeCycle: config.cycles[index + 1].number,
        });
        cursor = addDays(cursor, 1);
      }
    }
  });
  return {
    startDate,
    endDate: days.at(-1)?.date || startDate,
    days,
    byDate: Object.fromEntries(days.map((day) => [day.date, day])),
  };
}

export function monthMatrix(year, monthIndex) {
  const first = new Date(year, monthIndex, 1);
  const startWeekday = (first.getDay() + 6) % 7; // lunes = 0
  const daysInMonth = new Date(year, monthIndex + 1, 0).getDate();
  const cells = [];
  for (let i = 0; i < startWeekday; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(formatISODate(new Date(year, monthIndex, d)));
  while (cells.length % 7) cells.push(null);
  return cells;
}
