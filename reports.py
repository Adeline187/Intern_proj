from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from models import db, Invoice, Customer
from sqlalchemy import func, extract
from datetime import datetime

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')


def _build_report_data(user_id, year):
    """Query and assemble all chart/table data for a given year."""

    # ── 1. Monthly revenue (Paid invoices) for the selected year ──────────────
    monthly_rows = (
        db.session.query(
            extract('month', Invoice.issue_date).label('month'),
            func.sum(Invoice.total).label('revenue')
        )
        .filter(
            Invoice.user_id == user_id,
            Invoice.status == 'Paid',
            extract('year', Invoice.issue_date) == year
        )
        .group_by(extract('month', Invoice.issue_date))
        .order_by(extract('month', Invoice.issue_date))
        .all()
    )

    month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                   'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    monthly_revenue = [0.0] * 12
    for row in monthly_rows:
        monthly_revenue[int(row.month) - 1] = float(row.revenue or 0)

    # ── 2. Invoice status breakdown (all time for the year) ───────────────────
    status_rows = (
        db.session.query(Invoice.status, func.count(Invoice.id))
        .filter(
            Invoice.user_id == user_id,
            extract('year', Invoice.issue_date) == year
        )
        .group_by(Invoice.status)
        .all()
    )
    status_data = {row[0]: row[1] for row in status_rows}

    # ── 3. Top 5 customers by total revenue ───────────────────────────────────
    top_customers = (
        db.session.query(
            Customer.name,
            func.sum(Invoice.total).label('total_revenue'),
            func.count(Invoice.id).label('invoice_count')
        )
        .join(Invoice, Invoice.customer_id == Customer.id)
        .filter(
            Invoice.user_id == user_id,
            Invoice.status == 'Paid',
            extract('year', Invoice.issue_date) == year
        )
        .group_by(Customer.id, Customer.name)
        .order_by(func.sum(Invoice.total).desc())
        .limit(5)
        .all()
    )

    # ── 4. Paid vs Pending totals ─────────────────────────────────────────────
    paid_total = db.session.query(func.sum(Invoice.total)).filter(
        Invoice.user_id == user_id,
        Invoice.status == 'Paid',
        extract('year', Invoice.issue_date) == year
    ).scalar() or 0

    pending_total = db.session.query(func.sum(Invoice.total)).filter(
        Invoice.user_id == user_id,
        Invoice.status.in_(['Draft', 'Sent', 'Overdue']),
        extract('year', Invoice.issue_date) == year
    ).scalar() or 0

    # ── 5. Available years for the selector ───────────────────────────────────
    year_rows = (
        db.session.query(extract('year', Invoice.issue_date).label('yr'))
        .filter(Invoice.user_id == user_id)
        .group_by(extract('year', Invoice.issue_date))
        .order_by(extract('year', Invoice.issue_date).desc())
        .all()
    )
    available_years = [int(r.yr) for r in year_rows]
    if not available_years:
        available_years = [year]

    return {
        'month_labels': month_names,
        'monthly_revenue': monthly_revenue,
        'status_data': status_data,
        'top_customers': [
            {
                'name': c.name,
                'revenue': float(c.total_revenue or 0),
                'invoice_count': c.invoice_count
            }
            for c in top_customers
        ],
        'paid_total': float(paid_total),
        'pending_total': float(pending_total),
        'available_years': available_years,
        'selected_year': year,
    }


@reports_bp.route('/', methods=['GET'])
@login_required
def reports():
    Invoice.check_overdue_invoices(current_user.id)
    current_year = datetime.now().year
    year = request.args.get('year', current_year, type=int)
    data = _build_report_data(current_user.id, year)
    return render_template('reports.html', **data)


@reports_bp.route('/data', methods=['GET'])
@login_required
def reports_data():
    """AJAX endpoint – returns JSON so the year selector can swap charts without reload."""
    current_year = datetime.now().year
    year = request.args.get('year', current_year, type=int)
    data = _build_report_data(current_user.id, year)
    return jsonify(data)
