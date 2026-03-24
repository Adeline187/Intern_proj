import re
from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for
from flask_login import login_required, current_user
from models import db, Customer

customers_bp = Blueprint('customers', __name__, url_prefix='/customers')

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _sanitise_customer(data):
    """Strip, cap, and validate customer fields. Returns (clean_dict, error_str)."""
    name       = (data.get('name') or '').strip()[:100]
    email      = (data.get('email') or '').strip().lower()[:120]
    phone      = (data.get('phone') or '').strip()[:20]
    address    = (data.get('address') or '').strip()[:500]
    gst_number = (data.get('gst_number') or '').strip()[:50]

    if not name:
        return None, 'Customer name is required.'
    if email and not EMAIL_RE.match(email):
        return None, 'Please provide a valid email address.'

    return {
        'name': name,
        'email': email or None,
        'phone': phone or None,
        'address': address or None,
        'gst_number': gst_number or None,
    }, None


def _is_ajax(req):
    return (
        req.is_json
        or req.headers.get('Accept') == 'application/json'
        or req.headers.get('X-Requested-With') == 'XMLHttpRequest'
    )


@customers_bp.route('/', methods=['GET'])
@login_required
def list_customers():
    customers = Customer.query.filter_by(user_id=current_user.id).order_by(Customer.created_at.desc()).all()

    if _is_ajax(request):
        return jsonify([{
            'id': c.id, 'name': c.name, 'email': c.email,
            'phone': c.phone, 'address': c.address, 'gst_number': c.gst_number
        } for c in customers])

    return render_template('customers.html', customers=customers)


@customers_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add_customer():
    if request.method == 'POST':
        raw = request.get_json() if request.is_json else request.form
        fields, err = _sanitise_customer(raw)

        if err:
            if _is_ajax(request):
                return jsonify({'success': False, 'message': err}), 400
            flash(err, 'error')
            return redirect(url_for('customers.add_customer'))

        new_customer = Customer(user_id=current_user.id, **fields)
        db.session.add(new_customer)
        db.session.commit()

        if _is_ajax(request):
            return jsonify({'success': True, 'message': 'Customer added successfully', 'customer_id': new_customer.id}), 201

        flash('Customer added successfully!', 'success')
        return redirect(url_for('customers.list_customers'))

    return render_template('add_customer.html')


@customers_bp.route('/<int:customer_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_customer(customer_id):
    # IDOR-safe: scoped to current user
    customer = Customer.query.filter_by(id=customer_id, user_id=current_user.id).first_or_404()

    if request.method == 'POST':
        raw = request.get_json() if request.is_json else request.form
        fields, err = _sanitise_customer(raw)

        if err:
            if _is_ajax(request):
                return jsonify({'success': False, 'message': err}), 400
            flash(err, 'error')
            return redirect(url_for('customers.edit_customer', customer_id=customer_id))

        for key, val in fields.items():
            setattr(customer, key, val)
        db.session.commit()

        if _is_ajax(request):
            return jsonify({'success': True, 'message': 'Customer updated successfully'})

        flash('Customer updated successfully!', 'success')
        return redirect(url_for('customers.list_customers'))

    if _is_ajax(request):
        return jsonify({
            'id': customer.id, 'name': customer.name, 'email': customer.email,
            'phone': customer.phone, 'address': customer.address, 'gst_number': customer.gst_number
        })

    return render_template('edit_customer.html', customer=customer)


@customers_bp.route('/<int:customer_id>/delete', methods=['POST'])
@login_required
def delete_customer(customer_id):
    customer = Customer.query.filter_by(id=customer_id, user_id=current_user.id).first_or_404()
    db.session.delete(customer)
    db.session.commit()

    if _is_ajax(request):
        return jsonify({'success': True, 'message': 'Customer deleted successfully'})

    flash('Customer deleted successfully!', 'success')
    return redirect(url_for('customers.list_customers'))


@customers_bp.route('/<int:customer_id>/details', methods=['GET'])
@login_required
def get_customer_details(customer_id):
    # IDOR-safe: scoped to current user
    customer = Customer.query.filter_by(id=customer_id, user_id=current_user.id).first_or_404()
    return jsonify({
        'id': customer.id, 'name': customer.name, 'email': customer.email,
        'phone': customer.phone, 'address': customer.address, 'gst_number': customer.gst_number
    })
