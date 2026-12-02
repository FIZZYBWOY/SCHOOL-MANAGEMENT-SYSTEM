#!/usr/bin/env python3
"""
Demo data seeding script for Kinaawa High School Kyengera Mugongo.

Run with: python -m app.scripts.seed_demo

This script is idempotent - running it multiple times will not create duplicates.
"""

import asyncio
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from tabulate import tabulate

from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal, init_db
from app.core.security import hash_password
from app.models.tenant import Tenant
from app.models.user import User
from app.models.role import Role
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.class_ import Class, LevelCategory
from app.models.student import Student, Gender, BoardingStatus, StudentStatus
from app.models.guardian import Guardian
from app.models.student_guardian import StudentGuardian
from app.models.fee_structure import FeeStructure
from app.models.invoice import Invoice, InvoiceStatus
from app.models.ledger_entry import LedgerEntry, LedgerEntryType, LedgerEntrySource
from app.models.assessment import Assessment, AssessmentType
from app.models.subject import Subject
from app.models.report_card import ReportCard, ReportCardStatus
from app.services.subject import SubjectService
from app.services.grading_scheme import GradingSchemeService
from app.services.assessment import AssessmentTypeService, AssessmentService
from app.services.notification import NotificationService
from app.services.fee_structure import FeeStructureService
from app.services.invoice import InvoiceService
from app.services.ledger import LedgerService
from app.services.mark import MarkService
from app.schemas.mark import MarkCreate
from app.services.report_card import ReportCardService
from app.schemas.report_card import ReportCardGenerateRequest, ReportCardPublishRequest


# Configuration
TENANT_NAME = "Kinaawa High School Kyengera Mugongo"
TENANT_SLUG = "kinaawa-high-kyengera-mugongo"

DEMO_USERS = [
    {"email": "director@kinaawa.ac.ug", "role": "director", "full_name": "School Director"},
    {"email": "headteacher@kinaawa.ac.ug", "role": "headteacher", "full_name": "Headteacher"},
    {"email": "bursar@kinaawa.ac.ug", "role": "bursar", "full_name": "School Bursar"},
    {"email": "teacher@kinaawa.ac.ug", "role": "teacher", "full_name": "Class Teacher"},
]

DEMO_PASSWORD = "DemoPass123!"

ACADEMIC_YEAR_NAME = "2026"
TERM_NAME = "Term 3"

CLASSES = [
    {"name": "S.1 North", "level_category": "o_level", "stream": "North"},
    {"name": "S.2 North", "level_category": "o_level", "stream": "North"},
    {"name": "S.3 Science", "level_category": "o_level", "stream": "Science"},
    {"name": "S.4 Arts", "level_category": "o_level", "stream": "Arts"},
]

# Student & Guardian data for Micro-Step 6A-2
STUDENT_DATA = [
    # S.1 North students
    {
        "class_name": "S.1 North",
        "admission_number": "STU2026001",
        "first_name": "Kato",
        "last_name": "Mukasa",
        "other_names": "Junior",
        "gender": Gender.MALE,
        "date_of_birth": date(2012, 3, 15),
        "boarding_status": BoardingStatus.DAY,
        "guardian": {
            "full_name": "John Mukasa",
            "phone_number": "+256701234567",
            "email": "j.mukasa@email.com",
            "relationship_type": "Father",
        },
    },
    {
        "class_name": "S.1 North",
        "admission_number": "STU2026002",
        "first_name": "Nabatanzi",
        "last_name": "Namugga",
        "other_names": "Grace",
        "gender": Gender.FEMALE,
        "date_of_birth": date(2012, 7, 22),
        "boarding_status": BoardingStatus.DAY,
        "guardian": {
            "full_name": "Sarah Namugga",
            "phone_number": "+256702345678",
            "email": "s.namugga@email.com",
            "relationship_type": "Mother",
        },
    },
    {
        "class_name": "S.1 North",
        "admission_number": "STU2026003",
        "first_name": "Ssali",
        "last_name": "Kiggundu",
        "other_names": "Emmanuel",
        "gender": Gender.MALE,
        "date_of_birth": date(2011, 11, 5),
        "boarding_status": BoardingStatus.BOARDING,
        "guardian": {
            "full_name": "Peter Kiggundu",
            "phone_number": "+256703456789",
            "email": "p.kiggundu@email.com",
            "relationship_type": "Father",
        },
    },
    {
        "class_name": "S.1 North",
        "admission_number": "STU2026004",
        "first_name": "Nalubega",
        "last_name": "Kasule",
        "other_names": "Esther",
        "gender": Gender.FEMALE,
        "date_of_birth": date(2012, 1, 30),
        "boarding_status": BoardingStatus.DAY,
        "guardian": {
            "full_name": "Mary Kasule",
            "phone_number": "+256704567890",
            "email": "m.kasule@email.com",
            "relationship_type": "Mother",
        },
    },
    # S.4 Arts students
    {
        "class_name": "S.4 Arts",
        "admission_number": "STU2026005",
        "first_name": "Muwonge",
        "last_name": "Ssebuggwawo",
        "other_names": "David",
        "gender": Gender.MALE,
        "date_of_birth": date(2009, 5, 18),
        "boarding_status": BoardingStatus.DAY,
        "guardian": {
            "full_name": "Joseph Ssebuggwawo",
            "phone_number": "+256705678901",
            "email": "j.ssebuggwawo@email.com",
            "relationship_type": "Father",
        },
    },
    {
        "class_name": "S.4 Arts",
        "admission_number": "STU2026006",
        "first_name": "Nakato",
        "last_name": "Nambogo",
        "other_names": "Rebecca",
        "gender": Gender.FEMALE,
        "date_of_birth": date(2009, 9, 12),
        "boarding_status": BoardingStatus.BOARDING,
        "guardian": {
            "full_name": "Agnes Nambogo",
            "phone_number": "+256706789012",
            "email": "a.nambogo@email.com",
            "relationship_type": "Mother",
        },
    },
    {
        "class_name": "S.4 Arts",
        "admission_number": "STU2026007",
        "first_name": "Kato",
        "last_name": "Lwanga",
        "other_names": "Paul",
        "gender": Gender.MALE,
        "date_of_birth": date(2008, 12, 3),
        "boarding_status": BoardingStatus.DAY,
        "guardian": {
            "full_name": "Francis Lwanga",
            "phone_number": "+256707890123",
            "email": "f.lwanga@email.com",
            "relationship_type": "Father",
        },
    },
    {
        "class_name": "S.4 Arts",
        "admission_number": "STU2026008",
        "first_name": "Nabwire",
        "last_name": "Muyingo",
        "other_names": "Lydia",
        "gender": Gender.FEMALE,
        "date_of_birth": date(2009, 4, 25),
        "boarding_status": BoardingStatus.DAY,
        "guardian": {
            "full_name": "Rose Muyingo",
            "phone_number": "+256708901234",
            "email": "r.muyingo@email.com",
            "relationship_type": "Mother",
        },
    },
]

