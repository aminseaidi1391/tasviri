import os
import sqlite3
import secrets
from functools import wraps
from flask import Flask, request, redirect, url_for, session, flash, abort, render_template_string
from werkzeug.security import generate_password_hash, check_password_hash
from flask_socketio import SocketIO, join_room, emit
from jinja2 import DictLoader

# NOVA ROOM - single-file edition
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "nova_room.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
socketio = SocketIO(app, cors_allowed_origins=os.environ.get("CORS_ORIGINS", "*"))

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student'
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS rooms(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            active INTEGER NOT NULL DEFAULT 0
        )""")
        # Initial administrator account requested for NOVA ROOM.
        # The password is stored as a one-way hash, never as plain text in the database.
        admin_name = "Admin"
        admin_password = "Admin1391"
        found = conn.execute("SELECT id FROM users WHERE lower(username)=lower(?)", (admin_name,)).fetchone()
        if found:
            conn.execute("UPDATE users SET username=?, password=?, role='admin' WHERE id=?",
                         (admin_name, generate_password_hash(admin_password), found["id"]))
        else:
            conn.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                         (admin_name, generate_password_hash(admin_password), "admin"))

def logged_in(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

BASE = r"""
<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#080b18">
<title>{{ title or 'NOVA ROOM' }}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet">
<style>
:root{--bg:#080b18;--panel:rgba(19,27,49,.78);--line:rgba(255,255,255,.10);--muted:#9ba8c4;--white:#f4f7ff;--cyan:#68f0e4;--blue:#7b9cff;--violet:#a78bfa}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:radial-gradient(ellipse at 12% 8%,#18295b 0,transparent 32%),radial-gradient(ellipse at 90% 50%,#172044 0,transparent 30%),var(--bg);color:var(--white);font-family:Vazirmatn,Tahoma,sans-serif;min-height:100vh}
body:before{content:"";position:fixed;inset:0;pointer-events:none;opacity:.18;background-image:linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px);background-size:44px 44px;mask-image:linear-gradient(to bottom,black,transparent 90%)}
a{color:inherit;text-decoration:none}.wrap{width:min(1160px,92%);margin:auto;position:relative}
.nav{height:82px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);position:relative;z-index:3}
.logo{font-size:22px;font-weight:900;letter-spacing:1.5px}.logo span{color:var(--cyan);margin-right:7px}.navlinks{display:flex;align-items:center;gap:24px;color:#c0cbe0;font-size:13px}.navlinks a:hover{color:var(--cyan)}
.pill{border:1px solid #68f0e455;padding:9px 16px;border-radius:30px;color:var(--cyan)}
main{padding:32px 0 76px;min-height:calc(100vh - 145px)}
.hero{min-height:540px;display:flex;align-items:center;position:relative;overflow:hidden;border:1px solid var(--line);border-radius:34px;padding:70px 8%;background:linear-gradient(100deg,rgba(8,13,30,.97),rgba(10,17,37,.78)),url('https://images.unsplash.com/photo-1523240795612-9a054b0db644?auto=format&fit=crop&w=1800&q=85') center/cover;box-shadow:0 30px 100px #0005}
.hero-copy{max-width:650px;position:relative;z-index:1}.tag{display:inline-flex;align-items:center;gap:9px;color:var(--cyan);font-size:11px;letter-spacing:2.5px;font-weight:800}.dot{width:7px;height:7px;border-radius:50%;background:var(--cyan);box-shadow:0 0 18px var(--cyan)}
h1{font-size:clamp(42px,7vw,78px);line-height:1.24;margin:22px 0 16px;font-weight:900;letter-spacing:-2px}.gradient{background:linear-gradient(90deg,var(--cyan),#9bb8ff 55%,#c6a5ff);-webkit-background-clip:text;background-clip:text;color:transparent}
.lead{color:#aab7d0;line-height:2.2;font-size:15px;max-width:530px}.actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:30px}
.btn{border:0;display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:13px 23px;border-radius:13px;background:linear-gradient(110deg,var(--cyan),#8db7ff);color:#07101e;font:800 13px Vazirmatn;cursor:pointer;box-shadow:0 10px 30px #68f0e422;transition:.22s}
.btn:hover{transform:translateY(-3px);filter:brightness(1.08);box-shadow:0 15px 35px #68f0e433}.btn.secondary{background:#ffffff0b;color:var(--white);border:1px solid var(--line);box-shadow:none}.btn.danger{background:linear-gradient(110deg,#ff8d9b,#ffb28d)}.btn.sm{padding:9px 14px;font-size:12px}
.hero-glow{position:absolute;width:390px;height:390px;border-radius:50%;border:1px solid #68f0e422;left:4%;top:12%;box-shadow:0 0 0 45px #68f0e008,0 0 0 95px #68f0e005}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:15px;margin-top:18px}.stat,.feature,.panel,.room-card{background:var(--panel);border:1px solid var(--line);backdrop-filter:blur(18px);border-radius:22px}
.stat{padding:18px 22px}.stat strong{font-size:23px;color:var(--cyan);display:block}.stat span{font-size:12px;color:var(--muted)}
.features{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:60px}.feature{padding:24px;transition:.25s}.feature:hover,.room-card:hover{transform:translateY(-5px);border-color:#68f0e455}.feature-icon{width:43px;height:43px;border-radius:14px;display:grid;place-items:center;background:#68f0e418;color:var(--cyan);font-size:20px}.feature h3{margin:16px 0 6px}.feature p,.muted{color:var(--muted);font-size:13px;line-height:2}
.panel{padding:27px}.auth{width:min(460px,100%);margin:45px auto;padding:34px}.auth h1{font-size:31px;letter-spacing:0;margin:13px 0 22px}.field{display:grid;gap:8px;margin:14px 0}.field label{font-size:12px;color:#bdc8dd}.field input,.create-form input,.chat-form input{width:100%;background:#080f20;border:1px solid var(--line);border-radius:12px;padding:14px;color:white;font:14px Vazirmatn;outline:none}.field input:focus,.create-form input:focus,.chat-form input:focus{border-color:var(--cyan);box-shadow:0 0 0 3px #68f0e414}.auth .btn{width:100%;margin-top:12px}.flash{padding:12px 16px;border-radius:13px;background:#45371c;border:1px solid #a88a45;color:#ffe6a5;margin:0 0 18px;font-size:13px}
.page-head{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:22px 0 30px}.page-head h1{font-size:38px;letter-spacing:-1px;margin:8px 0}.page-head p{color:var(--muted);margin:0;font-size:13px}
.section-title{font-size:19px;margin:30px 0 16px}.create-form{display:flex;gap:10px}.create-form input{flex:1}.rooms{display:grid;grid-template-columns:repeat(auto-fill,minmax(245px,1fr));gap:15px}.room-card{padding:23px;transition:.25s}.room-card h3{margin:14px 0 4px}.room-code{color:var(--cyan);font-size:10px;letter-spacing:1.5px}.room-card p{color:var(--muted);font-size:12px}.room-head{display:flex;align-items:center;justify-content:space-between;gap:18px}
.class-layout{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:16px}.video-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}.video-grid video{width:100%;min-height:190px;object-fit:cover;background:#030713;border:1px solid var(--line);border-radius:15px}.controls{display:flex;gap:9px;flex-wrap:wrap;margin-top:15px}.chat{display:flex;flex-direction:column;min-height:380px}.messages{flex:1;min-height:250px;max-height:450px;overflow:auto}.message{padding:10px 5px;border-bottom:1px solid var(--line);font-size:12px;line-height:1.8}.message b{color:var(--cyan);margin-left:5px}.chat-form{display:flex;gap:7px;margin-top:12px}.chat-form input{min-width:0}.chat-form .btn{padding:8px 13px}
footer{border-top:1px solid var(--line);padding:25px 0;color:#7785a3;font-size:11px;text-align:center}
@media(max-width:760px){.nav{height:70px}.navlinks{gap:12px;font-size:11px}.hero{padding:55px 7%;min-height:470px}.hero-glow{left:-45%;top:35%}.stats,.features,.class-layout{grid-template-columns:1fr}.page-head,.room-head{align-items:flex-start;flex-direction:column}.create-form{flex-direction:column}.auth{margin:20px auto}.logo{font-size:18px}}
</style>
</head>
<body><div class="wrap">
<header class="nav"><a class="logo" href="{{ url_for('home') }}">NOVA<span>ROOM</span></a>
<nav class="navlinks">{% if session.get('user_id') %}<a href="{{url_for('dashboard')}}">داشبورد</a>{% if session.get('role')=='admin' %}<a href="{{url_for('admin_panel')}}">پنل مدیریت</a>{% endif %}<span>{{session.get('username')}}</span><a class="pill" href="{{url_for('logout')}}">خروج</a>{% else %}<a href="{{url_for('login')}}">ورود</a><a class="pill" href="{{url_for('register')}}">ساخت حساب</a>{% endif %}</nav></header>
{% with items=get_flashed_messages() %}{% if items %}<div style="padding-top:18px">{% for item in items %}<div class="flash">{{item}}</div>{% endfor %}</div>{% endif %}{% endwith %}
<main>{% block content %}{% endblock %}</main>
<footer>NOVA ROOM <span style="color:var(--cyan)">✦</span> فضای هوشمند یادگیری و ارتباط آنلاین</footer>
</div>{% block scripts %}{% endblock %}</body></html>
"""

HOME = r"""{% extends "base.html" %}{% block content %}
<section class="hero"><div class="hero-glow"></div><div class="hero-copy"><div class="tag"><i class="dot"></i> THE NEXT GENERATION CLASSROOM</div><h1>یادگیری فراتر از<br><span class="gradient">چهار دیوار.</span></h1><p class="lead">با NOVA ROOM با حساب کاربری خودت اتاق آنلاین بساز و لینک دعوت را با دیگران به اشتراک بگذار؛ جایی برای آموزش زنده، ارتباط تصویری و همکاری بدون مرز، با تجربه‌ای مدرن و روان.</p><div class="actions"><a class="btn" href="{{url_for('register')}}">🚀 شروع تجربه</a><a class="btn secondary" href="{{url_for('login')}}">ورود به حساب ←</a></div></div></section>
<div class="stats"><div class="stat"><strong>LIVE</strong><span>ارتباط ویدیویی زنده</span></div><div class="stat"><strong>24/7</strong><span>دسترسی به فضای یادگیری</span></div><div class="stat"><strong>∞</strong><span>امکان ساخت کلاس‌های مختلف</span></div></div>
<section class="features"><article class="feature"><div class="feature-icon">▣</div><h3>کلاس اختصاصی</h3><p>برای هر درس یا گروه آموزشی، اتاقی مجزا ایجاد کن.</p></article><article class="feature"><div class="feature-icon">◉</div><h3>ارتباط زنده</h3><p>با دوربین، میکروفون و اشتراک صفحه با کلاس در ارتباط باش.</p></article><article class="feature"><div class="feature-icon">✧</div><h3>گفتگوی هم‌زمان</h3><p>در محیط کلاس پیام بفرست و با اعضا تعامل داشته باش.</p></article></section>
{% endblock %}"""

AUTH = r"""{% extends "base.html" %}{% block content %}<section class="panel auth"><div class="tag"><i class="dot"></i> NOVA ROOM ACCOUNT</div><h1>{{'ساخت حساب جدید' if mode=='register' else 'خوش برگشتی!'}}</h1><p class="muted">{{'برای ورود به دنیای کلاس‌های آنلاین ثبت‌نام کن.' if mode=='register' else 'برای ادامه وارد حساب کاربری خودت شو.'}}</p><form method="post"><div class="field"><label>نام کاربری</label><input name="username" minlength="3" required autocomplete="username" placeholder="نام کاربری شما"></div><div class="field"><label>رمز عبور</label><input name="password" type="password" minlength="6" required autocomplete="{{'new-password' if mode=='register' else 'current-password'}}" placeholder="حداقل ۶ کاراکتر"></div><button class="btn" type="submit">{{'ایجاد حساب کاربری' if mode=='register' else 'ورود به NOVA ROOM'}}</button></form><p class="muted" style="margin-top:20px">{% if mode=='register' %}قبلاً حساب ساخته‌ای؟ <a style="color:var(--cyan)" href="{{url_for('login')}}">وارد شو</a>{% else %}حساب نداری؟ <a style="color:var(--cyan)" href="{{url_for('register')}}">ثبت‌نام کن</a>{% endif %}</p></section>{% endblock %}"""

DASH = r"""{% extends "base.html" %}{% block content %}
<section class="page-head"><div><div class="tag"><i class="dot"></i> YOUR LEARNING SPACE</div><h1>داشبورد شما</h1><p>کلاس‌ها و فضای آموزشی خودت را مدیریت کن.</p></div></section>
<section class="panel"><h3 style="margin-top:0">＋ ساخت اتاق جدید</h3><form class="create-form" method="post" action="{{url_for('create_room')}}"><input name="title" maxlength="80" required placeholder="مثلاً: کلاس ریاضی پیشرفته"><button class="btn">ایجاد اتاق و دریافت لینک</button></form><p class="muted" style="margin-bottom:0">بعد از ساخت، لینک اختصاصی اتاق را می‌توانی برای دیگران بفرستی.</p></section>
<h2 class="section-title">کلاس‌های موجود</h2><div class="rooms">{% for room in rooms %}<article class="room-card"><div class="room-code">NOVA CLASS · {{room.code}}</div><h3>{{room.title}}</h3><p>مدرس: {{room.owner}} · {{'در حال برگزاری' if room.active else 'آماده شروع'}}</p><a class="btn sm" href="{{url_for('classroom',code=room.code)}}">ورود به کلاس ←</a></article>{% else %}<div class="panel muted">هنوز کلاسی ساخته نشده است.</div>{% endfor %}</div>
{% endblock %}"""

ROOM = r"""{% extends "base.html" %}{% block content %}
<section class="page-head room-head"><div><div class="tag"><i class="dot"></i> LIVE CLASS · {{room.code}}</div><h1>{{room.title}}</h1><p>{{'کلاس در حال برگزاری است.' if room.active else 'کلاس هنوز شروع نشده است.'}}</p><button type="button" class="btn sm secondary" id="copyInvite">کپی لینک دعوت</button><span id="copyStatus" class="muted"></span></div>{% if session.get('role')=='admin' or session.get('user_id')==room.owner_id %}<form method="post" action="{{url_for('toggle_room',code=room.code)}}"><button class="btn {{'danger' if room.active else ''}}">{{'پایان کلاس' if room.active else 'شروع کلاس'}}</button></form>{% endif %}</section>
<div class="class-layout"><section class="panel"><div class="video-grid" id="videos"><video id="localVideo" autoplay muted playsinline></video></div><div class="controls"><button id="cameraBtn" class="btn sm">فعال‌سازی دوربین</button><button id="micBtn" class="btn sm secondary">میکروفون</button><button id="shareBtn" class="btn sm secondary">اشتراک صفحه</button></div><p id="mediaStatus" class="muted">برای شروع تماس، دسترسی دوربین و میکروفون را فعال کن. استفاده از HTTPS الزامی است.</p></section>
<aside class="panel chat"><h3 style="margin-top:0">گفتگوی کلاس</h3><div class="messages" id="messages"></div><form class="chat-form" id="chatForm"><input id="chatInput" placeholder="پیامت را بنویس..." autocomplete="off"><button class="btn sm">ارسال</button></form></aside></div>
{% endblock %}
{% block scripts %}<script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script><script>window.NOVA_CODE={{room.code|tojson}};</script>
<script>
(()=>{const inviteBtn=document.getElementById('copyInvite');if(inviteBtn){inviteBtn.addEventListener('click',async()=>{const status=document.getElementById('copyStatus');try{await navigator.clipboard.writeText(location.href);status.textContent='لینک اتاق کپی شد؛ برای دوستانت بفرست.'}catch(e){status.textContent='لینک اتاق: '+location.href}})}const code=window.NOVA_CODE,socket=io(),local=document.getElementById('localVideo'),status=document.getElementById('mediaStatus'),messages=document.getElementById('messages');let stream=null,peers=new Map(),screen=null;const cfg={iceServers:[{urls:'stun:stun.l.google.com:19302'}]};
function msg(user,text){let d=document.createElement('div');d.className='message';let b=document.createElement('b');b.textContent=user+':';let s=document.createElement('span');s.textContent=text;d.append(b,s);messages.append(d);messages.scrollTop=messages.scrollHeight}
async function startMedia(){stream=await navigator.mediaDevices.getUserMedia({video:true,audio:true});local.srcObject=stream;status.textContent='دوربین و میکروفون فعال هستند.'}
async function peer(id,offer){let pc=new RTCPeerConnection(cfg);peers.set(id,pc);if(stream)stream.getTracks().forEach(t=>pc.addTrack(t,stream));pc.onicecandidate=e=>{if(e.candidate)socket.emit('signal',{room:code,target:id,signal:{candidate:e.candidate}})};pc.ontrack=e=>{let v=document.getElementById('peer-'+id);if(!v){v=document.createElement('video');v.id='peer-'+id;v.autoplay=true;v.playsInline=true;document.getElementById('videos').append(v)}v.srcObject=e.streams[0]};pc.onconnectionstatechange=()=>{if(['failed','closed','disconnected'].includes(pc.connectionState)){pc.close();peers.delete(id);document.getElementById('peer-'+id)?.remove()}};if(offer){let d=await pc.createOffer();await pc.setLocalDescription(d);socket.emit('signal',{room:code,target:id,signal:{description:pc.localDescription}})}return pc}
socket.emit('join',{room:code});socket.on('peer-joined',d=>peer(d.sid,true));socket.on('signal',async d=>{let pc=peers.get(d.from)||await peer(d.from,false);try{if(d.signal.description){await pc.setRemoteDescription(d.signal.description);if(d.signal.description.type==='offer'){let a=await pc.createAnswer();await pc.setLocalDescription(a);socket.emit('signal',{room:code,target:d.from,signal:{description:pc.localDescription}})}}else if(d.signal.candidate)await pc.addIceCandidate(d.signal.candidate)}catch(e){console.warn(e)}});socket.on('peer-left',d=>{peers.get(d.sid)?.close();peers.delete(d.sid);document.getElementById('peer-'+d.sid)?.remove()});socket.on('chat',d=>msg(d.username,d.message));
document.getElementById('chatForm').addEventListener('submit',e=>{e.preventDefault();let i=document.getElementById('chatInput'),v=i.value.trim();if(v){socket.emit('chat',{room:code,message:v});i.value=''}});
document.getElementById('cameraBtn').onclick=async()=>{try{if(!stream)await startMedia();else stream.getVideoTracks().forEach(t=>t.enabled=!t.enabled)}catch(e){status.textContent='دسترسی دوربین ممکن نشد؛ مجوز مرورگر و HTTPS را بررسی کن.'}};
document.getElementById('micBtn').onclick=async()=>{try{if(!stream)await startMedia();else stream.getAudioTracks().forEach(t=>t.enabled=!t.enabled)}catch(e){status.textContent='دسترسی میکروفون ممکن نشد.'}};
document.getElementById('shareBtn').onclick=async()=>{try{screen=await navigator.mediaDevices.getDisplayMedia({video:true});let track=screen.getVideoTracks()[0];for(let pc of peers.values()){let sender=pc.getSenders().find(s=>s.track?.kind==='video');if(sender)await sender.replaceTrack(track)}local.srcObject=screen;track.onended=async()=>{if(stream){local.srcObject=stream;for(let pc of peers.values()){let sender=pc.getSenders().find(s=>s.track?.kind==='video');let cam=stream.getVideoTracks()[0];if(sender&&cam)await sender.replaceTrack(cam)}}}}catch(e){status.textContent='اشتراک‌گذاری صفحه لغو شد.'}};
})();
</script>{% endblock %}"""

ADMIN = r"""{% extends "base.html" %}{% block content %}
<section class="page-head"><div><div class="tag"><i class="dot"></i> NOVA ROOM CONTROL CENTER</div><h1>پنل مدیریت</h1><p>مدیریت کاربران و اتاق‌های ساخته‌شده</p></div><a class="btn secondary" href="{{url_for('dashboard')}}">بازگشت به داشبورد</a></section>
<div class="stats"><div class="stat"><strong>{{users|length}}</strong><span>کل کاربران</span></div><div class="stat"><strong>{{rooms|length}}</strong><span>کل اتاق‌ها</span></div><div class="stat"><strong>{{active_rooms}}</strong><span>اتاق‌های فعال</span></div></div>
<h2 class="section-title">کاربران ثبت‌نام‌شده</h2><section class="panel" style="overflow:auto"><table style="width:100%;border-collapse:collapse;min-width:480px"><thead><tr><th style="text-align:right;padding:12px">شناسه</th><th style="text-align:right;padding:12px">نام کاربری</th><th style="text-align:right;padding:12px">نقش</th><th style="text-align:right;padding:12px">عملیات</th></tr></thead><tbody>{% for u in users %}<tr style="border-top:1px solid var(--line)"><td style="padding:12px">{{u.id}}</td><td style="padding:12px">{{u.username}}</td><td style="padding:12px">{{'مدیر' if u.role=='admin' else 'کاربر'}}</td><td style="padding:12px">{% if u.role!='admin' %}<form method="post" action="{{url_for('delete_user',user_id=u.id)}}" onsubmit="return confirm('این حساب و اتاق‌هایش حذف شوند؟')"><button class="btn sm danger">حذف کاربر</button></form>{% else %}—{% endif %}</td></tr>{% else %}<tr><td colspan="4" class="muted">هنوز کاربری وجود ندارد.</td></tr>{% endfor %}</tbody></table></section>
<h2 class="section-title">همه اتاق‌ها</h2><div class="rooms">{% for r in rooms %}<article class="room-card"><div class="room-code">ROOM · {{r.code}}</div><h3>{{r.title}}</h3><p>سازنده: {{r.owner}} · {{'فعال' if r.active else 'غیرفعال'}}</p><div class="actions"><a class="btn sm" href="{{url_for('classroom',code=r.code)}}">مشاهده اتاق</a><form method="post" action="{{url_for('admin_delete_room',code=r.code)}}" onsubmit="return confirm('این اتاق حذف شود؟')"><button class="btn sm danger">حذف</button></form></div></article>{% else %}<div class="panel muted">هنوز اتاقی ساخته نشده است.</div>{% endfor %}</div>
{% endblock %}"""

ERROR = r"""{% extends "base.html" %}{% block content %}<section class="panel auth"><div class="tag">NOVA ROOM</div><h1>دسترسی ممکن نیست</h1><p class="muted">{{message}}</p><a class="btn" href="{{url_for('home')}}">بازگشت به خانه</a></section>{% endblock %}"""

app.jinja_loader = DictLoader({"base.html": BASE})

@app.route("/")
def home():
    return render_template_string(HOME, title="NOVA ROOM | کلاس آنلاین")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if username.lower() == "admin":
            flash("این نام کاربری رزرو شده است.")
        elif len(username) < 3 or len(password) < 6:
            flash("نام کاربری حداقل ۳ و رمز عبور حداقل ۶ کاراکتر باشد.")
        else:
            try:
                with get_db() as conn:
                    conn.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                                 (username, generate_password_hash(password), "student"))
                flash("حساب ساخته شد. حالا وارد شوید.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("این نام کاربری قبلاً استفاده شده است.")
    return render_template_string(AUTH, mode="register", title="ثبت‌نام | NOVA ROOM")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session.update(user_id=user["id"], username=user["username"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("نام کاربری یا رمز عبور اشتباه است.")
    return render_template_string(AUTH, mode="login", title="ورود | NOVA ROOM")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/dashboard")
@logged_in
def dashboard():
    with get_db() as conn:
        rooms = conn.execute("SELECT rooms.*,users.username owner FROM rooms JOIN users ON users.id=rooms.owner_id ORDER BY rooms.id DESC").fetchall()
    return render_template_string(DASH, rooms=rooms, title="داشبورد | NOVA ROOM")

@app.route("/rooms/create", methods=["POST"])
@logged_in
def create_room():
    title = request.form.get("title", "").strip()[:80]
    if not title:
        flash("عنوان کلاس را وارد کن.")
        return redirect(url_for("dashboard"))
    code = secrets.token_urlsafe(6)
    with get_db() as conn:
        conn.execute("INSERT INTO rooms(code,title,owner_id) VALUES(?,?,?)", (code, title, session["user_id"]))
    return redirect(url_for("classroom", code=code))

@app.route("/rooms/<code>")
@logged_in
def classroom(code):
    with get_db() as conn:
        room = conn.execute("SELECT * FROM rooms WHERE code=?", (code,)).fetchone()
    if not room:
        abort(404)
    return render_template_string(ROOM, room=room, title=room["title"] + " | NOVA ROOM")

@app.route("/rooms/<code>/toggle", methods=["POST"])
@logged_in
def toggle_room(code):
    with get_db() as conn:
        room = conn.execute("SELECT * FROM rooms WHERE code=?", (code,)).fetchone()
        if not room:
            abort(404)
        if session.get("role") != "admin" and room["owner_id"] != session["user_id"]:
            abort(403)
        conn.execute("UPDATE rooms SET active=? WHERE code=?", (0 if room["active"] else 1, code))
    return redirect(url_for("classroom", code=code))


@app.route("/admin")
@logged_in
def admin_panel():
    if session.get("role") != "admin":
        abort(403)
    with get_db() as conn:
        users = conn.execute("SELECT id,username,role FROM users ORDER BY id DESC").fetchall()
        rooms = conn.execute("SELECT rooms.*,users.username owner FROM rooms JOIN users ON users.id=rooms.owner_id ORDER BY rooms.id DESC").fetchall()
        active_rooms = conn.execute("SELECT COUNT(*) FROM rooms WHERE active=1").fetchone()[0]
    return render_template_string(ADMIN, users=users, rooms=rooms, active_rooms=active_rooms, title="پنل مدیریت | NOVA ROOM")

@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@logged_in
def delete_user(user_id):
    if session.get("role") != "admin":
        abort(403)
    if user_id == session.get("user_id"):
        flash("امکان حذف حساب مدیر واردشده وجود ندارد.")
        return redirect(url_for("admin_panel"))
    with get_db() as conn:
        conn.execute("DELETE FROM rooms WHERE owner_id=?", (user_id,))
        conn.execute("DELETE FROM users WHERE id=? AND role!='admin'", (user_id,))
    flash("حساب کاربر حذف شد.")
    return redirect(url_for("admin_panel"))

@app.route("/admin/rooms/<code>/delete", methods=["POST"])
@logged_in
def admin_delete_room(code):
    if session.get("role") != "admin":
        abort(403)
    with get_db() as conn:
        conn.execute("DELETE FROM rooms WHERE code=?", (code,))
    flash("اتاق حذف شد.")
    return redirect(url_for("admin_panel"))

@app.errorhandler(403)
def forbidden(_):
    return render_template_string(ERROR, message="برای انجام این کار مجوز نداری.", title="عدم دسترسی"), 403

@app.errorhandler(404)
def not_found(_):
    return render_template_string(ERROR, message="صفحه یا کلاس موردنظر پیدا نشد.", title="پیدا نشد"), 404

@socketio.on("join")
def socket_join(data):
    if not session.get("user_id"):
        return
    code = str(data.get("room", ""))
    with get_db() as conn:
        room = conn.execute("SELECT id FROM rooms WHERE code=?", (code,)).fetchone()
    if not room:
        return
    join_room(code)
    emit("peer-joined", {"sid": request.sid}, to=code, include_self=False)

@socketio.on("signal")
def socket_signal(data):
    if not session.get("user_id"):
        return
    target = data.get("target")
    if target:
        emit("signal", {"from": request.sid, "signal": data.get("signal")}, to=target)

@socketio.on("chat")
def socket_chat(data):
    if not session.get("user_id"):
        return
    code = str(data.get("room", ""))
    message = str(data.get("message", "")).strip()[:1000]
    if message:
        with get_db() as conn:
            room = conn.execute("SELECT id FROM rooms WHERE code=?", (code,)).fetchone()
        if room:
            emit("chat", {"username": session.get("username", "کاربر"), "message": message}, to=code)

init_db()

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
