import { CONFIG } from './config.js';

function emptyProgress(startDate = CONFIG.defaultStartDate) {
  return {
    version: 1,
    startDate,
    startDateCustom: false,
    cycles: {},
    updatedAt: new Date().toISOString(),
  };
}

/** Si el navegador guardó el default anterior y nadie cambió la fecha, pasa al default nuevo. */
export function migrateStartDate(progress) {
  if (!progress || progress.startDateCustom) return progress;
  if (!progress.startDate || progress.startDate === CONFIG.previousDefaultStartDate) {
    progress.startDate = CONFIG.defaultStartDate;
  } else if (progress.startDate !== CONFIG.defaultStartDate) {
    progress.startDateCustom = true;
  }
  return progress;
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

export function loadProgress() {
  try {
    const raw = localStorage.getItem(CONFIG.storageKey);
    if (!raw) return emptyProgress();
    const data = JSON.parse(raw);
    if (!data || data.version !== 1) return emptyProgress();
    data.cycles ||= {};
    const before = data.startDate;
    const customBefore = data.startDateCustom;
    migrateStartDate(data);
    if (data.startDate !== before || data.startDateCustom !== customBefore) saveProgress(data);
    return data;
  } catch {
    return emptyProgress();
  }
}

export function saveProgress(progress) {
  progress.updatedAt = new Date().toISOString();
  localStorage.setItem(CONFIG.storageKey, JSON.stringify(progress));
}

export function cycleBucket(progress, cycle) {
  const key = String(cycle);
  progress.cycles[key] ||= { puzzles: {}, days: {} };
  progress.cycles[key].puzzles ||= {};
  progress.cycles[key].days ||= {};
  return progress.cycles[key];
}

export function getPuzzleRecord(progress, cycle, puzzleId) {
  return cycleBucket(progress, cycle).puzzles[puzzleId] || null;
}

/** Guarda errores y tiempo. Si ya estaba resuelto en este ciclo, no pisa el primer intento. */
export function recordPuzzleResult(progress, cycle, puzzleId, result) {
  const bucket = cycleBucket(progress, cycle);
  const prev = bucket.puzzles[puzzleId];
  if (prev?.solved) {
    prev.timeMs = (prev.timeMs || 0) + (result.timeMs || 0);
    prev.updatedAt = new Date().toISOString();
    saveProgress(progress);
    return prev;
  }
  const errors = (prev?.errors || 0) + (result.errors || 0);
  const timeMs = (prev?.timeMs || 0) + (result.timeMs || 0);
  const solved = Boolean(result.solved);
  bucket.puzzles[puzzleId] = {
    solved,
    firstTry: solved && errors === 0,
    errors,
    timeMs,
    attempts: (prev?.attempts || 0) + 1,
    updatedAt: new Date().toISOString(),
  };
  saveProgress(progress);
  return bucket.puzzles[puzzleId];
}

export function markDayComplete(progress, cycle, date) {
  cycleBucket(progress, cycle).days[date] = {
    completed: true,
    completedAt: new Date().toISOString(),
  };
  saveProgress(progress);
}

export function puzzleIdsForDay(day, puzzles) {
  if (!day || day.type !== 'train') return [];
  return puzzles.slice(day.puzzleStart, day.puzzleStart + day.puzzleCount).map((p) => p.id);
}

export function dayStats(progress, cycle, puzzleIds) {
  const bucket = cycleBucket(progress, cycle);
  let solved = 0;
  let firstTry = 0;
  let attempted = 0;
  let timeMs = 0;
  let errors = 0;
  for (const id of puzzleIds) {
    const rec = bucket.puzzles[id];
    if (!rec) continue;
    attempted += 1;
    timeMs += rec.timeMs || 0;
    errors += rec.errors || 0;
    if (rec.solved) solved += 1;
    if (rec.solved && rec.errors === 0) firstTry += 1;
  }
  const total = puzzleIds.length;
  let status = 'pending';
  if (solved === total && total > 0) status = 'done';
  else if (attempted > 0) status = 'in_progress';
  return {
    status,
    solved,
    firstTry,
    attempted,
    total,
    timeMs,
    errors,
    accuracy: total ? firstTry / total : 0,
  };
}

export function cycleStats(progress, cycle, puzzleIds) {
  return dayStats(progress, cycle, puzzleIds);
}

export function exportProgress(progress) {
  return JSON.stringify({
    app: 'woodpecker-tactics',
    exportedAt: new Date().toISOString(),
    progress: clone(progress),
  }, null, 2);
}

export function importProgress(text) {
  const data = JSON.parse(text);
  const progress = data.progress || data;
  if (!progress || typeof progress !== 'object') throw new Error('El archivo no tiene progreso válido.');
  if (!progress.cycles || typeof progress.cycles !== 'object') throw new Error('Faltan los ciclos en el respaldo.');
  progress.version = 1;
  migrateStartDate(progress);
  progress.startDate ||= CONFIG.defaultStartDate;
  return progress;
}

export function resetProgress(startDate) {
  const progress = emptyProgress(startDate);
  saveProgress(progress);
  return progress;
}
