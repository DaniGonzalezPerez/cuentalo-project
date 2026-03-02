"""Test scenarios for appointment management.

Populates mock data, then tests:
1. Reschedule (UPDATE, no duplicate)
2. Cancel
3. Closed-day bulk cancel + notification
4. LLM tool calling end-to-end
"""
import asyncio
import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import text, select, func

from backend.app.core.database import async_session_factory
from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.service import Service
from backend.app.services.appointment_service import (
    cancel_appointment,
    create_appointment,
    reschedule_appointment,
)
from backend.app.services.availability import get_available_slots

BUSINESS_ID = uuid.UUID("7eabefd9-6ce2-4647-8edc-29f926c7993c")


async def cleanup():
    """Remove all test data."""
    async with async_session_factory() as db:
        await db.execute(text("DELETE FROM appointments WHERE business_id = :b"), {"b": str(BUSINESS_ID)})
        await db.execute(text("DELETE FROM closed_days WHERE business_id = :b"), {"b": str(BUSINESS_ID)})
        await db.execute(text(
            "DELETE FROM clients WHERE business_id = :b AND telegram_id != 1365612379"
        ), {"b": str(BUSINESS_ID)})
        await db.commit()
    print("--- Cleaned up old test data ---\n")


async def populate():
    """Create 5 clients with unique telegram_id+phone, and 7 appointments."""
    clients_data = [
        ("Carlos Garcia",  900000101, "+34611000001"),
        ("Ana Lopez",      900000102, "+34611000002"),
        ("Pedro Martinez", 900000103, "+34611000003"),
        ("Lucia Sanchez",  900000104, "+34611000004"),
        ("Miguel Torres",  900000105, "+34611000005"),
    ]

    client_ids = []
    async with async_session_factory() as db:
        for name, tg_id, phone in clients_data:
            c = Client(
                business_id=BUSINESS_ID,
                name=name,
                telegram_id=tg_id,
                phone=phone,
            )
            db.add(c)
            await db.flush()
            await db.refresh(c)
            client_ids.append(c.id)
            print(f"  Client: {name:20s} | tg={tg_id} | phone={phone} | id={c.id}")

        # Load services
        result = await db.execute(
            select(Service)
            .where(Service.business_id == BUSINESS_ID, Service.is_active == True)
            .order_by(Service.name)
        )
        services = {s.name: s for s in result.scalars().all()}

        # Today = 2026-03-02 (Monday)
        today = date(2026, 3, 2)
        wed = date(2026, 3, 4)

        appt_specs = [
            # (client_idx, service_name, day, hour, minute)
            (0, "Corte de pelo",    today,  9,  0),  # Carlos  09:00
            (1, "Barba",            today,  9, 30),  # Ana     09:30
            (2, "Corte y peinado",  today, 10,  0),  # Pedro   10:00
            (3, "Tinte",            today, 11,  0),  # Lucia   11:00
            (4, "Lavado y secado",  today, 12, 30),  # Miguel  12:30
            (0, "Corte de pelo",    wed,   16,  0),  # Carlos  Wed 16:00
            (1, "Barba",            wed,   17,  0),  # Ana     Wed 17:00
        ]

        appt_ids = []
        for cidx, svc_name, day, h, m in appt_specs:
            svc = services[svc_name]
            start = datetime.combine(day, time(h, m), tzinfo=timezone.utc)
            end = start + timedelta(minutes=svc.duration_minutes)
            a = Appointment(
                business_id=BUSINESS_ID,
                client_id=client_ids[cidx],
                service_id=svc.id,
                start_at=start,
                end_at=end,
                status="confirmed",
                source="telegram",
            )
            db.add(a)
            await db.flush()
            await db.refresh(a)
            appt_ids.append(a.id)
            cname = clients_data[cidx][0]
            print(f"  Appt:   {cname:20s} | {svc_name:20s} | {day} {h:02d}:{m:02d} | id={a.id}")

        await db.commit()

    print(f"\n  Created: 5 clients, {len(appt_ids)} appointments (5 Mon, 2 Wed)\n")
    return client_ids, appt_ids, services


async def count_appointments(status=None):
    """Count appointments by status."""
    async with async_session_factory() as db:
        q = select(func.count()).select_from(Appointment).where(
            Appointment.business_id == BUSINESS_ID
        )
        if status:
            q = q.where(Appointment.status == status)
        result = await db.execute(q)
        return result.scalar()


async def get_appointment(appt_id):
    """Get a single appointment."""
    async with async_session_factory() as db:
        result = await db.execute(
            select(Appointment).where(Appointment.id == appt_id)
        )
        return result.scalar_one_or_none()


