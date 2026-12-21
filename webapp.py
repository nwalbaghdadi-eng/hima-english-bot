"""Hima's plan: Telegram bot webhook + mobile-first Arabic web app.

One system of record: everything lives in the same Upstash state the bot uses,
so a tick in the app shows up in the bot and the other way round.
Outbound lessons stay OFF: the bot answers only what he asks.
"""
import os, sys, json, datetime
from flask import Flask, request, abort, Response, jsonify
import bot as core
from store import load, save

BASE = os.path.dirname(os.path.abspath(__file__))
SECRET = os.environ.get('WEBHOOK_SECRET', '')
TZ = datetime.timezone(datetime.timedelta(hours=2))

app = Flask(__name__)

_orig_send_daily = core.send_daily

def _guarded_send_daily(s, dry=False, force=False):
    if not force:
        return None
    return _orig_send_daily(s, dry, force=True)

core.send_daily = _guarded_send_daily
core.OUTBOUND = False

TRACKS = [
    ('skill', 'مهارة بتجيب فلوس', ['اختار الحرفة', 'أول نموذج', 'أول كلام', 'أول فلوس', 'تتكّرر']),
    ('money', 'فلوس ونظام', ['اعرف دخلك', 'فلوسك فين', 'فلوس البيبي', 'السدادة', 'قرار على ورق']),
    ('father', 'أبوة ومسؤولية', ['خط البيبي', 'الشهر الجاي', 'الولادة', 'أول ست شهور', 'السنة الأولى كاملة']),
    ('project', 'المشروع (البقرة)', ['التكلفة الحقيقية', 'الأرقام على الورق', 'السجل', 'السوق', 'قرار التوسّع']),
]
TRACK_MAX = 1100
POINTS = {'ward': 10, 'english3': 30, 'english_task': 20, 'track_session': 40, 'track_level': 100, 'father_month': 40}

def today():
    return datetime.datetime.now(TZ).date().isoformat()

def month_key():
    n = datetime.datetime.now(TZ)
    return str(n.year) + '-' + str(n.month).zfill(2)

def ensure(s):
    s.setdefault('ward', {'points': 0, 'streak': 0, 'best': 0, 'last_date': None})
    tr = s.setdefault('tracks', {})
    for k, _, _ in TRACKS:
        tr.setdefault(k, {'level': 1, 'points': 0})
    s.setdefault('english3_date', None)
    s.setdefault('english_task_date', None)
    s.setdefault('sessions', {})
    s.setdefault('father_month_key', None)
    s.setdefault('points', 0)
    return s

def summary(s):
    ward = s['ward']
    tr = s['tracks']
    tracks_pts = sum(tr[k]['points'] for k, _, _ in TRACKS)
    eng_pts = max(0, s['points'] - ward['points'] - tracks_pts)
    lv = core.CONTENT[s['level']]
    short = [l['id'] for l in core.CONTENT]
    t = today()
    tracks = []
    for k, name, levels in TRACKS:
        st = tr[k]
        lvl = max(1, min(5, st['level']))
        tracks.append({'key': k, 'name': name, 'level': lvl, 'levelName': levels[lvl - 1],
                       'points': st['points'], 'max': TRACK_MAX,
                       'done_today': s['sessions'].get(k) == t})
    if ward['last_date'] != t:
        nxt = 'ورد النهاردة، صفحة واحدة'
    elif s['english3_date'] != t:
        nxt = 'تلات مسائل إنجليزي من ' + short[s['level']]
    else:
        pend = [x['name'] for x in tracks if not x['done_today']]
        nxt = ('جلسة ' + pend[0]) if pend else 'خلصت كل حاجة النهاردة'
    return {
        'total': s['points'], 'streak': s['streak'], 'best_streak': s.get('best_streak', 0),
        'english': {'index': s['level'], 'name': short[s['level']], 'goal': lv['goal'],
                    'points': eng_pts, 'levels': short, 'level_day': s.get('level_day', 0),
                    'three_done': s['english3_date'] == t},
        'ward': {'points': ward['points'], 'streak': ward['streak'], 'best': ward['best'],
                 'done_today': ward['last_date'] == t},
        'tracks': tracks, 'next': nxt, 'today': t,
    }

def add_points(s, amount):
    s['points'] = s.get('points', 0) + amount

