import secrets
import sys

from app.models import CallEvent, CallSession, Customer
from app.db import Base, SessionLocal, engine 
from app.security import hash_code

def make_customer(account_id:str, name:str, overdue:int, dpd:int, pan_last4:str, birth_year:str, loan_type:str = "Personal Loan"):
    salt = secrets.token_hex(8)
    return Customer(
        account_id=  account_id,
        full_name = name,
        loan_type = loan_type,
        overdue_amount = overdue,
        dpd = dpd,
        salt = salt,
        pan_last4_hash = hash_code(pan_last4,salt),
        birth_year_hash = hash_code(birth_year, salt),
    )

DEMO_ACCOUNTS = ("ACC-88392", "ACC-77120")


def reset(db) -> int:
    """Unblock and unlock the demo accounts. Calls and events stay in the database."""
    customers = db.query(Customer).filter(Customer.account_id.in_(DEMO_ACCOUNTS)).all()
    for customer in customers:
        customer.do_not_call = False
        last_call = (
            db.query(CallSession)
            .filter_by(customer_id=customer.id)
            .order_by(CallSession.started_at.desc())
            .first()
        )
        if last_call:
            db.add(CallEvent(session_id=last_call.id, type="LOCK_RESET", payload={}))
    db.commit()
    return len(customers)


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if "--reset" in sys.argv:
            print(f"Reset {reset(db)} demo accounts.")
            return
        if db.query(Customer).count():
            print("Already seeded")
            return 
        db.add_all(
            [
                 make_customer("ACC-88392", "Rahul Sharma", 8499, 12, "1234", "1995"),
                make_customer("ACC-77120", "Priya Nair", 12500, 5, "5678", "1990", "Two-wheeler Loan"),
            ]
        )
        db.commit()
        print("seeded 2 customers.")

if __name__ == "__main__":
    main()