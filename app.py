import os, sqlite3, secrets, time
from functools import wraps
import chess
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_socketio import SocketIO, emit, join_room
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, 'veychess.db')
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')
rooms = {}
waiting = None
sid_to_room = {}


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            elo INTEGER NOT NULL DEFAULT 1200,
            wins INTEGER NOT NULL DEFAULT 0,
            losses INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )''')


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapped


def user_info(username):
    with db() as con:
        row = con.execute('SELECT username, elo, wins, losses FROM users WHERE username=?', (username,)).fetchone()
        return dict(row) if row else {'username': username, 'elo': 1200, 'wins': 0, 'losses': 0}


@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('lobby'))
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if len(username) < 3 or len(username) > 18 or not username.replace('_', '').isalnum():
            flash('Kullanıcı adı 3-18 karakter olmalı; harf, rakam ve _ kullanabilirsin.', 'error')
        elif len(password) < 6:
            flash('Şifre en az 6 karakter olmalı.', 'error')
        else:
            try:
                with db() as con:
                    con.execute('INSERT INTO users(username,password) VALUES(?,?)', (username, generate_password_hash(password)))
                flash('Hesabın oluşturuldu. Şimdi giriş yapabilirsin.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash('Bu kullanıcı adı zaten kullanılıyor.', 'error')
    return render_template('auth.html', mode='register')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        with db() as con:
            user = con.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('lobby'))
        flash('Kullanıcı adı veya şifre hatalı.', 'error')
    return render_template('auth.html', mode='login')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/lobby')
@login_required
def lobby():
    return render_template('lobby.html', user=user_info(session['username']))


@app.route('/play/<room_code>')
@login_required
def play(room_code):
    return render_template('game.html', room_code=room_code.upper(), username=session['username'])


@app.route('/leaderboard')
def leaderboard():
    with db() as con:
        players = con.execute('SELECT username, elo, wins, losses FROM users ORDER BY elo DESC, wins DESC LIMIT 50').fetchall()
    return render_template('leaderboard.html', players=players)


@app.route('/health')
def health():
    return jsonify(status='ok', service='VEYCHESS')


def room_payload(code):
    room = rooms[code]
    board = room['board']
    return {
        'fen': board.fen(), 'turn': 'white' if board.turn else 'black',
        'players': room['players'], 'status': 'finished' if board.is_game_over() else 'playing',
        'result': board.result() if board.is_game_over() else None,
        'legal_moves': [m.uci() for m in board.legal_moves]
    }


def create_room():
    code = secrets.token_hex(3).upper()
    while code in rooms:
        code = secrets.token_hex(3).upper()
    rooms[code] = {'board': chess.Board(), 'players': {}, 'created': time.time()}
    return code


@socketio.on('create_room')
def on_create(data=None):
    username = session.get('username')
    if not username:
        emit('error_message', {'message': 'Oynamak için giriş yapmalısın.'})
        return
    code = create_room()
    emit('room_created', {'code': code})


@socketio.on('join_room')
def on_join(data):
    username = session.get('username')
    code = str((data or {}).get('code', '')).strip().upper()
    if not username:
        emit('error_message', {'message': 'Oynamak için giriş yapmalısın.'}); return
    if code not in rooms:
        emit('error_message', {'message': 'Bu oda bulunamadı.'}); return
    room = rooms[code]
    if len(room['players']) >= 2:
        emit('error_message', {'message': 'Bu oda dolu.'}); return
    if any(p['username'] == username for p in room['players'].values()):
        emit('error_message', {'message': 'Aynı hesapla iki oyuncu katılamaz.'}); return
    color = 'white' if not room['players'] else 'black'
    room['players'][request.sid] = {'username': username, 'color': color}
    join_room(code); sid_to_room[request.sid] = code
    emit('joined_room', {'code': code, 'color': color, 'state': room_payload(code)})
    socketio.emit('state', room_payload(code), to=code)


@socketio.on('find_match')
def on_find_match(data=None):
    global waiting
    username = session.get('username')
    if not username:
        emit('error_message', {'message': 'Önce giriş yapmalısın.'}); return
    if waiting and waiting['sid'] != request.sid and waiting['code'] in rooms:
        other = waiting
        waiting = None
        code = other['code']
        socketio.emit('match_found', {'code': code}, to=other['sid'])
        emit('match_found', {'code': code})
    else:
        code = create_room()
        waiting = {'sid': request.sid, 'username': username, 'code': code}
        emit('waiting_match', {'message': 'Rakip aranıyor... Bu sayfayı açık tut.'})


@socketio.on('make_move')
def on_move(data):
    code = sid_to_room.get(request.sid)
    if not code or code not in rooms:
        emit('error_message', {'message': 'Önce bir maça katılmalısın.'}); return
    room = rooms[code]
    player = room['players'].get(request.sid)
    if not player:
        emit('error_message', {'message': 'Oyuncu doğrulanamadı.'}); return
    if len(room['players']) != 2:
        emit('error_message', {'message': 'Rakibin katılması bekleniyor.'}); return
    if room['board'].is_game_over(): return
    if player['color'] != ('white' if room['board'].turn else 'black'):
        emit('error_message', {'message': 'Sıra rakibinde.'}); return
    try:
        move = chess.Move.from_uci(str((data or {}).get('move', '')))
        if move not in room['board'].legal_moves:
            raise ValueError()
        room['board'].push(move)
        socketio.emit('state', room_payload(code), to=code)
    except Exception:
        emit('error_message', {'message': 'Geçersiz hamle.'})


@socketio.on('disconnect')
def on_disconnect():
    global waiting
    if waiting and waiting['sid'] == request.sid:
        waiting = None
    code = sid_to_room.pop(request.sid, None)
    if code in rooms:
        rooms[code]['players'].pop(request.sid, None)
        socketio.emit('opponent_left', {'message': 'Rakibin bağlantısı kesildi.'}, to=code)
        if not rooms[code]['players']:
            rooms.pop(code, None)


if __name__ == '__main__':
    init_db()
    socketio.run(app, host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
else:
    init_db()
