#!/usr/bin/env python3
"""Hima English practice bot. One poll per run; state in state.json."""
import json, os, sys, argparse, datetime, urllib.request, urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get('BOT_TOKEN') or open(os.path.join(BASE, '.token')).read().strip()
STATE_PATH = os.path.join(BASE, 'state.json')
CONTENT = json.load(open(os.path.join(BASE, 'content.json'), encoding='utf-8'))['levels']
VOICE_DIR = os.path.join(BASE, 'voice')
TZ = datetime.timezone(datetime.timedelta(hours=2))

def now():
    return datetime.datetime.now(TZ)

def today():
    return now().date().isoformat()

def api(method, **params):
    url = f'https://api.telegram.org/bot{TOKEN}/{method}'
    data = json.dumps(params).encode() if params else None
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=40).read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {'ok': False, 'error': f'http {e.code}'}
    except Exception as e:
        return {'ok': False, 'error': str(e)}

from store import load, save

def send(chat_id, text, dry=False):
    if dry:
        print('---SEND---'); print(text); print('---END---')
        return {'ok': True, 'dry': True}
    r = api('sendMessage', chat_id=chat_id, text=text, disable_web_page_preview=True)
    if not r.get('ok'):
        print('send failed:', r.get('error') or r.get('description'), file=sys.stderr)
    return r

def pick(seq, n):
    return seq[n % len(seq)]

def daily_problems(s):
    lv = CONTENT[s['level']]
    d = s['level_day']
    vocab = lv['vocab']
    words = [vocab[(d * 2 + i) % len(vocab)] for i in range(3)]
    def fill(t):
        return t.replace('{w1}', words[0][0]).replace('{w2}', words[1][0]).replace('{w3}', words[2][0])
    items = [
        {'type': 'استماع وقراءة', 'text': pick(lv['inputs'], d), 'points': '10'},
        {'type': 'كتابة', 'text': pick(lv['writings'], d), 'points': '10'},
        {'type': 'كلام، فويس', 'text': fill(pick(lv['speakings'], d)), 'points': '20'},
    ]
    return items, [w[0] for w in words]

def problems_text(s):
    lv = CONTENT[s['level']]
    items, words = daily_problems(s)
    lines = [f"مسائل النهاردة · {lv['name']} · يوم {s['level_day'] + 1}", '']
    for i, it in enumerate(items, 1):
        lines.append(f"{i}) {it['type']} ({it['points']} نقطة)")
        lines.append(it['text'])
        lines.append('')
    lines.append('كلمات النهاردة: ' + '، '.join(words))
    lines.append('')
    lines.append('ابعت إجابتك هنا نص أو فويس، واكتب رقم المسألة قبلها لو عايز.')
    return '\n'.join(lines)

WELCOME = (
    "أهلاً بيك. أنا بوت الإنجليزي بتاعك.\n\n"
    "كل يوم: تلات مسائل. كل تلات أيام: مهمة واحدة. آخر الشهر: مهمة كبيرة بتتسلّم.\n"
    "ابعت إجاباتك هنا نص أو فويس، وأنا هرجعلك بالتصحيح والنقط.\n\n"
    "/today مسائل النهاردة\n"
    "/task مهمة التلات أيام\n"
    "/month مهمة الشهر\n"
    "/score نقطك وسلسلتك\n"
    "/level المستويات وانت فين"
)

def populate_open(s):
    items, _ = daily_problems(s)
    s['open'] = []
    for i, it in enumerate(items, 1):
        s['open'].append({'pid': f"{today()}-{i}", 'n': i, 'type': it['type'],
                          'text': it['text'], 'points': it['points'], 'date': today()})
    s['last_daily_date'] = today()

def send_daily(s, dry=False, force=False):
    if not force and not OUTBOUND:
        return  # outbound lessons are off: the bot only answers what he asks
    if s['chat_id'] is None:
        return
    fresh = s['last_daily_date'] != today()
    if not force and not fresh:
        return
    if not force and now().hour < 7:
        return
    populate_open(s)
    send(s['chat_id'], problems_text(s), dry)
    if fresh:
        s['level_day'] += 1
        if s['level_day'] % 3 == 0 and s['last_task_date'] != today():
            send_task(s, dry)
        if s['level_day'] >= 30 and not s['month_sent']:
            send_month(s, dry)
            s['month_sent'] = True