# Fee structure for Term 3
FEE_STRUCTURE_DATA = {
    "name": "Term 3 Tuition",
    "amount": 450000.00,  # UGX 450,000 per term
}

# Assessment configuration for O-Level subjects
ASSESSMENT_CONFIG = [
    {"code": "CAT1", "name": "Continuous Assessment 1", "weight": 15.0, "is_exam": False},
    {"code": "CAT2", "name": "Continuous Assessment 2", "weight": 15.0, "is_exam": False},
    {"code": "CAT3", "name": "Continuous Assessment 3", "weight": 10.0, "is_exam": False},
    {"code": "MIDTERM", "name": "Midterm Exam", "weight": 20.0, "is_exam": True},
    {"code": "ENDTERM", "name": "End of Term Exam", "weight": 40.0, "is_exam": True},
]

# Sample marks data - for each student, subject, assessment combination
# We'll use core O-Level subjects: English, Mathematics, Biology, Chemistry, Physics, Geography, History, Commerce
SAMPLE_MARKS = {
    # S.1 North - Student 1 (STU2026001) - Good performer
    "STU2026001": {
        "ENG": {"CAT1": 78, "CAT2": 82, "CAT3": 75, "MIDTERM": 80, "ENDTERM": 85},
        "MAT": {"CAT1": 72, "CAT2": 76, "CAT3": 70, "MIDTERM": 74, "ENDTERM": 78},
        "BIO": {"CAT1": 68, "CAT2": 72, "CAT3": 65, "MIDTERM": 70, "ENDTERM": 75},
        "CHM": {"CAT1": 65, "CAT2": 68, "CAT3": 62, "MIDTERM": 66, "ENDTERM": 70},
        "PHY": {"CAT1": 70, "CAT2": 74, "CAT3": 68, "MIDTERM": 72, "ENDTERM": 76},
        "GEO": {"CAT1": 75, "CAT2": 78, "CAT3": 72, "MIDTERM": 76, "ENDTERM": 80},
        "HIS": {"CAT1": 80, "CAT2": 82, "CAT3": 78, "MIDTERM": 80, "ENDTERM": 84},
        "COM": {"CAT1": 72, "CAT2": 76, "CAT3": 70, "MIDTERM": 74, "ENDTERM": 78},
    },
    # S.1 North - Student 2 (STU2026002) - Average performer
    "STU2026002": {
        "ENG": {"CAT1": 60, "CAT2": 65, "CAT3": 58, "MIDTERM": 62, "ENDTERM": 68},
        "MAT": {"CAT1": 55, "CAT2": 58, "CAT3": 52, "MIDTERM": 56, "ENDTERM": 60},
        "BIO": {"CAT1": 50, "CAT2": 55, "CAT3": 48, "MIDTERM": 52, "ENDTERM": 58},
        "CHM": {"CAT1": 48, "CAT2": 52, "CAT3": 45, "MIDTERM": 50, "ENDTERM": 55},
        "PHY": {"CAT1": 52, "CAT2": 56, "CAT3": 50, "MIDTERM": 54, "ENDTERM": 58},
        "GEO": {"CAT1": 62, "CAT2": 65, "CAT3": 60, "MIDTERM": 64, "ENDTERM": 68},
        "HIS": {"CAT1": 65, "CAT2": 68, "CAT3": 62, "MIDTERM": 66, "ENDTERM": 70},
        "COM": {"CAT1": 58, "CAT2": 62, "CAT3": 55, "MIDTERM": 60, "ENDTERM": 65},
    },
    # S.1 North - Student 3 (STU2026003) - Strong performer
    "STU2026003": {
        "ENG": {"CAT1": 85, "CAT2": 88, "CAT3": 82, "MIDTERM": 86, "ENDTERM": 90},
        "MAT": {"CAT1": 82, "CAT2": 85, "CAT3": 80, "MIDTERM": 84, "ENDTERM": 88},
        "BIO": {"CAT1": 78, "CAT2": 82, "CAT3": 75, "MIDTERM": 80, "ENDTERM": 85},
        "CHM": {"CAT1": 76, "CAT2": 80, "CAT3": 74, "MIDTERM": 78, "ENDTERM": 82},
        "PHY": {"CAT1": 79, "CAT2": 82, "CAT3": 76, "MIDTERM": 80, "ENDTERM": 84},
        "GEO": {"CAT1": 82, "CAT2": 85, "CAT3": 80, "MIDTERM": 84, "ENDTERM": 88},
        "HIS": {"CAT1": 85, "CAT2": 88, "CAT3": 82, "MIDTERM": 86, "ENDTERM": 90},
        "COM": {"CAT1": 80, "CAT2": 84, "CAT3": 78, "MIDTERM": 82, "ENDTERM": 86},
    },
    # S.1 North - Student 4 (STU2026004) - Below average
    "STU2026004": {
        "ENG": {"CAT1": 45, "CAT2": 48, "CAT3": 42, "MIDTERM": 46, "ENDTERM": 50},
        "MAT": {"CAT1": 40, "CAT2": 44, "CAT3": 38, "MIDTERM": 42, "ENDTERM": 46},
        "BIO": {"CAT1": 38, "CAT2": 42, "CAT3": 35, "MIDTERM": 40, "ENDTERM": 44},
        "CHM": {"CAT1": 35, "CAT2": 38, "CAT3": 32, "MIDTERM": 36, "ENDTERM": 40},
        "PHY": {"CAT1": 42, "CAT2": 46, "CAT3": 40, "MIDTERM": 44, "ENDTERM": 48},
        "GEO": {"CAT1": 48, "CAT2": 50, "CAT3": 45, "MIDTERM": 48, "ENDTERM": 52},
        "HIS": {"CAT1": 50, "CAT2": 54, "CAT3": 48, "MIDTERM": 52, "ENDTERM": 56},
        "COM": {"CAT1": 44, "CAT2": 48, "CAT3": 42, "MIDTERM": 46, "ENDTERM": 50},
    },
    # S.4 Arts - Student 5 (STU2026005) - Good
    "STU2026005": {
        "ENG": {"CAT1": 75, "CAT2": 78, "CAT3": 72, "MIDTERM": 76, "ENDTERM": 80},
        "MAT": {"CAT1": 68, "CAT2": 72, "CAT3": 65, "MIDTERM": 70, "ENDTERM": 74},
        "LIT": {"CAT1": 80, "CAT2": 82, "CAT3": 78, "MIDTERM": 80, "ENDTERM": 84},
        "GEO": {"CAT1": 72, "CAT2": 76, "CAT3": 70, "MIDTERM": 74, "ENDTERM": 78},
        "HIS": {"CAT1": 78, "CAT2": 80, "CAT3": 75, "MIDTERM": 78, "ENDTERM": 82},
        "COM": {"CAT1": 70, "CAT2": 74, "CAT3": 68, "MIDTERM": 72, "ENDTERM": 76},
        "CRE": {"CAT1": 76, "CAT2": 78, "CAT3": 74, "MIDTERM": 76, "ENDTERM": 80},
        "KIS": {"CAT1": 65, "CAT2": 68, "CAT3": 62, "MIDTERM": 66, "ENDTERM": 70},
    },
    # S.4 Arts - Student 6 (STU2026006) - Average
    "STU2026006": {
        "ENG": {"CAT1": 58, "CAT2": 62, "CAT3": 55, "MIDTERM": 60, "ENDTERM": 65},
        "MAT": {"CAT1": 52, "CAT2": 56, "CAT3": 50, "MIDTERM": 54, "ENDTERM": 58},
        "LIT": {"CAT1": 62, "CAT2": 66, "CAT3": 58, "MIDTERM": 64, "ENDTERM": 68},
        "GEO": {"CAT1": 56, "CAT2": 60, "CAT3": 52, "MIDTERM": 58, "ENDTERM": 62},
        "HIS": {"CAT1": 60, "CAT2": 64, "CAT3": 56, "MIDTERM": 62, "ENDTERM": 66},
        "COM": {"CAT1": 54, "CAT2": 58, "CAT3": 50, "MIDTERM": 56, "ENDTERM": 60},
        "CRE": {"CAT1": 58, "CAT2": 62, "CAT3": 55, "MIDTERM": 60, "ENDTERM": 65},
        "KIS": {"CAT1": 50, "CAT2": 54, "CAT3": 48, "MIDTERM": 52, "ENDTERM": 56},
    },
    # S.4 Arts - Student 7 (STU2026007) - Strong
    "STU2026007": {
        "ENG": {"CAT1": 82, "CAT2": 85, "CAT3": 80, "MIDTERM": 84, "ENDTERM": 88},
        "MAT": {"CAT1": 78, "CAT2": 82, "CAT3": 76, "MIDTERM": 80, "ENDTERM": 84},
        "LIT": {"CAT1": 85, "CAT2": 88, "CAT3": 82, "MIDTERM": 86, "ENDTERM": 90},
        "GEO": {"CAT1": 80, "CAT2": 84, "CAT3": 78, "MIDTERM": 82, "ENDTERM": 86},
        "HIS": {"CAT1": 82, "CAT2": 86, "CAT3": 80, "MIDTERM": 84, "ENDTERM": 88},
        "COM": {"CAT1": 78, "CAT2": 82, "CAT3": 76, "MIDTERM": 80, "ENDTERM": 84},
        "CRE": {"CAT1": 80, "CAT2": 84, "CAT3": 78, "MIDTERM": 82, "ENDTERM": 86},
        "KIS": {"CAT1": 75, "CAT2": 78, "CAT3": 72, "MIDTERM": 76, "ENDTERM": 80},
    },
    # S.4 Arts - Student 8 (STU2026008) - Below average
    "STU2026008": {
        "ENG": {"CAT1": 42, "CAT2": 46, "CAT3": 40, "MIDTERM": 44, "ENDTERM": 48},
        "MAT": {"CAT1": 38, "CAT2": 42, "CAT3": 35, "MIDTERM": 40, "ENDTERM": 44},
        "LIT": {"CAT1": 45, "CAT2": 48, "CAT3": 42, "MIDTERM": 46, "ENDTERM": 50},
        "GEO": {"CAT1": 40, "CAT2": 44, "CAT3": 38, "MIDTERM": 42, "ENDTERM": 46},
        "HIS": {"CAT1": 44, "CAT2": 48, "CAT3": 40, "MIDTERM": 46, "ENDTERM": 50},
        "COM": {"CAT1": 38, "CAT2": 42, "CAT3": 35, "MIDTERM": 40, "ENDTERM": 44},
        "CRE": {"CAT1": 42, "CAT2": 46, "CAT3": 40, "MIDTERM": 44, "ENDTERM": 48},
        "KIS": {"CAT1": 35, "CAT2": 38, "CAT3": 32, "MIDTERM": 36, "ENDTERM": 40},
    },
}


