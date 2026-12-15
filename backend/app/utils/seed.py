from datetime import date, timedelta
import json

from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.models.logistics import Vehicle
from app.models.marketplace import IndustryRequirement
from app.models.residue import ResidueListing, ResidueType
from app.models.user import Agent, Farmer, Industry, User, UserRole
from app.services.farmer_pass import ensure_farmer_pass
from app.services.pricing import calculate_transparent_pricing
from app.utils.geo import resolve_coordinates

RESIDUE_TYPE_CATALOG = [
    {
        "name": "Paddy Straw",
        "category": "Straw",
        "emoji": "🌾",
        "accent_color": "#d9b25f",
        "base_price_per_tonne": 1800.0,
        "default_moisture_percent": 14.0,
        "common_uses": "Biofuel pellets, biogas, mushroom substrate, packaging board",
    },
    {
        "name": "Wheat Straw",
        "category": "Straw",
        "emoji": "🌿",
        "accent_color": "#e0c382",
        "base_price_per_tonne": 2600.0,
        "default_moisture_percent": 10.0,
        "common_uses": "Animal fodder, briquettes, compost, paper pulp",
    },
    {
        "name": "Cotton Stalks",
        "category": "Stalk",
        "emoji": "☁️",
        "accent_color": "#bfae8a",
        "base_price_per_tonne": 2200.0,
        "default_moisture_percent": 18.0,
        "common_uses": "Particle board, biochar, industrial boiler fuel",
    },
    {
        "name": "Sugarcane Bagasse",
        "category": "Bagasse",
        "emoji": "🎋",
        "accent_color": "#a9c08a",
        "base_price_per_tonne": 1400.0,
        "default_moisture_percent": 45.0,
        "common_uses": "Cogeneration power, biodegradable tableware, paper",
    },
    {
        "name": "Rice Husk",
        "category": "Husk",
        "emoji": "🍚",
        "accent_color": "#d3c19b",
        "base_price_per_tonne": 2400.0,
        "default_moisture_percent": 11.0,
        "common_uses": "Silica ash, biomass boilers, brick kilns, poultry bedding",
    },
    {
        "name": "Groundnut Shells",
        "category": "Shell",
        "emoji": "🥜",
        "accent_color": "#c9a27a",
        "base_price_per_tonne": 3800.0,
        "default_moisture_percent": 8.0,
        "common_uses": "Biomass pellets, activated carbon, livestock bedding",
    },
    {
        "name": "Maize Stalks",
        "category": "Stalk",
        "emoji": "🌽",
        "accent_color": "#e6cf7a",
        "base_price_per_tonne": 2000.0,
        "default_moisture_percent": 16.0,
        "common_uses": "Silage, bioethanol feedstock, compost",
    },
]


def seed_residue_types(db: Session) -> dict[str, ResidueType]:
    existing = {rt.name: rt for rt in db.query(ResidueType).all()}
    for item in RESIDUE_TYPE_CATALOG:
        if item["name"] not in existing:
            rt = ResidueType(**item, is_active=True)
            db.add(rt)
            db.flush()
            existing[rt.name] = rt
    db.commit()
    return existing


