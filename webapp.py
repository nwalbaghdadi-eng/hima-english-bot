"""Hima's plan: read-only Arabic web app + admin scoring + Telegram webhook.

Scoring model: an append-only history. Every point comes from one entry that
carries a reason (and optionally the submission it grades). Totals and levels
are derived from that history, so nothing can be set by hand and every score
traces back to a correction he read.
"""
import os, sys, json, datetime, uuid
from flask import Flask, request, abort, Response, jsonify
import bot as core
from store import load, save

BASE = os.path.dirname(os.path.abspath(__file__))
SECRET = os.environ.get('WEBHOOK_SECRET', '')
ADMIN = os.environ.get('ADMIN_SECRET', '')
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
    ('skill', 'مهارة بتجيب فلوس', ['اختار الحرفة', 'أول نموذج', 'أول كلام', 'أول فلوس', 'تتكّرر'], 1100),
    ('money', 'فلوس ونظام', ['اعرف دخلك', 'فلوسك فين', 'فلوس البيبي', 'السدادة', 'قرار على ورق'], 1100),
    ('father', 'أبوة ومسؤولية', ['خط البيبي', 'الشهر الجاي', 'الولادة', 'أول ست شهور', 'السنة الأولى كاملة'], 1100),
    ('project', 'المشروع (البقرة)', ['التكلفة الحقيقية', 'الأرقام على الورق', 'السجل', 'السوق', 'قرار التوسّع'], 1100),
]
TRACK_NAMES = dict([('english', 'الإنجليزي'), ('ward', 'الورد القرآني')] +
                   [(k, n) for k, n, _, _ in TRACKS])
VALID_TRACKS = set(TRACK_NAMES)
ENGLISH_MAX = 1190
ENGLISH_STEP = 140

def today():
    return datetime.datetime.now(TZ).date().isoformat()

def now_iso():
    return datetime.datetime.now(TZ).isoformat(timespec='seconds')

def ensure(s):
    s.setdefault('history', [])
    s.setdefault('points', 0)
    return s

def totals(s):
    per = {k: 0 for k in VALID_TRACKS}
    for e in s['history']:
        per[e['track']] = per.get(e['track'], 0) + e['amount']
    return per, sum(per.values())

def ward_streak(s):
    days = sorted({e['date'] for e in s['history'] if e['track'] == 'ward'}, reverse=True)
    if not days:
        return 0
    t = datetime.date.fromisoformat(today())
    last = datetime.date.fromisoformat(days[0])
    if (t - last).days > 1:
        return 0
    streak, cur = 1, last
    for d in days[1:]:
        dd = datetime.date.fromisoformat(d)
        if (cur - dd).days == 1:
            streak += 1
            cur = dd
        else:
            break
    return streak

