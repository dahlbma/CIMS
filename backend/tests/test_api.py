from __future__ import annotations

from collections.abc import Iterator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.api.app import create_app
from backend.config import (
    ApiCredential,
    ApiSettings,
    LoginCredential,
    Role,
)
from backend.models import (
    Base,
    Bottle,
    Compound,
    CompoundStructure,
    Department,
    InventoryRegistration,
    Location,
    LocationType,
    SubLocation,
    SubLocationLocationType,
    User,
)


@pytest.fixture()
def client() -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        reader = User(
            user_code="r-reader",
            display_name="Reader",
            is_active=True,
        )
        admin = User(
            user_code="r-admin",
            display_name="Admin",
            is_active=True,
        )
        department = Department(
            source_org_id=727,
            name="CIMS test",
        )
        room_location = Location(
            department=department,
            source_room_id=1,
            name="A5300",
            kind="ROOM",
        )
        fridge_type = LocationType(
            code="FRIDGE",
            display_name="Fridge",
            source_label_sv="Kyl",
            is_active=True,
        )
        organic_type = LocationType(
            code="ORGANIC_COMPOUNDS",
            display_name="Organic compounds",
            source_label_sv="Organiska ämnen",
            is_active=True,
        )
        room = SubLocation(
            location=room_location,
            name="A5300",
            kind="ROOM",
            source_room_id=1,
        )
        fridge = SubLocation(
            location=room_location,
            name="Chemistry fridge",
            kind="STORAGE",
            source_storage_id=10,
            barcode="SL10",
        )
        room_user_location = Location(
            department=department,
            name="Users CIMS",
            kind="USER_HUB",
        )
        user_destination = SubLocation(
            location=room_user_location,
            name="Admin",
            kind="USER",
            barcode="r-admin",
            user=admin,
            user_code="r-admin",
        )
        compound = Compound(
            cims_id=500,
            name="Test compound",
            cas_number="100-00-0",
        )
        structure = CompoundStructure(
            cims_id=500,
            source_smiles="CCO",
            canonical_smiles="CCO",
            inchi="InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
            inchikey="LFQSCWFLJHTTHZ-UHFFFAOYSA-N",
            parse_status="VALID",
        )
        registration = InventoryRegistration(
            source_year=2026,
            source_inventory_id=1001,
            compound=compound,
            department=department,
            home_sub_location=room,
            local_name="Test compound",
        )
        bottle = Bottle(
            bottle_id="B500",
            compound=compound,
            inventory_registration=registration,
            cims_id=500,
            source_transaction_year=2026,
            source_transaction_id=2001,
            source_record_type="Inventering",
            sub_location=room,
            location_type=None,
            quantity_value=10,
            quantity_unit="g",
            status="AVAILABLE",
            is_placeholder_id=False,
        )
        session.add_all(
            [
                reader,
                admin,
                department,
                room_location,
                room_user_location,
                fridge_type,
                organic_type,
                room,
                fridge,
                user_destination,
                compound,
                structure,
                registration,
                bottle,
            ]
        )
        session.flush()
        fridge_compatibility = SubLocationLocationType(
            sub_location_id=fridge.id,
            location_type="FRIDGE",
        )
        session.add(fridge_compatibility)
        session.commit()

    login_api_credential = ApiCredential(
        "login-session-token",
        "r-admin",
        Role.ADMIN,
    )
    settings = ApiSettings(
        environment="test",
        log_level="DEBUG",
        api_credentials=(
            ApiCredential("reader-token", "r-reader", Role.READER),
            ApiCredential("admin-token", "r-admin", Role.ADMIN),
            login_api_credential,
        ),
        login_credentials=(
            LoginCredential(
                username="fixture-user",
                password="fixture-password",
                api_credential=login_api_credential,
            ),
        ),
    )
    with TestClient(create_app(settings=settings, engine=engine)) as test_client:
        yield test_client
    engine.dispose()


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200, response.text
    assert response.json() == {"status": "ok"}