async def seed_tenant(db) -> tuple[Tenant, bool]:
    """Seed the demo tenant. Returns (tenant, created)."""
    stmt = select(Tenant).where(Tenant.slug == TENANT_SLUG)
    result = await db.execute(stmt)
    tenant = result.scalar_one_or_none()

    if tenant:
        print(f"✓ Tenant already exists: {tenant.name} (ID: {tenant.id})")
        return tenant, False

    tenant = Tenant(
        name=TENANT_NAME,
        slug=TENANT_SLUG,
        is_active=True,
    )
    db.add(tenant)
    await db.flush()
    await db.refresh(tenant)
    print(f"✓ Created tenant: {tenant.name} (ID: {tenant.id})")
    return tenant, True


async def seed_roles(db) -> dict[str, Role]:
    """Seed the 7 RBAC roles. Returns dict of role_name -> Role."""
    role_names = [
        ("super_admin", "System Administrator"),
        ("director", "School Director"),
        ("headteacher", "Headteacher"),
        ("bursar", "Bursar"),
        ("teacher", "Teacher"),
        ("parent", "Parent"),
        ("student", "Student"),
    ]

    roles = {}
    for name, description in role_names:
        stmt = select(Role).where(Role.name == name)
        result = await db.execute(stmt)
        role = result.scalar_one_or_none()

        if role:
            roles[name] = role
        else:
            role = Role(name=name, description=description)
            db.add(role)
            await db.flush()
            await db.refresh(role)
            roles[name] = role
            print(f"✓ Created role: {name}")

    return roles


