import { readFileSync } from 'node:fs';
import { Chess } from './vendor/chess.js';
import { PuzzleSession, validatePuzzleLine } from './puzzle-engine.js';
import { buildSchedule } from './plan.js';
import { CONFIG } from './config.js';
import { migrateStartDate } from './storage.js';

const data = JSON.parse(readFileSync(new URL('./puzzles.json', import.meta.url)));
const puzzles = data.puzzles;
if (puzzles.length < 280 || puzzles.length > 320) {
  throw new Error('Se esperaban ~300 puzles, hay ' + puzzles.length);
}

let mateAlts = 0;
for (const puzzle of puzzles) {
  validatePuzzleLine(puzzle);
  const session = new PuzzleSession(puzzle);
  if (session.chess.turn() !== session.playerColor) throw new Error(puzzle.id + ' turno');
  for (let i = 1; i < puzzle.moves.length; i += 2) {
    const uci = puzzle.moves[i];
    const result = session.playPlayerMove(uci.slice(0, 2), uci.slice(2, 4), uci[4]);
    if (result.status !== 'correct') {
      throw new Error(`${puzzle.id} rechazó la solución ${uci} en ply ${i}: ${result.status}`);
    }
  }
  if (!session.solved) throw new Error(puzzle.id + ' no quedó resuelto');
  if (session.errors !== 0) throw new Error(puzzle.id + ' marcó error en la línea correcta');
}

// Un error no revela nada: se cuenta y la posición no avanza.
{
  const puzzle = puzzles[0];
  const session = new PuzzleSession(puzzle);
  const fen = session.fen();
  const expected = puzzle.moves[1];
  const wrong = session.legalMoves().find((m) => (m.from + m.to + (m.promotion || '')) !== expected && (m.from + m.to) !== expected.slice(0, 4));
  if (wrong) {
    const result = session.playPlayerMove(wrong.from, wrong.to, wrong.promotion);
    if (result.status !== 'wrong') throw new Error('Se esperaba jugada incorrecta');
    if (session.fen() !== fen) throw new Error('La posición avanzó tras un error');
    if (session.errors !== 1) throw new Error('No se registró el error');
    if (session.solved) throw new Error('Un error no puede resolver el puzle');
    const uci = expected;
    const ok = session.playPlayerMove(uci.slice(0, 2), uci.slice(2, 4), uci[4]);
    if (ok.status !== 'correct') throw new Error('Tras el error debía aceptar la jugada correcta');
    if (ok.firstTry) throw new Error('Con un error no puede contar como primer intento');
  }
}

// Mate en 1: cualquier mate vale.
for (const puzzle of puzzles.filter((p) => p.themes.includes('mateIn1')).slice(0, 12)) {
  const session = new PuzzleSession(puzzle);
  const chess = new Chess(session.fen());
  const mates = chess.moves({ verbose: true }).filter((m) => {
    const probe = new Chess(chess.fen());
    probe.move(m);
    return probe.isCheckmate();
  });
  if (mates.length > 1) mateAlts += 1;
  for (const mate of mates) {
    const again = new PuzzleSession(puzzle);
    const result = again.playPlayerMove(mate.from, mate.to, mate.promotion);
    if (result.status !== 'correct' || !again.solved) {
      throw new Error(puzzle.id + ' debía aceptar mate alternativo ' + mate.san);
    }
  }
}

const schedule = buildSchedule(CONFIG.defaultStartDate, puzzles.length);
const trainDays = schedule.days.filter((d) => d.type === 'train');
const restDays = schedule.days.filter((d) => d.type === 'rest');
if (trainDays.length !== 41) throw new Error('Días de entrenamiento: ' + trainDays.length);
if (restDays.length !== 5) throw new Error('Días de descanso: ' + restDays.length);
if (schedule.startDate !== '2026-12-30') throw new Error('Fecha de inicio');
if (schedule.endDate !== '2027-02-13') throw new Error('Fecha de término: ' + schedule.endDate);
if (schedule.byDate['2026-12-30']?.cycle !== 1) throw new Error('El 30 de diciembre debe ser el primer día');
if (schedule.byDate['2026-12-31']?.type !== 'train') throw new Error('El 31 de diciembre debe seguir en el ciclo 1');
const cycle1 = trainDays.filter((d) => d.cycle === 1);
if (cycle1.reduce((n, d) => n + d.puzzleCount, 0) !== puzzles.length) {
  throw new Error('El ciclo 1 no cubre el set completo');
}

{
  const untouched = migrateStartDate({ startDate: '2026-12-31', cycles: {} });
  if (untouched.startDate !== '2026-12-30') throw new Error('El default anterior debía migrar');
  const custom = migrateStartDate({ startDate: '2026-12-31', startDateCustom: true, cycles: {} });
  if (custom.startDate !== '2026-12-31') throw new Error('Una fecha elegida en Ajustes no debe cambiar');
  const other = migrateStartDate({ startDate: '2027-01-05', cycles: {} });
  if (other.startDate !== '2027-01-05' || !other.startDateCustom) throw new Error('Una fecha distinta al default anterior debe conservarse');
}

console.log(`OK ${puzzles.length} puzles, líneas legales, checker, mates alternativos=${mateAlts}, calendario ${schedule.startDate} → ${schedule.endDate}`);
