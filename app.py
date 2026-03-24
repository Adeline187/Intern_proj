from flask import Flask, render_template, redirect, url_for
from config import Config
from models import db, User, Invoice
from auth import auth as auth_blueprint
from customers import customers_bp
from invoices import invoices_bp
from reports import reports_bp
from flask_login import LoginManager, current_user, login_required
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import func

app = Flask(__name__)
app.config.from_object(Config)

# ── Extensions ────────────────────────────────────────────────────────────────
db.init_app(app)

csrf = CSRFProtect(app)          # CSRF protection on all state-changing requests
# JSON API routes (Content-Type: application/json) are exempt by default

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["200 per day", "60 per hour"],
    storage_uri="memory://",
)

# ── Flask-Login ───────────────────────────────────────────────────────────────
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'error'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# ── Blueprints ────────────────────────────────────────────────────────────────
app.register_blueprint(auth_blueprint)
app.register_blueprint(customers_bp)
app.register_blueprint(invoices_bp)
app.register_blueprint(reports_bp)

# Expose limiter to blueprints via app extensions
app.extensions['limiter'] = limiter

with app.app_context():
    db.create_all()

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
@login_required
def dashboard():
    user_id = current_user.id

    overdue_count = Invoice.check_overdue_invoices(user_id)
    total_invoices = Invoice.query.filter_by(user_id=user_id).count()
    paid_invoices = Invoice.query.filter_by(user_id=user_id, status='Paid').count()
    pending_invoices = Invoice.query.filter(
        Invoice.user_id == user_id,
        Invoice.status.in_(['Draft', 'Sent', 'Overdue'])
    ).count()

    revenue_result = db.session.query(func.sum(Invoice.total)).filter(
        Invoice.user_id == user_id, Invoice.status == 'Paid'
    ).scalar()
    total_revenue = float(revenue_result) if revenue_result else 0.0

    pending_revenue_result = db.session.query(func.sum(Invoice.total)).filter(
        Invoice.user_id == user_id, Invoice.status.in_(['Draft', 'Sent', 'Overdue'])
    ).scalar()
    pending_revenue = float(pending_revenue_result) if pending_revenue_result else 0.0

    recent_invoices = Invoice.query.filter_by(user_id=user_id).order_by(
        Invoice.created_at.desc()
    ).limit(5).all()

    return render_template(
        'dashboard.html',
        overdue_count=overdue_count,
        total_revenue=total_revenue,
        total_invoices=total_invoices,
        paid_invoices=paid_invoices,
        pending_invoices=pending_invoices,
        pending_revenue=pending_revenue,
        recent_invoices=recent_invoices,
    )

if __name__ == '__main__':
    app.run(debug=True)
