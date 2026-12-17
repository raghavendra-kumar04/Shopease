"""Offline end-to-end checks for the ShopAssist CLI."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import db
import tools
from backupagent import ShopAssist


def tool_call(call_id, name, arguments):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
    )


def response(message):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
    )


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)

    def create(self, **_kwargs):
        if not self.responses:
            raise AssertionError("Unexpected model request")
        return self.responses.pop(0)


class ShopAssistFlowTest(unittest.TestCase):
    def setUp(self):
        self.old_db_path = db.DB_PATH
        self.temp_dir = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(self.temp_dir.name) / "shopassist_test.db"
        db.init_db()

        self.email = "shopassist.test@example.com"
        self.order_id = "ORD-10168"
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO customers (customer_id, name, email) VALUES (?, ?, ?)",
                ("C-TEST", "Test Customer", self.email),
            )
            conn.execute(
                "INSERT INTO orders "
                "(order_id, customer_id, total, order_date, status, delivered_date, payment_status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self.order_id,
                    "C-TEST",
                    749.0,
                    date.today().isoformat(),
                    "delivered",
                    date.today().isoformat(),
                    "paid",
                ),
            )
            conn.execute(
                "INSERT INTO order_items "
                "(order_id, product_id, name, price, qty, warranty_months) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (self.order_id, "P07", "Laptop 14-in", 749.0, 1, 24),
            )

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.temp_dir.cleanup()

    def test_verified_order_then_warranty_claim(self):
        completions = FakeCompletions([
            response(SimpleNamespace(
                content=None,
                tool_calls=[tool_call(
                    "lookup-call",
                    "lookup_order",
                    {"order_id": self.order_id, "email": self.email},
                )],
            )),
            response(SimpleNamespace(content="Order verified.", tool_calls=None)),
            response(SimpleNamespace(
                content=None,
                tool_calls=[tool_call(
                    "claim-call",
                    "claim_warranty",
                    {
                        "order_id": self.order_id,
                        "email": self.email,
                        "product_id": "P07",
                    },
                )],
            )),
            response(SimpleNamespace(content="Warranty claim filed.", tool_calls=None)),
        ])
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=completions),
        )
        assistant = ShopAssist(client)

        self.assertEqual(
            assistant.reply(f"Please check order {self.order_id}; email {self.email}"),
            "Order verified.",
        )
        ticket_id = assistant.ticket_id
        self.assertIsNotNone(ticket_id)
        self.assertEqual(
            assistant.reply("Please file a warranty claim for the laptop."),
            "Warranty claim filed.",
        )

        ticket = tools.get_ticket(ticket_id)
        self.assertEqual(ticket["status"], "closed")
        self.assertEqual(ticket["order_id"], self.order_id)
        claims = db.query(
            "SELECT order_id, product_id, ticket_id FROM warranty_claims WHERE order_id = ?",
            (self.order_id,),
        )
        self.assertEqual(
            [(row["order_id"], row["product_id"], row["ticket_id"]) for row in claims],
            [(self.order_id, "P07", ticket_id)],
        )
        self.assertEqual(completions.responses, [])


if __name__ == "__main__":
    unittest.main()
