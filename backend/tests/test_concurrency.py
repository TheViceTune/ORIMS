from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from tests.test_api import client, login, pick

def test_simultaneous_returns():
    h = login("admin", "admin123")
    pid, cust = pick()
    o = client.post("/orders", headers=h, json={
        "customer_id": cust, "items": [{"product_id": pid, "quantity": 1}]}).json()
    oid = o["order_id"]
    client.post(f"/orders/{oid}/payments", headers=h,
                json={"payment_method": "card", "payment_value": o["total"]})
    client.post(f"/orders/{oid}/shipments", headers=h, json={})
    client.post(f"/shipments/{oid}/deliver", headers=h)

    start = Barrier(2)
    def send(_):
        start.wait()
        return client.post(f"/orders/{oid}/returns", headers=h, json={
            "product_id": pid, "quantity": 1, "reason": "test"}).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(send, range(2)))
    assert codes == [201, 409]