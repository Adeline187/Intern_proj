from app import app
from models import db
from sqlalchemy import text

with app.app_context():
    try:
        db.session.execute(text("ALTER TABLE invoices ADD COLUMN tax_type VARCHAR(20) DEFAULT 'exclusive'"))
        db.session.execute(text("ALTER TABLE invoices ADD COLUMN gst_type VARCHAR(20) DEFAULT 'cgst_sgst'"))
        db.session.commit()
        print("GST Database Migration successful")
    except Exception as e:
        print("Error during GST migration:", e)
