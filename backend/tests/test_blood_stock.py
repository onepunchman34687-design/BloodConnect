"""Blood bank room, floor and blood availability (hospital + SmartQueue API)."""

KEY = {"X-API-Key": "test-integration-key"}

STOCK_BODY = {
    "external_ref": "9",
    "full_name": "Asha Rao",
    "phone": "9876543210",
    "blood_group": "O+",
    "date_of_birth": "1995-05-05",
    "latitude": 12.97,
    "longitude": 77.59,
    "location_label": "Indiranagar, Bengaluru",
    "consent": True,
}


def test_hospital_saves_room_floor_and_stock(app, api, hospital):
    row = hospital(blood_bank_floor="Second floor", blood_bank_room="Room 24")

    profile = row.call("get", "/api/hospital/profile").get_json()["hospital"]
    assert profile["blood_bank_floor"] == "Second floor"
    assert profile["blood_bank_room"] == "Room 24"

    stock = row.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    assert set(stock) == {"O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"}
    assert all(units == 0 for units in stock.values())

    saved = row.call(
        "put", "/api/hospital/blood-stock", json={"stock": {"O+": 12, "A+": 3, "AB-": 0}}
    )
    assert saved.status_code == 200
    assert saved.get_json()["stock"]["O+"] == 12
    assert saved.get_json()["stock"]["A+"] == 3

    bad = row.call("put", "/api/hospital/blood-stock", json={"stock": {"O+": -1}})
    assert bad.status_code == 400


def test_integration_shows_availability_room_and_floor(app, api, hospital):
    row = hospital(blood_bank_floor="Second floor", blood_bank_room="Room 24")
    row.call("put", "/api/hospital/blood-stock", json={"stock": {"O+": 12, "AB-": 0}})

    response = api("get", "/api/integration/blood-availability", headers=KEY)
    assert response.status_code == 200
    hospitals = response.get_json()["hospitals"]
    assert len(hospitals) == 1
    entry = hospitals[0]
    assert entry["blood_bank_floor"] == "Second floor"
    assert entry["blood_bank_room"] == "Room 24"
    assert entry["stock"]["O+"] == 12
    assert entry["stock"]["AB-"] == 0


def test_room_number_must_match_the_floor(app, api, hospital):
    row = hospital()
    base = {
        "name": "City General Hospital",
        "address": "12 MG Road, Bengaluru 560001",
        "representative_name": "Dr Meera Nair",
        "phone": "+91 80 1234 5678",
        "contact_email": "bloodbank@citygeneral.example",
        "latitude": 12.9611,
        "longitude": 77.5940,
    }

    ok_low = row.call("put", "/api/hospital/profile", json={**base, "blood_bank_floor": "Fourth floor", "blood_bank_room": "50"})
    assert ok_low.status_code == 200, ok_low.get_data(as_text=True)
    assert ok_low.get_json()["hospital"]["blood_bank_room"] == "Room 50"

    ok_fifth = row.call("put", "/api/hospital/profile", json={**base, "blood_bank_floor": "Fifth floor", "blood_bank_room": "55"})
    assert ok_fifth.status_code == 200

    for floor, room in [("Fourth floor", "51"), ("Ground floor", "0"), ("Fifth floor", "56"), ("Fifth floor", "40"), ("Sixth floor", "10")]:
        bad = row.call("put", "/api/hospital/profile", json={**base, "blood_bank_floor": floor, "blood_bank_room": room})
        assert bad.status_code == 400, (floor, room)

    no_floor = row.call("put", "/api/hospital/profile", json={**base, "blood_bank_room": "12"})
    assert no_floor.status_code == 400


def test_donor_sees_room_and_floor_on_hospitals_and_visits(app, api, hospital):
    row = hospital(blood_bank_floor="Second floor", blood_bank_room="Room 24")
    api("post", "/api/integration/donors", json=STOCK_BODY, headers=KEY)

    hospitals = api("get", "/api/integration/donors/9/hospitals", headers=KEY).get_json()
    assert hospitals["hospitals"][0]["blood_bank_room"] == "Room 24"
    assert hospitals["hospitals"][0]["blood_bank_floor"] == "Second floor"

    created = api(
        "post",
        "/api/integration/donors/9/visits",
        json={"hospital_id": str(row.hospital_id)},
        headers=KEY,
    )
    assert created.status_code == 201
    visit = created.get_json()["visit"]
    assert visit["hospital"]["blood_bank_room"] == "Room 24"
    assert visit["hospital"]["blood_bank_floor"] == "Second floor"
