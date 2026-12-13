from app import create_app

def test_pages():
    client = create_app("sqlite://").test_client()
    for url in ("/health", "/papers", "/authors", "/reviews"):
        assert client.get(url).status_code == 200

def test_csrf():
    client = create_app("sqlite://").test_client()
    assert client.post("/authors/new", data={"name": "Ali"}).status_code == 400