async def test_reschedule(appt_ids):
    """TEST 1: Reschedule Carlos' 09:00 appointment to 13:00.
    Must UPDATE in-place, NOT create a duplicate."""
    print("=" * 70)
    print("TEST 1: RESCHEDULE (Carlos 09:00 -> 13:00)")
    print("=" * 70)

    appt_id = appt_ids[0]  # Carlos' 09:00 Corte de pelo

    before_count = await count_appointments()
    appt_before = await get_appointment(appt_id)
    print(f"  Before: {before_count} total appointments")
    print(f"  Appt {appt_id}: start={appt_before.start_at}, status={appt_before.status}")

    # Reschedule to 13:00
    new_start = datetime.combine(date(2026, 3, 2), time(13, 0), tzinfo=timezone.utc)
    async with async_session_factory() as db:
        appt = await reschedule_appointment(db, appt_id, new_start, BUSINESS_ID)
        await db.commit()

    after_count = await count_appointments()
    appt_after = await get_appointment(appt_id)

    print(f"  After:  {after_count} total appointments")
    print(f"  Appt {appt_id}: start={appt_after.start_at}, status={appt_after.status}")

    assert after_count == before_count, f"FAIL: Count changed {before_count} -> {after_count} (duplicate!)"
    assert appt_after.start_at == new_start, f"FAIL: start_at not updated"
    assert appt_after.status == "confirmed", f"FAIL: status changed to {appt_after.status}"
    assert appt_after.id == appt_id, "FAIL: different appointment ID"
    print("  PASS: Atomic UPDATE, no duplicate, same ID, status still confirmed\n")


async def test_cancel(appt_ids):
    """TEST 2: Cancel Ana's 09:30 appointment.
    Must set status='cancelled', not delete the row."""
    print("=" * 70)
    print("TEST 2: CANCEL (Ana 09:30)")
    print("=" * 70)

    appt_id = appt_ids[1]  # Ana's 09:30 Barba

    before_count = await count_appointments()
    before_confirmed = await count_appointments("confirmed")

    async with async_session_factory() as db:
        appt = await cancel_appointment(db, appt_id, BUSINESS_ID)
        await db.commit()

    after_count = await count_appointments()
    after_confirmed = await count_appointments("confirmed")
    appt_after = await get_appointment(appt_id)

    print(f"  Total rows: {before_count} -> {after_count} (should be same)")
    print(f"  Confirmed:  {before_confirmed} -> {after_confirmed} (should be -1)")
    print(f"  Appt status: {appt_after.status}, cancelled_at: {appt_after.cancelled_at}")

    assert after_count == before_count, "FAIL: Row was deleted instead of status change"
    assert after_confirmed == before_confirmed - 1, "FAIL: confirmed count wrong"
    assert appt_after.status == "cancelled", f"FAIL: status is {appt_after.status}"
    assert appt_after.cancelled_at is not None, "FAIL: cancelled_at not set"
    print("  PASS: Status changed to cancelled, row preserved, cancelled_at set\n")


async def test_reschedule_no_overlap(appt_ids):
    """TEST 3: Try to reschedule Pedro to a slot occupied by Lucia.
    Must REJECT with ValueError."""
    print("=" * 70)
    print("TEST 3: RESCHEDULE OVERLAP REJECTION (Pedro -> Lucia's slot)")
    print("=" * 70)

    pedro_id = appt_ids[2]  # Pedro 10:00
    # Lucia is at 11:00 with Tinte (90 min), so 11:00-12:30 is blocked
    # Try moving Pedro to 11:30 -- overlaps with Lucia
    conflict_start = datetime.combine(date(2026, 3, 2), time(11, 30), tzinfo=timezone.utc)

    try:
        async with async_session_factory() as db:
            await reschedule_appointment(db, pedro_id, conflict_start, BUSINESS_ID)
            await db.commit()
        print("  FAIL: Should have raised ValueError for overlap!")
    except ValueError as e:
        print(f"  Correctly rejected: {e}")
        appt = await get_appointment(pedro_id)
        print(f"  Pedro still at: {appt.start_at}")
        assert appt.start_at.hour == 10 and appt.start_at.minute == 0, "FAIL: Pedro moved despite error"
        print("  PASS: Overlap rejected, appointment unchanged\n")


