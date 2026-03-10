from flask import Flask, render_template, request, redirect, session, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from datetime import datetime
import random
import string
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import socket

app = Flask(__name__)
app.config['SECRET_KEY'] = 'knot_super_secret_key_2024'  # Ключ для защиты сессий
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///knot.db'  # Файл базы данных
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False


EMAIL_ADDRESS = 'knotreg@gmail.com'
EMAIL_PASSWORD = 'qpre wkmh hqzk puzw'
SMTP_SERVER = 'smtp.gmail.com'
SMTP_PORT = 587


db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login_page'




class User(UserMixin, db.Model):
    """Модель пользователя"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)  # В реальном проекте хешируй!
    is_verified = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


    sent_messages = db.relationship('Message', foreign_keys='Message.sender_id', backref='sender', lazy=True)
    received_messages = db.relationship('Message', foreign_keys='Message.recipient_id', backref='recipient', lazy=True)


class Message(db.Model):

    __tablename__ = 'messages'

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)



temp_codes = {}


@login_manager.user_loader
def load_user(user_id):

    return User.query.get(int(user_id))




def generate_code():

    return ''.join(random.choices(string.digits, k=6))


def send_verification_code(email, code):

    msg = MIMEMultipart()
    msg['From'] = EMAIL_ADDRESS
    msg['To'] = email
    msg['Subject'] = 'Код подтверждения для KNOT'

    body = f"""
    <html>
        <body>
            <h2>Добро пожаловать в KNOT!</h2>
            <p>Ваш код подтверждения:</p>
            <h1 style="color: blue; font-size: 32px;">{code}</h1>
            <p>Введите этот код на сайте KNOT для завершения регистрации.</p>
        </body>
    </html>
    """
    msg.attach(MIMEText(body, 'html'))

    try:
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f'Ошибка отправки: {e}')
        return False


def get_ip():

    hostname = socket.gethostname()
    return socket.gethostbyname(hostname)




@app.route('/')
def index():

    if current_user.is_authenticated:
        return redirect(url_for('chats'))
    return redirect(url_for('login_page'))


@app.route('/login', methods=['GET', 'POST'])
def login_page():

    if current_user.is_authenticated:
        return redirect(url_for('chats'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')


        user = User.query.filter_by(username=username).first()

        if user and user.password == password:
            if not user.is_verified:
                return 'Подтвердите email! <a href="/register">Назад</a>'

            login_user(user, remember=True)
            return redirect(url_for('chats'))
        else:
            return 'Неверный логин или пароль! <a href="/login">Попробовать снова</a>'

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register_page():
    """Страница регистрации"""
    if current_user.is_authenticated:
        return redirect(url_for('chats'))

    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')


        if User.query.filter_by(username=username).first():
            return 'Имя пользователя уже занято! <a href="/register">Назад</a>'

        if User.query.filter_by(email=email).first():
            return 'Email уже зарегистрирован! <a href="/register">Назад</a>'


        code = generate_code()


        temp_codes[email] = {
            'code': code,
            'username': username,
            'password': password
        }


        if send_verification_code(email, code):
            return redirect(url_for('verify_page', email=email))
        else:
            return 'Ошибка отправки кода. Проверьте email и попробуйте снова. <a href="/register">Назад</a>'

    return render_template('register.html')


@app.route('/verify/<email>')
def verify_page(email):

    return render_template('verify.html', email=email)


@app.route('/verify_code', methods=['POST'])
def verify_code():

    email = request.form.get('email')
    user_code = request.form.get('code')

    if email in temp_codes:
        saved = temp_codes[email]
        if user_code == saved['code']:

            new_user = User(
                username=saved['username'],
                email=email,
                password=saved['password'],
                is_verified=True
            )
            db.session.add(new_user)
            db.session.commit()


            del temp_codes[email]


            login_user(new_user)

            return redirect(url_for('chats'))
        else:
            return f'Неверный код! <a href="/verify/{email}">Попробовать снова</a>'
    else:
        return 'Ошибка: email не найден. <a href="/register">Начать заново</a>'


@app.route('/chats')
@login_required
def chats():
    """Главная страница мессенджера"""

    users = User.query.filter(User.id != current_user.id).all()


    chats_data = []
    for user in users:

        last_message = Message.query.filter(
            ((Message.sender_id == current_user.id) & (Message.recipient_id == user.id)) |
            ((Message.sender_id == user.id) & (Message.recipient_id == current_user.id))
        ).order_by(Message.timestamp.desc()).first()


        unread_count = Message.query.filter_by(
            sender_id=user.id,
            recipient_id=current_user.id,
            is_read=False
        ).count()

        chats_data.append({
            'user': user,
            'last_message': last_message.content if last_message else 'Нет сообщений',
            'last_time': last_message.timestamp.strftime('%H:%M') if last_message else '',
            'unread': unread_count
        })

    return render_template('chats.html',
                           username=current_user.username,
                           chats=chats_data)


@app.route('/chat/<int:user_id>')
@login_required
def chat_with_user(user_id):
    """Переписка с конкретным пользователем"""

    other_user = User.query.get_or_404(user_id)


    messages = Message.query.filter(
        ((Message.sender_id == current_user.id) & (Message.recipient_id == user_id)) |
        ((Message.sender_id == user_id) & (Message.recipient_id == current_user.id))
    ).order_by(Message.timestamp).all()


    unread_messages = Message.query.filter_by(
        sender_id=user_id,
        recipient_id=current_user.id,
        is_read=False
    ).all()

    for msg in unread_messages:
        msg.is_read = True
    db.session.commit()

    return render_template('chat.html',
                           username=current_user.username,
                           other_user=other_user,
                           messages=messages)


@app.route('/send_message', methods=['POST'])
@login_required
def send_message():
    """Отправка сообщения"""
    recipient_id = request.form.get('recipient_id')
    content = request.form.get('content')

    if content and recipient_id:

        message = Message(
            sender_id=current_user.id,
            recipient_id=recipient_id,
            content=content
        )
        db.session.add(message)
        db.session.commit()

    return redirect(url_for('chat_with_user', user_id=recipient_id))


@app.route('/logout')
@login_required
def logout():
    """Выход"""
    logout_user()
    return redirect(url_for('login_page'))




if __name__ == '__main__':

    with app.app_context():
        db.create_all()
        print("✅ База данных создана/подключена")

    local_ip = get_ip()
    print(f"\n🚀 Сервер KNOT запущен!")
    print(f"📱 На телефоне:  http://{local_ip}:5000")
    print(f"💻 На компьютере: http://127.0.0.1:5000\n")

    app.run(host='0.0.0.0', port=5000, debug=True)