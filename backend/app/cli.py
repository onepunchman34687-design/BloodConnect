"""Protected CLI commands.

The first administrator is created here. No credential is ever hardcoded: the
command asks for the email and for the password, and the password is hidden
while it is typed.
"""

import click

from .auth import service as auth_service
from .common.errors import ApiError
from .extensions import db
from .models import Role, User, UserStatus


def _find_user_by_email(email: str) -> User | None:
    return db.session.scalar(
        db.select(User).where(db.func.lower(User.email) == email.strip().lower())
    )


# Demo hospitals around Bengaluru. Each one gets its own account, so a donor can
# see it and ask to give blood there. Coordinates are approximate.
DEMO_HOSPITALS = [
    ("MG Road General Hospital", "12 MG Road, Bengaluru 560001", 12.9750, 77.6050),
    ("St Mary's Trust Hospital", "5 Residency Road, Bengaluru 560025", 12.9690, 77.6000),
    ("Green Valley Medical Centre", "44 Indiranagar 100 Feet Road, Bengaluru 560038", 12.9719, 77.6412),
    ("Lakeview Multispeciality Hospital", "88 Koramangala 5th Block, Bengaluru 560095", 12.9345, 77.6266),
    ("Sunrise Heart Institute", "21 Jayanagar 4th Block, Bengaluru 560011", 12.9299, 77.5826),
    ("Ravi Children's Hospital", "7 Malleshwaram 8th Cross, Bengaluru 560003", 13.0031, 77.5709),
    ("Apex Trauma Centre", "19 Rajajinagar 1st Block, Bengaluru 560010", 12.9915, 77.5546),
    ("Harmony Women's Hospital", "63 Basavanagudi, Bengaluru 560004", 12.9422, 77.5738),
    ("Northside General Hospital", "102 Yelahanka New Town, Bengaluru 560064", 13.1007, 77.5963),
    ("Eastpoint Medical College Hospital", "9 Whitefield Main Road, Bengaluru 560066", 12.9698, 77.7500),
    ("Sai Specialty Hospital", "34 BTM Layout 2nd Stage, Bengaluru 560076", 12.9166, 77.6101),
    ("Prashanth Care Hospital", "12 HSR Layout Sector 2, Bengaluru 560102", 12.9121, 77.6446),
    ("Vidyaranya Hospital", "56 JP Nagar 6th Phase, Bengaluru 560078", 12.9077, 77.5851),
    ("Sanjeevini Hospital", "78 Banashankari 2nd Stage, Bengaluru 560070", 12.9250, 77.5468),
    ("Nova Life Hospital", "3 Hebbal Flyover Road, Bengaluru 560024", 13.0358, 77.5971),
    ("Sri Krishna Hospital", "27 Yeshwanthpur, Bengaluru 560022", 13.0233, 77.5540),
    ("Cauvery Medical Centre", "15 Kanakapura Main Road, Bengaluru 560062", 12.8830, 77.5480),
    ("Ashraya Hospital", "41 Electronic City Phase 1, Bengaluru 560100", 12.8452, 77.6602),
    ("Silverline Hospital", "6 Marathahalli Bridge, Bengaluru 560037", 12.9590, 77.6974),
    ("Anugraha Hospital", "22 Peenya Industrial Area, Bengaluru 560058", 13.0287, 77.5194),
    ("Vasudeva Hospital", "31 Nagarbhavi, Bengaluru 560072", 12.9595, 77.5100),
    ("Sparsh Orthopaedic Hospital", "18 Vijayanagar, Bengaluru 560040", 12.9719, 77.5290),
    ("Manasa Hospital", "52 RR Nagar, Bengaluru 560098", 12.9240, 77.5100),
    ("Sunflower Hospital", "9 Kalyan Nagar, Bengaluru 560043", 13.0280, 77.6400),
    ("Aster Care Hospital", "70 Kammanahalli, Bengaluru 560084", 13.0130, 77.6350),
    ("Regency Hospital", "14 Bellandur, Bengaluru 560103", 12.9260, 77.6760),
    ("Kaveri Heart Centre", "25 Sadashivanagar, Bengaluru 560080", 13.0068, 77.5780),
    ("Ganga Hospital", "17 Hennur Road, Bengaluru 560077", 13.0200, 77.6300),
    ("Shanti Hospital", "8 Sarjapur Road, Bengaluru 560035", 12.9070, 77.6800),
    ("Divine Touch Hospital", "39 Tumkur Road, Bengaluru 560073", 13.0400, 77.5130),
]


def _sample_licence_pdf() -> bytes:
    """A small, valid one-page PDF for the demo hospitals."""
    text = b"BT /F1 14 Tf 30 110 Td (BloodConnect demo licence) Tj ET"
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(bodies, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"

    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(bodies) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(bodies) + 1,
        xref_at,
    )
    return bytes(out)


DEMO_FLOORS = (
    "Ground floor",
    "First floor",
    "Second floor",
    "Third floor",
    "Fourth floor",
    "Fifth floor",
)
DEMO_STOCK_BASE = (14, 9, 6, 12, 4, 8, 3, 7)


