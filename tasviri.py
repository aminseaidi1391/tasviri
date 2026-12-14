import os, sqlite3, secrets, string
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from flask_socketio import SocketIO, join_room, leave_room, emit
from werkzeug.security import generate_password_hash, check_password_hash

BASE=os.path.dirname(os.path.abspath(__file__))
DB=os.environ.get("DATABASE_PATH",os.path.join(BASE,"nova.db"))
app=Flask(__name__)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_urlsafe(48),
 SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Lax",
 SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE","0")=="1")
socketio=SocketIO(app,async_mode="threading",cors_allowed_origins="*")

def conn():
 c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;return c
def init():
 with conn() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE,password TEXT,display TEXT,role TEXT,created TEXT);
  CREATE TABLE IF NOT EXISTS rooms(id INTEGER PRIMARY KEY,code TEXT UNIQUE,title TEXT,description TEXT,owner INTEGER,status TEXT,created TEXT);""")
  u=os.getenv("BOOTSTRAP_ADMIN_USER");p=os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
  if u and p and not c.execute("SELECT id FROM users WHERE username=?",(u,)).fetchone():
   c.execute("INSERT INTO users(username,password,display,role,created) VALUES(?,?,?,?,?)",(u,generate_password_hash(p),"مدیر سامانه","admin",datetime.now(timezone.utc).isoformat()))
init()
def me():
 if not session.get("uid"):return None
 with conn() as c:
  r=c.execute("SELECT id,username,display,role FROM users WHERE id=?",(session["uid"],)).fetchone()
  return dict(r) if r else None
def required(fn):
 @wraps(fn)
 def w(*a,**k):
  if not me():return redirect(url_for("login",next=request.path))
  return fn(*a,**k)
 return w
def allowed(*roles):
 def deco(fn):
  @wraps(fn)
  def w(*a,**k):
   u=me()
   if not u:return redirect(url_for("login"))
   if u["role"] not in roles:abort(403)
   return fn(*a,**k)
  return w
 return deco
def getroom(code):
 with conn() as c:
  r=c.execute("SELECT r.*,u.display AS owner_name FROM rooms r JOIN users u ON u.id=r.owner WHERE code=?",(code,)).fetchone()
  return dict(r) if r else None
def manager(u,r):return u and (u["role"]=="admin" or (u["role"]=="teacher" and u["id"]==r["owner"]))
@app.context_processor
def context():return {"me":me()}
@app.get("/")
def home():
 with conn() as c:rooms=c.execute("SELECT r.*,u.display AS owner_name FROM rooms r JOIN users u ON u.id=r.owner ORDER BY r.id DESC LIMIT 8").fetchall()
 return render_template("home.html",rooms=rooms)
@app.route("/register",methods=["GET","POST"])
def register():
 if request.method=="POST":
  un=request.form.get("username","").strip().lower();pw=request.form.get("password","");dn=request.form.get("display","").strip()
  if len(un)<3 or len(pw)<8 or not dn:flash("نام نمایشی، نام کاربری ۳ حرفی و رمز حداقل ۸ کاراکتر لازم است.","error")
  else:
   try:
    with conn() as c:c.execute("INSERT INTO users(username,password,display,role,created) VALUES(?,?,?,?,?)",(un,generate_password_hash(pw),dn,"student",datetime.now(timezone.utc).isoformat()))
    flash("حساب ساخته شد؛ وارد شوید.","success");return redirect(url_for("login"))
   except sqlite3.IntegrityError:flash("این نام کاربری قبلاً استفاده شده است.","error")
 return render_template("auth.html",mode="register")
@app.route("/login",methods=["GET","POST"])
def login():
 if request.method=="POST":
  with conn() as c:r=c.execute("SELECT * FROM users WHERE username=?",(request.form.get("username","").strip().lower(),)).fetchone()
  if r and check_password_hash(r["password"],request.form.get("password","")):
   session.clear();session["uid"]=r["id"];return redirect(request.args.get("next") or url_for("dashboard"))
  flash("نام کاربری یا رمز اشتباه است.","error")
 return render_template("auth.html",mode="login")
@app.get("/logout")
def logout():session.clear();return redirect("/")
@app.get("/dashboard")
@required
def dashboard():
 u=me()
 with conn() as c:
  if u["role"]=="admin":rooms=c.execute("SELECT r.*,u.display AS owner_name FROM rooms r JOIN users u ON u.id=r.owner ORDER BY r.id DESC").fetchall()
  elif u["role"]=="teacher":rooms=c.execute("SELECT r.*,u.display AS owner_name FROM rooms r JOIN users u ON u.id=r.owner WHERE owner=? ORDER BY r.id DESC",(u["id"],)).fetchall()
  else:rooms=c.execute("SELECT r.*,u.display AS owner_name FROM rooms r JOIN users u ON u.id=r.owner WHERE status='live'").fetchall()
 return render_template("dashboard.html",rooms=rooms)
@app.post("/rooms/create")
@allowed("admin","teacher")
def create():
 title=request.form.get("title","").strip()
 if not title:flash("عنوان کلاس را وارد کنید.","error");return redirect("/dashboard")
 code="".join(secrets.choice(string.ascii_uppercase+string.digits) for _ in range(7))
 with conn() as c:c.execute("INSERT INTO rooms(code,title,description,owner,status,created) VALUES(?,?,?,?,?,?)",(code,title,request.form.get("description",""),me()["id"],"scheduled",datetime.now(timezone.utc).isoformat()))
 return redirect("/dashboard")
@app.post("/rooms/<code>/status")
@required
def status(code):
 r=getroom(code);u=me()
 if not r:abort(404)
 if not manager(u,r):abort(403)
 s=request.form.get("status")
 if s not in ("live","ended","scheduled"):abort(400)
 with conn() as c:c.execute("UPDATE rooms SET status=? WHERE code=?",(s,code))
 socketio.emit("room-status",{"status":s},to=code);return redirect("/dashboard")
@app.get("/room/<code>")
@required
def room(code):
 r=getroom(code);u=me()
 if not r:abort(404)
 if r["status"]!="live" and not manager(u,r):flash("این اتاق اکنون فعال نیست.","error");return redirect("/dashboard")
 ice=__import__("json").loads(os.getenv("ICE_SERVERS_JSON",'[{"urls":"stun:stun.l.google.com:19302"}]'))
 return render_template("room.html",room=r,ice=ice)
@socketio.on("join-room")
def join(data):
 u=me();code=(data or {}).get("code","");r=getroom(code)
 if not u or not r or (r["status"]!="live" and not manager(u,r)):emit("room-error",{"message":"اجازه ورود به این اتاق وجود ندارد."});return
 join_room(code);socketio.server.save_session(request.sid,{"code":code,"user":u})
 emit("participant-joined",{"sid":request.sid,"name":u["display"]},to=code,include_self=False)
 emit("room-joined",{"name":u["display"]})
@socketio.on("signal")
def signal(d):
 s=socketio.server.get_session(request.sid) or {}
 if s.get("code") and d.get("kind") in ("offer","answer","ice") and d.get("target"):
  emit("signal",{"sender":request.sid,"kind":d["kind"],"payload":d.get("payload")},to=d["target"])
@socketio.on("chat-message")
def chat(d):
 s=socketio.server.get_session(request.sid) or {};u=s.get("user")
 if s.get("code") and u:
  m=(d.get("message") or "").strip()[:1000]
  if m:emit("chat-message",{"name":u["display"],"message":m},to=s["code"])
@socketio.on("leave-room")
def leave():
 s=socketio.server.get_session(request.sid) or {};code=s.get("code")
 if code:leave_room(code);emit("participant-left",{"sid":request.sid},to=code)
@socketio.on("disconnect")
def disconnect():
 s=socketio.server.get_session(request.sid) or {}
 if s.get("code"):emit("participant-left",{"sid":request.sid},to=s["code"])
@app.errorhandler(403)
def forbidden(e):return render_template("error.html",code=403,message="دسترسی مجاز نیست."),403
@app.errorhandler(404)
def missing(e):return render_template("error.html",code=404,message="صفحه پیدا نشد."),404
if __name__=="__main__":socketio.run(app,host="0.0.0.0",port=int(os.getenv("PORT",5000)),debug=False)
