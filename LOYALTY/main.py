import hashlib, hmac, html, os, secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import NaiveDatetime
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Field, Session, SQLModel, create_engine, select, func

STAMPS_NEEDED = 10
MIN_HOURS_BETWEEN_STAMPS = 4      # يمنع الختم المكرر بالغلط
REMIND_AFTER_DAYS = 18            # قبل ما ينتهي الجل غالباً

engine = create_engine("sqlite:///loyalty.db")
app = FastAPI()

_sf = Path(".secret")
if not _sf.exists():
    _sf.write_text(secrets.token_hex(32))
SECRET = os.getenv("SECRET_KEY", _sf.read_text()).encode()


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- النماذج ----------
class Salon(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    token: str = Field(default_factory=lambda: secrets.token_urlsafe(6), index=True)
    staff_pin: str


class Customer(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    salon_id: int = Field(foreign_key="salon.id", index=True)
    name: str
    phone: str = Field(index=True)
    card_token: str = Field(default_factory=lambda: secrets.token_urlsafe(8), index=True)
    stamps: int = 0
    free_rewards: int = 0
    last_visit: NaiveDatetime | None = None
    last_reminded: NaiveDatetime | None = None


class Visit(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    salon_id: int = Field(index=True)
    customer_id: int
    created_at: NaiveDatetime = Field(default_factory=now)


SQLModel.metadata.create_all(engine)


# ---------- أدوات ----------
def norm(phone: str) -> str:
    p = "".join(ch for ch in phone if ch.isdigit())
    if p.startswith("05"):
        p = "966" + p[1:]
    elif p.startswith("5") and len(p) == 9:
        p = "966" + p
    return p


def e(x) -> str:
    return html.escape(str(x))


def staff_cookie(salon: Salon) -> str:
    return hmac.new(SECRET, f"{salon.token}:{salon.staff_pin}".encode(), hashlib.sha256).hexdigest()


def get_salon(s: Session, token: str) -> Salon:
    salon = s.exec(select(Salon).where(Salon.token == token)).first()
    if not salon:
        raise HTTPException(404)
    return salon


def require_staff(req: Request, salon: Salon):
    got = req.cookies.get(f"st_{salon.token}", "")
    if not hmac.compare_digest(got, staff_cookie(salon)):
        raise HTTPException(403)


# ---------- التصميم ----------
CSS = """
:root{--plum:#3a1f3d;--plum2:#4d2a50;--pearl:#f7eff1;--rose:#e7a3b8;--gold:#c9a46b;--ink:#2a1a2c;--bg:#fbf6f4}
*{box-sizing:border-box}
body{margin:0;font-family:'Readex Pro',system-ui,sans-serif;background:var(--bg);color:var(--ink);
  min-height:100vh;padding:20px 16px 40px;display:flex;flex-direction:column;align-items:center}
main{width:100%;max-width:420px}
h1{font-size:1.4rem;font-weight:600;margin:8px 0 18px}
input,button{font:inherit}
input[type=text],input[type=tel],input[type=password],input[type=search]{
  width:100%;padding:14px;border:1.5px solid #e4d3d8;border-radius:12px;background:#fff;margin-bottom:12px}
input:focus,button:focus-visible{outline:3px solid var(--rose);outline-offset:1px}
.btn{display:block;width:100%;padding:14px;border:0;border-radius:12px;background:var(--plum);
  color:var(--pearl);font-weight:500;cursor:pointer}
.btn.small{display:inline-block;width:auto;padding:9px 16px;font-size:.9rem}
.btn.alt{background:var(--gold);color:var(--ink)}
.chk{display:flex;gap:10px;align-items:flex-start;font-size:.85rem;margin:4px 0 16px}
.msg{background:#fff;border-right:4px solid var(--rose);padding:12px 14px;border-radius:10px;margin-bottom:14px}

.card{background:linear-gradient(160deg,var(--plum2),var(--plum));color:var(--pearl);
  border-radius:24px;padding:26px 22px 22px;box-shadow:0 18px 40px -18px rgba(58,31,61,.7)}
.card .salon{font-size:.95rem;color:var(--rose)}
.card .who{font-size:1.5rem;font-weight:600;margin:2px 0 22px}
.pearls{display:grid;grid-template-columns:repeat(5,1fr);gap:12px}
.pearl{aspect-ratio:1;border-radius:50%;border:2px dashed rgba(247,239,241,.35);
  display:grid;place-items:center;font-size:.72rem;color:rgba(247,239,241,.6)}
.pearl.on{border:0;background:radial-gradient(circle at 32% 28%,#fff 0 12%,#f3dbe3 38%,#d9a7b9 100%);
  box-shadow:inset -3px -4px 8px rgba(120,60,90,.35),0 3px 8px rgba(0,0,0,.25)}
.pearl.gift{border-color:var(--gold);color:var(--gold);font-weight:500}
.foot{display:flex;justify-content:space-between;margin-top:22px;font-size:.9rem}
.reward{margin-top:16px;background:var(--gold);color:var(--ink);padding:12px 14px;border-radius:14px;font-weight:500}

.row{display:flex;align-items:center;justify-content:space-between;gap:10px;background:#fff;
  border-radius:14px;padding:12px 14px;margin-bottom:10px;border:1px solid #efe2e6}
.row b{display:block}.row small{color:#7a6a7d}
.acts{display:flex;gap:8px}.acts form{margin:0}
.stats{display:flex;gap:10px;margin-bottom:18px}
.stat{flex:1;background:var(--plum);color:var(--pearl);border-radius:14px;padding:12px 14px}
.stat b{font-size:1.5rem;display:block}
"""


def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html><html lang="ar" dir="rtl"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<link href="https://fonts.googleapis.com/css2?family=Readex+Pro:wght@300;400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body><main>{body}</main></body></html>""")


# ---------- صفحات الزبونة ----------
@app.get("/s/{token}")
def join_page(token: str):
    with Session(engine) as s:
        salon = get_salon(s, token)
        return page(salon.name, f"""
<h1>{e(salon.name)}</h1>
<p>سجلي مرة وحدة وخذي ختم مع كل زيارة. بعد {STAMPS_NEEDED} أختام، زيارتك مجانية.</p>
<form method="post" action="/join">
  <input type="hidden" name="token" value="{e(token)}">
  <input type="text" name="name" placeholder="اسمك" required autocomplete="name">
  <input type="tel" name="phone" placeholder="05xxxxxxxx" required inputmode="numeric" autocomplete="tel">
  <label class="chk"><input type="checkbox" name="consent" value="1" required>
    أوافق أستلم رسائل واتساب من الصالون (تذكير بالمواعيد والعروض).</label>
  <button class="btn">سجليني</button>
</form>""")


@app.post("/join")
def join(token: str = Form(), name: str = Form(), phone: str = Form(), consent: str = Form()):
    with Session(engine) as s:
        salon = get_salon(s, token)
        phone = norm(phone)
        if len(phone) < 11:
            raise HTTPException(400, "رقم الجوال غير صحيح")
        c = s.exec(select(Customer).where(Customer.salon_id == salon.id, Customer.phone == phone)).first()
        if not c:
            c = Customer(salon_id=salon.id, name=name.strip()[:60], phone=phone)
            s.add(c); s.commit(); s.refresh(c)
        return RedirectResponse(f"/card/{c.card_token}", 303)


@app.get("/card/{ct}")
def card(ct: str):
    with Session(engine) as s:
        c = s.exec(select(Customer).where(Customer.card_token == ct)).first()
        if not c:
            raise HTTPException(404)
        salon = s.get(Salon, c.salon_id)
        pearls = ""
        for i in range(STAMPS_NEEDED):
            if i < c.stamps:
                pearls += '<div class="pearl on"></div>'
            elif i == STAMPS_NEEDED - 1:
                pearls += '<div class="pearl gift">مجاني</div>'
            else:
                pearls += f'<div class="pearl">{i + 1}</div>'
        left = STAMPS_NEEDED - c.stamps
        reward = (f'<div class="reward">عندك {c.free_rewards} زيارة مجانية. أبلغي الموظفة عند الدفع.</div>'
                  if c.free_rewards else "")
        return page(salon.name, f"""
<div class="card">
  <div class="salon">{e(salon.name)}</div>
  <div class="who">{e(c.name)}</div>
  <div class="pearls">{pearls}</div>
  <div class="foot"><span>{c.stamps} من {STAMPS_NEEDED}</span><span>باقي {left}</span></div>
  {reward}
</div>""")


# ---------- لوحة الموظفة ----------
def back(token: str, msg: str = "", q: str = ""):
    from urllib.parse import quote
    return RedirectResponse(f"/staff/{token}?msg={quote(msg)}&q={quote(q)}", 303)


@app.get("/staff/{token}")
def staff_home(req: Request, token: str, q: str = "", msg: str = ""):
    with Session(engine) as s:
        salon = get_salon(s, token)
        try:
            require_staff(req, salon)
        except HTTPException:
            return page("دخول الموظفة", f"""
<h1>{e(salon.name)}</h1>
<form method="post" action="/staff/{e(token)}/login">
  <input type="password" name="pin" placeholder="الرمز السري" required inputmode="numeric">
  <button class="btn">دخول</button></form>""")

        today = now().replace(hour=0, minute=0, second=0, microsecond=0)
        total = s.exec(select(func.count()).select_from(Customer).where(Customer.salon_id == salon.id)).one()
        visits = s.exec(select(func.count()).select_from(Visit).where(
            Visit.salon_id == salon.id, Visit.created_at >= today)).one()

        stmt = select(Customer).where(Customer.salon_id == salon.id)
        qd = "".join(ch for ch in q if ch.isdigit())
        if qd:
            stmt = stmt.where(Customer.phone.endswith(qd))
        elif q.strip():
            stmt = stmt.where(Customer.name.contains(q.strip()))
        else:
            stmt = stmt.order_by(Customer.last_visit.desc())
        rows = ""
        for c in s.exec(stmt.limit(8)):
            redeem = (f'<form method="post" action="/staff/{e(token)}/redeem">'
                      f'<input type="hidden" name="cid" value="{c.id}"><input type="hidden" name="q" value="{e(q)}">'
                      f'<button class="btn small alt">استخدام مجانية ({c.free_rewards})</button></form>'
                      if c.free_rewards else "")
            rows += f"""<div class="row">
  <div><b>{e(c.name)}</b><small>••• {e(c.phone[-4:])} · {c.stamps}/{STAMPS_NEEDED}</small></div>
  <div class="acts">{redeem}
    <form method="post" action="/staff/{e(token)}/stamp">
      <input type="hidden" name="cid" value="{c.id}"><input type="hidden" name="q" value="{e(q)}">
      <button class="btn small">ختم</button></form></div></div>"""
        if not rows:
            rows = '<p>ما فيه زبونة بهالرقم. خليها تمسح الـQR وتسجل.</p>'
        flash = f'<div class="msg">{e(msg)}</div>' if msg else ""
        else:
        return page("لوحة الموظفة", f"""
<h1>{e(salon.name)}</h1>{flash}
<div class="stats"><div class="stat"><b>{visits}</b>زيارات اليوم</div>
<div class="stat"><b>{total}</b>زبونة مسجلة</div></div>
<form method="get"><input type="search" name="q" value="{e(q)}" placeholder="آخر 4 أرقام من الجوال أو الاسم"></form>
{rows}""")


@app.post("/staff/{token}/login")
def staff_login(token: str, pin: str = Form()):
    with Session(engine) as s:
        salon = get_salon(s, token)
        if not secrets.compare_digest(pin, salon.staff_pin):
            return back(token, "الرمز غير صحيح")
        r = RedirectResponse(f"/staff/{token}", 303)
        r.set_cookie(f"st_{token}", staff_cookie(salon), max_age=60 * 60 * 24 * 30,
                     httponly=True, samesite="lax")
        return r


@app.post("/staff/{token}/stamp")
def staff_stamp(req: Request, token: str, cid: int = Form(), q: str = Form("")):
    with Session(engine) as s:
        salon = get_salon(s, token); require_staff(req, salon)
        c = s.get(Customer, cid)
        if not c or c.salon_id != salon.id:
            raise HTTPException(404)
        if c.last_visit and now() - c.last_visit < timedelta(hours=MIN_HOURS_BETWEEN_STAMPS):
            return back(token, f"{c.name} أخذت ختم قبل قليل. ما يتكرر خلال {MIN_HOURS_BETWEEN_STAMPS} ساعات.", q)
        c.stamps += 1
        c.last_visit = now()
        msg = f"تم ختم {c.name} ({c.stamps}/{STAMPS_NEEDED})"
        if c.stamps >= STAMPS_NEEDED:
            c.stamps = 0
            c.free_rewards += 1
            msg = f"{c.name} أكملت {STAMPS_NEEDED} أختام وصارت لها زيارة مجانية 🎉"
        s.add(c); s.add(Visit(salon_id=salon.id, customer_id=c.id)); s.commit()
        return back(token, msg, q)


@app.post("/staff/{token}/redeem")
def staff_redeem(req: Request, token: str, cid: int = Form(), q: str = Form("")):
    with Session(engine) as s:
        salon = get_salon(s, token); require_staff(req, salon)
        c = s.get(Customer, cid)
        if not c or c.salon_id != salon.id or c.free_rewards < 1:
            raise HTTPException(400)
        c.free_rewards -= 1
        s.add(c); s.commit()
        return back(token, f"تم استخدام زيارة مجانية لـ{c.name}", q)


# ---------- تذكيرات واتساب (تشتغل فقط لو حطيتي المفاتيح) ----------
WA_TOKEN, WA_PHONE_ID = os.getenv("WA_TOKEN"), os.getenv("WA_PHONE_ID")


def send_whatsapp(phone: str, name: str, remaining: int):
    import httpx
    httpx.post(
        f"https://graph.facebook.com/v20.0/{WA_PHONE_ID}/messages",
        headers={"Authorization": f"Bearer {WA_TOKEN}"}, timeout=15,
        json={"messaging_product": "whatsapp", "to": phone, "type": "template",
              "template": {"name": "stamp_reminder", "language": {"code": "ar"},
                           "components": [{"type": "body", "parameters": [
                               {"type": "text", "text": name},
                               {"type": "text", "text": str(remaining)}]}]}})


def reminders_job():
    cutoff = now() - timedelta(days=REMIND_AFTER_DAYS)
    with Session(engine) as s:
        for c in s.exec(select(Customer).where(Customer.last_visit < cutoff)):
            if c.last_reminded and c.last_reminded > cutoff:
                continue
            try:
                send_whatsapp(c.phone, c.name, STAMPS_NEEDED - c.stamps)
                c.last_reminded = now(); s.add(c)
            except Exception as ex:
                print("reminder failed:", c.id, ex)
        s.commit()


if WA_TOKEN and WA_PHONE_ID:
    from apscheduler.schedulers.background import BackgroundScheduler
    sched = BackgroundScheduler()
    sched.add_job(reminders_job, "interval", hours=6)
    sched.start()