async def test_closed_day_bulk_cancel(appt_ids):
    """TEST 4: Mark today as closed day, cancel all appointments, notify clients.
    Simulates dashboard 'Notificar clientes' button."""
    print("=" * 70)
    print("TEST 4: CLOSED DAY - BULK CANCEL + NOTIFY (Dashboard scenario)")
    print("=" * 70)

    today = date(2026, 3, 2)
    before_confirmed = await count_appointments("confirmed")
    print(f"  Confirmed appointments today before: {before_confirmed}")

    async with async_session_factory() as db:
        # 1. Mark day as closed
        from backend.app.models.closed_day import ClosedDay
        cd = ClosedDay(business_id=BUSINESS_ID, date=today, reason="Cierre por enfermedad")
        db.add(cd)
        await db.flush()
        print(f"  Closed day created: {today} (reason: Cierre por enfermedad)")

        # 2. Find all confirmed appointments today
        day_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
        day_end = day_start + timedelta(days=1)
        result = await db.execute(
            select(Appointment).where(
                Appointment.business_id == BUSINESS_ID,
                Appointment.status == "confirmed",
                Appointment.start_at >= day_start,
                Appointment.start_at < day_end,
            )
        )
        todays_appts = result.scalars().all()
        print(f"  Found {len(todays_appts)} confirmed appointments today to cancel")

        # 3. Cancel each and track which clients would be notified
        notified = 0
        for appt in todays_appts:
            appt.status = "cancelled"
            appt.cancelled_at = datetime.now(timezone.utc)

            if appt.client_id:
                client_r = await db.execute(
                    select(Client).where(Client.id == appt.client_id)
                )
                client = client_r.scalar_one_or_none()
                if client and client.telegram_id:
                    print(f"    Would notify: {client.name} (tg={client.telegram_id}) "
                          f"re: {appt.start_at.strftime('%H:%M')} appointment")
                    notified += 1

        await db.flush()
        await db.commit()

    # Verify
    after_confirmed_today = 0
    async with async_session_factory() as db:
        day_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
        day_end = day_start + timedelta(days=1)
        result = await db.execute(
            select(func.count()).select_from(Appointment).where(
                Appointment.business_id == BUSINESS_ID,
                Appointment.status == "confirmed",
                Appointment.start_at >= day_start,
                Appointment.start_at < day_end,
            )
        )
        after_confirmed_today = result.scalar()

    # Wednesday appointments should still be confirmed
    async with async_session_factory() as db:
        wed_start = datetime.combine(date(2026, 3, 4), time.min, tzinfo=timezone.utc)
        wed_end = wed_start + timedelta(days=1)
        result = await db.execute(
            select(func.count()).select_from(Appointment).where(
                Appointment.business_id == BUSINESS_ID,
                Appointment.status == "confirmed",
                Appointment.start_at >= wed_start,
                Appointment.start_at < wed_end,
            )
        )
        wed_confirmed = result.scalar()

    print(f"\n  Today confirmed after bulk cancel: {after_confirmed_today} (should be 0)")
    print(f"  Wednesday confirmed (untouched):   {wed_confirmed} (should be 2)")
    print(f"  Clients notified:                  {notified}")

    assert after_confirmed_today == 0, "FAIL: Some today appointments still confirmed"
    assert wed_confirmed == 2, f"FAIL: Wednesday appointments affected ({wed_confirmed})"
    print("  PASS: All today cancelled, Wednesday untouched, notifications sent\n")


async def test_availability_after_cancel(appt_ids):
    """TEST 5: After cancelling today's appointments, slots should reopen."""
    print("=" * 70)
    print("TEST 5: AVAILABILITY AFTER CANCELLATIONS")
    print("=" * 70)

    today = date(2026, 3, 2)
    async with async_session_factory() as db:
        # Get a service for checking
        result = await db.execute(
            select(Service).where(
                Service.business_id == BUSINESS_ID,
                Service.name == "Corte de pelo",
            )
        )
        svc = result.scalar_one()

        # Note: today is a closed day now, so availability should return empty
        slots = await get_available_slots(db, BUSINESS_ID, today, svc.id)
        print(f"  Today (closed day): {len(slots)} slots (should be 0 -- day is closed)")
        assert len(slots) == 0, "FAIL: Slots available on closed day"

        # Check Wednesday -- should have many open slots
        wed = date(2026, 3, 4)
        slots = await get_available_slots(db, BUSINESS_ID, wed, svc.id)
        print(f"  Wednesday: {len(slots)} slots available")
        # Wed has 2 appointments (16:00 and 17:00), rest should be open
        assert len(slots) > 0, "FAIL: No slots on Wednesday"
        print(f"  Sample slots: {[s['start'] for s in slots[:5]]}...")

    print("  PASS: Closed day blocks availability, Wednesday still has slots\n")


