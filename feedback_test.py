"""Isolated checks for add_feedback(). Run with: python feedback_test.py"""
import tempfile
from pathlib import Path

import db
from db import init_db, query, transaction
import tools

ORDER_STATUSES = ("processing", "shipped", "delivered", "cancelled", "returned")
INVALID_IDS = ("ORD-00000", "ORD-99999", "not-an-order", "")


def check(label, actual, expected):
    assert actual == expected, f"{label}: expected {expected!r}, got {actual!r}"


def saved_rows(order_id=None):
    if order_id is None:
        return query("SELECT * FROM feedback")
    return query("SELECT * FROM feedback WHERE order_id = ?", (order_id,))


def create_test_orders():
    with transaction() as conn:
        conn.execute(
            "INSERT INTO customers (customer_id, name, email) VALUES (?, ?, ?)",
            ("FEEDBACK-TEST", "Feedback Test", "feedback-test@example.com"),
        )
        orders = {}
        for status in ORDER_STATUSES:
            order_id = f"FEEDBACK-{status.upper()}"
            conn.execute(
                "INSERT INTO orders (order_id, customer_id, total, order_date, status, payment_status) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (order_id, "FEEDBACK-TEST", 1, "2026-01-01", status, "paid"),
            )
            orders[status] = order_id
    return orders


def test_each_status(orders):
    for status, order_id in orders.items():
        comment = f"Feedback for a {status} order"
        result = tools.add_feedback(order_id, 4, comment)
        rows = saved_rows(order_id)

        if status != "delivered":
            check(f"{status} error", result.get("error"),
                  "Feedback is only allowed for delivered orders.")
            check(f"{status} rows saved", len(rows), 0)
            print(f"{status:<10} order {order_id}: rejected, nothing saved")
        else:
            check(f"{status} success", result.get("success"), True)
            check(f"{status} rows saved", len(rows), 1)
            row = rows[0]
            check(f"{status} saved fields",
                  (row["order_id"], row["rating"], row["comment"]),
                  (order_id, 4, comment))
            duplicate = tools.add_feedback(order_id, 5, "Duplicate feedback")
            check("duplicate feedback error", duplicate.get("error"),
                  "Feedback was already given for this order.")
            check("duplicate rows saved", len(saved_rows(order_id)), 1)
            print(f"{status:<10} order {order_id}: accepted, duplicate rejected")


def test_invalid_inputs():
    before = len(saved_rows())
    for order_id in INVALID_IDS:
        result = tools.add_feedback(order_id, 5, "This order does not exist")
        if not order_id:
            check("empty order ID error", result.get("error"), "An order ID is required.")
            continue
        assert "not found" in result.get("error", "").lower(), (
            f"{order_id!r}: expected a not-found error, got {result}"
        )

    invalid_rating = tools.add_feedback("FEEDBACK-DELIVERED", 6, "Invalid rating")
    check("invalid rating error", invalid_rating.get("error"),
          "Rating must be between 1 and 5.")
    check("rows saved for invalid inputs", len(saved_rows()), before)
    print(f"invalid order IDs ({len(INVALID_IDS)} tried) and rating: all rejected")


def main():
    with tempfile.TemporaryDirectory() as directory:
        db.DB_PATH = Path(directory) / "feedback_test.db"
        init_db()
        orders = create_test_orders()

        test_each_status(orders)
        test_invalid_inputs()
        check("total rows saved", len(saved_rows()), 1)

        print(f"\nstatuses tested: {', '.join(orders)}")
        print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
