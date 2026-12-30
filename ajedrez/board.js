const FILES = 'abcdefgh';

function squareColor(square) {
  const file = square.charCodeAt(0) - 97;
  const rank = Number(square[1]);
  return (file + rank) % 2 === 1 ? 'light' : 'dark';
}

function pieceSrc(piece) {
  return './pieces/' + piece.color + piece.type.toUpperCase() + '.svg';
}

export class ChessBoard {
  constructor(host, { onMove } = {}) {
    this.host = host;
    this.onMove = onMove;
    this.fen = '';
    this.flip = false;
    this.interactive = false;
    this.selected = null;
    this.legal = [];
    this.marks = {};
    this.drag = null;
    this.host.classList.add('board');
    this.host.setAttribute('role', 'grid');
    this.host.addEventListener('pointerdown', (e) => this.pointerDown(e));
    this.host.addEventListener('pointermove', (e) => this.pointerMove(e));
    this.host.addEventListener('pointerup', (e) => this.pointerUp(e));
    this.host.addEventListener('pointercancel', () => this.cancelDrag());
  }

  setPosition({ fen, flip, interactive, legal, lastMove, wrong, good, selected }) {
    this.fen = fen;
    this.flip = Boolean(flip);
    this.interactive = Boolean(interactive);
    this.legal = legal || [];
    if (selected !== undefined) this.selected = selected;
    this.marks = { lastMove, wrong, good };
    this.render();
  }

  squares() {
    const files = this.flip ? [...FILES].reverse() : [...FILES];
    const ranks = this.flip ? '12345678' : '87654321';
    const list = [];
    for (const rank of ranks) for (const file of files) list.push(file + rank);
    return list;
  }

  pieceMap() {
    const map = {};
    const rows = this.fen.split(' ')[0].split('/');
    rows.forEach((row, r) => {
      let file = 0;
      for (const ch of row) {
        if (/\d/.test(ch)) file += Number(ch);
        else {
          const color = ch === ch.toUpperCase() ? 'w' : 'b';
          map[FILES[file] + (8 - r)] = { color, type: ch.toLowerCase() };
          file += 1;
        }
      }
    });
    return map;
  }

  render() {
    const pieces = this.pieceMap();
    const squares = this.squares();
    this.host.replaceChildren();
    squares.forEach((square, i) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'square ' + squareColor(square);
      btn.dataset.square = square;
      btn.disabled = !this.interactive;
      const piece = pieces[square];
      if (piece) {
        const img = document.createElement('img');
        img.src = pieceSrc(piece);
        img.alt = '';
        img.draggable = false;
        btn.append(img);
      }
      const row = Math.floor(i / 8);
      const col = i % 8;
      if (col === 0) {
        const rank = document.createElement('span');
        rank.className = 'coord rank';
        rank.textContent = square[1];
        btn.append(rank);
      }
      if (row === 7) {
        const file = document.createElement('span');
        file.className = 'coord file';
        file.textContent = square[0];
        btn.append(file);
      }
      if (this.selected === square) btn.classList.add('selected');
      if (this.selected && this.legal.some((m) => m.from === this.selected && m.to === square)) {
        btn.classList.add('target');
      }
      const last = this.marks.lastMove;
      if (last && (last.from === square || last.to === square)) btn.classList.add('last-move');
      const good = this.marks.good;
      if (good && (good.from === square || good.to === square)) btn.classList.add('good');
      const wrong = this.marks.wrong;
      if (wrong && (wrong.from === square || wrong.to === square)) btn.classList.add('wrong');
      this.host.append(btn);
    });
  }

  squareFromPoint(x, y) {
    const el = document.elementFromPoint(x, y);
    return el?.closest?.('[data-square]')?.dataset.square || null;
  }

  pointerDown(event) {
    if (!this.interactive) return;
    const square = event.target.closest('[data-square]')?.dataset.square;
    if (!square) return;
    event.preventDefault();
    this.host.setPointerCapture?.(event.pointerId);
    this.drag = {
      from: square,
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      moved: false,
      piece: this.pieceMap()[square] || null,
    };
  }

  pointerMove(event) {
    if (!this.drag || event.pointerId !== this.drag.pointerId) return;
    const dx = event.clientX - this.drag.startX;
    const dy = event.clientY - this.drag.startY;
    if (Math.hypot(dx, dy) > 8) this.drag.moved = true;
    if (!this.drag.moved || !this.drag.piece) return;
    let ghost = document.querySelector('.drag-ghost');
    if (!ghost) {
      ghost = document.createElement('img');
      ghost.className = 'drag-ghost';
      ghost.src = pieceSrc(this.drag.piece);
      ghost.alt = '';
      document.body.append(ghost);
    }
    ghost.style.left = event.clientX + 'px';
    ghost.style.top = event.clientY + 'px';
    const origin = this.host.querySelector(`[data-square="${this.drag.from}"] img`);
    if (origin) origin.style.opacity = '0.25';
  }

  pointerUp(event) {
    if (!this.drag || event.pointerId !== this.drag.pointerId) return;
    const from = this.drag.from;
    const moved = this.drag.moved;
    const dest = this.squareFromPoint(event.clientX, event.clientY) || from;
    this.cancelDrag();
    if (!this.interactive) return;

    if (moved && dest !== from) {
      this.tryMove(from, dest);
      return;
    }

    if (this.selected && dest !== this.selected) {
      const can = this.legal.some((m) => m.from === this.selected && m.to === dest);
      if (can) {
        this.tryMove(this.selected, dest);
        return;
      }
    }

    const piece = this.pieceMap()[dest];
    const canSelect = piece && this.legal.some((m) => m.from === dest);
    this.selected = canSelect ? dest : null;
    this.render();
  }

  cancelDrag() {
    this.drag = null;
    document.querySelectorAll('.drag-ghost').forEach((el) => el.remove());
    this.host.querySelectorAll('img').forEach((img) => {
      img.style.opacity = '';
    });
  }

  tryMove(from, to) {
    const options = this.legal.filter((m) => m.from === from && m.to === to);
    this.selected = null;
    if (!options.length) {
      this.render();
      return;
    }
    this.onMove?.({ from, to, promotions: options.filter((m) => m.promotion) });
  }
}
