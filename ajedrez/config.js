/** Números del plan Woodpecker. Cámbialos aquí y el calendario se recalcula. */
export const CONFIG = {
  storageKey: 'woodpecker-tactics-v1',
  defaultStartDate: '2026-12-30',
  previousDefaultStartDate: '2026-12-31',
  restDaysBetweenCycles: 1,
  targetPuzzleCount: 300,
  cycles: [
    { number: 1, days: 20, puzzlesPerDay: 15 },
    { number: 2, days: 10, puzzlesPerDay: 30 },
    { number: 3, days: 5, puzzlesPerDay: 60 },
    { number: 4, days: 3, puzzlesPerDay: 100 },
    { number: 5, days: 2, puzzlesPerDay: 150 },
    { number: 6, days: 1, puzzlesPerDay: 300 },
  ],
};

export const THEME_LABELS = {
  mateIn1: 'Mate en 1',
  mateIn2: 'Mate en 2',
  hangingPiece: 'Pieza colgada',
  fork: 'Doble ataque',
  pin: 'Clavada',
  skewer: 'Ensarte',
  discoveredAttack: 'Ataque descubierto',
  backRankMate: 'Mate de pasillo',
  trappedPiece: 'Pieza atrapada',
  mate: 'Mate',
  crushing: 'Ventaja decisiva',
  advantage: 'Ventaja',
  short: 'Corto',
  oneMove: 'Una jugada',
};
