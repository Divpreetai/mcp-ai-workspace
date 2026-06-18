import datetime
from sqlalchemy.orm import Session
from app.database import Base, engine, SessionLocal
from app.models.sale import Sale
from app.models.document import Document
from app.models.audit import AuditLog
from app.models.chat import Conversation, Message

def seed_database():
    """
    Drops existing tables, creates new ones, and seeds the database with
    realistic sales metrics and company policy documentation.
    """
    print("Initializing database tables...")
    # Drop existing tables to ensure clean slate
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    session = SessionLocal()
    try:
        print("Seeding sales performance records...")
        sales_records = [
            # Q1 2026
            Sale(
                date=datetime.date(2026, 1, 10),
                product="Cloud Analytics Pro",
                category="Software",
                revenue=12000.0,
                units=10,
                region="North"
            ),
            Sale(
                date=datetime.date(2026, 2, 15),
                product="Enterprise Security Suite",
                category="Software",
                revenue=25000.0,
                units=5,
                region="East"
            ),
            Sale(
                date=datetime.date(2026, 3, 5),
                product="AI Development Copilot",
                category="Software",
                revenue=30000.0,
                units=20,
                region="West"
            ),
            # Q2 2026
            Sale(
                date=datetime.date(2026, 4, 12),
                product="Cloud Analytics Pro",
                category="Software",
                revenue=15000.0,
                units=12,
                region="North"
            ),
            Sale(
                date=datetime.date(2026, 4, 25),
                product="Workstation Gen 9",
                category="Hardware",
                revenue=9500.0,
                units=5,
                region="South"
            ),
            Sale(
                date=datetime.date(2026, 5, 18),
                product="Enterprise Security Suite",
                category="Software",
                revenue=35000.0,
                units=7,
                region="East"
            ),
            Sale(
                date=datetime.date(2026, 6, 2),
                product="AI Development Copilot",
                category="Software",
                revenue=45000.0,
                units=30,
                region="West"
            ),
            Sale(
                date=datetime.date(2026, 6, 10),
                product="Workstation Gen 9",
                category="Hardware",
                revenue=19000.0,
                units=10,
                region="South"
            )
        ]
        session.add_all(sales_records)
        
        print("Seeding knowledge base documentation...")
        docs = [
            Document(
                title="Q2 Sales Target Guidelines",
                content=(
                    "For Q2 2026, our target gross sales revenue was set at $100,000. "
                    "A primary goal is expanding software contracts and ensuring subscription renewals, "
                    "targeting a minimum of $80,000 in software revenues."
                ),
                category="Goals",
                tags="sales,q2,software"
            ),
            Document(
                title="Return Policy & Refunds",
                content=(
                    "Returns are allowed for hardware products within 30 days of purchase. "
                    "Software subscriptions are non-refundable after the 14-day evaluation period. "
                    "All refunds must be approved by the accounts manager."
                ),
                category="Policy",
                tags="refunds,returns,hardware,software"
            )
        ]
        session.add_all(docs)
        
        session.commit()
        print("Database seeded successfully!")
        
    except Exception as e:
        session.rollback()
        print(f"Error during seeding: {str(e)}")
        raise e
    finally:
        session.close()

if __name__ == "__main__":
    seed_database()
