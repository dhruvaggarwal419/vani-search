// Vāṇī Search worker: serves the static site (site/) and a small API for reviews and
// result feedback, stored in Cloudflare D1. Only /api/* reaches this code.
//
//   GET  /api/reviews                 approved reviews + average rating
//   POST /api/review   {rating, name, place, role, text}      -> saved as "pending"
//   POST /api/feedback {q, doc, vote: 1|-1, note}
//   GET  /api/admin/reviews?status=pending       (Authorization: Bearer ADMIN_TOKEN)
//   POST /api/admin/review {id, action: "approve"|"delete"}  (same header)
//   GET  /api/admin/feedback                     (same header) worst-rated searches

import { publicRoutes, adminRoutes, ensureSchema } from "./books.js";
import { letterRoutes } from "./letters.js";
import { userDataRoutes } from "./userdata.js";
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
const clip = (s, n) => (typeof s === "string" ? s.trim().slice(0, n) : "");

async function who(req, env) {
  // salted per-day hash: lets us limit spam without storing anyone's IP
  const ip = req.headers.get("CF-Connecting-IP") || "?";
  const day = new Date().toISOString().slice(0, 10);
  const data = new TextEncoder().encode(`${env.SALT || "vani"}|${ip}|${day}`);
  const h = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(h)].slice(0, 12).map(b => b.toString(16).padStart(2, "0")).join("");
}

// ---- administrators: the ADMIN_TOKEN secret is the master password; more admins live in D1
const hex = buf => [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
async function pwHash(password, saltHex) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const salt = new Uint8Array(saltHex.match(/../g).map(h => parseInt(h, 16)));
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: 20000 }, key, 256));
}
function same(a, b) {            // constant-time string compare
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}
// V1 setting "Allow any email to sign in" (site_settings.open_login = '1'). Default: off = only approved emails (the access mode before this setting existed).
let settingsReady = null;
const ensureSettings = db => (settingsReady ||= db.prepare("CREATE TABLE IF NOT EXISTS site_settings (k TEXT PRIMARY KEY, v TEXT NOT NULL, updated TEXT, by TEXT)").run().catch(e => { settingsReady = null; throw e; }));
async function openLogin(db) {
  await ensureSettings(db);
  const r = await db.prepare("SELECT v FROM site_settings WHERE k='open_login'").first();
  return !!r && r.v === "1";
}
async function userSession(db, u) {
  const token = hex(crypto.getRandomValues(new Uint8Array(32)));
  await db.batch([
    db.prepare("DELETE FROM user_sessions WHERE expires < datetime('now')"),
    db.prepare("INSERT INTO user_sessions (token, email, expires) VALUES (?,?,datetime('now','+90 days'))").bind(token, u.email),
    db.prepare("UPDATE users SET last_login=datetime('now') WHERE email=?").bind(u.email),
  ]);
  return { token, email: u.email, name: u.name || "" };
}
const sha = async s => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
const bearer = req => { const t = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, ""); return /^[0-9a-f]{64}$/.test(t) ? t : null; };
async function userOf(req, env) {
  // email users and administrators can both keep highlights/notes in the database
  const t = bearer(req);
  if (t) {
    const u = await env.DB.prepare("SELECT email FROM user_sessions WHERE token=? AND expires > datetime('now')").bind(t).first();
    if (u) return u;
  }
  const a = await adminOf(req, env);
  return a ? { email: "admin:" + String(a.name).toLowerCase() } : null;
}
// One-time code by email. Uses Brevo (free plan: 300 emails/day). Secrets: BREVO_KEY, MAIL_FROM (a sender verified in Brevo).
async function sendCode(env, email, code, why = "first") {
  if (env.DEV_SHOW_CODE === "1") return { ok: true };              // local testing: no real email
  if (!env.BREVO_KEY || !env.MAIL_FROM) return { ok: false, error: "Email login is not set up yet (administrator: add BREVO_KEY and MAIL_FROM)." };
  const r = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: { "api-key": env.BREVO_KEY, "Content-Type": "application/json", accept: "application/json" },
    body: JSON.stringify({
      sender: { email: env.MAIL_FROM, name: "Vāṇī Search" }, to: [{ email }],
      subject: `${why === "reset" ? "Reset your Vāṇī Search password" : "Confirm your email for Vāṇī Search"}: ${code}`,
      htmlContent: `<div style="font-family:Arial,sans-serif;font-size:16px"><p>Hare Kṛṣṇa 🙏</p><p>${why === "reset" ? "Your code to set a new Vāṇī Search password is:" : "Your code to confirm your email for Vāṇī Search is:"}</p>
        <p style="font-size:30px;font-weight:bold;letter-spacing:6px">${code}</p><p>It is valid for 10 minutes. If you did not ask for it, you can ignore this email.</p></div>`,
    }),
  });
  return r.ok ? { ok: true } : { ok: false, error: "Could not send the email right now. Please try again." };
}
async function sendApproval(env, email, name, site) {
  if (!env.BREVO_KEY || !env.MAIL_FROM) return;
  await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST", headers: { "api-key": env.BREVO_KEY, "Content-Type": "application/json", accept: "application/json" },
    body: JSON.stringify({ sender: { email: env.MAIL_FROM, name: "Vāṇī Search" }, to: [{ email }], subject: "Your Vāṇī Search access is approved 🙏",
      htmlContent: `<div style="font-family:Arial,sans-serif;font-size:16px"><p>Hare Kṛṣṇa ${name ? name.replace(/[<>&]/g, "") : ""} 🙏</p>
        <p>Your request for Vāṇī Search has been approved.</p><p>Open <a href="${site}">${site}</a> → <b>Log in</b> → enter this email.
        The first time we send a code to confirm your email, then you choose your password.</p></div>` }),
  });
}
// returns {name, root} for a logged-in admin, else null
async function adminOf(req, env) {
  const t = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!t) return null;
  if (env.ADMIN_TOKEN && t.length >= 12 && same(t, env.ADMIN_TOKEN)) return { name: "admin", root: 1 };
  if (!/^[0-9a-f]{64}$/.test(t)) return null;
  return await env.DB.prepare("SELECT name, root FROM sessions WHERE token=? AND expires > datetime('now')").bind(t).first();
}

