// Scopelight accounts: local to this browser only. Nothing is sent to the server.
// Passwords are salted and hashed with PBKDF2 (Web Crypto) before they are stored.
(function () {
  "use strict";
  var USERS = "scopelight-users", SESSION = "scopelight-session", BRIEFS = "scopelight-briefs:", GUEST = "sl_guest";
  var enc = new TextEncoder();

  function read(key, fallback) {
    try { var v = localStorage.getItem(key); return v ? JSON.parse(v) : fallback; } catch (e) { return fallback; }
  }
  function write(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; }
  }
  function hex(buf) { return Array.prototype.map.call(new Uint8Array(buf), function (b) { return b.toString(16).padStart(2, "0"); }).join(""); }
  function unhex(s) { var a = new Uint8Array(s.length / 2); for (var i = 0; i < a.length; i++) a[i] = parseInt(s.substr(i * 2, 2), 16); return a; }
  async function hash(password, saltHex) {
    var key = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
    var bits = await crypto.subtle.deriveBits({ name: "PBKDF2", salt: unhex(saltHex), iterations: 150000, hash: "SHA-256" }, key, 256);
    return hex(bits);
  }
  function norm(email) { return String(email || "").trim().toLowerCase(); }

  var Account = {
    available: function () {
      if (!(window.crypto && crypto.subtle)) return false;
      try { localStorage.setItem("scopelight-probe", "1"); localStorage.removeItem("scopelight-probe"); return true; }
      catch (e) { return false; }
    },
    current: function () { return read(SESSION, null); },
    isGuest: function () { try { return sessionStorage.getItem(GUEST) === "1"; } catch (e) { return false; } },
    continueAsGuest: function () { try { sessionStorage.setItem(GUEST, "1"); return true; } catch (e) { return false; } },
    clearGuest: function () { try { sessionStorage.removeItem(GUEST); } catch (e) {} },
    hasAccess: function () { return Boolean(this.current() || this.isGuest()); },
    async signUp(name, email, password) {
      email = norm(email);
      var users = read(USERS, {});
      if (users[email]) throw new Error("An account with this email already exists in this browser. Log in instead.");
      var salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      users[email] = { name: String(name).trim(), salt: salt, hash: await hash(password, salt), created: Date.now() };
      if (!write(USERS, users)) throw new Error("This browser blocked local storage, so an account can't be saved.");
      this.clearGuest();
      write(SESSION, { email: email, name: users[email].name });
      return users[email];
    },
    async logIn(email, password) {
      email = norm(email);
      var u = read(USERS, {})[email];
      if (!u || (await hash(password, u.salt)) !== u.hash) throw new Error("Email or password is incorrect.");
      this.clearGuest();
      write(SESSION, { email: email, name: u.name });
      return u;
    },
    signOut: function () {
      try { localStorage.removeItem(SESSION); } catch (e) {}
      this.clearGuest();
    },
    initials: function (name) {
      var parts = String(name || "?").trim().split(/\s+/);
      return ((parts[0] || "?")[0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
    },
    briefs: function () { var s = this.current(); return s ? read(BRIEFS + s.email, []) : []; },
    saveBrief: function (item) {
      var s = this.current(); if (!s) return false;
      var list = read(BRIEFS + s.email, []).filter(function (b) { return b.text !== item.text; });
      list.unshift(Object.assign({ id: Date.now().toString(36), saved: Date.now() }, item));
      return write(BRIEFS + s.email, list.slice(0, 50));
    },
    deleteBrief: function (id) {
      var s = this.current(); if (!s) return;
      write(BRIEFS + s.email, read(BRIEFS + s.email, []).filter(function (b) { return b.id !== id; }));
    },
  };
  window.ScopelightAccount = Account;
})();
