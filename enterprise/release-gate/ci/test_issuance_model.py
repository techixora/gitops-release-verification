"""Offline acceptance model, not an endpoint or payment-provider integration."""
from datetime import datetime, timedelta, timezone
import json
import sqlite3
import unittest

def accept(db, event, now):
    org = event.get("organization")
    if not isinstance(org, str) or not org:
        return False
    if event["type"] == "signup":
        if event.get("work_email_verified") is not True or event.get("eligible") is not True:
            return False
        key, kind, expires = "trial:" + org, "trial", now + timedelta(days=14)
    elif event["type"] == "payment":
        order = event.get("order")
        if not isinstance(order, str) or not order or not all((
            event.get("provider_event_verified") is True,
            event.get("order_matches") is True,
            event.get("status") == "paid",
            event.get("currency") == "USD",
            event.get("minor_units") == 250000,
        )):
            return False
        key, kind = "paid:" + order, "annual"
        try:
            expires = now.replace(year=now.year+1)
        except ValueError:
            expires = now.replace(year=now.year+1, day=28)
    else:
        return False
    claims = {"organization": org, "kind": kind, "expires": expires.isoformat()}
    with db:
        return db.execute("INSERT OR IGNORE INTO queue VALUES(?,?,NULL,0)", (key, json.dumps(claims))).rowcount == 1

def process(db, key, sign, deliver):
    row = db.execute("SELECT claims, artifact, delivered FROM queue WHERE id=?", (key,)).fetchone()
    if not row or row[2]:
        return False
    artifact = row[1]
    if artifact is None:
        artifact = sign(row[0])
        with db:
            db.execute("UPDATE queue SET artifact=? WHERE id=?", (artifact, key))
    deliver(key, artifact)
    with db:
        db.execute("UPDATE queue SET delivered=1 WHERE id=?", (key,))
    return True

class Triggers(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE queue(id TEXT PRIMARY KEY, claims TEXT, artifact TEXT, delivered INTEGER)")
        self.now = datetime(2026,12,3,tzinfo=timezone.utc)
        self.signup = dict(type="signup",organization="example.test",work_email_verified=True,eligible=True)
        self.payment = dict(type="payment",organization="example.test",order="sandbox-1",
                            provider_event_verified=True,order_matches=True,status="paid",
                            currency="USD",minor_units=250000)
    def submit(self, event):
        return accept(self.db, event, self.now)
    def claim(self, key):
        return json.loads(self.db.execute("SELECT claims FROM queue WHERE id=?", (key,)).fetchone()[0])
    def test_verified_trial_and_repeat(self):
        self.assertTrue(self.submit(self.signup))
        self.assertFalse(self.submit(self.signup))
        self.assertEqual(self.claim("trial:example.test")["expires"],"2026-12-17T00:00:00+00:00")
    def test_unverified_or_ineligible_trial(self):
        for change in (dict(work_email_verified=False),dict(eligible=False)):
            self.assertFalse(self.submit(self.signup | change))
    def test_trial_does_not_create_billing(self):
        self.submit(self.signup)
        self.assertEqual(self.db.execute("SELECT id FROM queue").fetchall(), [("trial:example.test",)])
    def test_paid_annual_and_repeat(self):
        self.assertTrue(self.submit(self.payment))
        self.assertFalse(self.submit(self.payment))
        self.assertEqual(self.claim("paid:sandbox-1")["expires"],"2027-12-03T00:00:00+00:00")
    def test_untrusted_unpaid_or_mismatched(self):
        for change in (dict(provider_event_verified=False),dict(status="pending"),dict(order_matches=False),
                       dict(minor_units=249999),dict(currency="EUR"),dict(order="")):
            self.assertFalse(self.submit(self.payment | change))
    def test_signup_and_payment_are_independent(self):
        self.assertTrue(self.submit(self.signup))
        self.assertTrue(self.submit(self.payment))
        self.assertEqual(self.db.execute("SELECT count(*) FROM queue").fetchone()[0],2)
    def test_failed_signing_retries(self):
        self.submit(self.signup)
        with self.assertRaises(RuntimeError):
            process(self.db,"trial:example.test",lambda _: self.fail_sign(),lambda *_: self.fail())
        self.assertTrue(process(self.db,"trial:example.test",lambda _: "signed",lambda *_: None))
    def fail_sign(self):
        raise RuntimeError("fake signer unavailable")
    def test_failed_delivery_reuses_signed_artifact(self):
        self.submit(self.payment)
        with self.assertRaises(RuntimeError):
            process(self.db,"paid:sandbox-1",lambda _: "signed-once",lambda *_: self.fail_sign())
        self.assertTrue(process(self.db,"paid:sandbox-1",lambda _: self.fail(),lambda _,v: self.assertEqual(v,"signed-once")))
        self.assertFalse(process(self.db,"paid:sandbox-1",lambda _: self.fail(),lambda *_: self.fail()))

if __name__ == "__main__":
    unittest.main(verbosity=2)
