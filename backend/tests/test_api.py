from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.api.app import create_app
from backend.chemistry.source import parse_structure_smiles
from backend.config import (
    ApiCredential,
    ApiSettings,
    LoginCredential,
    Role,
)
from backend.labels import Label, LabelPrintError
from backend.models import (
    Base,
    Bottle,
    Compound,
    CompoundStructure,
    Department,
    ImportBatch,
    ImportStagingRow,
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
        superuser = User(
            user_code="super",
            display_name="CIMS Superuser",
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
        reader_destination = SubLocation(
            location=room_user_location,
            name="Reader",
            kind="USER",
            barcode="r-reader",
            user=reader,
            user_code="r-reader",
        )
        compound = Compound(
            cims_id=500,
            name_prefix="trans-",
            name="Test compound",
            cas_number="100-00-0",
            molecular_formula="C2H6O",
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
                superuser,
                department,
                room_location,
                room_user_location,
                fridge_type,
                organic_type,
                room,
                fridge,
                user_destination,
                reader_destination,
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
        room_compatibility = SubLocationLocationType(
            sub_location_id=room.id,
            location_type="FRIDGE",
        )
        session.add_all([fridge_compatibility, room_compatibility])
        session.commit()

    login_api_credential = ApiCredential(
        "login-session-token",
        "r-admin",
        Role.ADMIN,
    )
    super_login_api_credential = ApiCredential(
        "super-login-session-token",
        "super",
        Role.SUPERUSER,
    )
    settings = ApiSettings(
        environment="test",
        log_level="DEBUG",
        api_credentials=(
            ApiCredential("reader-token", "r-reader", Role.READER),
            ApiCredential("admin-token", "r-admin", Role.ADMIN),
            ApiCredential("super-token", "super", Role.SUPERUSER),
            login_api_credential,
            super_login_api_credential,
        ),
        login_credentials=(
            LoginCredential(
                username="fixture-user",
                password="fixture-password",
                api_credential=login_api_credential,
            ),
            LoginCredential(
                username="super",
                password="duper",
                api_credential=super_login_api_credential,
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


def test_reader_finds_sub_locations_by_scanner_label(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        location = session.scalars(
            select(Location).where(Location.name == "A5300")
        ).one()
        fallback = SubLocation(
            location=location,
            name="Legacy box",
            kind="STORAGE",
            source_storage_id=37,
            barcode=None,
        )
        session.add(fallback)
        session.commit()
        fallback_id = fallback.id

    headers = {"Authorization": "Bearer reader-token"}
    barcode_response = client.get(
        "/api/sub-locations",
        headers=headers,
        params={"scanner_label": "sl10"},
    )
    fallback_response = client.get(
        "/api/sub-locations",
        headers=headers,
        params={"scanner_label": "37"},
    )
    user_response = client.get(
        "/api/sub-locations",
        headers=headers,
        params={"scanner_label": "R-READER"},
    )

    assert barcode_response.status_code == 200, barcode_response.text
    assert barcode_response.json()["total"] == 1
    assert barcode_response.json()["items"][0]["barcode"] == "SL10"
    assert fallback_response.status_code == 200, fallback_response.text
    assert fallback_response.json()["total"] == 1
    assert fallback_response.json()["items"][0]["id"] == fallback_id
    assert fallback_response.json()["items"][0]["scanner_label"] == "37"
    assert user_response.status_code == 200, user_response.text
    assert user_response.json()["total"] == 1
    assert user_response.json()["items"][0]["kind"] == "USER"
    assert user_response.json()["items"][0]["user_code"] == "r-reader"


def test_scanner_normalizes_legacy_bottle_and_location_wrappers(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer reader-token"}

    bottle_response = client.get(
        "/api/bottles/+BB500$",
        headers=headers,
    )
    location_response = client.get(
        "/api/sub-locations",
        headers=headers,
        params={"scanner_label": "+BR-READER$"},
    )

    assert bottle_response.status_code == 200, bottle_response.text
    assert bottle_response.json()["bottle_id"] == "B500"
    assert location_response.status_code == 200, location_response.text
    assert location_response.json()["total"] == 1
    assert location_response.json()["items"][0]["user_code"] == "r-reader"


def test_user_sub_location_uses_canonical_user_display_name(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        sub_location = session.scalars(
            select(SubLocation).where(SubLocation.user_code == "r-reader")
        ).one()
        sub_location.name = "Reder"
        bottle = session.get(Bottle, "B500")
        assert bottle is not None
        bottle.sub_location_id = sub_location.id
        session.commit()

    response = client.get(
        "/api/sub-locations",
        headers={"Authorization": "Bearer reader-token"},
        params={"scanner_label": "r-reader"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["name"] == "Reader"

    bottle_response = client.get(
        "/api/bottles/B500",
        headers={"Authorization": "Bearer reader-token"},
    )
    assert bottle_response.status_code == 200, bottle_response.text
    assert bottle_response.json()["sub_location_name"] == "Reader"


def test_reader_prints_bottle_and_sub_location_labels(
    client: TestClient,
    monkeypatch,
) -> None:
    submitted: list[tuple[list[Label], dict[str, object]]] = []

    def fake_print(labels, **kwargs):
        submitted.append((list(labels), kwargs))

    monkeypatch.setattr("backend.api.services.print_labels", fake_print)
    headers = {"Authorization": "Bearer reader-token"}

    with Session(client.app.state.engine) as session:
        reader_location = session.scalars(
            select(SubLocation).where(SubLocation.user_code == "r-reader")
        ).one()
        reader_location_id = reader_location.id
        reader_location.name = "Reder"
        session.commit()

    bottle_response = client.post(
        "/api/bottles/B500/label",
        headers=headers,
    )
    sub_locations = client.get(
        "/api/sub-locations?kind=STORAGE",
        headers=headers,
    ).json()["items"]
    fridge = next(
        item for item in sub_locations if item["barcode"] == "SL10"
    )
    sub_location_response = client.post(
        f"/api/sub-locations/{fridge['id']}/label",
        headers=headers,
    )
    user_location_response = client.post(
        f"/api/sub-locations/{reader_location_id}/label",
        headers=headers,
    )

    assert bottle_response.status_code == 200, bottle_response.text
    assert bottle_response.json() == {
        "label_type": "BOTTLE",
        "barcode": "B500",
        "short_text": "C2H6O",
        "printer": "HD-ZD421t",
    }
    assert sub_location_response.status_code == 200, (
        sub_location_response.text
    )
    assert sub_location_response.json() == {
        "label_type": "SUBLOCATION",
        "barcode": "SL10",
        "short_text": "Chemistry fridge",
        "printer": "HD-ZD421t",
    }
    assert user_location_response.status_code == 200, (
        user_location_response.text
    )
    assert user_location_response.json()["short_text"] == "Reader"
    assert [(label.kind, label.barcode) for labels, _ in submitted for label in labels] == [
        ("BOTTLE", "B500"),
        ("SUBLOCATION", "SL10"),
        ("SUBLOCATION", "r-reader"),
    ]
    assert all(
        kwargs
        == {
            "printer": "HD-ZD421t",
            "cups_server": "ipp.sys.kth.se:631",
        }
        for _, kwargs in submitted
    )


def test_label_print_rejects_missing_formula(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        compound = session.get(Compound, 500)
        assert compound is not None
        compound.molecular_formula = None
        session.commit()

    response = client.post(
        "/api/bottles/B500/label",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Bottle 'B500' has no molecular formula to print."
    )


def test_label_print_rejects_sub_location_without_barcode(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer reader-token"}
    sub_locations = client.get(
        "/api/sub-locations?kind=ROOM",
        headers=headers,
    ).json()["items"]
    room = next(item for item in sub_locations if item["barcode"] is None)

    response = client.post(
        f"/api/sub-locations/{room['id']}/label",
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        f"Sub-location {room['id']} has no barcode to print."
    )


def test_label_print_reports_printer_failure(
    client: TestClient,
    monkeypatch,
) -> None:
    def fail_print(*args, **kwargs):
        raise LabelPrintError("Printer queue unavailable.")

    monkeypatch.setattr("backend.api.services.print_labels", fail_print)

    response = client.post(
        "/api/bottles/B500/label",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Printer queue unavailable."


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


def test_superuser_can_log_in(client: TestClient) -> None:
    response = client.post(
        "/api/login",
        json={"username": "super", "password": "duper"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["user_code"] == "super"
    assert response.json()["role"] == "SUPERUSER"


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
    assert compounds.json()["items"][0]["bottle_locations"] == [
        {
            "bottle_id": "B500",
            "sub_location_name": "A5300",
        }
    ]
    assert compounds.json()["items"][0]["structure_status"] == "VALID"
    assert compounds.json()["items"][0]["source_smiles"] == "CCO"
    assert compounds.json()["items"][0]["canonical_smiles"] == "CCO"
    assert (
        compounds.json()["items"][0]["structure_image_url"]
        == "/api/compounds/500/structure.svg"
    )
    assert bottles.status_code == 200
    assert bottles.json()["items"][0]["bottle_id"] == "B500"
    assert (
        bottles.json()["items"][0]["compound_name"]
        == "trans-Test compound"
    )
    assert bottles.json()["items"][0]["structure_status"] == "VALID"
    assert bottles.json()["items"][0]["created_by_user_code"] is None
    assert bottles.json()["items"][0]["location_type"] is None
    assert bottles.json()["items"][0]["department_name"] == "CIMS test"


def test_bottle_list_hides_discarded_unless_explicitly_selected(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        compound = session.get(Compound, 500)
        registration = session.scalar(
            select(InventoryRegistration).where(
                InventoryRegistration.cims_id == 500
            )
        )
        room = session.scalar(
            select(SubLocation).where(SubLocation.name == "A5300")
        )
        assert compound is not None
        assert registration is not None
        assert room is not None
        session.add(
            Bottle(
                bottle_id="B501",
                compound=compound,
                inventory_registration=registration,
                sub_location=room,
                status="DISCARDED",
                discarded_at=date.today(),
                is_placeholder_id=False,
            )
        )
        session.commit()

    headers = {"Authorization": "Bearer reader-token"}
    active = client.get("/api/bottles", headers=headers)
    by_id = client.get("/api/bottles?bottle_id=B501", headers=headers)
    by_status = client.get("/api/bottles?status=DISCARDED", headers=headers)

    assert active.status_code == 200
    assert [item["bottle_id"] for item in active.json()["items"]] == ["B500"]
    assert by_id.status_code == 200
    assert [item["bottle_id"] for item in by_id.json()["items"]] == ["B501"]
    assert by_status.status_code == 200
    assert [item["bottle_id"] for item in by_status.json()["items"]] == [
        "B501"
    ]


def test_compound_bottle_locations_are_ordered_by_bottle_id(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        compound = session.get(Compound, 500)
        registration = session.scalar(
            select(InventoryRegistration).where(
                InventoryRegistration.cims_id == 500
            )
        )
        fridge = session.scalar(
            select(SubLocation).where(SubLocation.name == "Chemistry fridge")
        )
        assert compound is not None
        assert registration is not None
        assert fridge is not None
        session.add(
            Bottle(
                bottle_id="B501",
                compound=compound,
                inventory_registration=registration,
                sub_location=fridge,
                status="AVAILABLE",
                is_placeholder_id=False,
            )
        )
        session.commit()

    response = client.get(
        "/api/compounds?limit=10&offset=0",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 200
    compound_response = response.json()["items"][0]
    assert compound_response["bottle_count"] == 2
    assert compound_response["bottle_locations"] == [
        {
            "bottle_id": "B500",
            "sub_location_name": "A5300",
        },
        {
            "bottle_id": "B501",
            "sub_location_name": "Chemistry fridge",
        },
    ]


def test_compounds_sort_by_molecular_weight_with_missing_values_last(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        existing = session.get(Compound, 500)
        assert existing is not None
        existing.molecular_weight = Decimal("50")
        session.add_all(
            [
                Compound(
                    cims_id=501,
                    name="Unknown weight",
                    molecular_weight=None,
                ),
                Compound(
                    cims_id=502,
                    name="Low weight",
                    molecular_weight=Decimal("20"),
                ),
                Compound(
                    cims_id=503,
                    name="High weight",
                    molecular_weight=Decimal("100"),
                ),
            ]
        )
        session.commit()

    headers = {"Authorization": "Bearer reader-token"}
    descending = client.get(
        "/api/compounds?molecular_weight_order=desc",
        headers=headers,
    )
    ascending = client.get(
        "/api/compounds?molecular_weight_order=asc",
        headers=headers,
    )

    assert descending.status_code == 200, descending.text
    assert ascending.status_code == 200, ascending.text
    assert [
        item["cims_id"] for item in descending.json()["items"]
    ] == [503, 500, 502, 501]
    assert [
        item["cims_id"] for item in ascending.json()["items"]
    ] == [502, 500, 503, 501]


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


def test_bottle_list_searches_by_bottle_id(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer reader-token"}

    matched = client.get(
        "/api/bottles?bottle_id=b50",
        headers=headers,
    )
    missing = client.get(
        "/api/bottles?bottle_id=B99999",
        headers=headers,
    )

    assert matched.status_code == 200
    assert matched.json()["total"] == 1
    assert matched.json()["items"][0]["bottle_id"] == "B500"
    assert missing.status_code == 200
    assert missing.json()["total"] == 0


def test_users_route_requires_admin(client: TestClient) -> None:
    response = client.get(
        "/api/users",
        headers={"Authorization": "Bearer reader-token"},
    )

    assert response.status_code == 403


def test_superuser_can_create_and_deactivate_users(
    client: TestClient,
) -> None:
    admin_headers = {"Authorization": "Bearer admin-token"}
    super_headers = {"Authorization": "Bearer super-token"}
    with Session(client.app.state.engine) as session:
        session.add(
            User(
                user_code="r7569",
                display_name="Inactive high-code user",
                is_active=False,
            )
        )
        session.commit()
    payload = {
        "display_name": "New User",
        "email": "new-user@example.test",
    }

    assert (
        client.post(
            "/api/users",
            headers=admin_headers,
            json=payload,
        ).status_code
        == 403
    )
    created = client.post(
        "/api/users",
        headers=super_headers,
        json=payload,
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_active"] is True
    assert created.json()["display_name"] == "New User"
    generated_user_code = created.json()["user_code"]
    assert generated_user_code == "r7570"
    user_location = client.get(
        f"/api/sub-locations?kind=USER&user_code={generated_user_code}",
        headers=super_headers,
    ).json()["items"]
    assert len(user_location) == 1
    assert user_location[0]["barcode"] == generated_user_code

    supplied_code = client.post(
        "/api/users",
        headers=super_headers,
        json={**payload, "user_code": "r1234"},
    )
    assert supplied_code.status_code == 422

    active_users = client.get(
        "/api/users",
        headers=admin_headers,
    ).json()["items"]
    assert generated_user_code in {
        user["user_code"] for user in active_users
    }

    deactivated = client.patch(
        f"/api/users/{generated_user_code}",
        headers=super_headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False

    active_users = client.get(
        "/api/users",
        headers=admin_headers,
    ).json()["items"]
    assert generated_user_code not in {
        user["user_code"] for user in active_users
    }
    all_users = client.get(
        "/api/users?include_inactive=true",
        headers=super_headers,
    ).json()["items"]
    assert generated_user_code in {
        user["user_code"] for user in all_users
    }
    next_user = client.post(
        "/api/users",
        headers=super_headers,
        json={
            "display_name": "Next User",
            "email": None,
        },
    )
    assert next_user.status_code == 201, next_user.text
    assert next_user.json()["user_code"] == "r7571"
    assert (
        client.get(
            "/api/users?include_inactive=true",
            headers=admin_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/users/super",
            headers=super_headers,
            json={"is_active": False},
        ).status_code
        == 409
    )


def test_inactive_users_are_excluded_from_dropdown_data(
    client: TestClient,
) -> None:
    super_headers = {"Authorization": "Bearer super-token"}
    response = client.patch(
        "/api/users/r-admin",
        headers=super_headers,
        json={"is_active": False},
    )
    assert response.status_code == 200, response.text

    users = client.get(
        "/api/users",
        headers=super_headers,
    ).json()["items"]
    destinations = client.get(
        "/api/sub-locations?kind=USER",
        headers=super_headers,
    ).json()["items"]

    assert "r-admin" not in {user["user_code"] for user in users}
    assert "r-admin" not in {
        destination["user_code"] for destination in destinations
    }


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


def test_checkout_preserves_null_location_type(client: TestClient) -> None:
    sub_locations = client.get(
        "/api/sub-locations",
        headers={"Authorization": "Bearer admin-token"},
    )
    user_id = next(
        item["id"]
        for item in sub_locations.json()["items"]
        if item["kind"] == "USER"
    )

    response = client.post(
        "/api/bottles/B500/checkout",
        headers={"Authorization": "Bearer admin-token"},
        json={"destination_id": user_id},
    )

    assert response.status_code == 200, response.text
    assert response.json()["new_location_type"] is None
    assert response.json()["location_type_was_assigned"] is False
    bottle = client.get(
        "/api/bottles/B500",
        headers={"Authorization": "Bearer admin-token"},
    )
    assert bottle.json()["status"] == "CHECKED_OUT"
    assert bottle.json()["location_type"] is None

    fridge_id = next(
        item["id"]
        for item in sub_locations.json()["items"]
        if item["kind"] == "STORAGE"
    )
    checked_in = client.post(
        "/api/bottles/B500/checkin",
        headers={"Authorization": "Bearer admin-token"},
        json={"destination_id": fridge_id},
    )
    assert checked_in.status_code == 200, checked_in.text
    assert checked_in.json()["new_location_type"] == "FRIDGE"
    assert checked_in.json()["location_type_was_assigned"] is True
    events = client.get(
        "/api/bottles/B500/events",
        headers={"Authorization": "Bearer admin-token"},
    ).json()["items"]
    assert [event["event_type"] for event in events] == [
        "CHECKED_IN",
        "CHECKED_OUT",
    ]


def test_admin_registers_compound_and_adds_bottles(
    client: TestClient,
) -> None:
    admin_headers = {"Authorization": "Bearer admin-token"}
    options = client.get(
        "/api/bottle-filter-options",
        headers=admin_headers,
    ).json()
    sub_locations = client.get(
        "/api/sub-locations",
        headers=admin_headers,
    ).json()["items"]
    room_id = next(
        item["id"] for item in sub_locations if item["kind"] == "ROOM"
    )
    fridge_id = next(
        item["id"] for item in sub_locations if item["kind"] == "STORAGE"
    )
    department_id = options["departments"][0]["id"]

    created = client.post(
        "/api/compounds",
        headers=admin_headers,
        json={
            "name": "New reagent",
            "cas_number": "123-45-6",
            "registration": {
                "department_id": department_id,
                "home_sub_location_id": room_id,
                "local_name": "New reagent local",
            },
            "bottles": [
                {
                    "bottle_id": "B90001",
                    "sub_location_id": fridge_id,
                    "location_type": "FRIDGE",
                    "quantity_value": "250",
                    "quantity_unit": "ml",
                }
            ],
        },
    )

    assert created.status_code == 201, created.text
    cims_id = created.json()["cims_id"]
    registration_id = created.json()["inventory_registration_id"]
    assert created.json()["bottle_ids"] == ["B90001"]
    registrations = client.get(
        f"/api/compounds/{cims_id}/registrations",
        headers=admin_headers,
    )
    assert registrations.status_code == 200
    assert registrations.json()[0]["id"] == registration_id
    assert registrations.json()[0]["bottle_count"] == 1

    added = client.post(
        f"/api/compounds/{cims_id}/bottles",
        headers=admin_headers,
        json={
            "inventory_registration_id": registration_id,
            "bottles": [
                {
                    "bottle_id": "B90002",
                    "sub_location_id": fridge_id,
                    "location_type": "FRIDGE",
                    "quantity_value": "100",
                    "quantity_unit": "ml",
                }
            ],
        },
    )
    assert added.status_code == 201, added.text
    bottle = client.get(
        "/api/bottles/B90002",
        headers=admin_headers,
    )
    events = client.get(
        "/api/bottles/B90002/events",
        headers=admin_headers,
    )
    assert bottle.json()["inventory_registration_id"] == registration_id
    assert events.json()["items"][0]["event_type"] == "REGISTERED"


def test_admin_registers_new_structure_without_duplicate(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer admin-token"}
    before = client.get(
        "/api/compounds?limit=10&offset=0",
        headers=headers,
    ).json()["total"]

    duplicate_imported = client.post(
        "/api/compound-structures",
        headers=headers,
        json={
            "name": "Duplicate ethanol",
            "source_smiles": "OCC",
        },
    )
    assert duplicate_imported.status_code == 409
    assert duplicate_imported.json()["detail"] == (
        "This structure is already registered as CIMS 500."
    )
    assert (
        client.get("/api/compounds", headers=headers).json()["total"]
        == before
    )

    created = client.post(
        "/api/compound-structures",
        headers=headers,
        json={
            "name": "Ethylamine",
            "cas_number": "75-04-7",
            "source_smiles": "CCN",
        },
    )
    assert created.status_code == 201, created.text
    created_compound = created.json()
    assert created_compound["name"] == "Ethylamine"
    assert created_compound["canonical_smiles"] == "CCN"
    assert created_compound["molecular_formula"] == "C2H7N"
    assert created_compound["molecular_weight"] == "45.085000"
    assert created_compound["monoisotopic_mass"] == "45.057849224"
    assert created_compound["structure_status"] == "VALID"
    assert created_compound["bottle_count"] == 0

    duplicate_new = client.post(
        "/api/compound-structures",
        headers=headers,
        json={
            "name": "Equivalent ethylamine",
            "source_smiles": "NCC",
        },
    )
    assert duplicate_new.status_code == 409
    assert duplicate_new.json()["detail"] == (
        f"This structure is already registered as CIMS "
        f"{created_compound['cims_id']}."
    )
    assert (
        client.get("/api/compounds", headers=headers).json()["total"]
        == before + 1
    )


def test_admin_runs_bottle_state_operations_with_audit_events(
    client: TestClient,
) -> None:
    admin_headers = {"Authorization": "Bearer admin-token"}
    classified = client.post(
        "/api/bottles/B500/location-type",
        headers=admin_headers,
        json={
            "location_type": "FRIDGE",
            "reason": "Reviewed source placement.",
        },
    )
    assert classified.status_code == 200, classified.text
    assert classified.json()["event"]["event_type"] == "LOCATION_TYPE_CHANGED"

    adjusted = client.post(
        "/api/bottles/B500/quantity",
        headers=admin_headers,
        json={
            "quantity_value": "8.5",
            "quantity_unit": "g",
            "reason": "Used in assay.",
        },
    )
    assert adjusted.status_code == 200, adjusted.text
    assert adjusted.json()["bottle"]["quantity_value"] == "8.5"
    assert adjusted.json()["event"]["quantity_delta"] == "-1.500000"

    missing_discard_actor = client.post(
        "/api/bottles/B500/discard",
        headers=admin_headers,
        json={"reason": "Bottle damaged."},
    )
    assert missing_discard_actor.status_code == 422

    supplied_discard_date = client.post(
        "/api/bottles/B500/discard",
        headers=admin_headers,
        json={
            "actor_user_code": "r-reader",
            "reason": "Bottle damaged.",
            "discarded_at": "2000-01-01",
        },
    )
    assert supplied_discard_date.status_code == 422

    discarded = client.post(
        "/api/bottles/B500/discard",
        headers=admin_headers,
        json={
            "actor_user_code": "r-reader",
            "reason": "Bottle damaged.",
        },
    )
    assert discarded.status_code == 200, discarded.text
    assert discarded.json()["bottle"]["status"] == "DISCARDED"
    assert discarded.json()["bottle"]["discarded_at"] == str(date.today())
    assert discarded.json()["event"]["actor_user_code"] == "r-reader"
    assert discarded.json()["event"]["actor_user_display_name"] == "Reader"

    restored = client.post(
        "/api/bottles/B500/restore",
        headers=admin_headers,
        json={"reason": "Replacement cap confirmed."},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["bottle"]["status"] == "AVAILABLE"
    assert restored.json()["bottle"]["discard_reason"] is None

    events = client.get(
        "/api/bottles/B500/events",
        headers=admin_headers,
    ).json()["items"]
    assert [event["event_type"] for event in events] == [
        "RESTORED",
        "DISCARDED",
        "QUANTITY_ADJUSTED",
        "LOCATION_TYPE_CHANGED",
    ]
    discarded_event = next(
        event for event in events if event["event_type"] == "DISCARDED"
    )
    assert discarded_event["actor_user_code"] == "r-reader"
    assert discarded_event["actor_user_display_name"] == "Reader"


def test_admin_creates_bottle_copy_with_selected_registrar(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer admin-token"}
    source = client.get(
        "/api/bottles/B500",
        headers=headers,
    )
    assert source.status_code == 200, source.text

    preview = client.post(
        "/api/bottles/B500/copy-preview",
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    new_bottle_id = preview.json()["new_bottle_id"]
    assert len(new_bottle_id) == 6
    assert new_bottle_id.startswith("B")
    assert new_bottle_id[1:].isdigit()

    overlong_id = client.post(
        "/api/bottles/B500/copy",
        headers=headers,
        json={
            "new_bottle_id": "CIMS-12345678",
            "registered_by_user_code": "r-reader",
        },
    )
    assert overlong_id.status_code == 422

    missing_registrar = client.post(
        "/api/bottles/B500/copy",
        headers=headers,
        json={},
    )
    assert missing_registrar.status_code == 422

    invalid_registrar = client.post(
        "/api/bottles/B500/copy",
        headers=headers,
        json={
            "registered_by_user_code": "not-a-user",
        },
    )
    assert invalid_registrar.status_code == 409

    location_override = client.post(
        "/api/bottles/B500/copy",
        headers=headers,
        json={
            "registered_by_user_code": "r-reader",
            "sub_location_id": source.json()["sub_location_id"],
        },
    )
    assert location_override.status_code == 422

    copied = client.post(
        "/api/bottles/B500/copy",
        headers=headers,
        json={
            "registered_by_user_code": "r-reader",
        },
    )

    assert copied.status_code == 201, copied.text
    source_bottle = source.json()
    new_bottle = copied.json()["bottle"]
    registrar_location = client.get(
        "/api/sub-locations?kind=USER&user_code=r-reader",
        headers=headers,
    ).json()["items"][0]
    assert new_bottle["bottle_id"] == new_bottle_id
    assert new_bottle["bottle_id"] != source_bottle["bottle_id"]
    for field in (
        "cims_id",
        "inventory_registration_id",
        "location_type",
        "quantity_value",
        "quantity_unit",
        "normalized_quantity_value",
        "normalized_quantity_unit",
        "item_count",
        "supplier_id",
        "purchaser_reference",
        "article_number",
        "concentration",
        "package_size",
        "package_unit",
        "quality",
        "batch_number",
        "expiry_raw",
        "expiry_date",
        "free_text",
        "import_country",
    ):
        assert new_bottle[field] == source_bottle[field]
    assert new_bottle["sub_location_id"] == registrar_location["id"]
    assert new_bottle["sub_location_kind"] == "USER"
    assert new_bottle["user_code"] == "r-reader"
    assert new_bottle["status"] == "CHECKED_OUT"
    assert new_bottle["created_by_user_code"] == "r-reader"
    assert new_bottle["discarded_at"] is None
    assert new_bottle["discard_reason"] is None
    assert new_bottle["is_placeholder_id"] is False
    assert copied.json()["event"]["event_type"] == "REGISTERED"
    assert copied.json()["event"]["actor_user_code"] == "r-reader"
    assert copied.json()["event"]["actor_user_display_name"] == "Reader"
    assert (
        copied.json()["event"]["to_sub_location_id"]
        == registrar_location["id"]
    )
    assert copied.json()["event"]["note"] == (
        "Bottle created from bottle B500 and assigned to Reader."
    )
    fridge = next(
        item
        for item in client.get(
            "/api/sub-locations?kind=STORAGE",
            headers=headers,
        ).json()["items"]
        if item["name"] == "Chemistry fridge"
    )
    checked_in = client.post(
        f"/api/bottles/{new_bottle['bottle_id']}/checkin",
        headers=headers,
        json={
            "destination_id": fridge["id"],
            "requested_location_type": "FRIDGE",
        },
    )
    assert checked_in.status_code == 200, checked_in.text
    assert checked_in.json()["to_sub_location_id"] == fridge["id"]
    assert checked_in.json()["new_location_type"] == "FRIDGE"
    checked_in_bottle = client.get(
        f"/api/bottles/{new_bottle['bottle_id']}",
        headers=headers,
    ).json()
    assert checked_in_bottle["sub_location_id"] == fridge["id"]
    assert checked_in_bottle["status"] == "AVAILABLE"
    assert checked_in_bottle["location_type"] == "FRIDGE"


def test_admin_can_edit_copied_bottle_values(
    client: TestClient,
) -> None:
    headers = {"Authorization": "Bearer admin-token"}
    registrar_location = client.get(
        "/api/sub-locations?kind=USER&user_code=r-reader",
        headers=headers,
    ).json()["items"][0]

    response = client.post(
        "/api/bottles/B500/copy",
        headers=headers,
        json={
            "registered_by_user_code": "r-reader",
            "location_type": "FRIDGE",
            "quantity_value": "25",
            "quantity_unit": "ml",
            "item_count": 3,
            "purchaser_reference": "PO-999",
            "article_number": "ART-999",
            "concentration": "2 M",
            "package_size": "25",
            "package_unit": "ml",
            "quality": "HPLC",
            "batch_number": "LOT-99",
            "expiry_date": "2027-06-30",
            "free_text": "Use promptly.",
            "import_country": "Germany",
        },
    )

    assert response.status_code == 201, response.text
    bottle = response.json()["bottle"]
    assert bottle["bottle_id"].startswith("B")
    assert len(bottle["bottle_id"]) == 6
    first_copy_id = bottle["bottle_id"]
    assert bottle["sub_location_id"] == registrar_location["id"]
    assert bottle["status"] == "CHECKED_OUT"
    assert bottle["location_type"] == "FRIDGE"
    assert bottle["quantity_value"] == "25"
    assert bottle["quantity_unit"] == "ml"
    assert bottle["item_count"] == 3
    assert bottle["purchaser_reference"] == "PO-999"
    assert bottle["article_number"] == "ART-999"
    assert bottle["concentration"] == "2 M"
    assert bottle["package_size"] == "25"
    assert bottle["package_unit"] == "ml"
    assert bottle["quality"] == "HPLC"
    assert bottle["batch_number"] == "LOT-99"
    assert bottle["expiry_raw"] == "2027-06-30"
    assert bottle["expiry_date"] == "2027-06-30"
    assert bottle["free_text"] == "Use promptly."
    assert bottle["import_country"] == "Germany"

    cleared = client.post(
        f"/api/bottles/{first_copy_id}/copy",
        headers=headers,
        json={
            "registered_by_user_code": "r-reader",
            "location_type": "FRIDGE",
            "quantity_value": None,
            "quantity_unit": None,
            "item_count": None,
            "supplier_id": None,
            "purchaser_reference": None,
            "article_number": None,
            "concentration": None,
            "package_size": None,
            "package_unit": None,
            "quality": None,
            "batch_number": None,
            "expiry_date": None,
            "free_text": None,
            "import_country": None,
        },
    )

    assert cleared.status_code == 201, cleared.text
    cleared_bottle = cleared.json()["bottle"]
    assert cleared_bottle["quantity_value"] is None
    assert cleared_bottle["quantity_unit"] is None
    assert cleared_bottle["item_count"] is None
    assert cleared_bottle["supplier_id"] is None
    assert cleared_bottle["purchaser_reference"] is None
    assert cleared_bottle["article_number"] is None
    assert cleared_bottle["concentration"] is None
    assert cleared_bottle["package_size"] is None
    assert cleared_bottle["package_unit"] is None
    assert cleared_bottle["quality"] is None
    assert cleared_bottle["batch_number"] is None
    assert cleared_bottle["expiry_raw"] is None
    assert cleared_bottle["expiry_date"] is None
    assert cleared_bottle["free_text"] is None
    assert cleared_bottle["import_country"] is None


def test_reader_cannot_run_inventory_operations(client: TestClient) -> None:
    response = client.post(
        "/api/bottles/B500/discard",
        headers={"Authorization": "Bearer reader-token"},
        json={"reason": "Not permitted."},
    )

    assert response.status_code == 403


def test_admin_completes_barcode_less_staged_bottle(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        registration = session.scalars(
            select(InventoryRegistration).where(
                InventoryRegistration.source_inventory_id == 1001
            )
        ).one()
        batch = ImportBatch(
            source_file_name="staged.csv",
            source_file_type="CSV",
            file_sha256="a" * 64,
            source_year=2026,
            status="IMPORTED",
        )
        session.add(batch)
        session.flush()
        row = ImportStagingRow(
            import_batch_id=batch.id,
            source_row_number=99,
            source_year=2026,
            source_inventory_id=1001,
            source_transaction_id=2999,
            source_record_type="Inventering",
            record_kind="BOTTLE",
            raw_row={
                "Year": "2026",
                "Inventoryid": "1001",
                "Klaraid": "500",
                "Orgid": "727",
                "Roomid": "1",
                "Room": "A5300",
                "RoomBarcodeId": "",
                "floor": "A5",
                "Storageid": "",
                "Storage": "",
                "StorageBarcodeId": "",
                "Supplierid": "",
                "transid": "2999",
                "transtyp": "Inventering",
                "Egenskap": "",
                "amount": "12.5",
                "unit": "g",
                "normalisedamount": "",
                "normalicedunit": "",
                "antal": "1",
                "Beställare": "",
                "artnr": "",
                "conc": "",
                "pack_size": "",
                "pack_unit": "",
                "quality": "",
                "batch": "",
                "bastfore": "0",
                "Fritext": "Complete after barcode scan",
                "Importland": "",
                "Discarded": "",
                "kasserad": "",
            },
            validation_status="WARNING",
            cims_id=500,
            inventory_registration_id=registration.id,
        )
        session.add(row)
        session.commit()
        staging_row_id = row.id

    admin_headers = {"Authorization": "Bearer admin-token"}
    staged = client.get("/api/staged-bottles", headers=admin_headers)
    assert staged.status_code == 200
    assert staged.json()["total"] == 1
    assert staged.json()["items"][0]["candidate_bottle_id"] == "TMP-2999"
    assert (
        staged.json()["items"][0]["compound_name"]
        == "trans-Test compound"
    )

    rejected_placeholder = client.post(
        f"/api/staged-bottles/{staging_row_id}/complete",
        headers=admin_headers,
        json={"bottle_id": "TMP-2999"},
    )
    assert rejected_placeholder.status_code == 409

    completed = client.post(
        f"/api/staged-bottles/{staging_row_id}/complete",
        headers=admin_headers,
        json={"bottle_id": "B29990"},
    )

    assert completed.status_code == 200, completed.text
    assert completed.json()["bottle"]["bottle_id"] == "B29990"
    assert completed.json()["bottle"]["location_type"] == "FRIDGE"
    assert completed.json()["bottle"]["quantity_value"] == "12.5"
    assert completed.json()["event"]["event_type"] == "REGISTERED"
    assert (
        client.get("/api/staged-bottles", headers=admin_headers).json()["total"]
        == 0
    )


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


def test_admin_saves_rdkit_standardized_structure(
    client: TestClient,
) -> None:
    reader_response = client.post(
        "/api/compounds/500/structure",
        headers={"Authorization": "Bearer reader-token"},
        json={"source_smiles": "OCC"},
    )
    assert reader_response.status_code == 403

    response = client.post(
        "/api/compounds/500/structure",
        headers={"Authorization": "Bearer admin-token"},
        json={"source_smiles": "OCC"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["source_smiles"] == "OCC"
    assert response.json()["canonical_smiles"] == "CCO"
    assert response.json()["structure_status"] == "VALID"
    assert response.json()["inchikey"] == "LFQSCWFLJHTTHZ-UHFFFAOYSA-N"
    assert response.json()["molecular_formula"] == "C2H6O"
    assert response.json()["molecular_weight"] == "46.069000"
    assert response.json()["monoisotopic_mass"] == "46.041864812"
    with Session(client.app.state.engine) as session:
        stored = session.get(CompoundStructure, 500)
        assert stored is not None
        assert stored.fingerprint_blob
        assert stored.fingerprint_algorithm == "Morgan radius=2"
        assert stored.fingerprint_bits == 2048


def test_structure_save_rejects_invalid_rdkit_input(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/compounds/500/structure",
        headers={"Authorization": "Bearer admin-token"},
        json={"source_smiles": "[not-smiles"},
    )

    assert response.status_code == 422
    assert "parse" in response.json()["detail"].lower()
    current = client.get(
        "/api/compounds/500",
        headers={"Authorization": "Bearer reader-token"},
    )
    assert current.json()["canonical_smiles"] == "CCO"
    assert current.json()["structure_status"] == "VALID"


def test_reader_searches_exact_substructure_and_similarity(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        for cims_id, name, smiles in (
            (501, "Propanol", "CCCO"),
            (502, "Acetic acid", "CC(=O)O"),
            (503, "Benzyl alcohol", "c1ccccc1CO"),
        ):
            parsed = parse_structure_smiles(smiles)
            assert parsed.canonical_smiles is not None
            session.add(
                Compound(cims_id=cims_id, name=name, is_active=True)
            )
            session.add(
                CompoundStructure(
                    cims_id=cims_id,
                    source_smiles=smiles,
                    canonical_smiles=parsed.canonical_smiles,
                    inchi=parsed.inchi,
                    inchikey=parsed.inchikey,
                    fingerprint_algorithm="Morgan radius=2",
                    fingerprint_bits=2048,
                    fingerprint_blob=parsed.fingerprint_blob,
                    parse_status=parsed.parse_status,
                    parse_error=parsed.parse_error,
                )
            )
        session.commit()

    headers = {"Authorization": "Bearer reader-token"}
    exact = client.post(
        "/api/search/structure",
        headers=headers,
        json={
            "source_smiles": "OCC",
            "mode": "EXACT",
            "limit": 20,
            "offset": 0,
        },
    )
    assert exact.status_code == 200, exact.text
    assert exact.json()["query_canonical_smiles"] == "CCO"
    assert exact.json()["total"] == 1
    assert exact.json()["items"][0]["cims_id"] == 500

    substructure = client.post(
        "/api/search/structure",
        headers=headers,
        json={
            "source_smiles": "CO",
            "mode": "SUBSTRUCTURE",
            "limit": 20,
            "offset": 0,
        },
    )
    assert substructure.status_code == 200, substructure.text
    assert {item["cims_id"] for item in substructure.json()["items"]} == {
        500,
        501,
        502,
        503,
    }

    similarity = client.post(
        "/api/search/structure",
        headers=headers,
        json={
            "source_smiles": "OCC",
            "mode": "SIMILARITY",
            "threshold": 0.99,
            "limit": 20,
            "offset": 0,
        },
    )
    assert similarity.status_code == 200, similarity.text
    assert similarity.json()["total"] == 1
    assert similarity.json()["items"][0]["cims_id"] == 500
    assert similarity.json()["items"][0]["score"] == 1.0


def test_substructure_search_preserves_any_atom_from_ketcher_molfile(
    client: TestClient,
) -> None:
    with Session(client.app.state.engine) as session:
        for cims_id, name, smiles in (
            (501, "Oxygen ring", "C1CCOCC1"),
            (502, "Morpholine", "O1CCNCC1"),
            (503, "Nitrogen ring", "C1CNCCC1"),
        ):
            parsed = parse_structure_smiles(smiles)
            assert parsed.canonical_smiles is not None
            session.add(
                Compound(cims_id=cims_id, name=name, is_active=True)
            )
            session.add(
                CompoundStructure(
                    cims_id=cims_id,
                    source_smiles=smiles,
                    canonical_smiles=parsed.canonical_smiles,
                    inchi=parsed.inchi,
                    inchikey=parsed.inchikey,
                    fingerprint_algorithm="Morgan radius=2",
                    fingerprint_bits=2048,
                    fingerprint_blob=parsed.fingerprint_blob,
                    parse_status=parsed.parse_status,
                    parse_error=parsed.parse_error,
                )
            )
        session.commit()

    source_molfile = """
  -INDIGO-12152615492D

  6  6  0  0  0  0  0  0  0  0999 V2000
   12.0290   -7.0847    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
   12.0290   -8.0847    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
   12.8950   -8.5847    0.0000 A   0  0  0  0  0  0  0  0  0  0  0  0
   13.7610   -8.0847    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
   13.7610   -7.0847    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
   12.8950   -6.5847    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  2  3  1  0  0  0  0
  3  4  1  0  0  0  0
  4  5  1  0  0  0  0
  5  6  1  0  0  0  0
  6  1  1  0  0  0  0
M  END
"""
    response = client.post(
        "/api/search/structure",
        headers={"Authorization": "Bearer reader-token"},
        json={
            "source_smiles": "C1C*CCO1",
            "source_molfile": source_molfile,
            "mode": "SUBSTRUCTURE",
        },
    )

    assert response.status_code == 200, response.text
    assert {item["cims_id"] for item in response.json()["items"]} == {
        501,
        502,
    }
    assert "[!#1]" in response.json()["query_smarts"]


def test_structure_search_rejects_invalid_query(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/search/structure",
        headers={"Authorization": "Bearer reader-token"},
        json={
            "source_smiles": "[not-smiles",
            "mode": "SUBSTRUCTURE",
        },
    )

    assert response.status_code == 422
