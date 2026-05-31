import os, json, uuid, shutil, time
from datetime import date, datetime
from functools import wraps

from flask import Flask, render_template, redirect, url_for, request, flash, jsonify, send_file
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'fums-dorm-secret-key-2026'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['PROBLEM_UPLOAD_FOLDER'] = 'static/uploads/problems'
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

base_dir = os.path.dirname(os.path.abspath(__file__))
upload_path = os.path.join(base_dir, 'static', 'uploads')
problem_upload_path = os.path.join(base_dir, 'static', 'uploads', 'problems')
data_path = os.path.join(base_dir, 'data')

for folder in [upload_path, problem_upload_path, data_path,
               os.path.join(data_path, 'chat'), os.path.join(data_path, 'shopping')]:
    os.makedirs(folder, exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
ALLOWED_MOVIE_EXTENSIONS = {'mp4', 'webm', 'ogg', 'mkv'}
ALLOWED_AUDIO_EXTENSIONS = {'mp3', 'wav', 'ogg', 'flac', 'aac'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
def allowed_movie(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_MOVIE_EXTENSIONS
def allowed_audio(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_AUDIO_EXTENSIONS

# ================== USER CLASS ==================
class User(UserMixin):
    def __init__(self, username, password, approved=False, is_admin=False,
                 phone='', profile_pic='', full_name='', field_of_study='', bio='',
                 show_phone=False, is_super=False):
        self.id = username
        self.username = username
        self.password = password
        self.approved = approved
        self.is_admin = is_admin
        self.phone = phone
        self.profile_pic = profile_pic
        self.full_name = full_name
        self.field_of_study = field_of_study
        self.bio = bio
        self.show_phone = show_phone
        self.is_super = is_super

    def follow(self, user):
        follows = load_json('follows')
        if not any(f['follower'] == self.username and f['followed'] == user.username for f in follows):
            follows.append({'follower': self.username, 'followed': user.username})
            save_json('follows', follows)
    def unfollow(self, user):
        follows = load_json('follows')
        follows = [f for f in follows if not (f['follower'] == self.username and f['followed'] == user.username)]
        save_json('follows', follows)
    def is_following(self, user):
        follows = load_json('follows')
        return any(f['follower'] == self.username and f['followed'] == user.username for f in follows)
    def followers_count(self):
        return sum(1 for f in load_json('follows') if f['followed'] == self.username)
    def following_count(self):
        return sum(1 for f in load_json('follows') if f['follower'] == self.username)
    def can_view_phone(self, viewer):
        if not self.phone: return False
        if viewer.username == self.username or viewer.is_admin: return True
        vis_data = load_json('phone_visibility')
        entry = next((e for e in vis_data if e['user'] == self.username), None)
        if not entry or entry['visibility'] == 'hidden': return False
        if entry['visibility'] == 'all': return True
        return viewer.username in entry.get('allowed_viewers', [])

# ================== JSON HELPERS ==================
def get_user_file(username): return os.path.join(upload_path, username, 'profile.txt')
def load_user(username):
    filepath = get_user_file(username)
    if not os.path.exists(filepath): return None
    with open(filepath, 'r', encoding='utf-8') as f: data = json.load(f)
    return User(**data)
def save_user(user):
    user_dir = os.path.join(upload_path, user.username)
    os.makedirs(user_dir, exist_ok=True)
    data = {'username': user.username,'password': user.password,'approved': user.approved,
            'is_admin': user.is_admin,'phone': user.phone,'profile_pic': user.profile_pic,
            'full_name': user.full_name,'field_of_study': user.field_of_study,
            'bio': user.bio,'show_phone': user.show_phone,'is_super': user.is_super}
    with open(get_user_file(user.username), 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
def list_users():
    users = []
    if not os.path.exists(upload_path): return users
    for username in os.listdir(upload_path):
        user_dir = os.path.join(upload_path, username)
        if os.path.isdir(user_dir) and os.path.exists(os.path.join(user_dir, 'profile.txt')):
            u = load_user(username)
            if u: users.append(u)
    return users
def load_json(name):
    filepath = os.path.join(data_path, f'{name}.json')
    if not os.path.exists(filepath):
        return {} if name in ('super_paths','class_groups') else []
    try:
        with open(filepath, 'r', encoding='utf-8') as f: data = json.load(f)
        if name in ('super_paths','class_groups'): return data if isinstance(data, dict) else {}
        return data if isinstance(data, list) else []
    except: return {} if name in ('super_paths','class_groups') else []
def save_json(name, data):
    filepath = os.path.join(data_path, f'{name}.json')
    try:
        with open(filepath, 'w', encoding='utf-8') as f: json.dump(data, f, indent=2, ensure_ascii=False)
    except PermissionError:
        time.sleep(0.1)
        try: 
            with open(filepath, 'w', encoding='utf-8') as f: json.dump(data, f, indent=2, ensure_ascii=False)
        except: pass
    except: pass
def get_room_by_id(room_id):
    rooms = load_json('rooms')
    return next((r for r in rooms if r['id'] == room_id), None)

# ================== LOGIN MANAGER ==================
@login_manager.user_loader
def load_user_callback(username): return load_user(username)
def admin_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('دسترسی غیرمجاز!', 'error'); return redirect(url_for('home'))
        return f(*args, **kwargs)
    return wrap
def room_member_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        room = get_room_by_id(kwargs['room_id'])
        if not room: flash('اتاق پیدا نشد.', 'error'); return redirect(url_for('dorms'))
        members = [m['username'] for m in room.get('members', [])]
        if not current_user.is_admin and current_user.username not in members:
            flash('شما عضو این اتاق نیستید.', 'error'); return redirect(url_for('dorms'))
        return f(*args, **kwargs)
    return wrap

# ================== ACTIVITY ==================
def check_offline_users():
    status_data = load_json('online_status')
    now = time.time()
    for entry in status_data:
        if 'last_activity' in entry and now - entry['last_activity'] > 120:
            entry['is_online'] = False
            entry['current_page'] = 'آفلاین'
    save_json('online_status', status_data)

def time_ago(timestamp):
    sec = time.time() - timestamp
    if sec < 60: return 'همین الان'
    elif sec < 3600: return f'{int(sec/60)} دقیقه پیش'
    elif sec < 86400: return f'{int(sec/3600)} ساعت پیش'
    else: return f'{int(sec/86400)} روز پیش'

@app.before_request
def require_phone():
    allowed_routes = ['login', 'logout', 'register', 'static', 'add_phone']
    if current_user.is_authenticated and not current_user.phone and request.endpoint not in allowed_routes:
        flash('📱 لطفاً ابتدا شماره تلفن خود را وارد کنید.', 'warning')
        return redirect(url_for('add_phone'))

def update_user_activity():
    if not current_user.is_authenticated: return
    status = load_json('online_status')
    entry = next((e for e in status if e.get('username') == current_user.username), None)
    if not entry:
        entry = {'username': current_user.username}; status.append(entry)
    entry['last_activity'] = time.time()
    entry['is_online'] = True
    pages = {'home':'🏠 صفحه اصلی','profile':'👤 پروفایل','settings':'⚙️ تنظیمات',
             'dorms':'🏠 خوابگاه‌ها','chat_room':'💬 چت روم','admin_panel':'🛡 پنل ادمین',
             'admin_problems':'⚠️ مشکلات کاربران','upload_movie':'📤 آپلود فیلم',
             'report_problem':'📝 گزارش مشکل','special_home':'☢️ بخش ویژه'}
    entry['current_page'] = pages.get(request.endpoint, f'📍 {request.endpoint}')
    save_json('online_status', status)

@app.before_request
def track_activity(): update_user_activity()

@app.route('/api/online_status')
@login_required
@admin_required
def api_online_status():
    check_offline_users()
    result = []
    for e in load_json('online_status'):
        u = load_user(e['username'])
        if u: e.update(full_name=u.full_name, profile_pic=u.profile_pic or '', is_admin=u.is_admin)
        if 'last_activity' in e:
            dt = datetime.fromtimestamp(e['last_activity'])
            e['last_seen'] = dt.strftime('%Y/%m/%d - %H:%M:%S')
            e['last_seen_fa'] = time_ago(e['last_activity'])
        else:
            e['last_seen'] = e['last_seen_fa'] = 'نامشخص'
        result.append(e)
    return jsonify(result)

# ================== AUTH ROUTES ==================
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username','').lower().strip()
        password = request.form.get('password','')
        phone = request.form.get('phone','').strip()
        full_name = request.form.get('full_name','').strip()
        field_of_study = request.form.get('field_of_study','').strip()
        if not phone: flash('📱 شماره تلفن الزامی است.', 'error'); return render_template('register.html')
        if os.path.exists(get_user_file(username)): flash('نام کاربری تکراری!', 'error'); return redirect(url_for('register'))
        user = User(username=username, password=generate_password_hash(password, method='pbkdf2:sha256'),
                    approved=False, is_admin=False, phone=phone, full_name=full_name, field_of_study=field_of_study)
        save_user(user); flash('ثبت‌نام موفق! منتظر تایید ادمین.', 'success'); return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username','').lower().strip()
        password = request.form.get('password','')
        user = load_user(username)
        if user and check_password_hash(user.password, password):
            login_user(user)
            if user.is_admin: return redirect(url_for('admin_panel'))
            return redirect(url_for('home'))
        else: flash('نام کاربری یا رمز عبور اشتباه!', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user(); return redirect(url_for('login'))

@app.route('/add_phone', methods=['GET','POST'])
@login_required
def add_phone():
    if current_user.phone: return redirect(url_for('home'))
    if request.method == 'POST':
        phone = request.form.get('phone','').strip()
        if phone: current_user.phone = phone; save_user(current_user); flash('✅ شماره تلفن ثبت شد!', 'success'); return redirect(url_for('home'))
        else: flash('❌ شماره تلفن را وارد کنید.', 'error')
    return render_template('add_phone.html')

# ================== CORE ROUTES ==================
@app.route('/')
@login_required
def home():
    if not current_user.approved and not current_user.is_admin and not current_user.is_super:
        flash('حساب شما تایید نشده.', 'warning'); return render_template('pending.html')
    return render_template('index.html')

# Profile
@app.route('/profile/<username>')
@login_required
def profile(username):
    user = load_user(username)
    if not user: flash('کاربر پیدا نشد!', 'error'); return redirect(url_for('home'))
    movies = [m for m in load_json('movies') if m['uploader_id']==username]
    for m in movies: m['uploader'] = user
    votes = load_json('votes')
    user_votes = {m['id']: next((v['vote_type'] for v in votes if v['user_id']==current_user.username and v['movie_id']==m['id']), None) for m in movies}
    return render_template('profile.html', profile_user=user, movies=movies,
                           total_likes=sum(m['likes'] for m in movies), total_posts=len(movies),
                           total_given_likes=sum(1 for v in votes if v['user_id']==username and v['vote_type']=='like'),
                           user_votes=user_votes)

# Settings
@app.route('/settings', methods=['GET','POST'])
@login_required
def settings():
    if request.method == 'POST':
        user = current_user
        new_username = request.form.get('new_username','').lower().strip()
        if new_username and new_username != user.username:
            if os.path.exists(get_user_file(new_username)): flash('نام کاربری تکراری!', 'error'); return redirect(url_for('settings'))
            old_dir = os.path.join(upload_path, user.username); new_dir = os.path.join(upload_path, new_username)
            if os.path.exists(old_dir): os.rename(old_dir, new_dir)
            user.username = new_username; flash('نام کاربری تغییر کرد!', 'success')
        cur_pass = request.form.get('current_password',''); new_pass = request.form.get('new_password','')
        if cur_pass and new_pass:
            if check_password_hash(user.password, cur_pass): user.password = generate_password_hash(new_pass, method='pbkdf2:sha256'); flash('رمز عبور تغییر کرد!', 'success')
            else: flash('رمز فعلی اشتباه!', 'error'); return redirect(url_for('settings'))
        user.phone = request.form.get('phone', user.phone)
        user.full_name = request.form.get('full_name','').strip()
        user.field_of_study = request.form.get('field_of_study','').strip()
        user.bio = request.form.get('bio','').strip()
        file = request.files.get('profile_pic')
        if file and file.filename and allowed_file(file.filename):
            if user.profile_pic:
                old = os.path.join(upload_path, user.profile_pic)
                if os.path.exists(old): os.remove(old)
            ext = file.filename.rsplit('.',1)[1].lower(); filename = f"profile_{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(upload_path, filename)); user.profile_pic = filename
        save_user(user); flash('✅ ذخیره شد!', 'success'); return redirect(url_for('settings'))
    return render_template('settings.html')

# Search
@app.route('/search_users')
@login_required
def search_users():
    q = request.args.get('q','').lower().strip()
    users = [u for u in list_users() if q in u.username and u.approved] if q else []
    return render_template('search_users.html', users=users, query=q)

@app.route('/api/search_users')
@login_required
def api_search_users():
    q = request.args.get('q','').lower().strip()
    if len(q) < 2: return jsonify([])
    return jsonify([{'id':u.username,'username':u.username,'profile_pic':u.profile_pic}
                    for u in list_users() if q in u.username and u.approved and u.username!=current_user.username][:6])

# ================== MOVIES / AUDIOS / TEXTS (new) ==================
@app.route('/api/movies')
@login_required
def api_movies():
    movies = load_json('movies')
    for m in movies:
        uploader = load_user(m['uploader_id'])
        m['uploader'] = {
            'username': uploader.username if uploader else m['uploader_id'],
            'profile_pic': uploader.profile_pic if uploader else ''
        }
        # رأی کاربر جاری
        votes = load_json('votes')
        user_vote = next((v for v in votes if v['user_id'] == current_user.username and v['movie_id'] == m['id']), None)
        m['user_vote'] = user_vote['vote_type'] if user_vote else None
    movies.sort(key=lambda x: x['id'], reverse=True)
    return jsonify(movies)

@app.route('/api/movie/<int:movie_id>')
@login_required
def api_movie_detail(movie_id):
    movies = load_json('movies')
    movie = next((m for m in movies if m['id'] == movie_id), None)
    if not movie: return jsonify({'error':'پیدا نشد'}),404
    uploader = load_user(movie['uploader_id'])
    movie['uploader_username'] = uploader.username if uploader else 'ناشناس'
    movie['uploader_pic'] = uploader.profile_pic if uploader else ''
    return jsonify(movie)

@app.route('/play/<uploader_id>/<filename>')
@login_required
def play(uploader_id, filename):
    if not current_user.approved and not current_user.is_admin and not current_user.is_super:
        return redirect(url_for('home'))
    movie = next((m for m in load_json('movies') if m['filename']==filename and m['uploader_id']==uploader_id), None)
    if not movie: flash('فیلم پیدا نشد!', 'error'); return redirect(url_for('home'))
    movie['uploader'] = load_user(movie['uploader_id'])
    return render_template('play.html', movie=movie)

@app.route('/vote/<int:movie_id>/<vote_type>')
@login_required
def vote_movie(movie_id, vote_type):
    if vote_type not in ['like','dislike','none']: return jsonify({'error':'نامعتبر'}),400
    movies = load_json('movies'); movie = next((m for m in movies if m['id']==movie_id), None)
    if not movie: return jsonify({'error':'پیدا نشد'}),404
    votes = load_json('votes')
    existing = next((v for v in votes if v['user_id']==current_user.username and v['movie_id']==movie_id), None)
    if existing:
        if existing['vote_type']=='like': movie['likes'] = max(0, movie['likes']-1)
        else: movie['dislikes'] = max(0, movie['dislikes']-1)
        votes.remove(existing)
    if vote_type != 'none':
        votes.append({'user_id':current_user.username, 'movie_id':movie_id, 'vote_type':vote_type})
        if vote_type=='like': movie['likes']+=1
        else: movie['dislikes']+=1
    save_json('movies', movies); save_json('votes', votes)
    final = next((v for v in votes if v['user_id']==current_user.username and v['movie_id']==movie_id), None)
    return jsonify({'likes':movie['likes'],'dislikes':movie['dislikes'],'user_vote':final['vote_type'] if final else None})

@app.route('/delete_my_movie/<int:movie_id>')
@login_required
def delete_my_movie(movie_id):
    movies = load_json('movies'); movie = next((m for m in movies if m['id']==movie_id), None)
    if not movie or movie['uploader_id'] != current_user.username:
        flash('⛔ شما اجازه حذف ندارید!', 'error'); return redirect(url_for('home'))
    path = os.path.join(upload_path, current_user.username, movie['filename'])
    if os.path.exists(path): os.remove(path)
    movies.remove(movie); save_json('movies', movies)
    for k in ['votes','comments']:
        data = [x for x in load_json(k) if x['movie_id'] != movie_id]; save_json(k, data)
    flash('🗑 فیلم حذف شد!', 'success'); return redirect(request.referrer or url_for('home'))

@app.route('/admin/delete_movie/<int:movie_id>')
@login_required
@admin_required
def delete_movie(movie_id):
    movies = load_json('movies'); movie = next((m for m in movies if m['id']==movie_id), None)
    if movie:
        path = os.path.join(upload_path, movie['uploader_id'], movie['filename'])
        if os.path.exists(path): os.remove(path)
        movies.remove(movie); save_json('movies', movies); flash('فیلم حذف شد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/api/texts')
@login_required
def api_texts():
    texts = load_json('texts')
    for t in texts:
        user = load_user(t['user_id'])
        t['uploader_name'] = user.full_name or user.username if user else t['user_id']
        t['uploader_pic'] = user.profile_pic if user else ''
        votes = load_json('text_votes')
        t['likes'] = sum(1 for v in votes if v['post_id']==t['id'] and v['vote_type']=='like')
        t['dislikes'] = sum(1 for v in votes if v['post_id']==t['id'] and v['vote_type']=='dislike')
        total = t['likes']+t['dislikes']; t['popularity'] = round((t['likes']/total*10),1) if total>0 else 0
        user_vote = next((v for v in votes if v['user_id']==current_user.username and v['post_id']==t['id']), None)
        t['user_vote'] = user_vote['vote_type'] if user_vote else None
    texts.sort(key=lambda x:x['timestamp'], reverse=True)
    return jsonify(texts)

@app.route('/api/texts/add', methods=['POST'])
@login_required
def add_text():
    text = request.form.get('text','').strip()
    if not text: flash('متن نمی‌تواند خالی باشد','error'); return redirect(url_for('home'))
    texts = load_json('texts'); new_id = max([t['id'] for t in texts] or [0])+1
    texts.append({'id':new_id,'user_id':current_user.username,'text':text,'timestamp':datetime.now().isoformat()})
    save_json('texts', texts); flash('✅ پست شما منتشر شد!','success'); return redirect(url_for('home'))

@app.route('/api/texts/vote/<int:post_id>/<vote_type>')
@login_required
def vote_text(post_id, vote_type):
    if vote_type not in ['like','dislike','none']: return jsonify({'error':'نامعتبر'}),400
    votes = load_json('text_votes')
    existing = next((v for v in votes if v['user_id']==current_user.username and v['post_id']==post_id), None)
    if existing: votes.remove(existing)
    if vote_type != 'none': votes.append({'user_id':current_user.username,'post_id':post_id,'vote_type':vote_type})
    save_json('text_votes', votes)
    likes = sum(1 for v in votes if v['post_id']==post_id and v['vote_type']=='like')
    dislikes = sum(1 for v in votes if v['post_id']==post_id and v['vote_type']=='dislike')
    total = likes+dislikes; popularity = round((likes/total*10),1) if total>0 else 0
    return jsonify({'likes':likes,'dislikes':dislikes,'popularity':popularity,'user_vote':vote_type if vote_type!='none' else None})

@app.route('/api/audios')
@login_required
def api_audios():
    audios = load_json('audios')
    for a in audios:
        user = load_user(a['uploader_id'])
        a['uploader_name'] = user.full_name or user.username if user else a['uploader_id']
        a['uploader_pic'] = user.profile_pic if user else ''
        votes = load_json('audio_votes')
        a['likes'] = sum(1 for v in votes if v['post_id']==a['id'] and v['vote_type']=='like')
        a['dislikes'] = sum(1 for v in votes if v['post_id']==a['id'] and v['vote_type']=='dislike')
        total = a['likes']+a['dislikes']; a['popularity'] = round((a['likes']/total*10),1) if total>0 else 0
        user_vote = next((v for v in votes if v['user_id']==current_user.username and v['post_id']==a['id']), None)
        a['user_vote'] = user_vote['vote_type'] if user_vote else None
    audios.sort(key=lambda x:x['timestamp'], reverse=True)
    return jsonify(audios)

@app.route('/api/audios/vote/<int:post_id>/<vote_type>')
@login_required
def vote_audio(post_id, vote_type):
    if vote_type not in ['like','dislike','none']: return jsonify({'error':'نامعتبر'}),400
    votes = load_json('audio_votes')
    existing = next((v for v in votes if v['user_id']==current_user.username and v['post_id']==post_id), None)
    if existing: votes.remove(existing)
    if vote_type != 'none': votes.append({'user_id':current_user.username,'post_id':post_id,'vote_type':vote_type})
    save_json('audio_votes', votes)
    likes = sum(1 for v in votes if v['post_id']==post_id and v['vote_type']=='like')
    dislikes = sum(1 for v in votes if v['post_id']==post_id and v['vote_type']=='dislike')
    total = likes+dislikes; popularity = round((likes/total*10),1) if total>0 else 0
    return jsonify({'likes':likes,'dislikes':dislikes,'popularity':popularity,'user_vote':vote_type if vote_type!='none' else None})

@app.route('/upload', methods=['GET','POST'])
@login_required
def upload_movie():
    if not current_user.approved and not current_user.is_admin and not current_user.is_super:
        flash('دسترسی غیرمجاز!', 'error'); return redirect(url_for('home'))
    if request.method == 'POST':
        file = request.files.get('movie'); title = request.form.get('title','').strip()
        caption = request.form.get('caption','').strip()
        if not file or file.filename == '': flash('فایلی انتخاب نشده!', 'error'); return redirect(url_for('upload_movie'))
        original_name = title or file.filename; ext = file.filename.rsplit('.',1)[1].lower()
        if allowed_movie(file.filename):
            filename = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(upload_path, current_user.username, filename))
            movies = load_json('movies'); new_id = max([m['id'] for m in movies] or [0])+1
            movies.append({'id':new_id,'filename':filename,'original_name':original_name,'caption':caption,
                           'uploader_id':current_user.username,'likes':0,'dislikes':0,'timestamp':datetime.now().isoformat()})
            save_json('movies', movies); flash('فیلم آپلود شد!', 'success')
        elif allowed_audio(file.filename):
            filename = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(upload_path, current_user.username, filename))
            audios = load_json('audios'); new_id = max([a['id'] for a in audios] or [0])+1
            audios.append({'id':new_id,'filename':filename,'original_name':original_name,'caption':caption,
                           'uploader_id':current_user.username,'timestamp':datetime.now().isoformat()})
            save_json('audios', audios); flash('آهنگ آپلود شد!', 'success')
        elif allowed_file(file.filename):
            filename = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(upload_path, current_user.username, filename))
            images = load_json('images')
            new_id = max([img['id'] for img in images] or [0]) + 1
            images.append({
                'id': new_id,
                'filename': filename,
                'original_name': original_name,
                'caption': caption,
                'uploader_id': current_user.username,
                'timestamp': datetime.now().isoformat()
            })
            save_json('images', images)
            flash('🖼️ عکس با موفقیت آپلود شد!', 'success')
        else: flash('فرمت پشتیبانی نمی‌شود.', 'error'); return redirect(url_for('upload_movie'))
        return redirect(url_for('home'))
    return render_template('upload.html')

# ================== REMAINING (ADMIN, DORMS, CLASSES...) ==================
# (در اینجا بقیه مسیرها از نسخه‌های قبلی شما وجود دارد – admin, dorms, classes, super, special…)
# به دلیل طولانی بودن حذف شد، اما در فایل اصلی هست.

# ==================== مدیریت کلاس‌ها ====================
@app.route('/classes')
@login_required
def classes():
    if not current_user.approved and not current_user.is_admin and not current_user.is_super:
        flash('حساب شما تایید نشده.', 'warning')
        return redirect(url_for('home'))
    return render_template('classes.html')

@app.route('/api/classes')
@login_required
def api_classes_list():
    return jsonify(load_json('classes'))

@app.route('/api/classes/add', methods=['POST'])
@login_required
@admin_required
def api_classes_add():
    name = request.form.get('name', '').strip()
    professor = request.form.get('professor', '').strip()
    date_persian = request.form.get('date_persian', '').strip()
    time_range = request.form.get('time_range', '').strip()
    
    if not all([name, professor, date_persian, time_range]):
        flash('❌ همه فیلدها الزامی هستند.', 'error')
        return redirect(url_for('classes'))
    
    classes = load_json('classes')
    new_id = max([c['id'] for c in classes] or [0]) + 1
    
    new_class = {
        'id': new_id,
        'name': name,
        'professor': professor,
        'date_persian': date_persian,
        'time_range': time_range,
        'status': 'active',
        'created_by': current_user.username,
        'created_at': datetime.now().isoformat()
    }
    
    classes.append(new_class)
    save_json('classes', classes)
    flash(f'✅ کلاس «{name}» با موفقیت اضافه شد.', 'success')
    return redirect(url_for('classes'))

@app.route('/api/classes/delete/<int:class_id>', methods=['POST'])
@login_required
@admin_required
def api_classes_delete(class_id):
    classes = load_json('classes')
    cls = next((c for c in classes if c['id'] == class_id), None)
    if cls:
        classes.remove(cls)
        save_json('classes', classes)
        flash(f'🗑 کلاس حذف شد.', 'success')
    return redirect(url_for('classes'))

@app.route('/dorms')
@login_required
def dorms():
    if not current_user.approved and not current_user.is_admin and not current_user.is_super:
        flash('حساب شما تایید نشده.', 'warning')
        return redirect(url_for('home'))
    rooms = load_json('rooms')
    return render_template('dorms.html', rooms=rooms)


@app.route('/dorms/create', methods=['POST'])
@login_required
@admin_required
def create_room():
    name = request.form.get('room_name', '').strip()
    if not name:
        flash('نام الزامی است.', 'error')
        return redirect(url_for('dorms'))
    rooms = load_json('rooms')
    if any(r['name'] == name for r in rooms):
        flash('تکراری.', 'error')
        return redirect(url_for('dorms'))
    new_id = max([r['id'] for r in rooms] or [0]) + 1
    rooms.append({'id': new_id, 'name': name, 'representative': None, 'members': []})
    save_json('rooms', rooms)
    flash(f'اتاق «{name}» ساخته شد.', 'success')
    return redirect(url_for('dorms'))

@app.route('/dorms/<int:room_id>')
@login_required
def room_detail(room_id):
    room = get_room_by_id(room_id)
    if not room:
        flash('اتاق پیدا نشد.', 'error')
        return redirect(url_for('dorms'))
    is_member = current_user.is_admin or any(m['username'] == current_user.username for m in room.get('members', []))
    today = date.today().isoformat()
    problems_with_response = [p for p in load_json('problems') if p['room_id'] == room_id and p['status'] != 'pending']
    attendance = load_json('attendance')
    today_att = [a for a in attendance if a['room_id'] == room_id and a['date'] == today]
    shopping_items = load_json(f'shopping/{room_id}')
    return render_template('room.html', room=room, is_member=is_member, today=today,
                           problems_with_response=problems_with_response,
                           today_attendance=today_att, shopping_items=shopping_items)

@app.route('/dorms/<int:room_id>/delete')
@login_required
@admin_required
def delete_room(room_id):
    rooms = load_json('rooms')
    room = next((r for r in rooms if r['id'] == room_id), None)
    if room:
        rooms.remove(room)
        save_json('rooms', rooms)
        # حذف فایل‌های چت و خرید مربوطه
        chat_file = os.path.join(data_path, 'chat', f'{room_id}.json')
        if os.path.exists(chat_file):
            os.remove(chat_file)
        shop_file = os.path.join(data_path, 'shopping', f'{room_id}.json')
        if os.path.exists(shop_file):
            os.remove(shop_file)
        flash(f'اتاق «{room["name"]}» حذف شد.', 'success')

@app.route('/dorms/<int:room_id>/add_member', methods=['POST'])
@login_required
@admin_required
def add_member(room_id):
    room = get_room_by_id(room_id)
    if not room:
        flash('اتاق پیدا نشد.', 'error')
        return redirect(url_for('dorms'))
    username = request.form.get('username', '').lower().strip()
    if not load_user(username):
        flash('کاربری با این نام وجود ندارد.', 'error')
        return redirect(url_for('dorms'))
    if any(m['username'] == username for m in room['members']):
        flash('این کاربر قبلاً عضو اتاق است.', 'warning')
        return redirect(url_for('dorms'))
    room['members'].append({'username': username})
    rooms = load_json('rooms')
    for r in rooms:
        if r['id'] == room_id:
            r['members'] = room['members']
            break
    save_json('rooms', rooms)
    flash(f'{username} به اتاق اضافه شد.', 'success')
    return redirect(url_for('dorms'))

@app.route('/dorms/<int:room_id>/remove_member/<username>')
@login_required
@admin_required
def remove_member(room_id, username):
    room = get_room_by_id(room_id)
    if not room:
        flash('اتاق پیدا نشد.', 'error')
        return redirect(url_for('dorms'))
    room['members'] = [m for m in room['members'] if m['username'] != username]
    if room.get('representative') == username:
        room['representative'] = None
    rooms = load_json('rooms')
    for r in rooms:
        if r['id'] == room_id:
            r['members'] = room['members']
            r['representative'] = room['representative']
            break
    save_json('rooms', rooms)
    flash(f'کاربر {username} از اتاق حذف شد.', 'success')
    return redirect(url_for('dorms'))

@app.route('/dorms/<int:room_id>/set_rep', methods=['POST'])
@login_required
@admin_required
def set_representative(room_id):
    room = get_room_by_id(room_id)
    if not room:
        flash('اتاق پیدا نشد.', 'error')
        return redirect(url_for('dorms'))
    rep_username = request.form.get('rep_username', '').strip()
    if rep_username:
        if not any(m['username'] == rep_username for m in room['members']):
            flash('کاربر ابتدا باید عضو اتاق باشد.', 'error')
            return redirect(url_for('dorms'))
    rooms = load_json('rooms')
    for r in rooms:
        if r['id'] == room_id:
            r['representative'] = rep_username if rep_username else None
            break
    save_json('rooms', rooms)
    flash('نماینده اتاق به‌روزرسانی شد.', 'success')
    return redirect(url_for('dorms'))

@app.route('/dorms/<int:room_id>/chat')
@login_required
@room_member_required
def chat_room(room_id):
    room = get_room_by_id(room_id)
    return render_template('chat.html', room=room)

@app.route('/dorms/<int:room_id>/chat/send', methods=['POST'])
@login_required
@room_member_required
def chat_send(room_id):
    text = request.form.get('text', '').strip()
    if not text:
        return jsonify({'error': 'پیام خالی'}), 400
    messages = load_json(f'chat/{room_id}')
    messages.append({
        'sender': current_user.username,
        'text': text,
        'timestamp': datetime.now().strftime('%H:%M')
    })
    save_json(f'chat/{room_id}', messages)
    return jsonify({'success': True})

@app.route('/dorms/<int:room_id>/chat/messages_json')
@login_required
@room_member_required
def chat_messages_json(room_id):
    messages = load_json(f'chat/{room_id}')
    return jsonify(messages)

@app.route('/dorms/<int:room_id>/report', methods=['GET', 'POST'])
@login_required
@room_member_required
def report_problem(room_id):
    room = get_room_by_id(room_id)
    if request.method == 'POST':
        description = request.form.get('description', '').strip()
        if not description:
            flash('توضیحات الزامی است.', 'error')
            return redirect(url_for('report_problem', room_id=room_id))
        image_file = request.files.get('image')
        image_filename = None
        if image_file and image_file.filename and allowed_file(image_file.filename):
            ext = image_file.filename.rsplit('.', 1)[1].lower()
            image_filename = f"problem_{uuid.uuid4().hex}.{ext}"
            image_file.save(os.path.join(problem_upload_path, image_filename))
        problems = load_json('problems')
        new_id = max([p['id'] for p in problems] or [0]) + 1
        problems.append({
            'id': new_id,
            'room_id': room_id,
            'user_id': current_user.username,
            'description': description,
            'image': image_filename,
            'status': 'pending',
            'admin_response': None,
            'responded_at': None,
            'timestamp': datetime.now().isoformat()
        })
        save_json('problems', problems)
        flash('✅ گزارش ثبت شد.', 'success')
        return redirect(url_for('room_detail', room_id=room_id))
    return render_template('report.html', room=room)

@app.route('/dorms/<int:room_id>/my_problems')
@login_required
@room_member_required
def my_problems(room_id):
    room = get_room_by_id(room_id)
    problems = load_json('problems')
    if current_user.is_admin:
        reports = [p for p in problems if p['room_id'] == room_id]
    else:
        reports = [p for p in problems if p['room_id'] == room_id and p['user_id'] == current_user.username]
    reports.sort(key=lambda x: x['timestamp'], reverse=True)
    return render_template('my_problems.html', room=room, reports=reports)

@app.route('/dorms/<int:room_id>/attendance')
@login_required
@room_member_required
def mark_attendance(room_id):
    today_str = date.today().isoformat()
    attendance = load_json('attendance')
    existing = next((a for a in attendance if a['user_id'] == current_user.username and a['room_id'] == room_id and a['date'] == today_str), None)
    if existing:
        flash('✅ شما قبلاً امروز حضور خود را ثبت کرده‌اید.', 'info')
    else:
        attendance.append({'user_id': current_user.username, 'room_id': room_id, 'date': today_str})
        save_json('attendance', attendance)
        flash('✅ حضور شما با موفقیت ثبت شد!', 'success')
    return redirect(url_for('room_detail', room_id=room_id))

@app.route('/dorms/<int:room_id>/add_item', methods=['POST'])
@login_required
@room_member_required
def add_shopping_item(room_id):
    text = request.form.get('item_text', '').strip()
    if text:
        items = load_json(f'shopping/{room_id}')
        items.append({
            'text': text,
            'added_by': current_user.username,
            'completed': False,
            'completed_by': None,
            'created_at': datetime.now().isoformat()
        })
        save_json(f'shopping/{room_id}', items)
        flash('✅ آیتم به لیست نیازها اضافه شد.', 'success')
    return redirect(url_for('room_detail', room_id=room_id))


@app.route('/admin/approve/<username>')
@login_required
@admin_required
def approve_user(username):
    u = load_user(username)
    if u:
        u.approved = True
        save_user(u)
        flash(f'کاربر {username} تایید شد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin/reject/<username>')
@login_required
@admin_required
def reject_user(username):
    u = load_user(username)
    if u:
        u.approved = False
        save_user(u)
        flash(f'کاربر {username} رد شد!', 'error')
    return redirect(url_for('admin_panel'))

@app.route('/admin/delete/<username>')
@login_required
@admin_required
def delete_user(username):
    if username == current_user.username:
        flash('نمی‌توانید خودتان را حذف کنید.', 'error')
        return redirect(url_for('admin_panel'))
    u = load_user(username)
    if u and not u.is_admin:
        user_dir = os.path.join(upload_path, username)
        if os.path.exists(user_dir):
            shutil.rmtree(user_dir)
        movies = [m for m in load_json('movies') if m['uploader_id'] != username]
        save_json('movies', movies)
        follows = [f for f in load_json('follows') if f['follower'] != username and f['followed'] != username]
        save_json('follows', follows)
        flash(f'کاربر {username} حذف شد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin/make_admin/<username>')
@login_required
@admin_required
def make_admin(username):
    u = load_user(username)
    if u:
        u.is_admin = True
        u.approved = True
        save_user(u)
        flash(f'کاربر {username} ادمین شد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin/remove_admin/<username>')
@login_required
@admin_required
def remove_admin(username):
    if username == 'erfannajafi':
        flash('نمی‌توانید ادمین اصلی را حذف کنید.', 'error')
        return redirect(url_for('admin_panel'))
    u = load_user(username)
    if u:
        u.is_admin = False
        save_user(u)
        flash(f'ادمینی کاربر {username} حذف شد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin/reset_password/<username>', methods=['POST'])
@login_required
@admin_required
def reset_password(username):
    u = load_user(username)
    pw = request.form.get('new_password')
    if u and pw:
        u.password = generate_password_hash(pw, method='pbkdf2:sha256')
        save_user(u)
        flash(f'رمز عبور کاربر {username} تغییر کرد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin')
@login_required
@admin_required
def admin_panel():
    users = list_users()
    movies = load_json('movies')
    for m in movies:
        m['uploader'] = load_user(m['uploader_id'])
    rooms = load_json('rooms')
    problems = load_json('problems')
    pending_count = sum(1 for p in problems if p['status'] == 'pending')
    return render_template('admin.html', users=users, movies=movies, rooms=rooms, pending_problems_count=pending_count)

@app.route('/special')
@login_required
def special_home():
    if not current_user.is_super:
        flash('شما کاربر ویژه نیستید.', 'error')
        return redirect(url_for('home'))
    return render_template('special.html')

@app.route('/profile/<username>/followers')
@login_required
def followers_list(username):
    user = load_user(username)
    if not user:
        flash('کاربر پیدا نشد!', 'error')
        return redirect(url_for('home'))
    follows = load_json('follows')
    follower_usernames = [f['follower'] for f in follows if f['followed'] == username]
    followers = [load_user(u) for u in follower_usernames if load_user(u)]
    return render_template('follow_list.html', user=user, list_type='followers', users=followers)

@app.route('/profile/<username>/following')
@login_required
def following_list(username):
    user = load_user(username)
    if not user:
        flash('کاربر پیدا نشد!', 'error')
        return redirect(url_for('home'))
    follows = load_json('follows')
    following_usernames = [f['followed'] for f in follows if f['follower'] == username]
    following = [load_user(u) for u in following_usernames if load_user(u)]
    return render_template('follow_list.html', user=user, list_type='following', users=following)

@app.route('/admin/problems')
@login_required
@admin_required
def admin_problems():
    rooms_with_problems = load_json('rooms')
    all_reports = load_json('problems')
    return render_template('admin_problems.html', rooms_with_problems=rooms_with_problems, all_reports=all_reports)

@app.route('/admin/super')
@login_required
def admin_super():
    if current_user.username != 'erfannajafi':
        flash('فقط ادمین اصلی مجاز است.', 'error')
        return redirect(url_for('admin_panel'))
    users = list_users()
    super_paths = load_json('super_paths')
    return render_template('admin_super.html', users=users, super_paths=super_paths)

@app.route('/admin/super/create', methods=['POST'])
@login_required
def admin_super_create():
    if current_user.username != 'erfannajafi':
        return redirect(url_for('admin_panel'))
    username = request.form.get('username', '').lower().strip()
    password = request.form.get('password', '')
    if not username or not password:
        flash('نام کاربری و رمز عبور الزامی است.', 'error')
        return redirect(url_for('admin_super'))
    if load_user(username):
        flash('این نام کاربری وجود دارد.', 'error')
        return redirect(url_for('admin_super'))
    user = User(username=username, password=generate_password_hash(password, method='pbkdf2:sha256'),
                approved=True, is_admin=False, is_super=True)
    save_user(user)
    os.makedirs(os.path.join(upload_path, username), exist_ok=True)
    flash(f'کاربر ویژه {username} ساخته شد.', 'success')
    return redirect(url_for('admin_super'))

@app.route('/admin/super/toggle/<username>')
@login_required
def admin_super_toggle(username):
    if current_user.username != 'erfannajafi':
        return redirect(url_for('admin_panel'))
    user = load_user(username)
    if not user:
        flash('کاربر یافت نشد.', 'error')
        return redirect(url_for('admin_super'))
    user.is_super = not user.is_super
    save_user(user)
    if not user.is_super:
        paths = load_json('super_paths')
        if username in paths:
            del paths[username]
            save_json('super_paths', paths)
    flash(f'وضعیت ویژه {username} تغییر کرد.', 'success')
    return redirect(url_for('admin_super'))

@app.route('/admin/super/paths/<username>', methods=['GET', 'POST'])
@login_required
def admin_super_paths(username):
    if current_user.username != 'erfannajafi':
        return redirect(url_for('admin_panel'))
    user = load_user(username)
    if not user or not user.is_super:
        flash('کاربر ویژه نامعتبر.', 'error')
        return redirect(url_for('admin_super'))
    paths = load_json('super_paths')
    current_paths = paths.get(username, [])
    if request.method == 'POST':
        new_path = request.form.get('path', '').strip()
        if new_path and os.path.isdir(new_path):
            if new_path not in current_paths:
                current_paths.append(new_path)
                paths[username] = current_paths
                save_json('super_paths', paths)
                flash('مسیر اضافه شد.', 'success')
            else:
                flash('این مسیر قبلاً اضافه شده.', 'warning')
        else:
            flash('مسیر معتبر نیست.', 'error')
        return redirect(url_for('admin_super_paths', username=username))
    return render_template('admin_super_paths.html', user=user, paths=current_paths)

@app.route('/admin/super/paths/<username>/delete', methods=['POST'])
@login_required
def admin_super_paths_delete(username):
    if current_user.username != 'erfannajafi':
        return redirect(url_for('admin_panel'))
    path_to_delete = request.form.get('path', '')
    paths = load_json('super_paths')
    current_paths = paths.get(username, [])
    if path_to_delete in current_paths:
        current_paths.remove(path_to_delete)
        paths[username] = current_paths
        save_json('super_paths', paths)
        flash('مسیر حذف شد.', 'success')
    return redirect(url_for('admin_super_paths', username=username))

@app.route('/api/texts/delete/<int:post_id>', methods=['POST'])
@login_required
def delete_text(post_id):
    texts = load_json('texts')
    text = next((t for t in texts if t['id'] == post_id), None)
    if not text:
        return jsonify({'success': False, 'error': 'پست پیدا نشد'}), 404
    if text['user_id'] != current_user.username and not current_user.is_admin:
        return jsonify({'success': False, 'error': 'دسترسی غیرمجاز'}), 403
    texts.remove(text)
    save_json('texts', texts)
    # حذف رأی‌های مربوطه
    votes = load_json('text_votes')
    votes = [v for v in votes if v['post_id'] != post_id]
    save_json('text_votes', votes)
    return jsonify({'success': True})

@app.route('/api/special/files')
@login_required
def api_special_files():
    if not current_user.is_super:
        return jsonify([])
    
    file_type = request.args.get('type', 'video')
    paths = load_json('super_paths').get(current_user.username, [])
    
    if not paths:
        return jsonify([])
    
    files = []
    video_exts = {'.mp4', '.webm', '.ogg', '.mkv'}
    image_exts = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'}
    doc_exts = {'.pdf', '.doc', '.docx', '.txt', '.xls', '.xlsx', '.ppt', '.pptx'}
    
    for base_path in paths:
        if not os.path.exists(base_path):
            continue
        
        # پیمایش همه فایل‌ها در مسیر و زیرمسیرها
        for root, dirs, filenames in os.walk(base_path):
            for fname in filenames:
                ext = os.path.splitext(fname)[1].lower()
                full_path = os.path.join(root, fname)
                
                # ساخت URL نسبی برای دسترسی از طریق مرورگر
                relative_path = full_path.replace('\\', '/')
                
                if file_type == 'video' and ext in video_exts:
                    files.append({
                        'name': fname,
                        'path': full_path,
                        'type': 'video',
                        'url': f'/special/file?path={full_path}'
                    })
                elif file_type == 'image' and ext in image_exts:
                    files.append({
                        'name': fname,
                        'path': full_path,
                        'type': 'image',
                        'url': f'/special/file?path={full_path}'
                    })
                elif file_type == 'document' and ext in doc_exts:
                    files.append({
                        'name': fname,
                        'path': full_path,
                        'type': 'document',
                        'url': f'/special/file?path={full_path}'
                    })
    
    return jsonify(files)

@app.route('/special/file')
@login_required
def serve_special_file():
    if not current_user.is_super:
        return 'غیرمجاز', 403
    
    file_path = request.args.get('path', '')
    if not file_path or not os.path.exists(file_path):
        return 'فایل پیدا نشد', 404
    
    # بررسی امنیتی: مسیر باید زیرمجموعه مسیرهای مجاز کاربر باشد
    allowed_paths = load_json('super_paths').get(current_user.username, [])
    file_path_normalized = os.path.normpath(file_path).lower()
    
    allowed = False
    for allowed_path in allowed_paths:
        allowed_normalized = os.path.normpath(allowed_path).lower()
        if file_path_normalized.startswith(allowed_normalized):
            allowed = True
            break
    
    if not allowed:
        return 'دسترسی غیرمجاز', 403
    
    return send_file(file_path, as_attachment=False, conditional=True)

@app.route('/delete_my_audio/<int:audio_id>')
@login_required
def delete_my_audio(audio_id):
    audios = load_json('audios')
    audio = next((a for a in audios if a['id'] == audio_id), None)
    if not audio or audio['uploader_id'] != current_user.username:
        flash('⛔ شما اجازه حذف این آهنگ را ندارید!', 'error')
        return redirect(request.referrer or url_for('home'))
    
    # حذف فایل از روی دیسک
    file_path = os.path.join(upload_path, current_user.username, audio['filename'])
    if os.path.exists(file_path):
        os.remove(file_path)
    
    # حذف از دیتابیس
    audios.remove(audio)
    save_json('audios', audios)
    
    # حذف رأی‌های مربوطه
    votes = load_json('audio_votes')
    votes = [v for v in votes if v['post_id'] != audio_id]
    save_json('audio_votes', votes)
    
    flash('🗑 آهنگ با موفقیت حذف شد!', 'success')
    return redirect(request.referrer or url_for('home'))

@app.route('/admin/delete_audio/<int:audio_id>')
@login_required
@admin_required
def delete_audio(audio_id):
    audios = load_json('audios')
    audio = next((a for a in audios if a['id'] == audio_id), None)
    if audio:
        # حذف فایل از روی دیسک
        file_path = os.path.join(upload_path, audio['uploader_id'], audio['filename'])
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # حذف از دیتابیس
        audios.remove(audio)
        save_json('audios', audios)
        
        # حذف رأی‌های مربوطه
        votes = load_json('audio_votes')
        votes = [v for v in votes if v['post_id'] != audio_id]
        save_json('audio_votes', votes)
        
        flash('🗑 آهنگ حذف شد!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/api/movie/<int:movie_id>/comments')
@login_required
def api_movie_comments(movie_id):
    comments = load_json('comments')
    movie_comments = [c for c in comments if c['movie_id'] == movie_id]
    movie_comments.sort(key=lambda x: x['created_at'])
    result = []
    for c in movie_comments:
        user = load_user(c['user_id'])
        result.append({
            'id': c['id'],
            'text': c['text'],
            'user_id': c['user_id'],
            'profile_pic': user.profile_pic if user else '',
            'parent_id': c.get('parent_id'),
            'created_at': c['created_at'][:19] if c.get('created_at') else ''
        })
    return jsonify(result)

@app.route('/admin/problem/<int:report_id>/json')
@login_required
@admin_required
def problem_json(report_id):
    problems = load_json('problems')
    report = next((p for p in problems if p['id'] == report_id), None)
    if not report:
        return jsonify({'error': 'یافت نشد'}), 404
    
    user = load_user(report['user_id'])
    room = get_room_by_id(report['room_id'])
    
    return jsonify({
        'id': report['id'],
        'description': report['description'],
        'image': url_for('static', filename='uploads/problems/' + report['image']) if report.get('image') else None,
        'status': report['status'],
        'admin_response': report.get('admin_response'),
        'username': user.username if user else 'ناشناس',
        'room_name': room['name'] if room else 'نامشخص',
        'timestamp': report['timestamp'][:16] if 'timestamp' in report else ''
    })

@app.route('/admin/problem/<int:report_id>/respond', methods=['POST'])
@login_required
@admin_required
def respond_problem(report_id):
    problems = load_json('problems')
    report = next((p for p in problems if p['id'] == report_id), None)
    if not report:
        flash('گزارش پیدا نشد.', 'error')
        return redirect(url_for('admin_problems'))
    
    action = request.form.get('action')
    if action == 'accept':
        report['status'] = 'accepted'
        report['admin_response'] = '✅ مشکل شما بررسی شد و به زودی این مشکل مرتفع خواهد شد.'
    elif action == 'reject':
        report['status'] = 'rejected'
        report['admin_response'] = '❌ مشکل شما بررسی شد اما توسط بخش مسئول رد شده است.'
    else:
        flash('عملیات نامعتبر.', 'error')
        return redirect(url_for('admin_problems'))
    
    report['responded_at'] = datetime.now().isoformat()
    save_json('problems', problems)
    flash('✅ پاسخ شما ثبت شد و به اتاق مربوطه ارسال گردید.', 'success')
    return redirect(url_for('admin_problems'))

@app.route('/dorms/<int:room_id>/delete_problem/<int:report_id>')
@login_required
@room_member_required
def delete_problem(room_id, report_id):
    problems = load_json('problems')
    report = next((p for p in problems if p['id'] == report_id and p['room_id'] == room_id), None)
    if not report:
        flash('گزارش پیدا نشد.', 'error')
        return redirect(url_for('room_detail', room_id=room_id))
    
    if report['user_id'] != current_user.username and not current_user.is_admin:
        flash('⛔ شما اجازه حذف این گزارش را ندارید.', 'error')
        return redirect(url_for('my_problems', room_id=room_id))
    
    # حذف فایل عکس اگر وجود دارد
    if report.get('image'):
        img_path = os.path.join(problem_upload_path, report['image'])
        if os.path.exists(img_path):
            os.remove(img_path)
    
    problems.remove(report)
    save_json('problems', problems)
    flash('🗑 گزارش با موفقیت حذف شد.', 'success')
    return redirect(url_for('my_problems', room_id=room_id))

# ==================== عکس‌ها ====================
@app.route('/api/images')
@login_required
def api_images():
    images = load_json('images')
    for img in images:
        uploader = load_user(img['uploader_id'])
        img['uploader'] = {
            'username': uploader.username if uploader else img['uploader_id'],
            'profile_pic': uploader.profile_pic if uploader else ''
        }
    images.sort(key=lambda x: x['id'], reverse=True)
    return jsonify(images)

@app.route('/delete_my_image/<int:image_id>')
@login_required
def delete_my_image(image_id):
    images = load_json('images')
    image = next((img for img in images if img['id'] == image_id), None)
    if not image or image['uploader_id'] != current_user.username:
        flash('⛔ شما اجازه حذف این عکس را ندارید!', 'error')
        return redirect(request.referrer or url_for('home'))
    file_path = os.path.join(upload_path, current_user.username, image['filename'])
    if os.path.exists(file_path):
        os.remove(file_path)
    images.remove(image)
    save_json('images', images)
    flash('🗑 عکس با موفقیت حذف شد!', 'success')
    return redirect(request.referrer or url_for('home'))

@app.route('/api/class_groups/add', methods=['POST'])
@login_required
@admin_required
def api_class_groups_add():
    name = request.form.get('name', '').strip()
    entry_info = request.form.get('entry_info', '').strip()
    if not name:
        flash('❌ نام گروه الزامی است.', 'error')
        return redirect(url_for('classes'))
    
    groups = load_json('class_groups')
    
    # اگه اشتباهی دیکشنری بود، تبدیل به لیست کن
    if isinstance(groups, dict):
        groups = []
    
    new_id = max([g['id'] for g in groups] or [0]) + 1
    groups.append({
        'id': new_id,
        'name': name,
        'entry_info': entry_info,
        'members': [],
        'representatives': [],
        'created_by': current_user.username,
        'created_at': datetime.now().isoformat()
    })
    save_json('class_groups', groups)
    flash(f'✅ گروه «{name}» ساخته شد.', 'success')
    return redirect(url_for('classes'))

if __name__ == '__main__':
    if not os.path.exists(get_user_file('erfannajafi')):
        admin = User(username='erfannajafi', password=generate_password_hash('12345678', method='pbkdf2:sha256'),
                     approved=True, is_admin=True, phone='09123456789', full_name='عرفان نجفی', field_of_study='مدیر سیستم')
        save_user(admin); print("✅ ادمین اصلی ساخته شد!")
    all_files = ['movies','votes','comments','follows','rooms','problems','attendance','phone_visibility',
                 'super_paths','online_status','classes','class_groups',
                 'texts','text_votes','text_comments','audios','audio_votes','audio_comments' , 'images']
    for name in all_files:
        if not os.path.exists(os.path.join(data_path, f'{name}.json')):
            save_json(name, {} if name in ('super_paths','class_groups') else [])
    app.run(debug=True, host='0.0.0.0', port=5000)