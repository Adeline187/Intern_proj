from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone

db = SQLAlchemy()

class User(db.Model, UserMixin):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    business_name = db.Column(db.String(150))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    customers = db.relationship('Customer', backref='user', lazy=True)
    invoices = db.relationship('Invoice', backref='user', lazy=True)

    def set_password(self, password):
        """Hashes the user password and stores it."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Checks if the given password matches the hashed password."""
        return check_password_hash(self.password_hash, password)


class Customer(db.Model):
    __tablename__ = 'customers'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), index=True)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    gst_number = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    invoices = db.relationship('Invoice', backref='customer', lazy=True)


class Invoice(db.Model):
    __tablename__ = 'invoices'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False, index=True)
    invoice_number = db.Column(db.String(50), nullable=False, index=True, unique=True)
    status = db.Column(db.String(20), default='Draft') # Examples: Draft, Sent, Paid, Overdue
    issue_date = db.Column(db.Date, nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False, default=0.0)
    tax_rate = db.Column(db.Numeric(5, 2), default=0.00)
    tax_type = db.Column(db.String(20), default='exclusive')
    gst_type = db.Column(db.String(20), default='cgst_sgst')
    tax_amount = db.Column(db.Numeric(10, 2), default=0.00)
    total = db.Column(db.Numeric(10, 2), nullable=False, default=0.0)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    items = db.relationship('InvoiceItem', backref='invoice', lazy=True, cascade="all, delete-orphan")

    def calculate_totals(self):
        """Calculate subtotal, tax_amount, and total dynamically based on items."""
        from decimal import Decimal
        subtotal = sum(item.amount for item in self.items) if self.items else Decimal('0.0')
        rate = self.tax_rate if self.tax_rate else Decimal('0.0')
        rate_decimal = Decimal(str(rate)) / 100
        
        # Prevent AttributeError if migrations desync instances locally
        tax_type = getattr(self, 'tax_type', 'exclusive')
        
        if tax_type == 'inclusive':
            self.tax_amount = subtotal - (subtotal / (1 + rate_decimal))
            self.subtotal = subtotal
            self.total = subtotal
        else:
            self.subtotal = subtotal
            self.tax_amount = subtotal * rate_decimal
            self.total = subtotal + self.tax_amount

    @classmethod
    def generate_invoice_number(cls):
        """Generate an auto-incrementing invoice number formatted as INV-YYYY-XXXX."""
        current_year = datetime.now(timezone.utc).year
        # Query the last invoice created during the current year
        last_invoice = cls.query.filter(
            cls.invoice_number.like(f'INV-{current_year}-%')
        ).order_by(cls.invoice_number.desc()).first()
        
        if last_invoice:
            # Extract the sequence number from the last invoice and increment it
            last_sequence = int(last_invoice.invoice_number.split('-')[-1])
            new_sequence = last_sequence + 1
        else:
            # First invoice of the year
            new_sequence = 1
            
        return f'INV-{current_year}-{new_sequence:04d}'

    @classmethod
    def check_overdue_invoices(cls, user_id):
        """Finds drafts/sent invoices past their due date and marks them as overdue. Returns count of overdue invoices."""
        from datetime import date
        today = date.today()
        # Find invoices that should be marked overdue
        invoices_to_update = cls.query.filter(
            cls.user_id == user_id,
            cls.status.in_(['Draft', 'Sent']),
            cls.due_date < today
        ).all()
        
        for inv in invoices_to_update:
            inv.status = 'Overdue'
            
        if invoices_to_update:
            db.session.commit()
            
        # Return total overdue count securely 
        return cls.query.filter(
            cls.user_id == user_id,
            cls.status == 'Overdue'
        ).count()

class InvoiceItem(db.Model):
    __tablename__ = 'invoice_items'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('invoices.id'), nullable=False, index=True)
    description = db.Column(db.String(255), nullable=False)
    quantity = db.Column(db.Numeric(10, 2), nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)

    def calculate_amount(self):
        """Optional helper to automatically calculate the amount."""
        self.amount = self.quantity * self.unit_price