def english_level(pts):
    return max(0, min(len(core.CONTENT) - 1, pts // ENGLISH_STEP))

def track_level(pts, maxpts):
    step = maxpts / 5.0
    return max(1, min(5, int(pts // step) + 1))

def summary(s, hist_limit=30):
    per, total = totals(s)
    epts = max(0, per.get('english', 0))
    li = english_level(epts)
    short = [l['id'] for l in core.CONTENT]
    tracks = []
    for k, name, levels, mx in TRACKS:
        lvl = track_level(per.get(k, 0), mx)
        tracks.append({'key': k, 'name': name, 'level': lvl, 'levelName': levels[lvl - 1],
                       'points': per.get(k, 0), 'max': mx})
    t = today()
    ward_done = any(e['track'] == 'ward' and e['date'] == t for e in s['history'])
    eng_done = any(e['track'] == 'english' and e['date'] == t for e in s['history'])
    if not ward_done:
        nxt = 'ورد النهاردة، صفحة واحدة'
    elif not eng_done:
        nxt = 'تلات مسائل إنجليزي من ' + short[li]
    else:
        pend = [x['name'] for x in tracks if not any(e['track'] == x['key'] and e['date'] == t for e in s['history'])]
        nxt = ('جلسة ' + pend[0]) if pend else 'مفيش حاجة مستنية النهاردة'
    hist = list(reversed(s['history']))[:hist_limit]
    return {
        'total': total, 'streak': s.get('streak', 0),
        'english': {'index': li, 'name': short[li], 'goal': core.CONTENT[li]['goal'],
                    'points': epts, 'max': ENGLISH_MAX, 'levels': short},
        'ward': {'points': per.get('ward', 0), 'streak': ward_streak(s), 'done_today': ward_done},
        'tracks': tracks, 'next': nxt, 'today': t,
        'history': [{'id': e['id'], 'date': e['date'], 'track': e['track'],
                     'trackName': TRACK_NAMES.get(e['track'], e['track']),
                     'amount': e['amount'], 'reason': e['reason'],
                     'submission': e.get('submission')} for e in hist],
    }

LANDING = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>خطتي</title>
<style>body{margin:0;background:#0f1115;color:#eef1f6;font-family:-apple-system,"Segoe UI",Tahoma,sans-serif;
display:flex;align-items:center;justify-content:center;min-height:100vh;padding:24px;text-align:center}
.box{max-width:420px}h1{font-size:26px;margin:0 0 10px;color:#3ddc97}p{color:#9aa3b2;font-size:15px;line-height:1.7;margin:0 0 22px}
a.btn{display:inline-block;background:#1e222b;border:1px solid #2a2f3a;color:#eef1f6;text-decoration:none;
padding:14px 22px;border-radius:14px;font-size:16px}</style></head><body>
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
    return jsonify(summary(ensure(load())))

# ---- admin (main agent only) ---------------------------------------------

def admin_ok(secret):
    return bool(ADMIN) and secret == ADMIN

@app.get('/admin/<path:secret>/state')
def admin_state(secret):
    if not admin_ok(secret):
        abort(403)
    s = ensure(load())
    per, total = totals(s)
    return jsonify({'ok': True, 'total': total, 'per_track': per,
                    'last': summary(s, 10)['history']})

@app.post('/admin/<path:secret>/award')
def admin_award(secret):
    if not admin_ok(secret):
        abort(403)
    b = request.get_json(silent=True) or {}
    track = b.get('track')
    amount = b.get('amount')
    reason = (b.get('reason') or '').strip()
    if track not in VALID_TRACKS:
        return jsonify({'ok': False, 'error': 'track must be one of: ' + ', '.join(sorted(VALID_TRACKS))}), 400
    try:
        amount = int(amount)
    except Exception:
        return jsonify({'ok': False, 'error': 'amount must be an integer'}), 400
    if amount == 0 or abs(amount) > 500:
        return jsonify({'ok': False, 'error': 'amount must be between -500 and 500, not zero'}), 400
    if not reason:
        return jsonify({'ok': False, 'error': 'reason is required'}), 400
    s = ensure(load())
    entry = {'id': 'e' + uuid.uuid4().hex[:10], 'ts': now_iso(), 'date': today(),
             'track': track, 'amount': amount, 'reason': reason,
             'submission': b.get('submission')}
    s['history'].append(entry)
    s['points'] = totals(s)[1]
    save(s)
    per, total = totals(s)
    return jsonify({'ok': True, 'entry': entry, 'total': total, 'per_track': per})

@app.post('/admin/<path:secret>/void')
def admin_void(secret):
    if not admin_ok(secret):
        abort(403)
    b = request.get_json(silent=True) or {}
    eid = b.get('id')
    s = ensure(load())
    before = len(s['history'])
    s['history'] = [e for e in s['history'] if e['id'] != eid]
    if len(s['history']) == before:
        return jsonify({'ok': False, 'error': 'entry not found'}), 404
    s['points'] = totals(s)[1]
    save(s)
    per, total = totals(s)
    return jsonify({'ok': True, 'voided': eid, 'total': total, 'per_track': per})

# ---- telegram -------------------------------------------------------------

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
    return {'ok': True, 'skipped': 'outbound off', 'points': totals(s)[1]}

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
