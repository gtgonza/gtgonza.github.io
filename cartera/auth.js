/* Solo Mi portafolio usa esta puerta. El filtro y las fichas son públicos. */
(function () {
  const cfg = window.CARTERA_FIREBASE_CONFIG || {};
  const emails = (window.CARTERA_OWNER_EMAILS || []).map((e) => String(e).toLowerCase());
  const uids = window.CARTERA_OWNER_UIDS || [];

  function allowed(user) {
    if (!user) return false;
    const email = (user.email || "").toLowerCase();
    if (uids.length && uids.includes(user.uid)) return true;
    return emails.includes(email);
  }

  function gateHtml(message) {
    return `<section class="gate">
      <p class="label">Mi portafolio</p>
      <h1>Entrar con <em>Google</em>.</h1>
      <p class="lead">El filtro es público. Esta pestaña guarda sus compras y dividendos, y solo abre con su cuenta.</p>
      <p><button class="btn" id="googleBtn" type="button">Continuar con Google</button></p>
      <p class="disclaimer" id="gateMsg">${message || ""}</p>
    </section>`;
  }

  function showGate(message) {
    const box = document.getElementById("gate");
    const app = document.getElementById("privado");
    if (box) {
      box.hidden = false;
      box.innerHTML = gateHtml(message);
    }
    if (app) app.hidden = true;
    const btn = document.getElementById("googleBtn");
    if (btn) btn.onclick = () => window.carteraSignIn();
  }

  window.carteraAuthReady = new Promise((resolve) => {
    window.__carteraAuthResolve = resolve;
  });

  window.carteraBootAuth = async function () {
    showGate("Comprobando sesión…");
    const { initializeApp } = await import("https://www.gstatic.com/firebasejs/10.14.1/firebase-app.js");
    const authMod = await import("https://www.gstatic.com/firebasejs/10.14.1/firebase-auth.js");
    const fsMod = await import("https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js");
    const app = initializeApp(cfg);
    const auth = authMod.getAuth(app);
    const db = fsMod.getFirestore(app);
    const provider = new authMod.GoogleAuthProvider();

    window.carteraFirebase = { app, auth, db, authMod, fsMod };
    window.carteraSignIn = async () => {
      try {
        await authMod.signInWithPopup(auth, provider);
      } catch (err) {
        if (err && err.code === "auth/popup-blocked") {
          await authMod.signInWithRedirect(auth, provider);
          return;
        }
        showGate("No se pudo iniciar sesión. Revise que gtgonza.github.io esté en los dominios autorizados de Firebase.");
      }
    };
    window.carteraSignOut = () => authMod.signOut(auth);

    authMod.onAuthStateChanged(auth, async (user) => {
      if (!user) {
        showGate("");
        return;
      }
      if (!allowed(user)) {
        await authMod.signOut(auth);
        showGate("Esta cuenta de Google no está autorizada.");
        return;
      }
      const box = document.getElementById("gate");
      const appEl = document.getElementById("privado");
      if (box) box.hidden = true;
      if (appEl) appEl.hidden = false;
      window.__carteraUser = user;
      window.__carteraAuthResolve(user);
    });
  };
})();
