/**
 * auth.js — Login / Register modal & JWT management
 */

const Auth = (() => {
    const TOKEN_KEY = "dtm_token";
    const USER_KEY = "dtm_user";

    /* ── State ────────────────────────────────────────────────── */
    let _token = localStorage.getItem(TOKEN_KEY) || null;
    let _user = JSON.parse(localStorage.getItem(USER_KEY) || "null");
    let _onLoginCallbacks = [];

    /* ── Public helpers ───────────────────────────────────────── */
    function getToken() { return _token; }
    function getUser() { return _user; }
    function isLoggedIn() { return !!_token && !!_user; }
    function onLogin(cb) { _onLoginCallbacks.push(cb); }

    function authHeaders() {
        const h = { "Content-Type": "application/json" };
        if (_token) h["Authorization"] = `Bearer ${_token}`;
        return h;
    }

    /* ── Store / Clear ────────────────────────────────────────── */
    function _store(token, user) {
        _token = token; _user = user;
        localStorage.setItem(TOKEN_KEY, token);
        localStorage.setItem(USER_KEY, JSON.stringify(user));
        _updateHeaderUI();
        _onLoginCallbacks.forEach(cb => cb(user));
    }

    function logout() {
        _token = null; _user = null;
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
        _updateHeaderUI();
        SavedScenarios.clear();
    }

    /* ── Header UI ────────────────────────────────────────────── */
    function _updateHeaderUI() {
        const loggedOut = document.getElementById("authLoggedOut");
        const loggedIn = document.getElementById("authLoggedIn");
        const usernameEl = document.getElementById("headerUsername");
        if (!loggedOut || !loggedIn) return;
        if (isLoggedIn()) {
            loggedOut.hidden = true;
            loggedIn.hidden = false;
            usernameEl.textContent = _user.username;
        } else {
            loggedOut.hidden = false;
            loggedIn.hidden = true;
        }
    }

    /* ── Modal control ────────────────────────────────────────── */
    function showModal(form = "login") {
        document.getElementById("authModal").classList.add("active");
        _switchForm(form);
    }
    function hideModal() {
        document.getElementById("authModal").classList.remove("active");
        _clearErrors();
    }
    function _switchForm(form) {
        document.getElementById("loginFormSection").hidden = (form !== "login");
        document.getElementById("registerFormSection").hidden = (form !== "register");
    }
    function _setError(id, msg) {
        const el = document.getElementById(id);
        if (el) { el.textContent = msg; el.hidden = !msg; }
    }
    function _clearErrors() {
        ["loginError", "registerError"].forEach(id => _setError(id, ""));
    }

    /* ── API calls ────────────────────────────────────────────── */
    async function _register(username, password) {
        const res = await fetch("/api/auth/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
        return res.json();
    }

    async function _login(username, password) {
        const res = await fetch("/api/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
        return res.json();
    }

    async function verifyStoredToken() {
        if (!_token) return;
        try {
            const res = await fetch("/api/auth/me", { headers: authHeaders() });
            const data = await res.json();
            if (data.success) {
                _user = data.user;
                localStorage.setItem(USER_KEY, JSON.stringify(_user));
                _updateHeaderUI();
                SavedScenarios.load();
            } else {
                logout();
            }
        } catch { logout(); }
    }

    /* ── Wire events ──────────────────────────────────────────── */
    function init() {
        // Open modal
        document.getElementById("loginBtn")?.addEventListener("click", () => showModal("login"));

        // Close modal
        document.getElementById("authModalClose")?.addEventListener("click", hideModal);
        document.getElementById("authModal")?.addEventListener("click", e => {
            if (e.target.id === "authModal") hideModal();
        });

        // Switch forms
        document.getElementById("showRegister")?.addEventListener("click", () => _switchForm("register"));
        document.getElementById("showLogin")?.addEventListener("click", () => _switchForm("login"));

        // Submit login
        document.getElementById("submitLogin")?.addEventListener("click", async () => {
            const u = document.getElementById("loginUsername").value.trim();
            const p = document.getElementById("loginPassword").value.trim();
            if (!u || !p) { _setError("loginError", "Fill in all fields"); return; }
            const btn = document.getElementById("submitLogin");
            btn.disabled = true; btn.textContent = "Logging in…";
            const data = await _login(u, p);
            btn.disabled = false; btn.textContent = "Login";
            if (data.success) { _store(data.token, data.user); hideModal(); SavedScenarios.load(); }
            else _setError("loginError", data.error || "Login failed");
        });

        // Submit register
        document.getElementById("submitRegister")?.addEventListener("click", async () => {
            const u = document.getElementById("regUsername").value.trim();
            const p = document.getElementById("regPassword").value.trim();
            if (!u || !p) { _setError("registerError", "Fill in all fields"); return; }
            if (p.length < 6) { _setError("registerError", "Password min 6 chars"); return; }
            const btn = document.getElementById("submitRegister");
            btn.disabled = true; btn.textContent = "Creating account…";
            const data = await _register(u, p);
            btn.disabled = false; btn.textContent = "Create Account";
            if (data.success) { _store(data.token, data.user); hideModal(); SavedScenarios.load(); }
            else _setError("registerError", data.error || "Registration failed");
        });

        // Logout
        document.getElementById("logoutBtn")?.addEventListener("click", logout);

        // Restore from token
        _updateHeaderUI();
        verifyStoredToken();
    }

    return { init, getToken, getUser, isLoggedIn, authHeaders, onLogin, showModal, logout };
})();
