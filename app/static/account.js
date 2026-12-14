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

  var DEMO_EMAIL = "demo@scopelight.app";
  var DEMO_USER = {
    name: "Demo User",
    salt: "faa95b6a3baebbd9a4faa978cfc63317",
    hash: "fd6fb6ded72f672af3bfe156e37f5aca953674cafa9890d2fc757133ed3781ee",
    created: 1796000000000,
  };
  function ensureDemo() {
    var users = read(USERS, {});
    if (!users[DEMO_EMAIL]) {
      users[DEMO_EMAIL] = Object.assign({}, DEMO_USER);
      write(USERS, users);
    }
    try {
      if (localStorage.getItem(BRIEFS + DEMO_EMAIL) === null) {
        var now = Date.now();
        write(BRIEFS + DEMO_EMAIL, [
          {
            id: "demo-bakery",
            title: "Priya · Hi! We need a website for our bakery. 5 pages: Home,…",
            client: "Priya",
            text: "Hi! We need a website for our bakery.\n- 5 pages: Home, About, Menu, Gallery, Contact, maybe a blog\n- Contact form and Google Maps\n- No login needed\nLaunch by 15 March 2027. Budget is Rs. 40,000.\nWe will provide all photos and the logo. Use WordPress.\nFinal approval by our owner Priya. 2 rounds of revisions included.\nWe already have the domain sweetcrumbs.in.",
            brief: "# Project brief\n\n- **Project type:** Website (\"website for our bakery\")\n- **Pages:** Home, About, Menu, Gallery, Contact\n- **Features:** Contact form, Google Maps\n- **Out of scope:** Login (\"No login needed\")\n- **Deadline:** 15 March 2027\n- **Budget:** Rs. 40,000\n- **Platform:** WordPress\n- **Approver:** Priya\n- **Revisions:** 2 rounds\n- **Hosting / domain:** sweetcrumbs.in",
            confirmed: 10,
            stage: "proposal",
            overrides: [],
            saved: now - 864e5,
            updated: now - 864e5,
          },
          {
            id: "demo-yoga",
            title: "Rohan · Hey! Need a modern website for my yoga studio asap…",
            client: "Rohan",
            text: "Hey! Need a modern website for my yoga studio asap. Something clean and simple, maybe with online booking. Budget should be affordable. Can you start soon?",
            brief: "# Project brief\n\n- **Project type:** Website (\"website for my yoga studio\")\n- **Design direction:** Modern, clean and simple",
            confirmed: 2,
            stage: "intake",
            overrides: [],
            saved: now - 36e5,
            updated: now - 36e5,
          },
        ]);
      }
    } catch (e) {}
    return users;
  }
  ensureDemo();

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
      var users = ensureDemo();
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
      var users = ensureDemo();
      var u = users[email] || (email === DEMO_EMAIL ? DEMO_USER : null);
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
    briefs: function () { return this.projects(); },
    _owner: function () { var s = this.current(); return s ? s.email : "_guest"; },
    projects: function () { return read(BRIEFS + this._owner(), []); },
    saveBrief: function (item) { return this.saveProject(item); },
    saveProject: function (item) {
      var key = BRIEFS + this._owner();
      var list = read(key, []);
      var now = Date.now();
      var idx = item.id ? list.findIndex(function (b) { return b.id === item.id; }) : -1;
      if (idx < 0 && item.text) idx = list.findIndex(function (b) { return b.text === item.text; });
      var prev = idx >= 0 ? list[idx] : {};
      var recId = (item.id && String(item.id)) || prev.id || (now.toString(36) + Math.random().toString(36).slice(2, 6));
      var rec = Object.assign({
        saved: prev.saved || now,
        stage: prev.stage || "intake",
      }, prev, item, { id: recId, updated: now });
      if (idx >= 0) list.splice(idx, 1);
      list.unshift(rec);
      write(key, list.slice(0, 60));
      return rec;
    },
    updateProject: function (id, patch) {
      if (!id) return null;
      var key = BRIEFS + this._owner();
      var list = read(key, []);
      var idx = list.findIndex(function (b) { return b.id === id; });
      if (idx < 0) return null;
      list[idx] = Object.assign({}, list[idx], patch, { updated: Date.now() });
      write(key, list);
      return list[idx];
    },
    deleteBrief: function (id) { return this.deleteProject(id); },
    deleteProject: function (id) {
      var key = BRIEFS + this._owner();
      write(key, read(key, []).filter(function (b) { return b.id !== id; }));
    },
    async exportVault(passphrase) {
      if (!passphrase || passphrase.length < 4) throw new Error("Choose a passphrase (at least 4 characters).");
      if (!(window.crypto && crypto.subtle)) throw new Error("Encrypted backup requires Web Crypto (HTTPS or localhost).");
      var projects = {};
      try {
        for (var i = 0; i < localStorage.length; i++) {
          var k = localStorage.key(i);
          if (k && k.indexOf(BRIEFS) === 0) projects[k.slice(BRIEFS.length)] = read(k, []);
        }
      } catch (e) {}
      var payload = {
        v: 1, app: "scopelight", exportedAt: new Date().toISOString(),
        users: read(USERS, {}),
        projects: projects,
        history: read("scopelight-history", []),
        rate: read("scopelight-rate", null),
        proposals: read("scopelight-proposals", {}),
        forms: read("scopelight-forms", {}),
      };
      var salt = crypto.getRandomValues(new Uint8Array(16));
      var iv = crypto.getRandomValues(new Uint8Array(12));
      var keyMat = await crypto.subtle.importKey("raw", enc.encode(passphrase), "PBKDF2", false, ["deriveKey"]);
      var aesKey = await crypto.subtle.deriveKey({ name: "PBKDF2", salt: salt, iterations: 150000, hash: "SHA-256" }, keyMat, { name: "AES-GCM", length: 256 }, false, ["encrypt"]);
      var ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv: iv }, aesKey, enc.encode(JSON.stringify(payload)));
      return JSON.stringify({ format: "scopelight-vault", v: 1, salt: hex(salt), iv: hex(iv), ct: hex(ct) });
    },
    async importVault(rawText, passphrase) {
      if (!passphrase) throw new Error("Enter the backup passphrase.");
      if (!(window.crypto && crypto.subtle)) throw new Error("Encrypted backup requires Web Crypto (HTTPS or localhost).");
      var box;
      try { box = JSON.parse(rawText); } catch (e) { throw new Error("Invalid backup file."); }
      if (!box || box.format !== "scopelight-vault" || !box.salt || !box.iv || !box.ct) throw new Error("Not a valid Scopelight vault file.");
      var data;
      try {
        var keyMat = await crypto.subtle.importKey("raw", enc.encode(passphrase), "PBKDF2", false, ["deriveKey"]);
        var aesKey = await crypto.subtle.deriveKey({ name: "PBKDF2", salt: unhex(box.salt), iterations: 150000, hash: "SHA-256" }, keyMat, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
        var pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unhex(box.iv) }, aesKey, unhex(box.ct));
        data = JSON.parse(new TextDecoder().decode(pt));
      } catch (e) { throw new Error("Wrong passphrase or damaged backup file."); }
      if (!data || data.v !== 1 || typeof data.projects !== "object") throw new Error("Unsupported backup version.");
      var curUsers = read(USERS, {}), accountsAdded = 0;
      Object.keys(data.users || {}).forEach(function (em) {
        if (!curUsers[em]) { curUsers[em] = data.users[em]; accountsAdded++; }
      });
      write(USERS, curUsers);
      var projectsAdded = 0, me = this._owner();
      Object.keys(data.projects || {}).forEach(function (owner) {
        var targetOwner = owner === "_guest" ? me : owner;
        var existing = read(BRIEFS + targetOwner, []);
        var seen = {};
        existing.forEach(function (p) { seen[p.id] = true; });
        (data.projects[owner] || []).forEach(function (p) {
          if (!p || !p.text || seen[p.id]) return;
          existing.push(p); seen[p.id] = true; projectsAdded++;
        });
        write(BRIEFS + targetOwner, existing.slice(0, 60));
      });
      if (Array.isArray(data.history) && !read("scopelight-history", []).length) write("scopelight-history", data.history.slice(0, 8));
      if (data.rate && !read("scopelight-rate", null)) write("scopelight-rate", data.rate);
      if (data.proposals) write("scopelight-proposals", Object.assign({}, data.proposals, read("scopelight-proposals", {})));
      if (data.forms) write("scopelight-forms", Object.assign({}, data.forms, read("scopelight-forms", {})));
      return { accountsAdded: accountsAdded, projectsAdded: projectsAdded };
    },
  };
  window.ScopelightAccount = Account;
})();
