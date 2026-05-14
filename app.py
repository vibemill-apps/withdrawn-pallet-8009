import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///commute_offsets.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ---------- Models ----------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    tokens = db.Column(db.Integer, default=100)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    credits = db.Column(db.Integer, nullable=False)  # price in credits
    location = db.Column(db.String(100), nullable=False)
    image_url = db.Column(db.String(300), default='')
    is_sold = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    seller = db.relationship('User', backref='listings', lazy=True)

class Interest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    item = db.relationship('Item', backref='interests', lazy=True)
    user = db.relationship('User', backref='interests', lazy=True)

with app.app_context():
    db.create_all()
    # Seed data if empty
    if User.query.count() == 0:
        demo_users = ['alice', 'bob', 'charlie', 'diana']
        for u in demo_users:
            db.session.add(User(username=u, tokens=200))
        db.session.commit()
        # Some sample items
        items = [
            {'title': 'Bike commute to campus (Mon-Fri)', 'description': 'I bike 5 miles round trip every day. Earned 12 credits this week.', 'category': 'Biking', 'credits': 12, 'location': 'North Dorm', 'user_id': 1},
            {'title': 'Carpool from downtown', 'description': 'I drive 3 other students from downtown to campus. Monthly offset.', 'category': 'Carpool', 'credits': 30, 'location': 'Downtown', 'user_id': 2},
            {'title': 'Bus pass offset', 'description': 'Switched from driving to bus. Verified via transit app.', 'category': 'Transit', 'credits': 8, 'location': 'East Campus', 'user_id': 3},
            {'title': 'Walking commute', 'description': 'Walk 2 miles each way. No emissions!', 'category': 'Walking', 'credits': 5, 'location': 'West Village', 'user_id': 4},
            {'title': 'Electric scooter share', 'description': 'I use a shared e-scooter for short trips. Credits from 3 months.', 'category': 'Scooter', 'credits': 20, 'location': 'Student Union', 'user_id': 1},
        ]
        for data in items:
            item = Item(**data)
            db.session.add(item)
        db.session.commit()

# ---------- Routes ----------
@app.route('/')
def index():
    category = request.args.get('category')
    search = request.args.get('search', '').strip()
    query = Item.query.filter_by(is_sold=False)
    if category and category != 'All':
        query = query.filter_by(category=category)
    if search:
        query = query.filter(Item.title.contains(search) | Item.description.contains(search))
    items = query.order_by(Item.created_at.desc()).all()
    categories = ['All', 'Biking', 'Carpool', 'Transit', 'Walking', 'Scooter', 'Other']
    return render_template('index.html', items=items, categories=categories, current_category=category or 'All', search=search)

@app.route('/items/<int:item_id>')
def detail(item_id):
    item = Item.query.get_or_404(item_id)
    username = session.get('username')
    user = User.query.filter_by(username=username).first() if username else None
    already_interested = False
    if user:
        already_interested = Interest.query.filter_by(item_id=item.id, user_id=user.id).first() is not None
    return render_template('detail.html', item=item, user=user, already_interested=already_interested)

@app.route('/post', methods=['GET', 'POST'])
def post():
    username = session.get('username')
    if not username:
        flash('Please log in to post an item.')
        return redirect(url_for('login'))
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        category = request.form['category']
        credits = int(request.form['credits'])
        location = request.form['location']
        image_url = request.form.get('image_url', '')
        user = User.query.filter_by(username=username).first()
        if not user:
            flash('User not found.')
            return redirect(url_for('login'))
        item = Item(title=title, description=description, category=category, credits=credits, location=location, image_url=image_url, user_id=user.id)
        db.session.add(item)
        db.session.commit()
        flash('Listing posted!')
        return redirect(url_for('index'))
    categories = ['Biking', 'Carpool', 'Transit', 'Walking', 'Scooter', 'Other']
    return render_template('post.html', categories=categories)

@app.route('/items/<int:item_id>/interest', methods=['POST'])
def interest(item_id):
    username = session.get('username')
    if not username:
        flash('Please log in to express interest.')
        return redirect(url_for('login'))
    user = User.query.filter_by(username=username).first()
    item = Item.query.get_or_404(item_id)
    if item.is_sold:
        flash('This item has been sold.')
        return redirect(url_for('detail', item_id=item_id))
    # Check if already interested
    existing = Interest.query.filter_by(item_id=item_id, user_id=user.id).first()
    if existing:
        flash('You already expressed interest.')
    else:
        interest = Interest(item_id=item_id, user_id=user.id)
        db.session.add(interest)
        db.session.commit()
        flash('Interest recorded! The seller will be notified.')
    return redirect(url_for('detail', item_id=item_id))

@app.route('/items/<int:item_id>/sold', methods=['POST'])
def mark_sold(item_id):
    username = session.get('username')
    if not username:
        flash('Please log in.')
        return redirect(url_for('login'))
    item = Item.query.get_or_404(item_id)
    if item.seller.username != username:
        flash('You can only mark your own listings as sold.')
        return redirect(url_for('detail', item_id=item_id))
    item.is_sold = True
    # Transfer credits from buyer? For simplicity, just mark sold.
    db.session.commit()
    flash('Listing marked as sold!')
    return redirect(url_for('index'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        if not username:
            flash('Username required.')
            return render_template('login.html')
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(username=username, tokens=100)
            db.session.add(user)
            db.session.commit()
        session['username'] = username
        flash(f'Logged in as {username}')
        return redirect(url_for('index'))
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('Logged out.')
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
# idk
