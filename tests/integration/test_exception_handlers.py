from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_nexus.core.exception_handlers import (
    register_exception_handlers,
)
from ai_nexus.core.exceptions import (
    ConflictException,
    NotFoundException,
)

app = FastAPI(debug=False)

register_exception_handlers(app)


@app.get("/not-found")
async def not_found():
    raise NotFoundException("User not found")


@app.get("/conflict")
async def conflict():
    raise ConflictException("Email already exists")


@app.get("/unexpected")
async def unexpected():
    raise ValueError("Internal database error")


client = TestClient(
    app,
    raise_server_exceptions=False,
)


def test_not_found_exception():
    response = client.get("/not-found")

    assert response.status_code == 404

    assert response.json() == {
        "success": False,
        "error": {
            "code": "RESOURCE_NOT_FOUND",
            "message": "User not found",
        },
    }


def test_conflict_exception():
    response = client.get("/conflict")

    assert response.status_code == 409

    assert response.json() == {
        "success": False,
        "error": {
            "code": "RESOURCE_CONFLICT",
            "message": "Email already exists",
        },
    }


def test_unexpected_exception():
    response = client.get("/unexpected")

    assert response.status_code == 500

    assert response.json() == {
        "success": False,
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        },
    }


@app.get("/items/{item_id}")
async def get_item(item_id: int):
    return {"item_id": item_id}


def test_validation_error_format():
    response = client.get("/items/not-a-number")

    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"][0]["loc"] == ["path", "item_id"]
    assert "input" not in body["error"]["details"][0]


def test_unknown_route_uses_error_format():
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"