def test_api_requires_bearer_token(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 401


def test_username_password_login_issues_session_token(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/login",
        json={
            "username": "fixture-user",
            "password": "fixture-password",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "access_token": "login-session-token",
        "token_type": "bearer",
        "user_code": "r-admin",
        "role": "ADMIN",
    }


def test_username_password_login_rejects_invalid_password(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/login",
        json={"username": "fixture-user", "password": "wrong"},
    )

    assert response.status_code == 401


def test_authenticated_health_checks_database(client: TestClient) -> None:
    response = client.get(
        "/api/health",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "environment": "test",
    }


def test_reader_can_page_compounds_and_bottles(client: TestClient) -> None:
    compounds = client.get(
        "/api/compounds?limit=10&offset=0",
        headers={"Authorization": "Bearer reader-token"},
    )
    bottles = client.get(
        "/api/bottles?status=AVAILABLE",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert compounds.status_code == 200
    assert compounds.json()["total"] == 1
    assert compounds.json()["items"][0]["cims_id"] == 500
    assert compounds.json()["items"][0]["bottle_count"] == 1
    assert compounds.json()["items"][0]["structure_status"] == "VALID"
    assert compounds.json()["items"][0]["source_smiles"] == "CCO"
    assert compounds.json()["items"][0]["canonical_smiles"] == "CCO"
    assert (
        compounds.json()["items"][0]["structure_image_url"]
        == "/api/compounds/500/structure.svg"
    )
    assert bottles.status_code == 200
    assert bottles.json()["items"][0]["bottle_id"] == "B500"
    assert bottles.json()["items"][0]["location_type"] is None
    assert bottles.json()["items"][0]["department_name"] == "CIMS test"


def test_phase3_filter_options_and_data_quality(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer reader-token"}
    options = client.get("/api/bottle-filter-options", headers=headers)
    quality = client.get("/api/data-quality", headers=headers)

    assert options.status_code == 200
    assert options.json()["departments"][0]["name"] == "CIMS test"
    assert options.json()["units"] == ["g"]
    assert quality.status_code == 200
    assert quality.json()["summary"] == {
        "missing_barcode": 0,
        "missing_structure": 0,
        "no_storage_barcode": 0,
        "unclassified_location_type": 1,
        "unresolved_user_aliases": 0,
        "staged_bottles": 0,
    }


def test_bottle_list_supports_phase3_unclassified_filter(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/bottles?unclassified=true",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["bottle_id"] == "B500"


def test_users_route_requires_admin(client: TestClient) -> None:
    response = client.get(
        "/api/users",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 403


def test_admin_moves_and_classifies_bottle_atomically(
    client: TestClient,
) -> None:
    sub_locations = client.get(
        "/api/sub-locations",
        headers={"Authorization": "Bearer admin-token"},
    )
    fridge_id = next(
        item["id"]
        for item in sub_locations.json()["items"]
        if item["name"] == "Chemistry fridge"
    )

    response = client.post(
        "/api/bottles/B500/move",
        headers={"Authorization": "Bearer admin-token"},
        json={"destination_id": fridge_id},
    )

    assert response.status_code == 200, response.text
    assert response.json()["new_location_type"] == "FRIDGE"
    assert response.json()["location_type_was_assigned"] is True

    bottle = client.get(
        "/api/bottles/B500",
        headers={"Authorization": "Bearer admin-token"},
    )
    events = client.get(
        "/api/bottles/B500/events",
        headers={"Authorization": "Bearer admin-token"},
    )
    assert bottle.json()["sub_location_id"] == fridge_id
    assert bottle.json()["location_type"] == "FRIDGE"
    assert events.json()["total"] == 1
    assert events.json()["items"][0]["previous_location_type"] is None
    assert events.json()["items"][0]["new_location_type"] == "FRIDGE"


def test_structure_image_endpoint_requires_auth_and_returns_svg(
    client: TestClient,
) -> None:
    assert client.get("/api/compounds/500/structure.svg").status_code == 401

    response = client.get(
        "/api/compounds/500/structure.svg?width=320&height=220",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in response.text
    assert response.headers["cache-control"] == "private, max-age=3600"


def test_missing_structure_image_returns_not_found(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/compounds/501/structure.svg",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 404
