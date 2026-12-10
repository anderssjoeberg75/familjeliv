"""Bug: the dashboard fires several requests at once. FastAPI runs sync endpoints in a thread pool,
and one shared sqlite3 connection used from several threads failed with
'InterfaceError: bad parameter or other API misuse'."""
from concurrent.futures import ThreadPoolExecutor


def test_parallel_requests_do_not_break_the_database(client, user):
    for i in range(5):
        client.post("/api/events", json={"title": f"E{i}", "date": "2026-12-10"})
        client.post("/api/shopping", json={"name": f"vara {i}"})
    paths = ["/api/events?start=2026-12-01&end=2026-12-31", "/api/shopping",
             "/api/meals?week=2026-W50", "/api/notes?kind=message", "/api/users"] * 30

    def get(path):
        return client.get(path).status_code

    with ThreadPoolExecutor(max_workers=12) as pool:
        codes = list(pool.map(get, paths))
    assert codes == [200] * len(paths)