async def seed_demo_users(db, tenant: Tenant, roles: dict[str, Role]) -> list[User]:
    """Seed demo staff users. Returns list of created/existing users."""
    users = []
    for user_data in DEMO_USERS:
        role_name = user_data["role"]
        role = roles.get(role_name)
        if not role:
            print(f"⚠ Role '{role_name}' not found, skipping user {user_data['email']}")
            continue

        stmt = select(User).where(
            User.tenant_id == tenant.id,
            User.email == user_data["email"],
        )
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

        if user:
            print(f"✓ User already exists: {user_data['email']} ({role_name})")
            users.append(user)
        else:
            user = User(
                tenant_id=tenant.id,
                role_id=role.id,
                email=user_data["email"],
                password_hash=hash_password(DEMO_PASSWORD),
                full_name=user_data["full_name"],
                is_active=True,
            )
            db.add(user)
            await db.flush()
            await db.refresh(user)
            print(f"✓ Created user: {user_data['email']} ({role_name})")
            users.append(user)

    return users


async def seed_academic_year(db, tenant: Tenant) -> tuple[AcademicYear, bool]:
    """Seed the academic year. Returns (year, created)."""
    stmt = select(AcademicYear).where(
        AcademicYear.tenant_id == tenant.id,
        AcademicYear.name == ACADEMIC_YEAR_NAME,
    )
    result = await db.execute(stmt)
    year = result.scalar_one_or_none()

    if year:
        # Ensure it's marked as current
        if not year.is_current:
            year.is_current = True
            await db.flush()
        print(f"✓ Academic year already exists: {year.name} (ID: {year.id})")
        return year, False

    year = AcademicYear(
        tenant_id=tenant.id,
        name=ACADEMIC_YEAR_NAME,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(year)
    await db.flush()
    await db.refresh(year)
    print(f"✓ Created academic year: {year.name} (ID: {year.id})")
    return year, True


async def seed_term(db, tenant: Tenant, academic_year: AcademicYear) -> tuple[Term, bool]:
    """Seed the term. Returns (term, created)."""
    stmt = select(Term).where(
        Term.tenant_id == tenant.id,
        Term.academic_year_id == academic_year.id,
        Term.name == TERM_NAME,
    )
    result = await db.execute(stmt)
    term = result.scalar_one_or_none()

    if term:
        if not term.is_current:
            term.is_current = True
            await db.flush()
        print(f"✓ Term already exists: {term.name} (ID: {term.id})")
        return term, False

    term = Term(
        tenant_id=tenant.id,
        academic_year_id=academic_year.id,
        name=TERM_NAME,
        start_date=date(2026, 9, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(term)
    await db.flush()
    await db.refresh(term)
    print(f"✓ Created term: {term.name} (ID: {term.id})")
    return term, True


async def seed_classes(db, tenant: Tenant, academic_year: AcademicYear) -> list[Class]:
    """Seed classes. Returns list of created/existing classes."""
    classes = []
    for class_data in CLASSES:
        stmt = select(Class).where(
            Class.tenant_id == tenant.id,
            Class.name == class_data["name"],
        )
        result = await db.execute(stmt)
        cls = result.scalar_one_or_none()

        if cls:
            print(f"✓ Class already exists: {cls.name}")
            classes.append(cls)
        else:
            cls = Class(
                tenant_id=tenant.id,
                name=class_data["name"],
                level_category=class_data["level_category"],
                stream=class_data["stream"],
            )
            db.add(cls)
            await db.flush()
            await db.refresh(cls)
            print(f"✓ Created class: {cls.name} ({cls.stream})")
            classes.append(cls)

    return classes


async def seed_defaults(db, tenant: Tenant) -> dict[str, int]:
    """Seed default subjects, grading schemes, assessment types, notification templates."""
    counts = {}

    # Default subjects
    subject_service = SubjectService()
    subjects = await subject_service.create_default_subjects(db, tenant.id)
    counts["subjects"] = len(subjects)
    print(f"✓ Seeded {counts['subjects']} default subjects")

    # Default grading schemes
    grading_service = GradingSchemeService()
    schemes = await grading_service.create_default_schemes(db, tenant.id)
    counts["grading_schemes"] = len(schemes)
    print(f"✓ Seeded {counts['grading_schemes']} default grading schemes")

    # Default assessment types
    assessment_type_service = AssessmentTypeService()
    types = await assessment_type_service.create_default_types(db, tenant.id)
    counts["assessment_types"] = len(types)
    print(f"✓ Seeded {counts['assessment_types']} default assessment types")

    # Default notification templates
    notification_service = NotificationService()
    templates = await notification_service.create_default_templates(db, tenant.id)
    counts["notification_templates"] = len(templates)
    print(f"✓ Seeded {counts['notification_templates']} default notification templates")

    return counts


async def seed_students_and_guardians(
    db, tenant: Tenant, classes: list[Class], bursar_user: User
) -> tuple[list[Student], list[Guardian], dict[str, int]]:
    """Seed 8 students and their guardians across S.1 North and S.4 Arts."""
    students = []
    guardians = []
    counts = {"students": 0, "guardians": 0, "student_guardian_links": 0}

    # Get classes by name
    class_by_name = {c.name: c for c in classes}
    s1_north = class_by_name.get("S.1 North")
    s4_arts = class_by_name.get("S.4 Arts")

    if not s1_north or not s4_arts:
        print("⚠ Required classes not found, skipping student seeding")
        return students, guardians, counts

    for student_data in STUDENT_DATA:
        class_name = student_data["class_name"]
        cls = class_by_name.get(class_name)
        if not cls:
            print(f"⚠ Class {class_name} not found, skipping student {student_data['admission_number']}")
            continue

        admission_number = student_data["admission_number"]
        guardian_data = student_data["guardian"]
        guardian_phone = guardian_data["phone_number"]

        # Check if student already exists
        stmt = select(Student).where(
            Student.tenant_id == tenant.id,
            Student.admission_number == admission_number,
        )
        result = await db.execute(stmt)
        student = result.scalar_one_or_none()

        if student:
            print(f"✓ Student already exists: {admission_number}")
            students.append(student)
        else:
            # Create student
            student = Student(
                tenant_id=tenant.id,
                admission_number=admission_number,
                first_name=student_data["first_name"],
                last_name=student_data["last_name"],
                other_names=student_data.get("other_names"),
                gender=student_data["gender"],
                date_of_birth=student_data["date_of_birth"],
                boarding_status=student_data["boarding_status"],
                class_id=cls.id,
                status=StudentStatus.ACTIVE,
            )
            db.add(student)
            await db.flush()
            await db.refresh(student)
            students.append(student)
            counts["students"] += 1
            print(f"✓ Created student: {student.first_name} {student.last_name} ({admission_number})")

        # Check if guardian already exists by phone
        stmt = select(Guardian).where(
            Guardian.tenant_id == tenant.id,
            Guardian.phone_number == guardian_phone,
        )
        result = await db.execute(stmt)
        guardian = result.scalar_one_or_none()

        if guardian:
            print(f"✓ Guardian already exists: {guardian.full_name} ({guardian_phone})")
        else:
            guardian = Guardian(
                tenant_id=tenant.id,
                full_name=guardian_data["full_name"],
                phone_number=guardian_phone,
                email=guardian_data.get("email"),
                relationship_type=guardian_data["relationship_type"],
            )
            db.add(guardian)
            await db.flush()
            await db.refresh(guardian)
            counts["guardians"] += 1
            print(f"✓ Created guardian: {guardian.full_name} ({guardian_phone})")

        guardians.append(guardian)

        # Link student to guardian (primary contact)
        stmt = select(StudentGuardian).where(
            StudentGuardian.tenant_id == tenant.id,
            StudentGuardian.student_id == student.id,
            StudentGuardian.guardian_id == guardian.id,
        )
        result = await db.execute(stmt)
        link = result.scalar_one_or_none()

        if not link:
            link = StudentGuardian(
                tenant_id=tenant.id,
                student_id=student.id,
                guardian_id=guardian.id,
                is_primary_contact=True,
            )
            db.add(link)
            await db.flush()
            counts["student_guardian_links"] += 1
            print(f"✓ Linked student {admission_number} to guardian {guardian.full_name}")

    await db.flush()
    return students, guardians, counts


async def seed_billing_and_payments(
    db, tenant: Tenant, students: list[Student], term: Term, academic_year: AcademicYear,
    classes: list[Class], bursar_user: User
) -> dict[str, int]:
    """Create fee structure, invoices, and record payments for students."""
    counts = {"fee_structures": 0, "invoices": 0, "payments": 0, "partial_payments": 0}

    fee_service = FeeStructureService()
    invoice_service = InvoiceService()
    ledger_service = LedgerService()

    # Get classes by name
    class_by_name = {c.name: c for c in classes}
    s1_north = class_by_name.get("S.1 North")
    s4_arts = class_by_name.get("S.4 Arts")

    if not s1_north or not s4_arts:
        print("⚠ Required classes not found, skipping billing seeding")
        return counts

    # Create fee structure for Term 3 Tuition
    for cls in [s1_north, s4_arts]:
        fs = await fee_service.get_by_name_year_term_class(
            db, tenant.id,
            FEE_STRUCTURE_DATA["name"],
            academic_year.id,
            term.id,
            cls.id,
            None,  # boarding_status - applies to all
        )
        if fs:
            print(f"✓ Fee structure already exists: {fs.name} for {cls.name}")
        else:
            fs = await fee_service.create(
                db=db,
                tenant_id=tenant.id,
                actor_id=bursar_user.id,
                data={
                    "name": FEE_STRUCTURE_DATA["name"],
                    "academic_year_id": academic_year.id,
                    "term_id": term.id,
                    "class_id": cls.id,
                    "boarding_status": None,
                    "amount": FEE_STRUCTURE_DATA["amount"],
                    "is_active": True,
                },
            )
            counts["fee_structures"] += 1
            print(f"✓ Created fee structure: {fs.name} for {cls.name} (UGX {fs.amount:,.2f})")

    # Create invoices for each student
    student_invoices = {}
    for student in students:
        # Determine which fee structure applies
        cls = class_by_name.get(student.class_.name) if student.class_ else None
        if not cls:
            continue

        fs = await fee_service.get_by_name_year_term_class(
            db, tenant.id,
            FEE_STRUCTURE_DATA["name"],
            academic_year.id,
            term.id,
            cls.id,
            None,
        )
        if not fs:
            print(f"⚠ No fee structure for {cls.name}, skipping invoice for {student.admission_number}")
            continue

        # Check if invoice already exists
        stmt = select(Invoice).where(
            Invoice.tenant_id == tenant.id,
            Invoice.student_id == student.id,
            Invoice.fee_structure_id == fs.id,
        )
        result = await db.execute(stmt)
        invoice = result.scalar_one_or_none()

        if invoice:
            print(f"✓ Invoice already exists: {invoice.invoice_number} for {student.admission_number}")
            student_invoices[student.id] = invoice
        else:
            invoice = await invoice_service.create(
                db=db,
                tenant_id=tenant.id,
                actor_id=bursar_user.id,
                data={
                    "student_id": student.id,
                    "fee_structure_id": fs.id,
                    "total_amount": fs.amount,
                    "due_date": date(2026, 11, 30),
                },
            )
            student_invoices[student.id] = invoice
            counts["invoices"] += 1
            print(f"✓ Created invoice: {invoice.invoice_number} for {student.admission_number} (UGX {invoice.total_amount:,.2f})")

    # Record payments - full for first 4 students (indices 0-3), partial for last 4 (indices 4-7)
    for idx, student in enumerate(students):
        invoice = student_invoices.get(student.id)
        if not invoice:
            continue

        # Full payment for first half, partial for second half
        is_full_payment = idx < 4
        if is_full_payment:
            payment_amount = invoice.total_amount
        else:
            payment_amount = round(invoice.total_amount * Decimal("0.6"), 2)
        payment_type = "FULL" if is_full_payment else "PARTIAL"

        reference_id = f"PAY-{invoice.invoice_number}-{payment_type}-{student.admission_number}"

        # Check if payment already recorded
        stmt = select(LedgerEntry).where(
            LedgerEntry.tenant_id == tenant.id,
            LedgerEntry.reference_id == reference_id,
        )
        result = await db.execute(stmt)
        existing_payment = result.scalar_one_or_none()

        if existing_payment:
            print(f"✓ Payment already recorded: {reference_id} for {student.admission_number}")
            if is_full_payment:
                counts["payments"] += 1
            else:
                counts["partial_payments"] += 1
        else:
            entry = await ledger_service.record_payment(
                db=db,
                tenant_id=tenant.id,
                actor_id=bursar_user.id,
                student_id=student.id,
                amount=Decimal(str(payment_amount)),
                reference_id=reference_id,
                description=f"Term 3 Tuition - {payment_type} Payment",
                invoice_id=invoice.id,
            )
            if is_full_payment:
                counts["payments"] += 1
            else:
                counts["partial_payments"] += 1
            print(f"✓ Recorded {payment_type.lower()} payment: UGX {payment_amount:,.2f} for {student.admission_number} (Ref: {reference_id})")

    await db.flush()
    return counts


async def seed_assessments_and_marks(
    db, tenant: Tenant, students: list[Student], term: Term, academic_year: AcademicYear,
    classes: list[Class], bursar_user: User
) -> dict[str, int]:
    """Create assessments and enter marks for students."""
    counts = {"assessments": 0, "marks": 0}

    assessment_type_service = AssessmentTypeService()
    assessment_service = AssessmentService()
    mark_service = MarkService()

    # Get assessment types
    assessment_types = {}
    for at_data in ASSESSMENT_CONFIG:
        at = await assessment_type_service.get_by_code(db, tenant.id, at_data["code"])
        if at:
            assessment_types[at_data["code"]] = at
        else:
            # Should not happen as defaults are seeded
            print(f"⚠ Assessment type {at_data['code']} not found")
            return counts

    # Get classes by name
    class_by_name = {c.name: c for c in classes}
    s1_north = class_by_name.get("S.1 North")
    s4_arts = class_by_name.get("S.4 Arts")

    if not s1_north or not s4_arts:
        print("⚠ Required classes not found, skipping assessments")
        return counts

    # Get subjects for O-Level
    subject_service = SubjectService()
    subjects_list, _ = await subject_service.get_by_tenant(
        db, tenant.id, level_category=LevelCategory.O_LEVEL, limit=200
    )
    subject_by_code = {s.code: s for s in subjects_list}

    # Define subject codes for each class
    s1_subject_codes = ["ENG", "MAT", "BIO", "CHM", "PHY", "GEO", "HIS", "COM"]
    s4_subject_codes = ["ENG", "MAT", "LIT", "GEO", "HIS", "COM", "CRE", "KIS"]

    # Create assessments for S.1 North
    s1_students = [s for s in students if s.class_id == s1_north.id]
    for subject_code in s1_subject_codes:
        subject = subject_by_code.get(subject_code)
        if not subject:
            print(f"⚠ Subject {subject_code} not found, skipping")
            continue

        for at_code in ASSESSMENT_CONFIG:
            at = assessment_types[at_code["code"]]
            assessment_name = f"{subject_code} - {at.name}"

            # Check if assessment exists
            stmt = select(Assessment).where(
                Assessment.tenant_id == tenant.id,
                Assessment.academic_year_id == academic_year.id,
                Assessment.term_id == term.id,
                Assessment.class_id == s1_north.id,
                Assessment.subject_id == subject.id,
                Assessment.assessment_type_id == at.id,
            )
            result = await db.execute(stmt)
            assessment = result.scalar_one_or_none()

            if assessment:
                print(f"✓ Assessment already exists: {assessment_name} for S.1 North")
            else:
                assessment = Assessment(
                    tenant_id=tenant.id,
                    academic_year_id=academic_year.id,
                    term_id=term.id,
                    class_id=s1_north.id,
                    subject_id=subject.id,
                    assessment_type_id=at.id,
                    name=assessment_name,
                    max_marks=Decimal("100.00"),
                    assessment_date=date(2026, 10, 15),
                    is_published=True,
                )
                db.add(assessment)
                await db.flush()
                await db.refresh(assessment)
                counts["assessments"] += 1
                print(f"✓ Created assessment: {assessment_name} for S.1 North")

            # Enter marks for S.1 North students
            for student in s1_students:
                student_marks = SAMPLE_MARKS.get(student.admission_number, {})
                subject_marks = student_marks.get(subject_code, {})
                mark_value = subject_marks.get(at_code["code"])

                if mark_value is None:
                    continue

                # Check if mark exists
                existing_mark = await mark_service.get_by_student_assessment(
                    db, tenant.id, student.id, assessment.id
                )

                if existing_mark:
                    # Update if different
                    if existing_mark.marks_obtained != mark_value:
                        existing_mark.marks_obtained = Decimal(str(mark_value))
                        await db.flush()
                        counts["marks"] += 1
                else:
                    # Create new mark
                    mark_data = MarkCreate(
                        student_id=student.id,
                        assessment_id=assessment.id,
                        marks_obtained=Decimal(str(mark_value)),
                        client_mutation_id=uuid.uuid4(),  # Unique for idempotency
                        client_timestamp=datetime.now(timezone.utc),
                    )
                    await mark_service.create_or_update_mark(
                        db=db,
                        tenant_id=tenant.id,
                        mark_data=mark_data,
                        actor_id=bursar_user.id,
                    )
                    counts["marks"] += 1

    # Create assessments for S.4 Arts
    s4_students = [s for s in students if s.class_id == s4_arts.id]
    for subject_code in s4_subject_codes:
        subject = subject_by_code.get(subject_code)
        if not subject:
            print(f"⚠ Subject {subject_code} not found, skipping")
            continue

        for at_data in ASSESSMENT_CONFIG:
            at = assessment_types[at_data["code"]]
            assessment_name = f"{subject_code} - {at.name}"

            stmt = select(Assessment).where(
                Assessment.tenant_id == tenant.id,
                Assessment.academic_year_id == academic_year.id,
                Assessment.term_id == term.id,
                Assessment.class_id == s4_arts.id,
                Assessment.subject_id == subject.id,
                Assessment.assessment_type_id == at.id,
            )
            result = await db.execute(stmt)
            assessment = result.scalar_one_or_none()

            if assessment:
                print(f"✓ Assessment already exists: {assessment_name} for S.4 Arts")
            else:
                assessment = Assessment(
                    tenant_id=tenant.id,
                    academic_year_id=academic_year.id,
                    term_id=term.id,
                    class_id=s4_arts.id,
                    subject_id=subject.id,
                    assessment_type_id=at.id,
                    name=assessment_name,
                    max_marks=Decimal("100.00"),
                    assessment_date=date(2026, 10, 15),
                    is_published=True,
                )
                db.add(assessment)
                await db.flush()
                await db.refresh(assessment)
                counts["assessments"] += 1
                print(f"✓ Created assessment: {assessment_name} for S.4 Arts")

            # Enter marks for S.4 Arts students
            for student in s4_students:
                student_marks = SAMPLE_MARKS.get(student.admission_number, {})
                subject_marks = student_marks.get(subject_code, {})
                mark_value = subject_marks.get(at_data["code"])

                if mark_value is None:
                    continue

                existing_mark = await mark_service.get_by_student_assessment(
                    db, tenant.id, student.id, assessment.id
                )

                if existing_mark:
                    if existing_mark.marks_obtained != mark_value:
                        existing_mark.marks_obtained = Decimal(str(mark_value))
                        await db.flush()
                        counts["marks"] += 1
                else:
                    mark_data = MarkCreate(
                        student_id=student.id,
                        assessment_id=assessment.id,
                        marks_obtained=Decimal(str(mark_value)),
                        client_mutation_id=uuid.uuid4(),
                        client_timestamp=datetime.now(timezone.utc),
                    )
                    await mark_service.create_or_update_mark(
                        db=db,
                        tenant_id=tenant.id,
                        mark_data=mark_data,
                        actor_id=bursar_user.id,
                    )
                    counts["marks"] += 1

    await db.flush()
    return counts


async def seed_report_cards(
    db, tenant: Tenant, students: list[Student], term: Term, academic_year: AcademicYear,
    classes: list[Class], bursar_user: User
) -> dict[str, int]:
    """Generate and publish report cards for all students."""
    counts = {"report_cards_generated": 0, "report_cards_published": 0}

    report_card_service = ReportCardService()
    grading_service = GradingSchemeService()

    # Get default grading scheme for O-Level
    scheme = await grading_service.get_default_for_level(db, tenant.id, LevelCategory.O_LEVEL)
    if not scheme:
        print("⚠ No default O-Level grading scheme found")
        return counts

    # Generate report cards for all students
    student_ids = [s.id for s in students]

    request = ReportCardGenerateRequest(
        student_ids=student_ids,
        academic_year_id=academic_year.id,
        term_id=term.id,
        grading_scheme_id=scheme.id,
        class_teacher_comment="Good progress this term. Keep up the hard work!",
        headteacher_comment="Satisfactory performance overall. Encouraged to maintain consistency.",
        next_term_begins=date(2027, 2, 1),
        school_reopens=date(2027, 2, 1),
    )

    generated = await report_card_service.generate_report_cards(db, tenant.id, request)
    counts["report_cards_generated"] = len(generated)
    print(f"✓ Generated {len(generated)} report cards")

    # Publish all generated report cards
    if generated:
        publish_request = ReportCardPublishRequest(
            report_card_ids=[rc.id for rc in generated],
        )
        published_count = await report_card_service.publish_report_cards(
            db=db,
            tenant_id=tenant.id,
            request=publish_request,
            actor_id=bursar_user.id,
        )
        counts["report_cards_published"] = published_count
        print(f"✓ Published {published_count} report cards")

    await db.flush()
    return counts


async def print_summary(
    tenant: Tenant, users: list[User], year: AcademicYear, term: Term,
    classes: list[Class], counts: dict[str, int], students: list[Student] = None
):
    """Print a concise summary table."""
    print("\n" + "=" * 70)
    print("SEED SUMMARY")
    print("=" * 70)

    # Tenant info
    tenant_table = [
        ["Tenant Name", tenant.name],
        ["Tenant ID", str(tenant.id)],
        ["Tenant Slug", tenant.slug],
        ["Academic Year", year.name],
        ["Current Term", term.name],
    ]
    print(tabulate(tenant_table, tablefmt="simple"))

    # Demo logins
    print("\nDemo Logins (password: DemoPass123!):")
    login_table = []
    for user in users:
        login_table.append([user.email, user.role.name, user.full_name])
    print(tabulate(login_table, headers=["Email", "Role", "Name"], tablefmt="simple"))

    # Classes
    print("\nClasses:")
    class_table = []
    for cls in classes:
        class_table.append([cls.name, cls.level_category.value, cls.stream or "-"])
    print(tabulate(class_table, headers=["Class", "Level", "Stream"], tablefmt="simple"))

    # Students
    if students:
        print("\nStudents:")
        student_table = []
        for s in students:
            class_name = s.class_.name if s.class_ else "N/A"
            student_table.append([
                s.admission_number,
                f"{s.first_name} {s.last_name}",
                class_name,
                s.gender.value,
                s.boarding_status.value,
            ])
        print(tabulate(student_table, headers=["Adm #", "Name", "Class", "Gender", "Boarding"], tablefmt="simple"))

    # All counts
    print("\nAll Seeded Data:")
    all_table = [[k.replace("_", " ").title(), v] for k, v in counts.items()]
    print(tabulate(all_table, headers=["Item", "Count"], tablefmt="simple"))

    print("\n" + "=" * 70)


async def fix_database_constraints(db):
    """Fix any incorrect database constraints from older migrations."""
    # Drop old incorrect unique constraint on subjects if it exists
    try:
        await db.execute(text(
            "ALTER TABLE subjects DROP CONSTRAINT IF EXISTS uq_subjects_tenant_code"
        ))
        await db.flush()
        print("✓ Fixed subjects unique constraint")
    except Exception as e:
        print(f"⚠ Could not fix subjects constraint: {e}")


async def main():
    """Main entry point."""
    print("Initializing database...")
    await init_db()

    async with AsyncSessionLocal() as db:
        try:
            print(f"\nSeeding demo data for: {TENANT_NAME}")
            print("-" * 50)

            # Step 1: Seed tenant
            tenant, _ = await seed_tenant(db)

            # Step 2: Seed roles
            roles = await seed_roles(db)

            # Step 3: Seed demo users
            users = await seed_demo_users(db, tenant, roles)

            # Get bursar user for audit logging
            bursar_user = next((u for u in users if u.role.name == "bursar"), users[0])

            # Step 4: Seed academic year
            year, _ = await seed_academic_year(db, tenant)

            # Step 5: Seed term
            term, _ = await seed_term(db, tenant, year)

            # Step 6: Seed classes
            classes = await seed_classes(db, tenant, year)

            # Step 7: Fix database constraints
            await fix_database_constraints(db)

            # Step 8: Seed defaults (subjects, grading schemes, assessment types, notification templates)
            counts = await seed_defaults(db, tenant)

            # Step 9: Seed students and guardians
            students, guardians, student_counts = await seed_students_and_guardians(
                db, tenant, classes, bursar_user
            )
            counts.update(student_counts)

            # Step 10: Seed billing and payments
            billing_counts = await seed_billing_and_payments(
                db, tenant, students, term, year, classes, bursar_user
            )
            counts.update(billing_counts)

            # Step 11: Seed assessments and marks
            assessment_counts = await seed_assessments_and_marks(
                db, tenant, students, term, year, classes, bursar_user
            )
            counts.update(assessment_counts)

            # Step 12: Generate and publish report cards
            report_card_counts = await seed_report_cards(
                db, tenant, students, term, year, classes, bursar_user
            )
            counts.update(report_card_counts)

            # Commit all changes
            await db.commit()

            # Print summary
            await print_summary(tenant, users, year, term, classes, counts, students)

            print("\n✓ Seeding completed successfully!")

        except Exception as e:
            await db.rollback()
            print(f"\n✗ Error during seeding: {e}")
            raise
        finally:
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())