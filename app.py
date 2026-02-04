from flask import Flask, jsonify, request, session, send_file, send_from_directory
from flask_cors import CORS
import json
import os
from datetime import datetime
import uuid

app = Flask(__name__, static_folder='static', static_url_path='')
app.secret_key = os.environ.get('SECRET_KEY', 'skillswap-secret-key-2024')
CORS(app, supports_credentials=True)

DB_FILE = 'data.json'

def init_database():
    if not os.path.exists(DB_FILE):
        default_data = {
            "users": [],
            "requests": [],
            "stats": {"total_members": 0, "skill_exchanges": 0, "active_today": 0}
        }
        save_database(default_data)

def load_database():
    try:
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    except:
        init_database()
        return load_database()

def save_database(data):
    with open(DB_FILE, 'w') as f:
        json.dump(data, f, indent=2)

# ========== ROUTES ==========
@app.route('/')
def home():
    return send_file('index.html')

@app.route('/dashboard')
def dashboard():
    return send_file('dashboard.html')

@app.route('/static/<path:path>')
def serve_static(path):
    return send_from_directory('static', path)

# ========== API ROUTES ==========
@app.route('/api/health')
def health():
    return jsonify({"status": "ok", "message": "SkillSwap API Running 🚀"})

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    username = data.get('username', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '')
    
    if not username or not email or not password:
        return jsonify({'error': 'All fields required'}), 400
    
    db = load_database()
    
    if any(u['email'] == email for u in db['users']):
        return jsonify({'error': 'Email already exists'}), 400
    
    new_user = {
        'id': str(uuid.uuid4()),
        'username': username,
        'email': email,
        'password': password,
        'skills': data.get('skills', []),
        'rating': 5.0,
        'helps_given': 0,
        'credits': 10,
        'location': data.get('location', ''),
        'created_at': datetime.now().isoformat()
    }
    
    db['users'].append(new_user)
    db['stats']['total_members'] = len(db['users'])
    save_database(db)
    
    session['user_id'] = new_user['id']
    
    # Remove password from response
    user_response = new_user.copy()
    user_response.pop('password')
    
    return jsonify({'success': True, 'user': user_response})

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    email = data.get('email', '').strip()
    password = data.get('password', '')
    
    db = load_database()
    user = next((u for u in db['users'] if u['email'] == email and u['password'] == password), None)
    
    if not user:
        return jsonify({'error': 'Invalid credentials'}), 401
    
    session['user_id'] = user['id']
    
    # Remove password from response
    user_response = user.copy()
    user_response.pop('password')
    
    return jsonify({'success': True, 'user': user_response})

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True})

@app.route('/api/current-user')
def get_current_user():
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401
    
    db = load_database()
    user = next((u for u in db['users'] if u['id'] == session['user_id']), None)
    
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    user_data = user.copy()
    user_data.pop('password', None)
    return jsonify({'user': user_data})

@app.route('/api/requests', methods=['GET'])
def get_requests():
    db = load_database()
    user_id = session.get('user_id')
    
    requests = db['requests'][-20:][::-1]  # Last 20, newest first
    
    for req in requests:
        creator = next((u for u in db['users'] if u['id'] == req.get('created_by_id')), None)
        if creator:
            req['created_by'] = creator['username']
        else:
            req['created_by'] = 'Unknown'
        
        req['is_creator'] = req.get('created_by_id') == user_id
        req['already_offered'] = False
        
        if 'offers' in req and user_id:
            req['already_offered'] = any(offer.get('user_id') == user_id for offer in req['offers'])
    
    return jsonify({'requests': requests})

@app.route('/api/requests', methods=['POST'])
def create_request():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    data = request.json
    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    category = data.get('category', '').strip()
    
    if not title or not description or not category:
        return jsonify({'error': 'All fields required'}), 400
    
    db = load_database()
    user_id = session['user_id']
    
    user = next((u for u in db['users'] if u['id'] == user_id), None)
    if not user or user.get('credits', 0) < 1:
        return jsonify({'error': 'No credits available'}), 400
    
    user['credits'] -= 1
    
    new_request = {
        'id': str(uuid.uuid4()),
        'title': title,
        'description': description,
        'category': category,
        'created_by': user['username'],
        'created_by_id': user_id,
        'created_at': datetime.now().isoformat(),
        'status': 'open',
        'offers': []
    }
    
    db['requests'].append(new_request)
    db['stats']['skill_exchanges'] += 1
    save_database(db)
    
    return jsonify({'success': True, 'request': new_request})

@app.route('/api/requests/<request_id>/offer', methods=['POST'])
def offer_help(request_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    db = load_database()
    user_id = session['user_id']
    
    user = next((u for u in db['users'] if u['id'] == user_id), None)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    request_item = next((r for r in db['requests'] if r['id'] == request_id), None)
    if not request_item:
        return jsonify({'error': 'Request not found'}), 404
    
    if request_item.get('created_by_id') == user_id:
        return jsonify({'error': 'Cannot offer help to your own request'}), 400
    
    if 'offers' not in request_item:
        request_item['offers'] = []
    
    if any(offer.get('user_id') == user_id for offer in request_item['offers']):
        return jsonify({'error': 'You already offered help for this request'}), 400
    
    offer = {
        'id': str(uuid.uuid4()),
        'user_id': user_id,
        'username': user['username'],
        'message': request.json.get('message', 'I can help with this!'),
        'created_at': datetime.now().isoformat(),
        'status': 'pending'
    }
    
    request_item['offers'].append(offer)
    user['helps_given'] = user.get('helps_given', 0) + 1
    
    if request_item.get('status') == 'open':
        request_item['status'] = 'offer_received'
    
    save_database(db)
    
    return jsonify({'success': True, 'offer': offer})

@app.route('/api/stats')
def get_stats():
    db = load_database()
    return jsonify(db['stats'])

# ========== ERROR HANDLING ==========
@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({'error': 'Server error'}), 500

# ========== MAIN ==========
if __name__ == '__main__':
    init_database()
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') == 'development'
    app.run(host='0.0.0.0', port=port, debug=debug)