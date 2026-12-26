import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-only-secret",
            "UPLOAD_DIR": tmp_path / "uploads",
            "OUTPUT_DIR": tmp_path / "outputs",
            "THUMBNAIL_DIR": tmp_path / "thumbnails",
            "MAX_UPLOAD_BYTES": 32,
            "MAX_CONTENT_LENGTH": 1024 * 1024,
            "PROBE_TIMEOUT_SECONDS": 1,
            "PROCESSING_TIMEOUT_SECONDS": 1,
        }
    )
    return app


@pytest.fixture
def client(app):
    return app.test_client()