async function api(req, env, url) {
  const db = env.DB;
  const p = url.pathname;

  if (p === "/api/reviews" && req.method === "GET") {
    const { results } = await db.prepare(
      "SELECT id, created, rating, name, place, role, text FROM reviews WHERE status='approved' ORDER BY id DESC LIMIT 100").all();
    const s = await db.prepare("SELECT COUNT(*) n, AVG(rating) avg FROM reviews WHERE status='approved'").first();
    return json({ reviews: results, count: s.n, avg: s.avg ? Math.round(s.avg * 10) / 10 : null });
  }

  if (p === "/api/review" && req.method === "POST") {
    const b = await req.json().catch(() => null);
    if (!b) return json({ error: "bad request" }, 400);
    const rating = Math.round(Number(b.rating));
    const text = clip(b.text, 1500);
    if (!(rating >= 1 && rating <= 5) || text.length < 3) return json({ error: "Please give a rating and a few words." }, 400);
    if (b.website) return json({ ok: true }); // honeypot field filled by bots
    const w = await who(req, env);
    const c = await db.prepare("SELECT COUNT(*) n FROM reviews WHERE who=?").bind(w).first();
    if (c.n >= 3) return json({ error: "Thank you! You have already sent reviews today." }, 429);
    // reviews appear at once (no approval step); admins can delete unwanted ones
    await db.prepare("INSERT INTO reviews (rating, name, place, role, text, who, status) VALUES (?,?,?,?,?,?,'approved')")
      .bind(rating, clip(b.name, 60), clip(b.place, 60), clip(b.role, 60), text, w).run();
    return json({ ok: true });
  }

  if (p === "/api/feedback" && req.method === "POST") {
    const b = await req.json().catch(() => null);
    const vote = Number(b?.vote), doc = Number(b?.doc);
    if (!b || ![1, -1].includes(vote) || !Number.isInteger(doc) || !clip(b.q, 200)) return json({ error: "bad request" }, 400);
    const w = await who(req, env);
    const c = await db.prepare("SELECT COUNT(*) n FROM feedback WHERE who=?").bind(w).first();
    if (c.n >= 300) return json({ ok: true });
    await db.prepare("INSERT INTO feedback (q, doc, vote, note, who) VALUES (?,?,?,?,?)")
      .bind(clip(b.q, 200).toLowerCase(), doc, vote, clip(b.note, 500), w).run();
    return json({ ok: true });
  }

  { const r = await letterRoutes({ p, req, db, json, clip, admin: null }); if (r && p === "/api/letter-topics") return r; }
  // ---- books added by the admin (searchable at once, stored in D1 with FTS5): see books.js
  { const r = await publicRoutes({ p, req, url, db, json, clip }); if (r) return r; }
  let m;
  if (p === "/api/xlocate" && req.method === "POST") {
    // which added-book page holds this highlighted text? (used to repair old notes)
    const b = await req.json().catch(() => ({}));
    const text = clip(b.text, 3000), norm = t => t.replace(/\s+/g, " ").trim();
    const words = (text.match(/[\p{L}\p{N}]+/gu) || []).slice(0, 8);
    if (words.length < 2) return json({});
    const { results } = await db.prepare(
      `SELECT p.id, p.page, p.text, b.name FROM bpages_fts JOIN bpages p ON p.id = bpages_fts.rowid JOIN books b ON b.id = p.book
       WHERE bpages_fts MATCH ? AND b.status='ready' LIMIT 30`).bind('"' + words.join(" ") + '"').all();
    const want = norm(text), hit = results.find(r => norm(r.text).includes(want));
    return json(hit ? { id: hit.id, page: hit.page, name: hit.name } : {});
  }

  // ---- login / logout
  if (p === "/api/login" && req.method === "POST") {
    // administrator login: username + password (master: username "admin" + the ADMIN_TOKEN password)
    const b = await req.json().catch(() => ({}));
    const name = clip(b.name, 60), password = typeof b.password === "string" ? b.password.slice(0, 200) : "";
    if (!name || !password) return json({ error: "Please enter your username and password." }, 400);
    const w = await who(req, env), acct = "a:" + name.toLowerCase();
    const f = await db.prepare("SELECT COUNT(*) n FROM login_fails WHERE who=? AND at > datetime('now','-1 hour')").bind(w).first();
    const fa = await db.prepare("SELECT COUNT(*) n FROM login_fails WHERE who=? AND at > datetime('now','-1 hour')").bind(acct).first();
    if (f.n >= 10 || fa.n >= 10) return json({ error: "Too many wrong attempts. Please try again after an hour." }, 429);
    let root = 0, ok = false, display = name;
    if (name.toLowerCase() === "admin") {
      if (env.ADMIN_TOKEN && password.length >= 8 && same(password, env.ADMIN_TOKEN)) { ok = true; root = 1; display = "admin"; }
    } else {
      const a = await db.prepare("SELECT name, salt, hash FROM admins WHERE name=?").bind(name).first();
      // always do the slow hash, so a wrong username takes as long as a wrong password
      const h = await pwHash(password, a ? a.salt : "00000000000000000000000000000000");
      if (a && same(h, a.hash)) { ok = true; display = a.name; }
    }
    if (!ok) {
      await db.batch([db.prepare("INSERT INTO login_fails (who) VALUES (?)").bind(w), db.prepare("INSERT INTO login_fails (who) VALUES (?)").bind(acct)]);
      return json({ error: "Wrong username or password." }, 401);
    }
    const token = hex(crypto.getRandomValues(new Uint8Array(32)));
    await db.batch([
      db.prepare("DELETE FROM sessions WHERE expires < datetime('now')"),
      db.prepare("DELETE FROM login_fails WHERE at < datetime('now','-1 day') OR who=?").bind(acct),
      db.prepare("INSERT INTO sessions (token, name, root, expires) VALUES (?,?,?,datetime('now','+7 days'))").bind(token, display, root),
    ]);
    return json({ token, name: display, root });
  }
  if (p === "/api/logout" && req.method === "POST") {
    const t = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
    if (/^[0-9a-f]{64}$/.test(t)) await db.prepare("DELETE FROM sessions WHERE token=?").bind(t).run();
    return json({ ok: true });
  }

  // ---- email users: allow-listed emails log in with a one-time code (OTP), then stay logged in
  if (p === "/api/access/request" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    const email = clip(b.email, 120).toLowerCase(), name = clip(b.name, 80), remarks = clip(b.remarks, 1000);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return json({ error: "Please enter a valid email." }, 400);
    if (name.length < 2) return json({ error: "Please write your name." }, 400);
    if (remarks.length < 5) return json({ error: "Please tell us a little about yourself (who you are, temple / place, how you will use it)." }, 400);
    if (b.website) return json({ ok: true });   // bots fill this hidden field
    if (await db.prepare("SELECT 1 FROM users WHERE email=?").bind(email).first())
      return json({ error: "This email already has access — just log in." }, 400);
    if (await db.prepare("SELECT 1 FROM access_requests WHERE email=? AND status='pending'").bind(email).first())
      return json({ ok: true, already: true });
    const w = await who(req, env);
    const c = await db.prepare("SELECT COUNT(*) n FROM access_requests WHERE who=?").bind(w).first();
    if (c.n >= 5) return json({ error: "Too many requests today. Please try again tomorrow." }, 429);
    await db.prepare("INSERT INTO access_requests (email, name, remarks, who) VALUES (?,?,?,?)").bind(email, name, remarks, w).run();
    return json({ ok: true });
  }
  if (p === "/api/auth/status" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    const u = await db.prepare("SELECT pw_hash FROM users WHERE email=?").bind(clip(b.email, 120).toLowerCase()).first();
    if (!u) {
      const email = clip(b.email, 120).toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return json({ error: "Please enter a valid email." }, 400);
      if (!(await openLogin(db))) return json({ error: "This email does not have access yet. Please ask an administrator." }, 403);
      return json({ allowed: true, hasPassword: false, open: true });       // open sign-in: the account is made after the code is verified
    }
    return json({ allowed: true, hasPassword: !!u.pw_hash });
  }
  if (p === "/api/auth/password" && req.method === "POST") {      // normal login: email + password
    const b = await req.json().catch(() => ({}));
    const email = clip(b.email, 120).toLowerCase(), password = typeof b.password === "string" ? b.password.slice(0, 200) : "";
    const w = await who(req, env);
    const f = await db.prepare("SELECT COUNT(*) n FROM login_fails WHERE (who=? OR who=?) AND at > datetime('now','-1 hour')").bind(w, "u:" + email).first();
    if (f.n >= 10) return json({ error: "Too many wrong attempts. Please try again after an hour, or use “Forgot password”." }, 429);
    const u = await db.prepare("SELECT email, name, pw_salt, pw_hash FROM users WHERE email=?").bind(email).first();
    if (!u || !u.pw_hash || !same(await pwHash(password, u.pw_salt), u.pw_hash)) {
      await db.batch([db.prepare("INSERT INTO login_fails (who) VALUES (?)").bind(w), db.prepare("INSERT INTO login_fails (who) VALUES (?)").bind("u:" + email)]);
      return json({ error: "Wrong email or password." }, 401);
    }
    return json(await userSession(db, u));
  }
  if (p === "/api/auth/request" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    const email = clip(b.email, 120).toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return json({ error: "Please enter a valid email." }, 400);
    const u = await db.prepare("SELECT email FROM users WHERE email=?").bind(email).first();
    if (!u && !(await openLogin(db))) return json({ error: "This email does not have access yet. Please ask an administrator." }, 403);
    const recent = await db.prepare("SELECT COUNT(*) n FROM otps WHERE email=? AND created > datetime('now','-1 hour')").bind(email).first();
    if (recent.n >= 5) return json({ error: "Too many codes requested. Please try again in an hour." }, 429);
    const code = String(crypto.getRandomValues(new Uint32Array(1))[0] % 1000000).padStart(6, "0");
    const salt = hex(crypto.getRandomValues(new Uint8Array(8)));
    await db.prepare("INSERT INTO otps (email, code_hash, expires) VALUES (?,?,datetime('now','+10 minutes'))")
      .bind(email, salt + ":" + await sha(salt + code)).run();
    const sent = await sendCode(env, email, code, b.reset ? "reset" : "first");
    if (!sent.ok) return json({ error: sent.error }, 503);
    return json({ ok: true, ...(env.DEV_SHOW_CODE === "1" ? { devCode: code } : {}) });   // devCode only in local testing
  }
  if (p === "/api/auth/verify" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    const email = clip(b.email, 120).toLowerCase(), code = clip(b.code, 12).replace(/\D/g, "");
    const o = await db.prepare("SELECT rowid, code_hash, tries FROM otps WHERE email=? AND expires > datetime('now') ORDER BY created DESC LIMIT 1").bind(email).first();
    if (!o) return json({ error: "The code has expired. Please ask for a new one." }, 400);
    if (o.tries >= 5) return json({ error: "Too many wrong tries. Please ask for a new code." }, 429);
    const [salt, h] = o.code_hash.split(":");
    if (!same(await sha(salt + code), h)) {
      await db.prepare("UPDATE otps SET tries = tries + 1 WHERE rowid=?").bind(o.rowid).run();
      return json({ error: "Wrong code. Please check the email and try again." }, 401);
    }
    // the code is right. Open sign-in on: a standard user account is created now (never an administrator). Off: only approved emails.
    if (!(await db.prepare("SELECT 1 FROM users WHERE email=?").bind(email).first())) {
      if (!(await openLogin(db))) return json({ error: "This email does not have access yet. Please ask an administrator." }, 403);
      await db.prepare("INSERT OR IGNORE INTO users (email, name, added_by) VALUES (?,?,?)").bind(email, email.split("@")[0].slice(0, 80), "open sign-in").run();
    }
    // set the (new) password — first login and "forgot password" both end here
    const password = typeof b.password === "string" ? b.password : "";
    if (password.length < 8) return json({ error: "Please choose a password of at least 8 characters." }, 400);
    const ps = hex(crypto.getRandomValues(new Uint8Array(16)));
    await db.batch([
      db.prepare("DELETE FROM otps WHERE email=? OR expires < datetime('now')").bind(email),
      db.prepare("UPDATE users SET pw_salt=?, pw_hash=? WHERE email=?").bind(ps, await pwHash(password, ps), email),
      db.prepare("DELETE FROM login_fails WHERE who=?").bind("u:" + email),
    ]);
    const u = await db.prepare("SELECT email, name FROM users WHERE email=?").bind(email).first();
    return json(await userSession(db, u));
  }
  if (p === "/api/auth/logout" && req.method === "POST") {
    const t = bearer(req);
    if (t) await db.prepare("DELETE FROM user_sessions WHERE token=?").bind(t).run();
    return json({ ok: true });
  }

  // ---- bookmarks and history (logged-in users; see userdata.js)
  if (p === "/api/bookmarks" || p === "/api/bookmarks/delete" || p === "/api/history" || p === "/api/history/clear") {
    const me = await userOf(req, env);
    if (!me) return json({ error: "Please log in with your email to keep bookmarks and history in your account." }, 401);
    const r = await userDataRoutes({ p, req, db, json, clip, me });
    if (r) return r;
  }

  // ---- highlights & notes (logged-in email users only)
  if (p.startsWith("/api/notes")) {
    const me = await userOf(req, env);
    if (!me) return json({ error: "Please log in with your email to save highlights and notes." }, 401);
    if (p === "/api/notes" && req.method === "GET") {
      const doc = url.searchParams.get("doc");
      const q = doc != null
        ? db.prepare("SELECT id, doc, ref, text, note, created, updated FROM highlights WHERE email=? AND doc=? ORDER BY id").bind(me.email, +doc)
        : db.prepare("SELECT id, doc, ref, text, note, created, updated FROM highlights WHERE email=? ORDER BY id DESC LIMIT 2000").bind(me.email);
      return json({ notes: (await q.all()).results });
    }
    const b = await req.json().catch(() => ({}));
    if (p === "/api/notes" && req.method === "POST") {
      const text = clip(b.text, 3000);
      if (!Number.isInteger(+b.doc) || !+b.doc || text.length < 2) return json({ error: "Select some text first." }, 400);   // doc: built-in passage id, or -(added-book page id)
      // same words on the same passage already saved: update its note instead of adding a duplicate
      const dup = await db.prepare("SELECT id FROM highlights WHERE email=? AND doc=? AND text=?").bind(me.email, +b.doc, text).first();
      if (dup) {
        if (clip(b.note, 5000)) await db.prepare("UPDATE highlights SET note=?, updated=datetime('now') WHERE id=?").bind(clip(b.note, 5000), dup.id).run();
        return json({ id: dup.id });
      }
      const c = await db.prepare("SELECT COUNT(*) n FROM highlights WHERE email=?").bind(me.email).first();
      if (c.n >= 5000) return json({ error: "Limit reached (5,000 highlights)." }, 400);
      const r = await db.prepare("INSERT INTO highlights (email, doc, ref, text, note) VALUES (?,?,?,?,?) RETURNING id")
        .bind(me.email, +b.doc, clip(b.ref, 200), text, clip(b.note, 5000) || null).first();
      return json({ id: r.id });
    }
    if (p === "/api/notes/relink" && req.method === "POST") {      // old notes saved with doc=0: point them at their added-book page
      if (!Number.isInteger(+b.doc) || +b.doc >= 0) return json({ error: "bad doc" }, 400);
      await db.prepare("UPDATE highlights SET doc=?, ref=? WHERE id=? AND email=? AND doc=0").bind(+b.doc, clip(b.ref, 200), +b.id, me.email).run();
      return json({ ok: true });
    }
    if (p === "/api/notes/update" && req.method === "POST") {
      await db.prepare("UPDATE highlights SET note=?, updated=datetime('now') WHERE id=? AND email=?").bind(clip(b.note, 5000) || null, +b.id, me.email).run();
      return json({ ok: true });
    }
    if (p === "/api/notes/delete" && req.method === "POST") {
      await db.prepare("DELETE FROM highlights WHERE id=? AND email=?").bind(+b.id, me.email).run();
      return json({ ok: true });
    }
    return json({ error: "not found" }, 404);
  }

  if (p.startsWith("/api/admin/")) {
    const me = await adminOf(req, env);
    if (!me) return json({ error: "not allowed" }, 401);
    if (p === "/api/admin/me") return json(me);
    if (p === "/api/admin/settings" && req.method === "GET") return json({ allowAnyEmail: await openLogin(db) });
    if (p === "/api/admin/settings" && req.method === "POST") {
      const b = await req.json().catch(() => ({}));
      if (typeof b.allowAnyEmail !== "boolean") return json({ error: "allowAnyEmail must be true or false" }, 400);
      await ensureSettings(db);
      await db.prepare("INSERT INTO site_settings (k, v, updated, by) VALUES ('open_login', ?, datetime('now'), ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated=excluded.updated, by=excluded.by").bind(b.allowAnyEmail ? "1" : "0", me.name).run();
      return json({ ok: true, allowAnyEmail: b.allowAnyEmail });
    }
    if (p === "/api/admin/password" && req.method === "POST") {      // change my own password
      const b = await req.json().catch(() => ({}));
      if (me.root) return json({ error: "The master password is set on Cloudflare (ADMIN_TOKEN); it cannot be changed here." }, 400);
      const a = await db.prepare("SELECT id, salt, hash FROM admins WHERE name=?").bind(me.name).first();
      if (!a || !same(await pwHash(String(b.current || ""), a.salt), a.hash)) return json({ error: "Your current password is not right." }, 400);
      if (String(b.password || "").length < 10) return json({ error: "The new password must have at least 10 characters." }, 400);
      const salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      await db.batch([db.prepare("UPDATE admins SET salt=?, hash=? WHERE id=?").bind(salt, await pwHash(b.password, salt), a.id),
        db.prepare("DELETE FROM sessions WHERE name=? AND root=0 AND token<>?").bind(me.name, (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, ""))]);
      return json({ ok: true });
    }
    if (p === "/api/admin/admins/reset" && req.method === "POST") {   // another admin forgot: set a new password for them
      const b = await req.json().catch(() => ({}));
      if (String(b.password || "").length < 10) return json({ error: "The new password must have at least 10 characters." }, 400);
      const a = await db.prepare("SELECT id, name FROM admins WHERE id=?").bind(+b.id).first();
      if (!a) return json({ error: "not found" }, 404);
      const salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      await db.batch([db.prepare("UPDATE admins SET salt=?, hash=? WHERE id=?").bind(salt, await pwHash(b.password, salt), a.id),
        db.prepare("DELETE FROM sessions WHERE name=? AND root=0").bind(a.name)]);
      return json({ ok: true });
    }
    if (p === "/api/admin/requests" && req.method === "GET") {
      const { results } = await db.prepare("SELECT id, email, name, remarks, created, status, decided_by, decided FROM access_requests ORDER BY (status='pending') DESC, id DESC LIMIT 300").all();
      return json({ requests: results });
    }
    if (p === "/api/admin/requests/decide" && req.method === "POST") {
      const b = await req.json().catch(() => ({}));
      const r = await db.prepare("SELECT id, email, name FROM access_requests WHERE id=?").bind(+b.id).first();
      if (!r) return json({ error: "not found" }, 404);
      const approve = b.action === "approve";
      const steps = [db.prepare("UPDATE access_requests SET status=?, decided_by=?, decided=datetime('now') WHERE id=?").bind(approve ? "approved" : "rejected", me.name, r.id)];
      if (approve) steps.push(db.prepare("INSERT OR IGNORE INTO users (email, name, added_by) VALUES (?,?,?)").bind(r.email, r.name, me.name));
      await db.batch(steps);
      if (approve) await sendApproval(env, r.email, r.name, new URL(req.url).origin).catch(() => {});
      return json({ ok: true });
    }
    if (p === "/api/admin/users" && req.method === "GET") {
      const { results } = await db.prepare(
        "SELECT u.email, u.name, u.added_by, u.created, u.last_login, (SELECT COUNT(*) FROM highlights h WHERE h.email=u.email) notes FROM users u ORDER BY u.created DESC").all();
      return json({ users: results });
    }
    if (p === "/api/admin/users" && req.method === "POST") {      // add one or many emails (comma / new line separated)
      const b = await req.json().catch(() => ({}));
      const emails = String(b.emails || "").toLowerCase().split(/[\s,;]+/).filter(e => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)).slice(0, 500);
      if (!emails.length) return json({ error: "No valid email found." }, 400);
      await db.batch(emails.map(e => db.prepare("INSERT OR IGNORE INTO users (email, name, added_by) VALUES (?,?,?)").bind(e, clip(b.name, 80) || null, me.name)));
      return json({ ok: true, added: emails.length });
    }
    if (p === "/api/admin/users/delete" && req.method === "POST") {
      const b = await req.json().catch(() => ({}));
      const e = clip(b.email, 120).toLowerCase();
      await db.batch([db.prepare("DELETE FROM users WHERE email=?").bind(e), db.prepare("DELETE FROM user_sessions WHERE email=?").bind(e)]);
      return json({ ok: true });
    }
    if (p === "/api/admin/admins" && req.method === "GET") {
      const { results } = await db.prepare("SELECT id, name, created, created_by FROM admins ORDER BY id").all();
      return json({ admins: results });
    }
    if (p === "/api/admin/admins" && req.method === "POST") {      // add another administrator
      const b = await req.json().catch(() => ({}));
      const name = clip(b.name, 60), password = typeof b.password === "string" ? b.password : "";
      if (!/^[\p{L}\p{N}._-]{3,40}$/u.test(name)) return json({ error: "Username: 3–40 letters, numbers, dot, dash or underscore (no spaces)." }, 400);
      if (password.length < 10) return json({ error: "Password must have at least 10 characters." }, 400);
      if (name.toLowerCase() === "admin") return json({ error: "That name is reserved." }, 400);
      const salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      try {
        await db.prepare("INSERT INTO admins (name, salt, hash, created_by) VALUES (?,?,?,?)").bind(name, salt, await pwHash(password, salt), me.name).run();
      } catch { return json({ error: "An administrator with this name already exists." }, 400); }
      return json({ ok: true });
    }
    if (p === "/api/admin/admins/delete" && req.method === "POST") {
      const b = await req.json().catch(() => ({}));
      const a = await db.prepare("SELECT name FROM admins WHERE id=?").bind(+b.id).first();
      if (!a) return json({ error: "not found" }, 404);
      if (a.name.toLowerCase() === String(me.name).toLowerCase()) return json({ error: "You cannot remove yourself." }, 400);
      await db.batch([db.prepare("DELETE FROM admins WHERE id=?").bind(+b.id), db.prepare("DELETE FROM sessions WHERE name=? AND root=0").bind(a.name)]);
      return json({ ok: true });
    }
    { const r = await adminRoutes({ p, req, url, db, json, clip }); if (r) return r; }
    { const r = await letterRoutes({ p, req, db, json, clip, admin: me }); if (r) return r; }
    if (p === "/api/admin/reviews") {
      const st = url.searchParams.get("status") === "approved" ? "approved" : "pending";
      const { results } = await db.prepare("SELECT id, created, rating, name, place, role, text, status FROM reviews WHERE status=? ORDER BY id DESC LIMIT 200").bind(st).all();
      return json({ reviews: results });
    }
    if (p === "/api/admin/review" && req.method === "POST") {
      const b = await req.json().catch(() => ({}));
      const id = Number(b.id);
      if (b.action === "approve") await db.prepare("UPDATE reviews SET status='approved' WHERE id=?").bind(id).run();
      else if (b.action === "delete") await db.prepare("DELETE FROM reviews WHERE id=?").bind(id).run();
      else return json({ error: "bad action" }, 400);
      return json({ ok: true });
    }
    if (p === "/api/admin/feedback") {
      const { results } = await db.prepare(
        `SELECT q, doc, SUM(vote) score, COUNT(*) n, GROUP_CONCAT(note, ' | ') notes
         FROM feedback GROUP BY q, doc ORDER BY score ASC, n DESC LIMIT 200`).all();
      return json({ feedback: results });
    }
  }
  return json({ error: "not found" }, 404);
}

