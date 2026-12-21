"""Webhook front for the English practice bot.

Outbound lessons are OFF: the bot answers only what he asks (/today, /task,
/month, /score, /level) and never starts a lesson on its own. The app chat is
where the lessons live now. State, points and streaks stay untouched in Upstash.
"""
import os, sys
from flask import Flask, request, abort
import bot as core
from store import load, save

app = Flask(__name__)
SECRET = os.environ.get('WEBHOOK_SECRET', '')

# Guard: no scheduled outbound. A forced send only happens when he asks for it.
_orig_send_daily = core.send_daily

def _guarded_send_daily(s, dry=False, force=False):
    if not force:
        return None
    return _orig_send_daily(s, dry, force=True)

core.send_daily = _guarded_send_daily
core.OUTBOUND = False


@app.get('/')
def health():
    return {'ok': True, 'service': 'hima-english-bot', 'outbound': False}


@app.post('/tg/<path:secret>')
def telegram(secret):
    if SECRET and secret != SECRET:
        abort(403)
    update = request.get_json(silent=True) or {}
    s = load()
    try:
        core.handle(s, update)
        save(s)
    except Exception as e:
        print('handle error:', type(e).__name__, file=sys.stderr)
        return {'ok': False}, 200
    return {'ok': True}


@app.get('/tg/<path:secret>/tick')
def tick(secret):
    """Kept for compatibility: does nothing while outbound is off."""
    if SECRET and secret != SECRET:
        abort(403)
    s = load()
    return {'ok': True, 'skipped': 'outbound off', 'points': s.get('points'),
            'streak': s.get('streak'), 'level_day': s.get('level_day'),
            'last_daily_date': s.get('last_daily_date')}


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
