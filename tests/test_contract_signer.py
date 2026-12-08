from datetime import date

import pytest

from src.contract_signer import DonorReceipt, VolunteerReminder, should_sign


def test_positive_receipt_with_future_reminder_is_eligible():
    receipt = DonorReceipt(donor_name="Mina Chen", amount_cents=2500)
    reminder = VolunteerReminder(volunteer_name="Sam Lee", reminder_date=date(2026, 10, 30))

    assert should_sign(receipt, reminder, date(2026, 10, 24)) is True


def test_zero_receipt_is_not_eligible():
    receipt = DonorReceipt(donor_name="Mina Chen", amount_cents=0)
    reminder = VolunteerReminder(volunteer_name="Sam Lee", reminder_date=date(2026, 10, 30))

    assert should_sign(receipt, reminder, date(2026, 10, 24)) is False
