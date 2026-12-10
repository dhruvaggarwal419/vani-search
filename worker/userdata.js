// Bookmarks and History of signed-in users (v1). Anonymous visitors, and v2, keep both on their own device.
// A location: h = the link that reopens it (#d=123), t = title, b = book, s = chapter / page line.
let ready = null;
const ensure = db => (ready ||= db.batch([
  db.prepare(`CREATE TABLE IF NOT EXISTS user_bookmarks (email TEXT NOT NULL, h TEXT NOT NULL, t TEXT, b TEXT, s TEXT, ts INTEGER NOT NULL, PRIMARY KEY (email, h))`),
  db.prepare(`CREATE TABLE IF NOT EXISTS user_history (email TEXT NOT NULL, h TEXT NOT NULL, t TEXT, b TEXT, s TEXT, ts INTEGER NOT NULL, PRIMARY KEY (email, h))`),
]).catch(e => { ready = null; throw e; }));
const HASH = /^#(d|x)=\d{1,9}(&[a-z]+=[\w.\-]{1,40})*$/;
const MAX_BOOKMARKS = 2000, MAX_HISTORY = 25;

export async function userDataRoutes({ p, req, db, json, clip, me }) {
  await ensure(db);
  if (req.method === "GET" && (p === "/api/bookmarks" || p === "/api/history")) {
    const tb = p === "/api/history" ? "user_history" : "user_bookmarks";
    const { results } = await db.prepare(`SELECT h, t, b, s, ts FROM ${tb} WHERE email=? ORDER BY ts DESC LIMIT ${p === "/api/history" ? MAX_HISTORY : MAX_BOOKMARKS}`).bind(me.email).all();
    return json({ items: results });
  }
  const b = req.method === "POST" ? await req.json().catch(() => ({})) : {};
  const h = String(b.h || "").slice(0, 80);
  if (p === "/api/bookmarks" && req.method === "POST") {
    if (!HASH.test(h)) return json({ error: "bad location" }, 400);
    const n = (await db.prepare("SELECT COUNT(*) n FROM user_bookmarks WHERE email=?").bind(me.email).first()).n;
    if (n >= MAX_BOOKMARKS) return json({ error: "Limit reached (2,000 bookmarks)." }, 400);
    await db.prepare("INSERT OR IGNORE INTO user_bookmarks (email, h, t, b, s, ts) VALUES (?,?,?,?,?,?)").bind(me.email, h, clip(b.t, 200), clip(b.b, 200), clip(b.s, 300), Number(b.ts) || Date.now()).run();
    return json({ ok: true });
  }
  if (p === "/api/bookmarks/delete" && req.method === "POST") {
    await db.prepare("DELETE FROM user_bookmarks WHERE email=? AND h=?").bind(me.email, h).run();
    return json({ ok: true });
  }
  if (p === "/api/history" && req.method === "POST") {
    if (!HASH.test(h)) return json({ error: "bad location" }, 400);
    // the same place again only moves to the top; only the 25 newest places are kept
    await db.batch([
      db.prepare("INSERT INTO user_history (email, h, t, b, s, ts) VALUES (?,?,?,?,?,?) ON CONFLICT(email, h) DO UPDATE SET t=excluded.t, b=excluded.b, s=excluded.s, ts=excluded.ts").bind(me.email, h, clip(b.t, 200), clip(b.b, 200), clip(b.s, 300), Date.now()),
      db.prepare(`DELETE FROM user_history WHERE email=? AND h NOT IN (SELECT h FROM user_history WHERE email=? ORDER BY ts DESC LIMIT ${MAX_HISTORY})`).bind(me.email, me.email),
    ]);
    return json({ ok: true });
  }
  if (p === "/api/history/clear" && req.method === "POST") {
    await db.prepare("DELETE FROM user_history WHERE email=?").bind(me.email).run();
    return json({ ok: true });
  }
  return null;
}