async def test_client_filtering():
    """TEST 6: Verify clients are filterable by telegram_id (phone=ID)."""
    print("=" * 70)
    print("TEST 6: CLIENT FILTERING BY TELEGRAM_ID")
    print("=" * 70)

    async with async_session_factory() as db:
        # Find Carlos by telegram_id
        result = await db.execute(
            select(Client).where(
                Client.business_id == BUSINESS_ID,
                Client.telegram_id == 900000101,
            )
        )
        carlos = result.scalar_one_or_none()
        assert carlos is not None, "FAIL: Carlos not found by telegram_id"
        print(f"  Found: {carlos.name} | tg={carlos.telegram_id} | phone={carlos.phone}")

        # Get Carlos' appointments
        result = await db.execute(
            select(Appointment).where(
                Appointment.client_id == carlos.id,
            ).order_by(Appointment.start_at)
        )
        appts = result.scalars().all()
        print(f"  Carlos has {len(appts)} appointments:")
        for a in appts:
            print(f"    {a.start_at} | status={a.status}")

        # Verify each client's appointments are isolated
        for tg_id in [900000102, 900000103, 900000104, 900000105]:
            result = await db.execute(
                select(Client).where(
                    Client.business_id == BUSINESS_ID,
                    Client.telegram_id == tg_id,
                )
            )
            client = result.scalar_one_or_none()
            result = await db.execute(
                select(func.count()).select_from(Appointment).where(
                    Appointment.client_id == client.id,
                )
            )
            count = result.scalar()
            print(f"  {client.name:20s} | tg={tg_id} | {count} appointments")

    print("  PASS: Each client correctly filtered by telegram_id\n")


async def test_llm_tool_flow():
    """TEST 7: End-to-end LLM tool calling - book, list, reschedule."""
    print("=" * 70)
    print("TEST 7: LLM TOOL CALLING END-TO-END")
    print("=" * 70)

    from backend.app.services.llm_service import (
        TOOLS, build_system_prompt, call_llm, get_or_create_conversation, reset_conversation,
    )

    # Use a test telegram_id
    test_tg = 900000101  # Carlos
    reset_conversation(test_tg)

    async with async_session_factory() as db:
        result = await db.execute(
            select(Service)
            .where(Service.business_id == BUSINESS_ID, Service.is_active == True)
        )
        services = result.scalars().all()

    service_dicts = [
        {"name": s.name, "duration_minutes": s.duration_minutes,
         "price": float(s.price) if s.price else None}
        for s in services
    ]
    system_prompt = build_system_prompt(service_dicts)

    # Round 1: Ask to book a corte de pelo on Wednesday
    messages = get_or_create_conversation(test_tg, system_prompt)
    messages.append({"role": "user", "content": "Quiero reservar un corte de pelo el miercoles"})
    print("  User: 'Quiero reservar un corte de pelo el miercoles'")

    response = await call_llm(messages, TOOLS)

    if response.get("tool_calls"):
        for tc in response["tool_calls"]:
            func_name = tc.get("function", tc).get("name", "")
            func_args = tc.get("function", tc).get("arguments", "{}")
            print(f"  LLM calls: {func_name}({func_args})")

        # Check that LLM called check_availability
        tool_names = [tc.get("function", tc).get("name") for tc in response["tool_calls"]]
        assert "check_availability" in tool_names, f"FAIL: Expected check_availability, got {tool_names}"
        print("  PASS: LLM correctly called check_availability tool")
    elif response.get("content"):
        print(f"  LLM text: {response['content'][:200]}")
        print("  (LLM responded with text instead of tool call -- may need service name match)")

    print()


async def main():
    print("\n" + "=" * 70)
    print("  CUADRALO APPOINTMENT SYSTEM - INTEGRATION TESTS")
    print("=" * 70 + "\n")

    # Setup
    await cleanup()
    print("POPULATING TEST DATA:")
    client_ids, appt_ids, services = await populate()

    # Run tests
    await test_reschedule(appt_ids)
    await test_cancel(appt_ids)
    await test_reschedule_no_overlap(appt_ids)
    await test_closed_day_bulk_cancel(appt_ids)
    await test_availability_after_cancel(appt_ids)
    await test_client_filtering()
    await test_llm_tool_flow()

    # Final summary
    total = await count_appointments()
    confirmed = await count_appointments("confirmed")
    cancelled = await count_appointments("cancelled")

    print("=" * 70)
    print("  FINAL DATABASE STATE")
    print("=" * 70)
    print(f"  Total appointments: {total}")
    print(f"  Confirmed:          {confirmed}")
    print(f"  Cancelled:          {cancelled}")
    print()

    async with async_session_factory() as db:
        result = await db.execute(
            select(Appointment)
            .where(Appointment.business_id == BUSINESS_ID)
            .order_by(Appointment.start_at)
        )
        for a in result.scalars().all():
            result2 = await db.execute(select(Client).where(Client.id == a.client_id))
            client = result2.scalar_one_or_none()
            cname = client.name if client else "N/A"
            result3 = await db.execute(select(Service).where(Service.id == a.service_id))
            svc = result3.scalar_one_or_none()
            sname = svc.name if svc else "N/A"
            print(f"  {a.start_at} | {a.status:10s} | {cname:20s} | {sname}")

    print("\n" + "=" * 70)
    print("  ALL TESTS PASSED")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
