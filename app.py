from flask import Flask, request, jsonify, render_template, redirect, session, send_file
import sqlite3, os, socket, qrcode, pyautogui, io, secrets, random, smtplib
from email.mime.text import MIMEText
from functools import wraps
from PIL import ImageDraw
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.urandom(24)

# -------- SETTINGS --------
MOVE_STEP = 30
otp_store = {}

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

# -------- EMAIL OTP --------
def send_otp(email, otp):
    sender = "addfraudpvt@gmail.com"
    app_password = "ogmbisvgyreneqxy"   # 16-digit app password

    msg = MIMEText(f"Your AirDeck OTP is: {otp}")
    msg['Subject'] = "AirDeck OTP"
    msg['From'] = sender
    msg['To'] = email

    server = smtplib.SMTP("smtp.gmail.com", 587)
    server.starttls()
    server.login(sender, app_password)
    server.send_message(msg)
    server.quit()

# -------- GET IP --------
def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 1))
        ip = s.getsockname()[0]
    except:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip

# -------- DB --------
def init_db():
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users (email TEXT, password TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS sessions (session_id TEXT, email TEXT)")
    conn.commit()
    conn.close()

init_db()

# -------- LOGIN REQUIRED --------
def login_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if 'user' not in session:
            return redirect('/')
        return f(*args, **kwargs)
    return wrap

# -------- LOGIN --------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = sqlite3.connect("database.db")
        c = conn.cursor()

        c.execute("SELECT password FROM users WHERE email=?", (email,))
        user = c.fetchone()

        if user:
            if not check_password_hash(user[0], password):
                return "Wrong password"
        else:
            hashed = generate_password_hash(password)
            c.execute("INSERT INTO users VALUES (?, ?)", (email, hashed))
            conn.commit()

        otp = str(random.randint(100000, 999999))
        otp_store[email] = otp
        send_otp(email, otp)

        session['temp_user'] = email
        return redirect('/verify')

    return render_template('login.html')

# -------- VERIFY OTP --------
@app.route('/verify', methods=['GET', 'POST'])
def verify():
    if request.method == 'POST':
        otp = request.form['otp']
        email = session.get('temp_user')

        if otp_store.get(email) == otp:
            session['user'] = email
            otp_store.pop(email, None)
            return redirect('/start')
        else:
            return "Invalid OTP"

    return render_template('verify.html')

# -------- START --------
@app.route('/start')
@login_required
def start():
    return render_template('start.html')

# -------- QR GENERATION --------
current_session = None

@app.route('/generate')
@login_required
def generate():
    global current_session

    current_session = secrets.token_urlsafe(16)

    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("INSERT INTO sessions VALUES (?, ?)", (current_session, session['user']))
    conn.commit()

    url = f"http://{get_ip()}:5000/connect/{current_session}"

    os.makedirs("static", exist_ok=True)
    qr_path = f"static/{current_session}.png"
    qrcode.make(url).save(qr_path)

    return render_template('qr.html', qr=qr_path, sid=current_session)

# -------- CONNECT (NO LOGIN FOR PHONE) --------
@app.route('/connect/<sid>')
def connect(sid):
    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    c.execute("SELECT email FROM sessions WHERE session_id=?", (sid,))
    if not c.fetchone():
        return "Invalid session"

    return render_template('control.html', session_id=sid)

# -------- SCREEN PREVIEW --------
@app.route('/screen')
def screen():
    img = pyautogui.screenshot()
    img = img.resize((img.width//2, img.height//2))

    x, y = pyautogui.position()
    draw = ImageDraw.Draw(img)
    draw.ellipse((x//2-10, y//2-10, x//2+10, y//2+10), fill="red")

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return send_file(buf, mimetype='image/png')

# -------- DIRECT CONTROL (MAIN WORKING PART) --------
@app.route('/move/<action>')
def move(action):
    print("MOVE:", action)

    if action == "UP":
        pyautogui.moveRel(0, -MOVE_STEP)
    elif action == "DOWN":
        pyautogui.moveRel(0, MOVE_STEP)
    elif action == "LEFT":
        pyautogui.moveRel(-MOVE_STEP, 0)
    elif action == "RIGHT":
        pyautogui.moveRel(MOVE_STEP, 0)

    elif action == "CLICK":
        pyautogui.click()
    elif action == "RIGHT_CLICK":
        pyautogui.rightClick()

    elif action == "NEXT":
        pyautogui.press("right")
    elif action == "PREV":
        pyautogui.press("left")

    elif action == "ESC":
        pyautogui.press("esc")

    elif action == "SLEEP":
        os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")

    elif action == "CLOSE_ALL":
        pyautogui.hotkey('alt', 'f4')

    return "OK"

# -------- RUN --------
if __name__ == '__main__':
    print(f"\nLaptop: http://127.0.0.1:5000")
    print(f"Mobile: http://{get_ip()}:5000\n")

    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)