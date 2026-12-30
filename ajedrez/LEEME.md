# Método Woodpecker · táctica

Entrenador estático para GitHub Pages. Reemplaza la app anterior de `/ajedrez/`.

Resuelves un set fijo de puzles de la [base abierta de Lichess](https://database.lichess.org/#puzzles) (CC0) y lo repites en ciclos cada vez más cortos, con un día de descanso entre ciclos.

El plan parte, por defecto, el 31 de diciembre de 2026. Puedes cambiar la fecha en Ajustes.

## Cómo entrenar

1. Abre el calendario y toca el día.
2. Juega cada puzle en el tablero (arrastra o toca).
3. Si la jugada es incorrecta, se marca en rojo, se deshace y puedes seguir intentando. No hay pistas ni solución.
4. Un puzle con cualquier error no cuenta como resuelto a la primera. Se guardan los errores y el tiempo.

El progreso queda en este navegador. Expórtalo en Ajustes para respaldarlo o pasarlo a otro dispositivo.

## Números del plan

Están en `config.js`: días por ciclo, puzles por día y descansos.

## Licencias

Puzles: Lichess, CC0. chess.js: BSD-2-Clause (`vendor/CHESS-LICENSE`). Piezas Cburnett: ver `pieces/CREDITOS.md`.
