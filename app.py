"""Webhook front for the English practice bot (Render web service)."""
import os, json
from flask import Flask, request, abort
import bot as core
from store import load, save

app = Flask(__name__)
SECRET = os.environ.get('WEBHOOK_SECRET', '')

@app.get('/')
def health():
    return {'ok': True, 'service': 'hima-english-bot'}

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
        print('handle error:', type(e).__name__, file=__import__('sys').stderr)
        return {'ok': False}, 200
    return {'ok': True}

@app.get('/tg/<path:secret>/tick')
def tick(secret):
    """Daily push: called by a scheduler/uptime ping; sends today's problems once a day."""
    if SECRET and secret != SECRET:
        abort(403)
    s = load()
    core.send_daily(s)
    save(s)
    return {'ok': True, 'last_daily_date': s.get('last_daily_date'), 'level_day': s.get('level_day')}

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
