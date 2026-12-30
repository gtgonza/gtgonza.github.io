import { Chess } from './vendor/chess.js';

export function applyUci(chess, uci) {
  if (!uci || uci.length < 4) throw new Error('Jugada UCI inválida');
  const move = chess.move({
    from: uci.slice(0, 2),
    to: uci.slice(2, 4),
    promotion: uci.length > 4 ? uci[4] : undefined,
  });
  if (!move) throw new Error('Jugada ilegal: ' + uci);
  return move;
}

export function uciOf(move) {
  return move.from + move.to + (move.promotion || '');
}

export function playerMoveCount(moves) {
  return Math.floor(moves.length / 2);
}

export function sideToMoveAfterSetup(puzzle) {
  const chess = new Chess(puzzle.fen);
  applyUci(chess, puzzle.moves[0]);
  return chess.turn();
}

export function validatePuzzleLine(puzzle) {
  const chess = new Chess(puzzle.fen);
  if (!Array.isArray(puzzle.moves) || puzzle.moves.length < 2) {
    throw new Error(puzzle.id + ': la línea necesita al menos 2 jugadas');
  }
  for (const uci of puzzle.moves) applyUci(chess, uci);
  return true;
}

/**
 * Sesión de un puzle Lichess.
 * moves[0] es la jugada del rival; después alternan jugador y rival.
 * Un error no revela la solución: se registra y el tablero vuelve a la posición.
 */
export class PuzzleSession {
  constructor(puzzle) {
    this.puzzle = puzzle;
    this.chess = new Chess(puzzle.fen);
    this.ply = 0;
    this.errors = 0;
    this.solved = false;
    this.lastMove = null;
    this.setupMove = applyUci(this.chess, puzzle.moves[0]);
    this.ply = 1;
    this.lastMove = this.setupMove;
    this.playerColor = this.chess.turn();
  }

  fen() {
    return this.chess.fen();
  }

  expectedUci() {
    return this.puzzle.moves[this.ply] || null;
  }

  isPlayerTurn() {
    return !this.solved && this.chess.turn() === this.playerColor;
  }

  legalMoves() {
    return this.chess.moves({ verbose: true });
  }

  /**
   * Intenta la jugada del jugador.
   * correct: la línea sigue; wrong: hay que deshacer y reintentar.
   */
  playPlayerMove(from, to, promotion) {
    if (!this.isPlayerTurn()) return { status: 'ignored' };
    const legal = this.legalMoves().filter((m) => m.from === from && m.to === to);
    if (!legal.length) return { status: 'illegal' };
    const needsPromotion = legal.some((m) => m.promotion);
    if (needsPromotion && !promotion) return { status: 'promotion', choices: legal };

    const probe = new Chess(this.chess.fen());
    let played;
    try {
      played = probe.move({ from, to, promotion: promotion || undefined });
    } catch {
      return { status: 'illegal' };
    }
    if (!played) return { status: 'illegal' };

    const uci = uciOf(played);
    const expected = this.expectedUci();
    const mateOk = probe.isCheckmate();
    const listed = expected && (uci === expected || uci === expected.slice(0, 4) && !expected[4]);
    const accepted = listed || mateOk;

    if (!accepted) {
      this.errors += 1;
      return {
        status: 'wrong',
        move: played,
        fenAfter: probe.fen(),
        errors: this.errors,
      };
    }

    const move = applyUci(this.chess, uci);
    this.lastMove = move;
    this.ply += 1;

    let reply = null;
    if (this.ply < this.puzzle.moves.length && !this.chess.isCheckmate()) {
      reply = applyUci(this.chess, this.puzzle.moves[this.ply]);
      this.lastMove = reply;
      this.ply += 1;
    }

    if (this.ply >= this.puzzle.moves.length || this.chess.isCheckmate()) {
      this.solved = true;
    }

    return {
      status: 'correct',
      move,
      reply,
      fen: this.chess.fen(),
      solved: this.solved,
      errors: this.errors,
      firstTry: this.errors === 0,
    };
  }
}

export function firstTrySolved(record) {
  return Boolean(record?.solved && record.errors === 0);
}