def do_action(s, kind, track=None):
    t = today()
    if kind == 'ward':
        w = s['ward']
        if w['last_date'] == t:
            return None, 'الورد متسجل النهاردة خلاص'
        last = w['last_date']
        if last is None:
            w['streak'] = 1
        else:
            gap = (datetime.date.fromisoformat(t) - datetime.date.fromisoformat(last)).days
            w['streak'] = w['streak'] + 1 if gap == 1 else (max(w['streak'], 1) if gap == 2 else 1)
        w['best'] = max(w['best'], w['streak'])
        w['prev_last_date'] = last
        w['prev_streak'] = w['streak'] - 1 if w['streak'] > 1 else 0
        w['last_date'] = t
        w['points'] += POINTS['ward']
        add_points(s, POINTS['ward'])
        return POINTS['ward'], None
    if kind == 'ward_undo':
        w = s['ward']
        if w['last_date'] != t:
            return None, 'مفيش ورد متسجل النهاردة'
        w['last_date'] = w.get('prev_last_date')
        w['streak'] = max(0, w.get('prev_streak', 0))
        w['points'] = max(0, w['points'] - POINTS['ward'])
        s['points'] = max(0, s.get('points', 0) - POINTS['ward'])
        return -POINTS['ward'], None
    if kind == 'english3':
        if s['english3_date'] == t:
            return None, 'التلات مسائل متسجلة النهاردة'
        s['english3_date'] = t
        add_points(s, POINTS['english3'])
        return POINTS['english3'], None
    if kind == 'english_task':
        if s['english_task_date'] == t:
            return None, 'المهمة متسجلة النهاردة'
        s['english_task_date'] = t
        add_points(s, POINTS['english_task'])
        return POINTS['english_task'], None
    if kind == 'father_month':
        if s['father_month_key'] == month_key():
            return None, 'مبلغ الشهر ده متسجل خلاص'
        s['father_month_key'] = month_key()
        st = s['tracks']['father']
        st['points'] = min(TRACK_MAX, st['points'] + POINTS['father_month'])
        add_points(s, POINTS['father_month'])
        return POINTS['father_month'], None
    if kind in ('track_session', 'track_level'):
        if track not in [k for k, _, _ in TRACKS]:
            return None, 'تراك مش معروف'
        st = s['tracks'][track]
        if kind == 'track_session':
            if s['sessions'].get(track) == t:
                return None, 'جلسة النهاردة متسجلة'
            s['sessions'][track] = t
            st['points'] = min(TRACK_MAX, st['points'] + POINTS['track_session'])
            add_points(s, POINTS['track_session'])
            return POINTS['track_session'], None
        if st['level'] >= 5:
            return None, 'خلصت مستويات التراك ده'
        st['level'] += 1
        st['points'] = min(TRACK_MAX, st['points'] + POINTS['track_level'])
        add_points(s, POINTS['track_level'])
        return POINTS['track_level'], None
    return None, 'مش معروف'

LANDING = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>خطتي</title>
<style>body{margin:0;background:#0f1115;color:#eef1f6;font-family:-apple-system,"Segoe UI",Tahoma,sans-serif;
display:flex;align-items:center;justify-content:center;min-height:100vh;padding:24px;text-align:center}
.box{max-width:420px}h1{font-size:26px;margin:0 0 10px;color:#3ddc97}p{color:#9aa3b2;font-size:15px;line-height:1.7;margin:0 0 22px}
a.btn{display:inline-block;background:#1e222b;border:1px solid #2a2f3a;color:#eef1f6;text-decoration:none;
padding:14px 22px;border-radius:14px;font-size:16px}a.btn:active{transform:scale(.99)}</style></head><body>
<div class="box"><h1>خطتي</h1>
<p>ده تطبيق متابعة الهدف: نقطك ومستوياتك والورد اليومي وخط البيبي.<br>افتحه من الزرار.</p>
<a class="btn" href="/app/__SECRET__">افتح التطبيق</a></div></body></html>"""

MISS = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>خطتي</title>
<style>body{margin:0;background:#0f1115;color:#eef1f6;font-family:-apple-system,"Segoe UI",Tahoma,sans-serif;
display:flex;align-items:center;justify-content:center;min-height:100vh;padding:24px;text-align:center}
.box{max-width:420px}h1{font-size:22px;margin:0 0 10px}p{color:#9aa3b2;font-size:15px;line-height:1.7;margin:0 0 20px}
a.btn{display:inline-block;background:#1e222b;border:1px solid #2a2f3a;color:#eef1f6;text-decoration:none;
padding:14px 22px;border-radius:14px;font-size:16px}</style></head><body>
<div class="box"><h1>اللينك ناقص</h1>
<p>اللينك اللي فتحته مش كامل، عشان كده التطبيق مافتحش. الزرار ده بيفتحه صح.</p>
<a class="btn" href="/">افتح التطبيق</a></div></body></html>"""

@app.get('/')
def landing():
    return Response(LANDING.replace('__SECRET__', SECRET), mimetype='text/html; charset=utf-8')

@app.get('/healthz')
def health():
    return {'ok': True, 'service': 'hima-english-bot', 'outbound': False}

@app.get('/app/<path:secret>')
def webapp(secret):
    if SECRET and secret != SECRET:
        return Response(MISS, status=403, mimetype='text/html; charset=utf-8')
    with open(os.path.join(BASE, 'web', 'index.html'), encoding='utf-8') as f:
        html = f.read().replace('__SECRET__', secret)
    return Response(html, mimetype='text/html; charset=utf-8')

@app.get('/api/<path:secret>/state')
def api_state(secret):
    if SECRET and secret != SECRET:
        abort(403)
    s = ensure(load())
    return jsonify(summary(s))

@app.post('/api/<path:secret>/action')
def api_action(secret):
    if SECRET and secret != SECRET:
        abort(403)
    body = request.get_json(silent=True) or {}
    kind = body.get('kind')
    track = body.get('track')
    s = ensure(load())
    pts, err = do_action(s, kind, track)
    if err:
        return jsonify({'ok': False, 'error': err}), 200
    save(s)
    return jsonify({'ok': True, 'points': pts, 'state': summary(s)})

@app.post('/tg/<path:secret>')
def telegram(secret):
    if SECRET and secret != SECRET:
        abort(403)
    update = request.get_json(silent=True) or {}
    s = ensure(load())
    try:
        core.handle(s, update)
        save(s)
    except Exception as e:
        print('handle error:', type(e).__name__, file=sys.stderr)
        return {'ok': False}, 200
    return {'ok': True}

@app.get('/tg/<path:secret>/tick')
def tick(secret):
    if SECRET and secret != SECRET:
        abort(403)
    s = ensure(load())
    return {'ok': True, 'skipped': 'outbound off', 'points': s.get('points'),
            'streak': s.get('streak'), 'level_day': s.get('level_day')}

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
