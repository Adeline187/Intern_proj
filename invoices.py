from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for
from flask_login import login_required, current_user
from models import db, Invoice, InvoiceItem, Customer
from datetime import datetime
from decimal import Decimal, InvalidOperation

invoices_bp = Blueprint('invoices', __name__, url_prefix='/invoices')

ALLOWED_TAX_TYPES  = {'exclusive', 'inclusive'}
ALLOWED_GST_TYPES  = {'cgst_sgst', 'igst'}
ALLOWED_TAX_RATES  = {0, 5, 12, 18, 28}


def _validate_invoice_data(data):
    """Validate and sanitise invoice payload. Returns (clean, error_message)."""
    errors = []

    # ── Customer ──────────────────────────────────────────────────────────
    customer_id = data.get('customer_id')
    if not customer_id:
        return None, 'Customer is required.'

    # ── Line items ────────────────────────────────────────────────────────
    items_data = data.get('items', [])
    if not items_data:
        return None, 'An invoice must have at least one line item.'

    clean_items = []
    for item in items_data:
        desc = (item.get('description') or '').strip()[:255]
        if not desc:
            return None, 'All line items must have a description.'
        try:
            qty = Decimal(str(item.get('quantity', 0)))
            if qty <= 0:
                return None, 'Item quantity must be greater than zero.'
        except (InvalidOperation, ValueError):
            return None, 'Item quantity must be a valid number.'
        try:
            price = Decimal(str(item.get('unit_price', 0)))
            if price < 0:
                return None, 'Item price cannot be negative.'
        except (InvalidOperation, ValueError):
            return None, 'Item unit price must be a valid number.'
        clean_items.append({'description': desc, 'quantity': qty, 'unit_price': price})

    # ── Dates ─────────────────────────────────────────────────────────────
    try:
        issue_date = datetime.strptime(data.get('issue_date', ''), '%Y-%m-%d').date()
        due_date   = datetime.strptime(data.get('due_date', ''), '%Y-%m-%d').date()
    except ValueError:
        return None, 'Invalid date format. Use YYYY-MM-DD.'
    if issue_date > due_date:
        return None, 'Due date must be on or after the issue date.'

    # ── Tax ───────────────────────────────────────────────────────────────
    try:
        tax_rate = Decimal(str(data.get('tax_rate', 0)))
        if int(tax_rate) not in ALLOWED_TAX_RATES:
            return None, f'Tax rate must be one of {sorted(ALLOWED_TAX_RATES)}.'
    except (InvalidOperation, ValueError):
        return None, 'Tax rate must be a valid number.'

    tax_type = (data.get('tax_type') or 'exclusive').strip().lower()
    if tax_type not in ALLOWED_TAX_TYPES:
        return None, f'Tax type must be one of {ALLOWED_TAX_TYPES}.'

    gst_type = (data.get('gst_type') or 'cgst_sgst').strip().lower()
    if gst_type not in ALLOWED_GST_TYPES:
        return None, f'GST type must be one of {ALLOWED_GST_TYPES}.'

    return {
        'customer_id': int(customer_id),
        'invoice_number': (data.get('invoice_number') or '').strip()[:50],
        'issue_date': issue_date,
        'due_date': due_date,
        'tax_rate': tax_rate,
        'tax_type': tax_type,
        'gst_type': gst_type,
        'notes': (data.get('notes') or '').strip()[:2000],
        'items': clean_items,
    }, None

@invoices_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_invoice():
    if request.method == 'POST':
        # Accept JSON payloads for complex nested data structures
        if not request.is_json:
            return jsonify({"success": False, "message": "Expected JSON payload"}), 400
            
        data = request.get_json()

        try:
            clean, err = _validate_invoice_data(data)
            if err:
                return jsonify({'success': False, 'message': err}), 400

            # IDOR check: customer must belong to current user
            customer = Customer.query.filter_by(id=clean['customer_id'], user_id=current_user.id).first()
            if not customer:
                return jsonify({'success': False, 'message': 'Invalid customer selected.'}), 400

            # Invoice number uniqueness
            inv_number = clean['invoice_number'] or Invoice.generate_invoice_number()
            if clean['invoice_number']:
                if Invoice.query.filter_by(invoice_number=inv_number).first():
                    return jsonify({'success': False, 'message': f"Invoice number '{inv_number}' is already in use."}), 400

            new_invoice = Invoice(
                user_id=current_user.id,
                customer_id=customer.id,
                invoice_number=inv_number,
                status='Draft',
                issue_date=clean['issue_date'],
                due_date=clean['due_date'],
                notes=clean['notes'],
                tax_rate=clean['tax_rate'],
                tax_type=clean['tax_type'],
                gst_type=clean['gst_type'],
            )

            for item in clean['items']:
                inv_item = InvoiceItem(
                    description=item['description'],
                    quantity=item['quantity'],
                    unit_price=item['unit_price'],
                    amount=item['quantity'] * item['unit_price'],
                )
                new_invoice.items.append(inv_item)

            new_invoice.calculate_totals()
            db.session.add(new_invoice)
            db.session.commit()

            flash('Invoice generated successfully!', 'success')
            return jsonify({'success': True, 'message': 'Invoice saved', 'redirect_url': url_for('index')}), 201

        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'message': f'Server error: {str(e)}'}), 500

    # Handle standard GET Page render requests
    customers = Customer.query.filter_by(user_id=current_user.id).all()
    next_invoice_number = Invoice.generate_invoice_number()
    today = datetime.now().strftime('%Y-%m-%d')
    
    return render_template(
        'create_invoice.html', 
        customers=customers, 
        next_invoice_number=next_invoice_number,
        today=today
    )