def seed_initial_database(db: Session) -> None:
    """
    Idempotently seed reference residue types and initial database records
    when the database has zero users, so the live application starts with real
    relational rows instead of empty screens.
    """
    rts = seed_residue_types(db)
    if db.query(User).count() > 0:
        return

    # 1. Admin account
    admin_user = User(
        full_name="KhetKosh Admin",
        email="admin@khetkosh.in",
        phone="9000000001",
        password_hash=hash_password("Admin@123"),
        role=UserRole.ADMIN.value,
        preferred_language="en",
        is_active=True,
        phone_verified=True,
    )
    db.add(admin_user)
    db.flush()

    # 2. Village Agent
    agent_user = User(
        full_name="Ramesh Deshmukh",
        email="agent@khetkosh.in",
        phone="9000000002",
        password_hash=hash_password("Agent@123"),
        role=UserRole.AGENT.value,
        preferred_language="mr",
        is_active=True,
        phone_verified=True,
    )
    db.add(agent_user)
    db.flush()
    agent = Agent(
        user_id=agent_user.id,
        agent_code="KK-AGT-0001",
        full_name=agent_user.full_name,
        phone=agent_user.phone,
        state="Maharashtra",
        district="Nashik",
        assigned_villages="Ozar, Sinnar, Niphad",
        is_verified=True,
    )
    db.add(agent)
    db.flush()

    # 3. Industry Buyer
    ind_user = User(
        full_name="Sahyadri BioEnergy Pvt Ltd",
        email="buyer@khetkosh.in",
        phone="9000000003",
        password_hash=hash_password("Buyer@123"),
        role=UserRole.INDUSTRY.value,
        preferred_language="en",
        is_active=True,
        phone_verified=True,
    )
    db.add(ind_user)
    db.flush()
    ilat, ilon = resolve_coordinates(None, None, "Pune", "Pune, Maharashtra")
    industry = Industry(
        user_id=ind_user.id,
        industry_name="Sahyadri BioEnergy Pvt Ltd",
        industry_type="Biomass Pellet & Cogeneration",
        contact_person="Vikram Joshi",
        phone=ind_user.phone,
        email=ind_user.email,
        location="Chakan MIDC, Pune",
        district="Pune",
        state="Maharashtra",
        latitude=ilat,
        longitude=ilon,
        required_residue_types=json.dumps(["Paddy Straw", "Wheat Straw", "Sugarcane Bagasse"]),
        required_quantity_tonnes=250.0,
        quality_requirements="Clean baled or chopped dry biomass",
        max_moisture_percent=20.0,
        preferred_collection_location="Chakan MIDC, Pune",
        is_verified=True,
    )
    db.add(industry)
    db.flush()

    # 4. Farmers & real Residue Listings across Indian agricultural hubs
    sample_farmers = [
        ("Harpreet Singh", "9810000001", "Haryana", "Karnal", "Taraori", "hi", "Sahyadri FPO", "Paddy Straw", 240.0, 14.0, "standard"),
        ("Gurpreet Kaur", "9810000002", "Punjab", "Ludhiana", "Jagraon", "hi", "Malwa Agro Co-op", "Wheat Straw", 180.0, 10.0, "premium"),
        ("Suresh Patil", "9810000003", "Maharashtra", "Jalgaon", "Pachora", "mr", "Khandesh Cotton FPO", "Cotton Stalks", 90.0, 18.0, "standard"),
        ("Prakash Jadhav", "9810000004", "Maharashtra", "Kolhapur", "Shirol", "mr", "Panchganga Cane Co-op", "Sugarcane Bagasse", 320.0, 45.0, "standard"),
        ("Ganesh Shinde", "9810000005", "Maharashtra", "Nashik", "Niphad", "mr", "Godavari Farmers FPO", "Maize Stalks", 60.0, 16.0, "standard"),
        ("Rameshbhai Patel", "9810000006", "Gujarat", "Junagadh", "Keshod", "en", "Saurashtra Groundnut FPO", "Groundnut Shells", 40.0, 8.0, "premium"),
        ("Mahesh Pawar", "9810000007", "Maharashtra", "Nashik", "Ozar", "mr", "Godavari Farmers FPO", "Paddy Straw", 45.0, 13.0, "standard"),
    ]

    for idx, (fname, phone, state, dist, village, lang, fpo, rname, qty, moist, grade) in enumerate(sample_farmers, start=1):
        u = User(
            full_name=fname,
            phone=phone,
            password_hash=hash_password("Farmer@123"),
            role=UserRole.FARMER.value,
            preferred_language=lang,
            is_active=True,
            phone_verified=True,
        )
        db.add(u)
        db.flush()
        lat, lon = resolve_coordinates(None, None, dist, f"{village}, {dist}")
        f = Farmer(
            user_id=u.id,
            registered_by_agent_id=agent.id if idx in {5, 7} else None,
            full_name=fname,
            phone=phone,
            state=state,
            district=dist,
            village=village,
            preferred_language=lang,
            farm_location=f"{village}, {dist}, {state}",
            latitude=lat,
            longitude=lon,
            approximate_land_area_acres=6.5,
            fpo_or_cooperative=fpo,
            has_smartphone=(idx != 7),
            verification_status="verified",
            verified_by_user_id=agent_user.id,
        )
        db.add(f)
        db.flush()
        ensure_farmer_pass(db, f, status="active")

        rt = rts[rname]
        bd = calculate_transparent_pricing(
            base_price_per_tonne=rt.base_price_per_tonne,
            quantity=qty,
            unit="tonnes",
            quality_grade=grade,
            moisture_percent=moist,
        )
        listing = ResidueListing(
            listing_code=f"KK-RES-{1000 + idx}",
            farmer_id=f.id,
            residue_type_id=rt.id,
            created_by_user_id=u.id,
            source_channel="agent" if idx in {5, 7} else "web",
            total_quantity=qty,
            available_quantity=qty,
            quantity_unit="tonnes",
            moisture_percent=moist,
            quality_grade=grade,
            harvest_date=date.today() - timedelta(days=idx * 3),
            storage_condition="Covered field stack",
            village=village,
            district=dist,
            state=state,
            pickup_location=f"{village} Collection Point, {dist}",
            latitude=lat,
            longitude=lon,
            image_urls=[],
            availability_status="limited" if qty <= 90 else "available",
            estimated_price_per_tonne=bd.effective_rate_per_tonne,
            estimated_total_price=bd.gross_value,
            verification_status="verified",
            verified_by_agent_id=agent.id,
        )
        db.add(listing)

    # 5. Open Industry Requirement & Fleet Vehicles
    req1 = IndustryRequirement(
        industry_id=industry.id,
        residue_type_id=rts["Paddy Straw"].id,
        required_quantity_tonnes=150.0,
        fulfilled_quantity_tonnes=0.0,
        max_price_per_tonne=2100.0,
        max_moisture_percent=18.0,
        preferred_quality_grade="standard",
        delivery_location="Chakan MIDC, Pune",
        latitude=ilat,
        longitude=ilon,
        notes="Prefer baled paddy straw; collective FPO loads welcome.",
        status="open",
    )
    db.add(req1)

    vehicles = [
        Vehicle(
            registration_number="MH-15-TR-4421",
            vehicle_type="10-Wheeler Biomass Truck",
            capacity_tonnes=22.0,
            driver_name="Santosh More",
            driver_phone="9822001122",
            base_location="Nashik Collection Hub",
            is_available=True,
        ),
        Vehicle(
            registration_number="MH-14-ET-7789",
            vehicle_type="Tractor Trolley + Baler",
            capacity_tonnes=8.0,
            driver_name="Balu Kale",
            driver_phone="9822003344",
            base_location="Pune Rural Hub",
            is_available=True,
        ),
    ]
    db.add_all(vehicles)
    db.commit()
