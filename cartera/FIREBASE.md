# Firebase para Mi portafolio

El filtro, las fichas y la metodología son públicos y leen JSON del repositorio. Solo **Mi portafolio** pide Google Sign-In, y solo acepta `gonzabgm@gmail.com`.

## Pasos en Firebase Console

1. Abrir [Firebase Console](https://console.firebase.google.com/) → proyecto `org-notes-f3f07` (el mismo de las notas).
2. **Authentication → Sign-in method → Google**: activado.
3. **Authentication → Settings → Authorized domains**:
   - `gtgonza.github.io`
   - `localhost`
4. **Firestore → Rules**: publicar `cartera/firestore.rules`.
   - Las notas siguen con la regla de uid.
   - `cartera_tx` y `cartera_div` exigen además el correo del dueño.
5. Si cambia el correo, actualizar `CARTERA_OWNER_EMAILS` en `cartera/firebase-config.js` y el correo en las reglas.

Los datos de mercado no se mueven a Firestore. El portafolio queda en:

- `users/{uid}/cartera_tx/{id}`
- `users/{uid}/cartera_div/{id}`