def _demo_room_number(index: int, floor: str) -> int:
    """Room numbers follow the BloodConnect layout: 1-50 up to Fourth floor, 41-55 on Fifth."""
    if floor == "Fifth floor":
        return 41 + (index - 1) % 15
    return 1 + ((index - 1) * 7) % 50


def _ensure_demo_blood_bank(hospital, index: int) -> None:
    """Set the demo blood bank floor, room and sample stock when they are missing."""
    from .hospital.service import STOCK_ORDER
    from .models import HospitalBloodStock

    floor = DEMO_FLOORS[(index - 1) % len(DEMO_FLOORS)]
    hospital.blood_bank_floor = floor
    hospital.blood_bank_room = f"Room {_demo_room_number(index, floor)}"
    hospital.blood_bank_bed = f"Bed {1 + (index - 1) % 8}"
    hospital.donation_days = "Monday to Saturday"
    hospital.donation_open_time = "09:00"
    hospital.donation_close_time = "17:00"
    existing = {
        row.blood_group
        for row in db.session.scalars(
            db.select(HospitalBloodStock).where(HospitalBloodStock.hospital_id == hospital.id)
        ).all()
    }
    for position, group in enumerate(STOCK_ORDER):
        if group in existing:
            continue
        units = (DEMO_STOCK_BASE[position] + index) % 15
        db.session.add(
            HospitalBloodStock(hospital_id=hospital.id, blood_group=group, units=units)
        )


def _ensure_sample_licence(hospital) -> bool:
    """Add the sample licence to a seeded hospital that has none."""
    from io import BytesIO

    from werkzeug.datastructures import FileStorage

    from .common.storage import save_document
    from .models import HospitalDocument
    from .models.enums import DocumentType

    existing = db.session.scalar(
        db.select(HospitalDocument.id)
        .where(
            HospitalDocument.hospital_id == hospital.id,
            HospitalDocument.doc_type == DocumentType.LICENCE,
        )
        .limit(1)
    )
    if existing is not None:
        return False

    stored_name, size, extension = save_document(
        FileStorage(stream=BytesIO(_sample_licence_pdf()), filename="licence-demo.pdf"),
        "licence",
    )
    db.session.add(
        HospitalDocument(
            hospital_id=hospital.id,
            doc_type=DocumentType.LICENCE,
            stored_filename=stored_name,
            original_name="licence-demo.pdf",
            content_type=extension,
            size_bytes=size,
        )
    )
    return True


