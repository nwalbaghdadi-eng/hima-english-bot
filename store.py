"""State storage: Upstash Redis REST when configured, local JSON file otherwise."""
import json, os, urllib.request, urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))
LOCAL = os.path.join(BASE, 'state.json')
KEY = os.environ.get('STATE_KEY', 'english-bot:state')

def _upstash():
    url = os.environ.get('UPSTASH_REDIS_REST_URL') or os.environ.get('UPSTASH_REST_URL')
    tok = os.environ.get('UPSTASH_REDIS_REST_TOKEN') or os.environ.get('UPSTASH_REST_TOKEN')
    if url and tok:
        return url.rstrip('/'), tok
    return None

def default_state():
    return {
        'chat_id': None, 'offset': 0, 'level': 0, 'level_day': 0,
        'points': 0, 'streak': 0, 'best_streak': 0,
        'last_active_date': None, 'last_daily_date': None, 'last_task_date': None,
        'month_sent': False, 'open': [], 'answers': [],
    }

def _req(url, tok, method='GET', data=None):
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Authorization': f'Bearer {tok}'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def load():
    up = _upstash()
    if up:
        url, tok = up
        try:
            d = _req(f'{url}/get/{KEY}', tok)
            raw = d.get('result')
            if raw:
                return json.loads(raw)
        except Exception:
            pass
        return default_state()
    if os.path.exists(LOCAL):
        return json.load(open(LOCAL, encoding='utf-8'))
    return default_state()

def save(s):
    up = _upstash()
    if up:
        url, tok = up
        body = json.dumps(s, ensure_ascii=False).encode()
        _req(f'{url}/set/{KEY}', tok, method='POST', data=body)
        return
    tmp = LOCAL + '.tmp'
    json.dump(s, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, LOCAL)