def send_task(s, dry=False):
    lv = CONTENT[s['level']]
    idx = (s['level_day'] // 3) % len(lv['task3'])
    text = ("مهمة التلات أيام · 30 لـ 40 دقيقة\n\n"
            + lv['task3'][idx] +
            "\n\n10 دقايق تدخل بالمادة، 20 تنتج، 5 نراجعهم. ابعت اللي طلع منك هنا.")
    send(s['chat_id'], text, dry)
    s['last_task_date'] = today()

def send_month(s, dry=False):
    lv = CONTENT[s['level']]
    text = (f"مهمة الشهر · {lv['name']}\n\n{lv['month']}\n\n"
            "تسجّل وبتكتب، والاتنين بيتحفظوا معاك. لما تبعتهم، بنعمل اختبار المستوى.")
    send(s['chat_id'], text, dry)

def score_text(s):
    lv = CONTENT[s['level']]
    return (f"نقطك: {s['points']}\n"
            f"السلسلة: {s['streak']} يوم (أطول سلسلة: {s['best_streak']})\n"
            f"المستوى: {lv['name']} · يوم {s['level_day']} من 30")

def level_text(s):
    lines = ['المستويات:']
    for i, lv in enumerate(CONTENT):
        mark = ' ← انت هنا' if i == s['level'] else ''
        lines.append(f"{lv['id']} · {lv['goal']}{mark}")
    return '\n'.join(lines)

def record_answer(s, chat_id, n, text, kind='text', voice_path=None):
    if not s['open']:
        send(chat_id, "مفيش مسائل مفتوحة دلوقتي. اكتب /today تجيب مسائل النهاردة.")
        return
    target = None
    if n:
        for p in s['open']:
            if p['n'] == n:
                target = p
                break
    if target is None:
        target = s['open'][0]
    s['open'] = [p for p in s['open'] if p['pid'] != target['pid']]
    aid = f"a{len(s['answers']) + 1}"
    s['answers'].append({
        'id': aid, 'pid': target['pid'], 'n': target['n'], 'type': target['type'],
        'question': target['text'], 'answer': text, 'kind': kind,
        'voice': voice_path, 'date': today(), 'corrected': False,
    })
    t = today()
    if s['last_active_date'] != t:
        last = s['last_active_date']
        if last is None:
            s['streak'] = 1
        else:
            gap = (datetime.date.fromisoformat(t) - datetime.date.fromisoformat(last)).days
            if gap == 1:
                s['streak'] += 1
            elif gap == 2:
                s['streak'] = max(s['streak'], 1)
            else:
                s['streak'] = 1
        s['last_active_date'] = t
        s['best_streak'] = max(s['best_streak'], s['streak'])
    send(chat_id, f"وصلت ✓ (مسألة {target['n']}، {target['type']}). هرجعلك بالتصحيح والنقط.")

def download_voice(file_id):
    r = api('getFile', file_id=file_id)
    if not r.get('ok'):
        return None
    path = r['result']['file_path']
    os.makedirs(VOICE_DIR, exist_ok=True)
    out = os.path.join(VOICE_DIR, os.path.basename(path))
    url = f'https://api.telegram.org/file/bot{TOKEN}/{path}'
    with urllib.request.urlopen(url, timeout=60) as resp, open(out, 'wb') as f:
        f.write(resp.read())
    return out

OWNER = os.environ.get('OWNER_CHAT_ID')
OUTBOUND = os.environ.get('OUTBOUND', 'off') == 'on'

def handle(s, upd, dry=False):
    msg = upd.get('message') or upd.get('edited_message') or {}
    chat_id = (msg.get('chat') or {}).get('id')
    if not chat_id:
        return
    if OWNER and str(chat_id) != str(OWNER):
        return  # only the owner's chat is served
    if s.get('chat_id') and str(chat_id) != str(s['chat_id']) and not OWNER:
        return
    s['chat_id'] = chat_id
    text = (msg.get('text') or '').strip()
    voice = msg.get('voice') or msg.get('audio')
    low = text.lower()
    if low.startswith('/start') or low.startswith('/help'):
        send(chat_id, WELCOME, dry)
        return
    if low.startswith('/today') or low.startswith('/next'):
        send_daily(s, dry, force=True)
        return
    if low.startswith('/task'):
        send_task(s, dry)
        return
    if low.startswith('/month'):
        send_month(s, dry)
        return
    if low.startswith('/score'):
        send(chat_id, score_text(s), dry)
        return
    if low.startswith('/level'):
        send(chat_id, level_text(s), dry)
        return
    if voice:
        path = None if dry else download_voice(voice['file_id'])
        record_answer(s, chat_id, None, '(فويس)', kind='voice', voice_path=path)
        return
    if text:
        norm = low.strip(' .!؟?،').strip()
        greetings = {'ابدء','ابدا','ابدأ','يلا','يلّا','تمام','اوك','أوك','ok','hi','hello','هاي','سلام','ازيك','إزيك','مساء','صباح','test','تجربة'}
        if norm in greetings:
            if s['open']:
                send(chat_id, "تمام، البوت شغال ✅ دي مسائل النهاردة:\n\n" + problems_text(s), dry)
            else:
                send(chat_id, "البوت شغال ✅ اكتب /today لو عايز مسائل النهاردة، أو /score لنقطك.", dry)
            return
        n = None
        parts = text.split()
        first = parts[0] if parts else ''
        first = first.translate(str.maketrans('١٢٣٤٥٦٧٨٩', '123456789'))
        if first.isdigit() and 1 <= int(first) <= 3:
            n = int(first)
            rest = text[len(parts[0]):].strip()
            text = rest or text
        record_answer(s, chat_id, n, text)

def cmd_poll(args):
    s = load()
    r = api('getUpdates', offset=s['offset'], timeout=0, limit=50)
    if not r.get('ok'):
        print(json.dumps({'ok': False, 'error': r.get('error') or r.get('description')}, ensure_ascii=False))
        return 1
    ups = r.get('result', [])
    for u in ups:
        handle(s, u, args.dry)
        s['offset'] = u['update_id'] + 1
    send_daily(s, args.dry)
    save(s)
    pend = [a for a in s['answers'] if not a['corrected']]
    print(json.dumps({'ok': True, 'updates': len(ups), 'pending': pend, 'points': s['points'],
                      'streak': s['streak'], 'level': CONTENT[s['level']]['id'], 'level_day': s['level_day']},
                     ensure_ascii=False, indent=1))
    return 0

def cmd_correct(args):
    s = load()
    hit = None
    for a in s['answers']:
        if a['id'] == args.id:
            hit = a
            break
    if hit is None:
        print(json.dumps({'ok': False, 'error': f'answer {args.id} not found'}))
        return 1
    if hit['corrected']:
        print(json.dumps({'ok': False, 'error': f"answer {args.id} already corrected"}))
        return 1
    pts = int(args.points)
    hit['corrected'] = True
    hit['given_points'] = pts
    s['points'] += pts
    body = f"مسألة {hit['n']} · {hit['type']}\n\n{args.feedback}\n\n+{pts} نقطة · مجموعك {s['points']}"
    send(s['chat_id'], body, args.dry)
    save(s)
    print(json.dumps({'ok': True, 'sent': True, 'points': s['points'], 'answer': hit['id']}, ensure_ascii=False))
    return 0

def cmd_daily(args):
    s = load()
    send_daily(s, args.dry, force=True)
    save(s)
    print(json.dumps({'ok': True, 'level_day': s['level_day']}, ensure_ascii=False))
    return 0

def cmd_level(args):
    s = load()
    if args.up:
        s['level'] = min(s['level'] + 1, len(CONTENT) - 1)
        s['level_day'] = 0
        s['month_sent'] = False
        s['open'] = []
        lv = CONTENT[s['level']]
        if s['chat_id']:
            send(s['chat_id'], f"خلصت المستوى اللي فات. المستوى الجديد: {lv['name']}\n{lv['goal']}\n\nاكتب /today تبدأ.", args.dry)
        save(s)
    print(json.dumps({'ok': True, 'level': CONTENT[s['level']]['id'], 'level_day': s['level_day']}, ensure_ascii=False))
    return 0

def cmd_say(args):
    s = load()
    if s['chat_id'] is None:
        print(json.dumps({'ok': False, 'error': 'no chat yet'}))
        return 1
    r = send(s['chat_id'], args.text, args.dry)
    print(json.dumps({'ok': bool(r.get('ok')), 'message_id': (r.get('result') or {}).get('message_id'),
                      'error': r.get('error') or r.get('description')}, ensure_ascii=False))
    return 0

def cmd_state(args):
    s = load()
    print(json.dumps({k: s[k] for k in ('chat_id', 'level', 'level_day', 'points', 'streak', 'best_streak',
                                        'last_active_date', 'last_daily_date', 'month_sent')}, ensure_ascii=False, indent=1))
    return 0

def main():
    p = argparse.ArgumentParser()
    p.add_argument('cmd', choices=['poll', 'correct', 'daily', 'level', 'state', 'say'])
    p.add_argument('--id')
    p.add_argument('--points')
    p.add_argument('--feedback')
    p.add_argument('--up', action='store_true')
    p.add_argument('--dry', action='store_true')
    p.add_argument('--text')
    a = p.parse_args()
    return {'poll': cmd_poll, 'correct': cmd_correct, 'daily': cmd_daily,
            'level': cmd_level, 'state': cmd_state, 'say': cmd_say}[a.cmd](a)

if __name__ == '__main__':
    sys.exit(main())
