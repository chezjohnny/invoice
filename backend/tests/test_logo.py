import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.conftest import MakeInvoice

LOGO = "/tenant/profile/logo"


def _image(size: tuple[int, int], fmt: str = "PNG", mode: str = "RGBA") -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, (120, 20, 40, 128)[: len(mode)]).save(buffer, format=fmt)
    return buffer.getvalue()


def _upload(client: TestClient, headers: dict[str, str], data: bytes, content_type: str):
    return client.put(LOGO, content=data, headers={**headers, "Content-Type": content_type})


def _stored(client: TestClient, headers: dict[str, str]) -> Image.Image:
    resp = client.get(LOGO, headers=headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    return Image.open(io.BytesIO(resp.content))


def test_a_png_logo_is_kept_with_its_transparency(client: TestClient, auth_headers: dict[str, str]):
    assert client.get(LOGO, headers=auth_headers).status_code == 404
    resp = _upload(client, auth_headers, _image((300, 120)), "image/png")
    assert resp.status_code == 200, resp.text
    assert resp.json()["has_logo"] is True
    assert client.get("/tenant/profile", headers=auth_headers).json()["has_logo"] is True

    logo = _stored(client, auth_headers)
    assert (logo.format, logo.mode, logo.size) == ("PNG", "RGBA", (300, 120))


def test_a_large_photo_is_stored_as_a_smaller_png(client: TestClient, auth_headers: dict[str, str]):
    resp = _upload(client, auth_headers, _image((2000, 1000), "JPEG", "RGB"), "image/jpeg")
    assert resp.status_code == 200, resp.text

    logo = _stored(client, auth_headers)
    assert (logo.format, logo.mode, logo.size) == ("PNG", "RGB", (800, 400))


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        (b"not an image", "image/png"),
        (_image((10, 10), "GIF", "P"), "image/gif"),
        (_image((10, 10), "TIFF", "I"), "image/tiff"),
        (b"\x89PNG" + b"\0" * (2 * 1024 * 1024), "image/png"),
    ],
    ids=["unreadable", "GIF", "TIFF", "over 2 MB"],
)
def test_a_logo_that_is_no_usable_image_is_refused(
    client: TestClient, auth_headers: dict[str, str], data: bytes, content_type: str
):
    assert _upload(client, auth_headers, data, content_type).status_code == 422
    assert client.get(LOGO, headers=auth_headers).status_code == 404


def test_the_logo_is_removed_and_kept_apart_from_the_profile(
    client: TestClient,
    auth_headers: dict[str, str],
    other_headers: dict[str, str],
    complete_profile: None,
):
    _upload(client, auth_headers, _image((30, 30)), "image/png")
    # Another tenant sees none.
    assert client.get(LOGO, headers=other_headers).status_code == 404
    # Saving the profile, which carries no logo, leaves it in place.
    profile = client.get("/tenant/profile", headers=auth_headers).json()
    read_only = ("id", "tenant_id", "is_complete", "has_logo")
    body = {k: v for k, v in profile.items() if k not in read_only}
    assert client.put("/tenant/profile", json=body, headers=auth_headers).json()["has_logo"]

    resp = client.delete(LOGO, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["has_logo"] is False
    assert client.get(LOGO, headers=auth_headers).status_code == 404


@pytest.mark.usefixtures("complete_profile")
def test_the_pdf_prints_the_logo(
    client: TestClient, auth_headers: dict[str, str], make_invoice: MakeInvoice
):
    invoice = make_invoice("issue")
    url = f"/invoices/{invoice['id']}/pdf"

    def images() -> int:
        pdf: bytes = client.get(url, headers=auth_headers).content
        return pdf.count(b"/Subtype /Image")

    without = images()  # the QR code
    _upload(client, auth_headers, _image((300, 120)), "image/png")
    assert images() > without  # with its alpha mask, a second image
