import { Chess } from './vendor/chess.js';
import { CONFIG, THEME_LABELS } from './config.js';
import { buildSchedule, monthMatrix, parseISODate, todayISO } from './plan.js';
import { PuzzleSession } from './puzzle-engine.js';
import { ChessBoard } from './board.js';
import {
  cycleStats,
  dayStats,
  exportProgress,
  getPuzzleRecord,
  importProgress,
  loadProgress,
  markDayComplete,
  puzzleIdsForDay,
  recordPuzzleResult,
  resetProgress,
  saveProgress,
} from './storage.js';

const $ = (id) => document.getElementById(id);
const MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const WEEKDAYS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'];

let puzzles = [];
let progress = loadProgress();
let schedule = buildSchedule(progress.startDate, 0);
let viewMonth = parseISODate(progress.startDate);
let session = null;
let board = null;
let busy = false;
let puzzleTimer = { started: 0, elapsed: 0, handle: null };
let sessionTimer = { started: 0, elapsed: 0, handle: null };
let recordedErrors = 0;
let recordedTime = 0;

function formatTime(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function formatLongDate(iso) {
  const d = parseISODate(iso);
  return d.toLocaleDateString('es-CL', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
}

function statusLabel(status) {
  return { pending: 'Pendiente', in_progress: 'En curso', done: 'Hecho' }[status] || status;
}

function show(view) {
  for (const id of ['viewHome', 'viewTrain', 'viewStats', 'viewSettings']) {
    $(id).hidden = id !== view;
  }
  document.querySelectorAll('[data-view]').forEach((btn) => {
    btn.classList.toggle('selected', btn.dataset.view === view);
  });
}

function notice(text) {
  $('notice').hidden = !text;
  $('notice').textContent = text || '';
}

function rebuildSchedule() {
  schedule = buildSchedule(progress.startDate, puzzles.length);
}

function dayPuzzleSlice(day) {
  return puzzles.slice(day.puzzleStart, day.puzzleStart + day.puzzleCount);
}

function renderPlan() {
  const list = $('planList');
  list.replaceChildren();
  CONFIG.cycles.forEach((cycle, i) => {
    const item = document.createElement('li');
    const minutes = cycle.number === 1 ? 'unos 30 min' : cycle.number === 6 ? 'el día largo: resuelves el set completo' : 'el mismo set, más rápido';
    item.innerHTML = `<strong>Ciclo ${cycle.number}</strong> · ${cycle.days} día${cycle.days === 1 ? '' : 's'} · ~${cycle.puzzlesPerDay} puzles/día · ${minutes}`;
    list.append(item);
    if (i < CONFIG.cycles.length - 1) {
      const rest = document.createElement('li');
      rest.className = 'rest-item';
      rest.textContent = `Descanso · ${CONFIG.restDaysBetweenCycles} día`;
      list.append(rest);
    }
  });
  $('planRange').textContent = `Desde el ${formatLongDate(schedule.startDate)} hasta el ${formatLongDate(schedule.endDate)}. Set fijo de ${puzzles.length} puzles.`;
}

function renderCalendar() {
  const year = viewMonth.getFullYear();
  const month = viewMonth.getMonth();
  $('monthLabel').textContent = `${MONTHS[month]} ${year}`;
  const grid = $('calendarGrid');
  grid.replaceChildren();
  WEEKDAYS.forEach((name) => {
    const h = document.createElement('div');
    h.className = 'cal-head';
    h.textContent = name;
    grid.append(h);
  });
  const today = todayISO();
  for (const iso of monthMatrix(year, month)) {
    const cell = document.createElement('button');
    cell.type = 'button';
    cell.className = 'cal-cell';
    if (!iso) {
      cell.classList.add('empty');
      cell.disabled = true;
      grid.append(cell);
      continue;
    }
    const dayNum = Number(iso.slice(-2));
    const entry = schedule.byDate[iso];
    cell.dataset.date = iso;
    if (iso === today) cell.classList.add('today');
    const num = document.createElement('span');
    num.className = 'cal-num';
    num.textContent = String(dayNum);
    cell.append(num);
    if (!entry) {
      cell.classList.add('outside');
      cell.disabled = true;
    } else if (entry.type === 'rest') {
      cell.classList.add('rest');
      const meta = document.createElement('span');
      meta.className = 'cal-meta';
      meta.textContent = 'Descanso';
      cell.append(meta);
      cell.disabled = true;
    } else {
      const ids = puzzleIdsForDay(entry, puzzles);
      const stats = dayStats(progress, entry.cycle, ids);
      cell.classList.add('train', stats.status);
      const meta = document.createElement('span');
      meta.className = 'cal-meta';
      meta.innerHTML = `C${entry.cycle} · ${entry.puzzleCount}<br>${statusLabel(stats.status)}${stats.attempted ? ` · ${Math.round(stats.accuracy * 100)}%` : ''}`;
      cell.append(meta);
      cell.onclick = () => openDay(iso);
    }
    grid.append(cell);
  }
}

function renderHome() {
  renderPlan();
  renderCalendar();
  const today = schedule.byDate[todayISO()];
  if (today?.type === 'train') {
    $('todayHint').hidden = false;
    $('todayHint').textContent = `Hoy toca el ciclo ${today.cycle}: ${today.puzzleCount} puzles.`;
  } else if (today?.type === 'rest') {
    $('todayHint').hidden = false;
    $('todayHint').textContent = 'Hoy es día de descanso entre ciclos.';
  } else {
    $('todayHint').hidden = true;
  }
}

function renderStats() {
  const host = $('statsBody');
  host.replaceChildren();
  const ids = puzzles.map((p) => p.id);
  CONFIG.cycles.forEach((cycle) => {
    const stats = cycleStats(progress, cycle.number, ids);
    const card = document.createElement('article');
    card.className = 'stat-card';
    card.innerHTML = `
      <h3>Ciclo ${cycle.number}</h3>
      <p class="muted">${cycle.days} día${cycle.days === 1 ? '' : 's'} · ~${cycle.puzzlesPerDay} puzles/día</p>
      <dl>
        <div><dt>Resueltos</dt><dd>${stats.solved} / ${stats.total}</dd></div>
        <div><dt>A la primera</dt><dd>${stats.total ? Math.round((stats.firstTry / stats.total) * 100) : 0}%</dd></div>
        <div><dt>Precisión</dt><dd>${stats.solved ? Math.round((stats.firstTry / stats.solved) * 100) : 0}%</dd></div>
        <div><dt>Tiempo</dt><dd>${formatTime(stats.timeMs)}</dd></div>
        <div><dt>Errores</dt><dd>${stats.errors}</dd></div>
      </dl>`;
    host.append(card);
  });
}

function startClock(clock) {
  stopClock(clock);
  clock.started = Date.now();
  clock.handle = setInterval(updateTimers, 250);
}

function stopClock(clock) {
  if (clock.handle) {
    clock.elapsed += Date.now() - clock.started;
    clearInterval(clock.handle);
    clock.handle = null;
  }
}

function clockMs(clock) {
  return clock.elapsed + (clock.handle ? Date.now() - clock.started : 0);
}

function updateTimers() {
  $('puzzleTime').textContent = formatTime(clockMs(puzzleTimer));
  $('sessionTime').textContent = formatTime(clockMs(sessionTimer));
}

function resetClock(clock) {
  stopClock(clock);
  clock.elapsed = 0;
}

async function loadPuzzles() {
  const res = await fetch('./puzzles.json');
  if (!res.ok) throw new Error('No se pudo cargar el set de puzles.');
  const data = await res.json();
  puzzles = data.puzzles || data;
}

function currentPuzzle() {
  return session?.queue[session.index] || null;
}

function openDay(iso) {
  const day = schedule.byDate[iso];
  if (!day || day.type !== 'train') return;
  const slice = dayPuzzleSlice(day);
  const ids = slice.map((p) => p.id);
  const stats = dayStats(progress, day.cycle, ids);
  let index = slice.findIndex((p) => !getPuzzleRecord(progress, day.cycle, p.id)?.solved);
  if (index < 0) index = 0;
  session = {
    date: iso,
    day,
    queue: slice,
    index,
    cycle: day.cycle,
  };
  resetClock(sessionTimer);
  startClock(sessionTimer);
  show('viewTrain');
  window.scrollTo(0, 0);
  $('trainTitle').textContent = formatLongDate(iso);
  $('trainMeta').textContent = `Ciclo ${day.cycle} · día ${day.cycleDay} de ${day.cycleDays} · ${slice.length} puzles`;
  $('dayProgress').textContent = `${stats.solved} / ${slice.length} resueltos`;
  loadPuzzle();
}

function setFeedback(text, kind) {
  const el = $('feedback');
  el.textContent = text;
  el.className = 'feedback' + (kind ? ' ' + kind : '');
}

function renderBoard(extra = {}) {
  const puzzleSession = session.runner;
  const fen = extra.fen || puzzleSession.fen();
  const chess = new Chess(fen);
  board.setPosition({
    fen,
    flip: puzzleSession.playerColor === 'b',
    interactive: Boolean(extra.interactive ?? (puzzleSession.isPlayerTurn() && !busy)),
    legal: extra.legal || (puzzleSession.isPlayerTurn() ? puzzleSession.legalMoves() : chess.moves({ verbose: true })),
    lastMove: extra.lastMove === undefined ? puzzleSession.lastMove : extra.lastMove,
    wrong: extra.wrong || null,
    good: extra.good || null,
    selected: extra.selected ?? null,
  });
}

function loadPuzzle() {
  const puzzle = currentPuzzle();
  if (!puzzle) return;
  session.runner = new PuzzleSession(puzzle);
  recordedErrors = 0;
  recordedTime = 0;
  resetClock(puzzleTimer);
  startClock(puzzleTimer);
  busy = false;
  $('puzzleIndex').textContent = `Puzle ${session.index + 1} de ${session.queue.length}`;
  $('sideToMove').textContent = session.runner.playerColor === 'w' ? 'Juegan blancas' : 'Juegan negras';
  $('nextPuzzle').disabled = true;
  $('nextPuzzle').textContent = session.index === session.queue.length - 1 ? 'Terminar el día' : 'Siguiente puzle';
  const rec = getPuzzleRecord(progress, session.cycle, puzzle.id);
  if (rec?.solved) {
    setFeedback('Este puzle ya lo resolviste en este ciclo. Puedes repetirlo para practicar.', 'ok');
  } else {
    setFeedback('Encuentra la mejor jugada. Si te equivocas, el tablero vuelve atrás y puedes seguir intentando.', '');
  }
  $('themeAfter').hidden = true;
  renderBoard({ lastMove: session.runner.setupMove });
  updateTimers();
}

function persistCurrent(solved) {
  const puzzle = currentPuzzle();
  if (!puzzle || !session?.runner) return;
  const errorsNow = session.runner.errors;
  const deltaErrors = errorsNow - recordedErrors;
  recordedErrors = errorsNow;
  const timeNow = clockMs(puzzleTimer);
  const deltaTime = Math.max(0, timeNow - recordedTime);
  recordedTime = timeNow;
  if (!solved && deltaErrors === 0 && deltaTime === 0) return;
  recordPuzzleResult(progress, session.cycle, puzzle.id, {
    solved,
    errors: deltaErrors,
    timeMs: deltaTime,
  });
}

function finishPuzzle() {
  stopClock(puzzleTimer);
  persistCurrent(true);
  const puzzle = currentPuzzle();
  const rec = getPuzzleRecord(progress, session.cycle, puzzle.id);
  const ids = session.queue.map((p) => p.id);
  const stats = dayStats(progress, session.cycle, ids);
  $('dayProgress').textContent = `${stats.solved} / ${session.queue.length} resueltos`;
  if (stats.solved === session.queue.length) markDayComplete(progress, session.cycle, session.date);
  const themes = (puzzle.themes || []).map((t) => THEME_LABELS[t] || t).slice(0, 3).join(' · ');
  $('themeAfter').hidden = false;
  $('themeAfter').innerHTML = `${themes ? themes + ' · ' : ''}<a href="${puzzle.url}" target="_blank" rel="noopener">Ver en Lichess</a>`;
  setFeedback(
    rec.firstTry
      ? `¡Bien! Lo resolviste a la primera en ${formatTime(rec.timeMs)}.`
      : `Resuelto en ${formatTime(rec.timeMs)}, con ${rec.errors} error${rec.errors === 1 ? '' : 'es'}. En las estadísticas no cuenta como acierto a la primera.`,
    'ok',
  );
  $('nextPuzzle').disabled = false;
  renderBoard({ interactive: false, good: session.runner.lastMove });
}

async function onBoardMove({ from, to, promotions }) {
  if (busy || !session?.runner?.isPlayerTurn()) return;
  let promotion;
  if (promotions.length) {
    promotion = await askPromotion();
    if (!promotion) {
      renderBoard();
      return;
    }
  }
  const result = session.runner.playPlayerMove(from, to, promotion);
  if (result.status === 'illegal' || result.status === 'ignored') {
    renderBoard();
    return;
  }
  if (result.status === 'wrong') {
    busy = true;
    persistCurrent(false);
    setFeedback('Jugada incorrecta. El tablero vuelve a la posición: sigue intentando.', 'bad');
    renderBoard({
      fen: result.fenAfter,
      interactive: false,
      lastMove: result.move,
      wrong: result.move,
    });
    await wait(650);
    busy = false;
    renderBoard({ lastMove: session.runner.lastMove, wrong: null });
    return;
  }
  if (result.status === 'correct') {
    busy = true;
    setFeedback(result.solved ? 'Correcto.' : 'Bien. El rival responde…', 'ok');
    renderBoard({
      interactive: false,
      lastMove: result.move,
      good: result.move,
    });
    await wait(280);
    if (result.reply) {
      renderBoard({
        interactive: false,
        lastMove: result.reply,
        good: result.move,
      });
      await wait(380);
    }
    busy = false;
    if (result.solved) finishPuzzle();
    else {
      setFeedback('Sigue: encuentra la siguiente jugada.', '');
      renderBoard();
    }
  }
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function askPromotion() {
  const dialog = $('promotion');
  dialog.showModal();
  return new Promise((resolve) => {
    const finish = (value) => {
      dialog.removeEventListener('click', onClick);
      dialog.removeEventListener('cancel', onCancel);
      dialog.close();
      resolve(value);
    };
    const onClick = (e) => {
      if (e.target.dataset.piece) finish(e.target.dataset.piece);
      else if (e.target.id === 'cancelPromotion') finish(null);
    };
    const onCancel = (e) => {
      e.preventDefault();
      finish(null);
    };
    dialog.addEventListener('click', onClick);
    dialog.addEventListener('cancel', onCancel);
  });
}

function goNext() {
  if (!session?.runner?.solved) return;
  if (session.index >= session.queue.length - 1) {
    stopClock(sessionTimer);
    stopClock(puzzleTimer);
    show('viewHome');
    renderHome();
    return;
  }
  session.index += 1;
  loadPuzzle();
}

function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 500);
}

function bind() {
  board = new ChessBoard($('board'), { onMove: onBoardMove });
  document.querySelectorAll('[data-view]').forEach((btn) => {
    btn.onclick = () => {
      const view = btn.dataset.view;
      if (view === 'viewTrain' && !session) return;
      if (view !== 'viewTrain') {
        if (session?.runner && !session.runner.solved) persistCurrent(false);
        stopClock(puzzleTimer);
        stopClock(sessionTimer);
      }
      show(view);
      window.scrollTo(0, 0);
      if (view === 'viewHome') renderHome();
      if (view === 'viewStats') renderStats();
      if (view === 'viewSettings') {
        $('startDate').value = progress.startDate;
      }
    };
  });
  $('prevMonth').onclick = () => {
    viewMonth = new Date(viewMonth.getFullYear(), viewMonth.getMonth() - 1, 1);
    renderCalendar();
  };
  $('nextMonth').onclick = () => {
    viewMonth = new Date(viewMonth.getFullYear(), viewMonth.getMonth() + 1, 1);
    renderCalendar();
  };
  $('backCalendar').onclick = () => {
    if (session?.runner && !session.runner.solved) persistCurrent(false);
    stopClock(sessionTimer);
    stopClock(puzzleTimer);
    show('viewHome');
    renderHome();
  };
  $('nextPuzzle').onclick = goNext;
  $('saveStart').onclick = () => {
    const value = $('startDate').value;
    if (!value) return;
    progress.startDate = value;
    progress.startDateCustom = true;
    saveProgress(progress);
    rebuildSchedule();
    viewMonth = parseISODate(value);
    notice('Fecha de inicio actualizada. El calendario se recalculó; tu progreso por ciclo se mantiene.');
    renderHome();
  };
  $('exportBtn').onclick = () => download('woodpecker-progreso-' + todayISO() + '.json', exportProgress(progress));
  $('importFile').onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      progress = importProgress(await file.text());
      saveProgress(progress);
      rebuildSchedule();
      viewMonth = parseISODate(progress.startDate);
      notice('Respaldo importado.');
      renderHome();
    } catch (err) {
      notice(err.message);
    } finally {
      e.target.value = '';
    }
  };
  $('resetBtn').onclick = () => {
    if (!confirm('¿Borrar todo el progreso de este navegador?')) return;
    progress = resetProgress(progress.startDate);
    notice('Progreso borrado.');
    renderHome();
    renderStats();
  };
  window.addEventListener('pagehide', () => {
    if (session?.runner && !session.runner.solved) persistCurrent(false);
  });
}

async function main() {
  bind();
  try {
    await loadPuzzles();
  } catch (err) {
    notice(err.message);
    return;
  }
  if (!progress.startDate) progress.startDate = CONFIG.defaultStartDate;
  rebuildSchedule();
  viewMonth = parseISODate(schedule.startDate);
  $('puzzleCountLabel').textContent = String(puzzles.length);
  renderHome();
  show('viewHome');
}

main();
