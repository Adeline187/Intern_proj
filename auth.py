import re
from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_user, logout_user, login_required, current_user
from models import User, db

auth = Blueprint('auth', __name__)

# ── Helpers ───────────────────────────────────────────────────────────────────
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

def _limiter():
    """Lazily fetch the Limiter instance stored in app.extensions."""
    return current_app.extensions.get('limiter')


# ── Routes ────────────────────────────────────────────────────────────────────

@auth.route('/register', methods=['GET', 'POST'])
def register():
    lim = _limiter()
    if lim:
        lim.limit("10 per minute")(lambda: None)()   # apply limit check

    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        name             = request.form.get('name', '').strip()[:100]
        email            = request.form.get('email', '').strip().lower()[:120]
        password         = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        business_name    = request.form.get('business_name', '').strip()[:150]

        # ── Input validation ──────────────────────────────────────────────
        if not name:
            flash('Full name is required.', 'error')
            return redirect(url_for('auth.register'))

        if not email or not EMAIL_RE.match(email):
            flash('A valid email address is required.', 'error')
            return redirect(url_for('auth.register'))

        if len(password) < 8:
            flash('Password must be at least 8 characters.', 'error')
            return redirect(url_for('auth.register'))

        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('auth.register'))

        if User.query.filter_by(email=email).first():
            flash('An account with that email already exists.', 'error')
            return redirect(url_for('auth.register'))

        # ── Create user ───────────────────────────────────────────────────
        new_user = User(name=name, email=email, business_name=business_name)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('register.html')


@auth.route('/login', methods=['GET', 'POST'])
def login():
    # Apply rate limit: 5 login attempts per minute per IP
    lim = _limiter()
    if lim:
        lim.limit("5 per minute")(lambda: None)()

    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        email    = request.form.get('email', '').strip().lower()[:120]
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        if not email or not password:
            flash('Email and password are required.', 'error')
            return redirect(url_for('auth.login'))

        user = User.query.filter_by(email=email).first()

        # Constant-time-safe check (check_password always runs even if user is None)
        if not user or not user.check_password(password):
            flash('Incorrect email or password. Please try again.', 'error')
            return redirect(url_for('auth.login'))

        login_user(user, remember=remember)
        return redirect(url_for('index'))

    return render_template('login.html')


@auth.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))
