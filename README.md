# VEYCHESS
Online multiplayer chess starter built with Flask, Flask-SocketIO and python-chess.

## Run locally
```bash
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Render
- Root directory: leave blank if this folder is the repository root.
- Build: `pip install -r requirements.txt`
- Start: `gunicorn -w 1 --threads 100 app:app`
- Set a strong `SECRET_KEY` environment variable.

Live game rooms are held in memory and reset on restart. Keep one web instance and one worker for this starter.