// ---- members only: book/search data and PDFs need a login (cookie "vs" set at login)
const COOKIE = "vs";
const cookieOf = req => (req.headers.get("Cookie") || "").split(/;\s*/).map(c => c.split("=")).find(([k]) => k === COOKIE)?.[1] || "";
const okTokens = new Map();   // small per-isolate cache so every data file does not hit the database
async function loggedIn(req, env) {
  const t = cookieOf(req);
  if (!/^[0-9a-f]{64}$/.test(t)) return false;
  const c = okTokens.get(t);
  if (c && c > Date.now()) return true;
  const ok = await env.DB.prepare("SELECT 1 FROM user_sessions WHERE token=? AND expires > datetime('now') UNION SELECT 1 FROM sessions WHERE token=? AND expires > datetime('now')").bind(t, t).first();
  if (ok) { okTokens.set(t, Date.now() + 5 * 60e3); if (okTokens.size > 5000) okTokens.clear(); }
  return !!ok;
}
const withCookie = (res, token) => {
  const r = new Response(res.body, res);
  r.headers.append("Set-Cookie", token
    ? `${COOKIE}=${token}; Path=/; Max-Age=${90 * 86400}; HttpOnly; Secure; SameSite=Lax`
    : `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax`);
  return r;
};

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname.startsWith("/api/")) {
      try {
        const res = await api(req, env, url);
        // logins hand the browser a cookie, logouts remove it
        if (["/api/auth/password", "/api/auth/verify", "/api/login"].includes(url.pathname) && res.status === 200) {
          const body = await res.clone().json().catch(() => ({}));
          if (body.token) return withCookie(res, body.token);
        }
        if (["/api/auth/logout", "/api/logout"].includes(url.pathname)) return withCookie(res, null);
        if (url.pathname === "/api/auth/check") return json({ ok: await loggedIn(req, env) });
        return res;
      } catch (e) { return json({ error: "server error" }, 500); }
    }
    if ((url.pathname.startsWith("/data/") || url.pathname.startsWith("/pdf/")) && !(await loggedIn(req, env))) {
      return new Response(JSON.stringify({ error: "login required" }), { status: 401, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
    }
    return env.ASSETS.fetch(req);
  },
};
