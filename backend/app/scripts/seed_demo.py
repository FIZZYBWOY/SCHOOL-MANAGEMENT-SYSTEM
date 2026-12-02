#!/usr/bin/env python3
"""
Demo data seeding script for Kinaawa High School Kyengera Mugongo.

Run with: python -m app.scripts.seed_demo

This script is idempotent - running it multiple times will not create duplicates.
"""

import asyncio
import uuid
from datetime import date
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
from app.models.class_ import Class
from app.services.subject import SubjectService
from app.services.grading_scheme import GradingSchemeService
from app.services.assessment import AssessmentTypeService
from app.services.notification import NotificationService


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


async def print_summary(tenant: Tenant, users: list[User], year: AcademicYear, term: Term, classes: list[Class], counts: dict[str, int]):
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

    # Defaults created
    print("\nDefaults Seeded:")
    defaults_table = [[k.replace("_", " ").title(), v] for k, v in counts.items()]
    print(tabulate(defaults_table, headers=["Item", "Count"], tablefmt="simple"))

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

            # Step 4: Seed academic year
            year, _ = await seed_academic_year(db, tenant)

            # Step 5: Seed term
            term, _ = await seed_term(db, tenant, year)

            # Step 6: Seed classes
            classes = await seed_classes(db, tenant, year)

            # Step 7: Fix database constraints
            await fix_database_constraints(db)

            # Step 8: Seed defaults
            counts = await seed_defaults(db, tenant)

            # Commit all changes
            await db.commit()

            # Print summary
            await print_summary(tenant, users, year, term, classes, counts)

            print("\n✓ Seeding completed successfully!")

        except Exception as e:
            await db.rollback()
            print(f"\n✗ Error during seeding: {e}")
            raise
        finally:
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())