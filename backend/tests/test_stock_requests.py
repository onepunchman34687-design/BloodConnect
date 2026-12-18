"""Blood stock requests between hospitals, with explicit approve or reject."""


def _set_stock(hospital_row, **units):
    response = hospital_row.call("put", "/api/hospital/blood-stock", json={"stock": units})
    assert response.status_code == 200, response.get_data(as_text=True)


def _request(requester_row, supplier_row, group="O+", units=3):
    return requester_row.call(
        "post",
        "/api/hospital/blood-stock/requests",
        json={
            "supplier_hospital_id": supplier_row.hospital_id,
            "blood_group": group,
            "units": units,
        },
    )


def test_other_hospital_stock_excludes_self(app, hospital):
    supplier = hospital(email="supplier@example.com", name="Supplier Hospital")
    requester = hospital(email="requester@example.com", name="Requester Hospital")
    pending = hospital(email="pending@example.com", name="Pending Hospital", approved=False)
    _set_stock(supplier, **{"O+": 8, "A+": 2})

    response = requester.call("get", "/api/hospital/blood-stock/hospitals")
    assert response.status_code == 200, response.get_data(as_text=True)
    hospitals = response.get_json()["hospitals"]
    names = [row["name"] for row in hospitals]
    assert names == ["Supplier Hospital"]
    assert "Requester Hospital" not in names
    assert "Pending Hospital" not in names
    assert pending.hospital_id
    assert hospitals[0]["stock"]["O+"] == 8


def test_request_is_pending_until_supplier_approves_and_then_moves_units(app, hospital):
    supplier = hospital(email="supplier@example.com", name="Supplier Hospital")
    requester = hospital(email="requester@example.com", name="Requester Hospital")
    _set_stock(supplier, **{"O+": 10})
    _set_stock(requester, **{"O+": 1})

    created = _request(requester, supplier, "O+", 3)
    assert created.status_code == 201, created.get_data(as_text=True)
    visit = created.get_json()["request"]
    assert visit["status"] == "PENDING"
    request_id = visit["id"]

    # Nothing moves before the supplier approves.
    supplier_stock = supplier.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    requester_stock = requester.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    assert supplier_stock["O+"] == 10
    assert requester_stock["O+"] == 1

    supplier_requests = supplier.call("get", "/api/hospital/blood-stock/requests").get_json()
    assert [row["id"] for row in supplier_requests["incoming"]] == [request_id]
    assert supplier_requests["incoming"][0]["requester"]["name"] == "Requester Hospital"
    assert supplier_requests["outgoing"] == []

    requester_requests = requester.call("get", "/api/hospital/blood-stock/requests").get_json()
    assert requester_requests["incoming"] == []
    assert [row["id"] for row in requester_requests["outgoing"]] == [request_id]

    approved = supplier.call(
        "post", f"/api/hospital/blood-stock/requests/{request_id}/approve"
    )
    assert approved.status_code == 200, approved.get_data(as_text=True)
    assert approved.get_json()["request"]["status"] == "APPROVED"
    assert approved.get_json()["request"]["responded_at"]

    supplier_stock = supplier.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    requester_stock = requester.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    assert supplier_stock["O+"] == 7
    assert requester_stock["O+"] == 4

    again = supplier.call("post", f"/api/hospital/blood-stock/requests/{request_id}/approve")
    assert again.status_code == 409
    assert again.get_json()["code"] == "request_closed"


def test_supplier_reject_leaves_stock_unchanged(app, hospital):
    supplier = hospital(email="supplier@example.com", name="Supplier Hospital")
    requester = hospital(email="requester@example.com", name="Requester Hospital")
    _set_stock(supplier, **{"A+": 5})
    request_id = _request(requester, supplier, "A+", 2).get_json()["request"]["id"]

    rejected = supplier.call("post", f"/api/hospital/blood-stock/requests/{request_id}/reject")
    assert rejected.status_code == 200, rejected.get_data(as_text=True)
    assert rejected.get_json()["request"]["status"] == "REJECTED"

    supplier_stock = supplier.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    requester_stock = requester.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    assert supplier_stock["A+"] == 5
    assert requester_stock["A+"] == 0

    closed = supplier.call("post", f"/api/hospital/blood-stock/requests/{request_id}/reject")
    assert closed.status_code == 409
    assert closed.get_json()["code"] == "request_closed"


def test_requester_can_cancel_only_its_own_pending_request(app, hospital):
    supplier = hospital(email="supplier@example.com", name="Supplier Hospital")
    requester = hospital(email="requester@example.com", name="Requester Hospital")
    other = hospital(email="other@example.com", name="Other Hospital")
    _set_stock(supplier, **{"O+": 6})
    request_id = _request(requester, supplier, "O+", 2).get_json()["request"]["id"]

    wrong = other.call("post", f"/api/hospital/blood-stock/requests/{request_id}/cancel")
    assert wrong.status_code == 404

    supplier_try = supplier.call(
        "post", f"/api/hospital/blood-stock/requests/{request_id}/cancel"
    )
    assert supplier_try.status_code == 404

    cancelled = requester.call(
        "post", f"/api/hospital/blood-stock/requests/{request_id}/cancel"
    )
    assert cancelled.status_code == 200, cancelled.get_data(as_text=True)
    assert cancelled.get_json()["request"]["status"] == "CANCELLED"

    supplier_stock = supplier.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    requester_stock = requester.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    assert supplier_stock["O+"] == 6
    assert requester_stock["O+"] == 0

    approve = supplier.call(
        "post", f"/api/hospital/blood-stock/requests/{request_id}/approve"
    )
    assert approve.status_code == 409
    assert approve.get_json()["code"] == "request_closed"

    again = requester.call(
        "post", f"/api/hospital/blood-stock/requests/{request_id}/cancel"
    )
    assert again.status_code == 409


def test_request_validation_and_authorization(app, hospital):
    supplier = hospital(email="supplier@example.com", name="Supplier Hospital")
    requester = hospital(email="requester@example.com", name="Requester Hospital")
    other = hospital(email="other@example.com", name="Other Hospital")
    pending = hospital(email="pending@example.com", name="Pending Hospital", approved=False)
    _set_stock(supplier, **{"B+": 2})

    too_many = _request(requester, supplier, "B+", 3)
    assert too_many.status_code == 400
    assert too_many.get_json()["code"] == "insufficient_stock"

    bad_group = _request(requester, supplier, "ZZ", 1)
    assert bad_group.status_code == 400

    bad_units = _request(requester, supplier, "B+", 0)
    assert bad_units.status_code == 400

    self_request = _request(supplier, supplier, "B+", 1)
    assert self_request.status_code == 400
    assert self_request.get_json()["code"] == "self_request"

    not_approved = _request(pending, supplier, "B+", 1)
    assert not_approved.status_code == 403
    assert not_approved.get_json()["code"] == "hospital_not_approved"

    request_id = _request(requester, supplier, "B+", 2).get_json()["request"]["id"]
    wrong_hospital = other.call(
        "post", f"/api/hospital/blood-stock/requests/{request_id}/approve"
    )
    assert wrong_hospital.status_code == 404

    # Stock dropped after the request. Approval must not create negative stock.
    _set_stock(supplier, **{"B+": 1})
    broke = supplier.call("post", f"/api/hospital/blood-stock/requests/{request_id}/approve")
    assert broke.status_code == 409
    assert broke.get_json()["code"] == "insufficient_stock"
    supplier_stock = supplier.call("get", "/api/hospital/blood-stock").get_json()["stock"]
    assert supplier_stock["B+"] == 1