@invoices_bp.route('/', methods=['GET'])
@login_required
def list_invoices():
    Invoice.check_overdue_invoices(current_user.id)
    invoices = Invoice.query.filter_by(user_id=current_user.id).order_by(Invoice.issue_date.desc()).all()
    return render_template('invoices.html', invoices=invoices)

@invoices_bp.route('/overdue', methods=['GET'])
@login_required
def overdue_invoices():
    Invoice.check_overdue_invoices(current_user.id)
    invoices = Invoice.query.filter_by(user_id=current_user.id, status='Overdue').order_by(Invoice.due_date.asc()).all()
    return render_template('invoices.html', invoices=invoices, filter_title="Action Required: Overdue Invoices")

@invoices_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_invoice(id):
    invoice = Invoice.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    
    if request.method == 'POST':
        if not request.is_json:
            return jsonify({"success": False, "message": "Expected JSON payload"}), 400
            
        data = request.get_json()
        try:
            clean, err = _validate_invoice_data(data)
            if err:
                return jsonify({'success': False, 'message': err}), 400

            # IDOR check: customer must belong to current user
            customer = Customer.query.filter_by(id=clean['customer_id'], user_id=current_user.id).first()
            if not customer:
                return jsonify({'success': False, 'message': 'Invalid customer selected.'}), 400

            # Invoice number uniqueness (allow keeping the same number)
            if clean['invoice_number'] and clean['invoice_number'] != invoice.invoice_number:
                if Invoice.query.filter_by(invoice_number=clean['invoice_number']).first():
                    return jsonify({'success': False, 'message': f"Invoice number '{clean['invoice_number']}' is already in use."}), 400
                invoice.invoice_number = clean['invoice_number']

            invoice.customer_id = customer.id
            invoice.issue_date  = clean['issue_date']
            invoice.due_date    = clean['due_date']
            invoice.notes       = clean['notes']
            invoice.tax_rate    = clean['tax_rate']
            invoice.tax_type    = clean['tax_type']
            invoice.gst_type    = clean['gst_type']

            # Recreate line items
            for old_item in invoice.items[:]:
                db.session.delete(old_item)
            invoice.items = []

            for item in clean['items']:
                inv_item = InvoiceItem(
                    description=item['description'],
                    quantity=item['quantity'],
                    unit_price=item['unit_price'],
                    amount=item['quantity'] * item['unit_price'],
                )
                invoice.items.append(inv_item)

            invoice.calculate_totals()
            db.session.commit()

            flash(f'Invoice {invoice.invoice_number} updated successfully!', 'success')
            return jsonify({'success': True, 'message': 'Invoice updated', 'redirect_url': url_for('invoices.list_invoices')}), 200

        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'message': f'Server error: {str(e)}'}), 500


    customers = Customer.query.filter_by(user_id=current_user.id).all()
    return render_template('edit_invoice.html', invoice=invoice, customers=customers)



@invoices_bp.route('/<int:id>/view', methods=['GET'])
@login_required
def view_invoice(id):
    # Professional read-only readout route compiling the nested database hierarchies explicitly
    invoice = Invoice.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    return render_template('invoice_detail.html', invoice=invoice)


@invoices_bp.route('/<int:id>/delete', methods=['POST'])
@login_required
def delete_invoice(id):
    # Safely lock deletion strictly to owner mechanism
    inv = Invoice.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    db.session.delete(inv)
    db.session.commit()
    return jsonify({"success": True, "message": "Record definitively erased from the ledger"})

@invoices_bp.route('/<int:id>/status', methods=['POST'])
@login_required
def toggle_status(id):
    # Reversible state mapping capability
    inv = Invoice.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    
    if inv.status == 'Paid':
        inv.status = 'Draft'
        message = "Marked structurally as pending"
    else:
        inv.status = 'Paid'
        message = "Invoice fulfilled!"
        
    db.session.commit()
    return jsonify({"success": True, "message": message, "new_status": inv.status})

@invoices_bp.route('/<int:id>/pdf', methods=['GET'])
@login_required
def download_pdf(id):
    from flask import make_response
    invoice = Invoice.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    
    # Inline PDF styling requires standalone document DOM mapping
    rendered_html = render_template('invoice_pdf.html', invoice=invoice, current_user=current_user)
    
    try:
        from weasyprint import HTML
        # Explicit payload instantiation parsing string directly matching inline CSS properly
        pdf_bytes = HTML(string=rendered_html).write_pdf()
        
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename={invoice.invoice_number}.pdf'
        
        return response
    except ImportError:
        flash('Internal Server Error: WeasyPrint dependencies (like GTK+) are currently unmapped on the server host limits rendering.', 'error')
        return redirect(url_for('invoices.view_invoice', id=invoice.id))
    except Exception as e:
        flash(f'Fault encountered generating PDF blob: {str(e)}', 'error')
        return redirect(url_for('invoices.view_invoice', id=invoice.id))