def register_cli(app) -> None:
    @app.cli.command("create-admin")
    @click.option("--email", prompt="Administrator email")
    @click.password_option(
        "--password",
        prompt="Administrator password (hidden)",
        confirmation_prompt=True,
    )
    @click.option(
        "--force",
        is_flag=True,
        help="Create an administrator even if one already exists.",
    )
    def create_admin(email: str, password: str, force: bool) -> None:
        """Create an administrator account."""
        from .common.validation import validate_email, validate_password

        try:
            email = validate_email(email)
            validate_password(password)
        except ApiError as err:
            raise click.ClickException(err.message) from None

        admin_count = db.session.scalar(
            db.select(db.func.count()).select_from(User).where(User.role == Role.ADMIN)
        )
        if admin_count and not force:
            raise click.ClickException(
                "An administrator already exists. Use --force to create another one."
            )

        if _find_user_by_email(email) is not None:
            raise click.ClickException(f"An account with {email} already exists.")

        admin = User(email=email, role=Role.ADMIN, status=UserStatus.ACTIVE)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()

        click.echo(f"Administrator created: {admin.email}")
        click.echo("The password is not stored anywhere in plain text.")

    @app.cli.command("suspend-user")
    @click.argument("email")
    @click.option("--reason", prompt="Reason for suspension")
    def suspend_user(email: str, reason: str) -> None:
        """Suspend an account and revoke its active sessions."""
        user = _find_user_by_email(email)
        if user is None:
            raise click.ClickException(f"No account found for {email}.")

        auth_service.suspend_account(user, reason)
        click.echo(f"Suspended {user.email}. All active sessions are revoked.")

    @app.cli.command("reactivate-user")
    @click.argument("email")
    def reactivate_user(email: str) -> None:
        """Return a suspended account to active."""
        user = _find_user_by_email(email)
        if user is None:
            raise click.ClickException(f"No account found for {email}.")

        auth_service.reactivate_account(user)
        click.echo(f"Reactivated {user.email}. The user must log in again.")

    @app.cli.command("list-admins")
    def list_admins() -> None:
        """Show administrator accounts (email and status only)."""
        admins = db.session.scalars(
            db.select(User).where(User.role == Role.ADMIN).order_by(User.created_at)
        ).all()
        if not admins:
            click.echo("No administrator accounts yet. Run: flask create-admin")
            return
        for admin in admins:
            click.echo(f"{admin.email}  status={admin.status.value}  id={admin.id}")

    @app.cli.command("seed-hospitals")
    @click.option("--count", default=30, show_default=True, help="How many demo hospitals to add.")
    @click.password_option(
        "--password",
        prompt="Password for the seeded hospital accounts (hidden)",
        confirmation_prompt=True,
    )
    def seed_hospitals(count: int, password: str) -> None:
        """Create approved demo hospitals, with a sample licence on each one."""
        from .common.validation import validate_email, validate_password
        from .models import Hospital
        from .models.enums import HospitalStatus

        try:
            validate_password(password)
        except ApiError as err:
            raise click.ClickException(err.message) from None

        created = 0
        licences = 0
        for index, (name, address, latitude, longitude) in enumerate(
            DEMO_HOSPITALS[:count], start=1
        ):
            email = validate_email(f"hospital{index:02d}@demo.bloodconnect.local")
            user = _find_user_by_email(email)

            if user is None:
                user = User(email=email, role=Role.HOSPITAL, status=UserStatus.ACTIVE)
                user.set_password(password)
                db.session.add(user)
                db.session.flush()

                hospital = Hospital(
                    user_id=user.id,
                    name=name,
                    address=address,
                    phone="+91 80 4000 %04d" % index,
                    contact_email=f"bloodbank{index:02d}@demo.bloodconnect.local",
                    representative_name="Blood Bank Officer",
                    latitude=latitude,
                    longitude=longitude,
                    arrival_instructions="Ask for the blood bank at the main reception.",
                    status=HospitalStatus.APPROVED,
                    submitted_at=db.func.now(),
                    reviewed_at=db.func.now(),
                )
                db.session.add(hospital)
                db.session.flush()
                created += 1
            else:
                hospital = db.session.scalar(
                    db.select(Hospital).where(Hospital.user_id == user.id)
                )

            if hospital is not None:
                _ensure_demo_blood_bank(hospital, index)
            if hospital is not None and _ensure_sample_licence(hospital):
                licences += 1

        db.session.commit()
        click.echo(
            f"Created {created} hospital account(s) and {licences} sample licence(s). "
            "The password is the one you typed."
        )

    @app.cli.command("seed-demo-hospitals")
    @click.password_option(
        "--password",
        prompt="Password for the demo hospital accounts (hidden)",
        confirmation_prompt=True,
    )
    def seed_demo_hospitals(password: str) -> None:
        """Create requester and supplier demo hospitals with sample stock."""
        from .common.validation import validate_email, validate_password
        from .hospital.service import STOCK_ORDER
        from .models import Hospital, HospitalBloodStock
        from .models.enums import HospitalStatus

        try:
            validate_password(password)
        except ApiError as err:
            raise click.ClickException(err.message) from None

        demo_rows = [
            (
                "Demo Requester Hospital",
                "demo.hospital@bloodconnect.local",
                "12 MG Road, Bengaluru 560001",
                {"O+": 1, "A+": 0, "B+": 0, "AB+": 0},
            ),
            (
                "Demo Supplier Hospital",
                "demo.supplier@bloodconnect.local",
                "12 MG Road, Bengaluru 560001",
                {"O+": 12, "A+": 5, "B+": 3, "AB+": 0},
            ),
        ]
        created = 0
        for name, email, address, sample_stock in demo_rows:
            email = validate_email(email)
            user = _find_user_by_email(email)
            if user is None:
                user = User(email=email, role=Role.HOSPITAL, status=UserStatus.ACTIVE)
                user.set_password(password)
                db.session.add(user)
                db.session.flush()
            hospital = db.session.scalar(
                db.select(Hospital).where(Hospital.user_id == user.id)
            )
            if hospital is None:
                hospital = Hospital(
                    user_id=user.id,
                    name=name,
                    address=address,
                    phone="+91 80 1234 5678",
                    contact_email="bloodbank@example.org",
                    representative_name="Demo Officer",
                    latitude=12.96,
                    longitude=77.59,
                    arrival_instructions="Ask for the blood bank.",
                    status=HospitalStatus.APPROVED,
                    submitted_at=db.func.now(),
                    reviewed_at=db.func.now(),
                )
                db.session.add(hospital)
                db.session.flush()
                created += 1

            existing = {
                row.blood_group
                for row in db.session.scalars(
                    db.select(HospitalBloodStock).where(
                        HospitalBloodStock.hospital_id == hospital.id
                    )
                ).all()
            }
            for group in STOCK_ORDER:
                if group not in existing:
                    db.session.add(
                        HospitalBloodStock(
                            hospital_id=hospital.id,
                            blood_group=group,
                            units=sample_stock.get(group, 0),
                        )
                    )

        db.session.commit()
        click.echo(
            f"Created {created} demo hospital account(s). "
            "The password is the one you typed."
        )

    @app.cli.command("seed-awareness")
    def seed_awareness() -> None:
        """Insert starter educational content."""
        from .awareness.service import seed_awareness_content

        created = seed_awareness_content()
        click.echo(f"Inserted {created} awareness article(s).")
