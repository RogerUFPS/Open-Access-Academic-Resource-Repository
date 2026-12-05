"""Imagen compartida de entrega; su sustitución individual no borra el original."""
import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from botocore.exceptions import ClientError
from django.conf import settings

from .storage import build_public_url, get_s3_client


IMAGE_KEY = "delivery/v1/temp.png"
IMAGE_FILE = Path(__file__).with_suffix("") / "temp.png"


def install_image():
    data = IMAGE_FILE.read_bytes()
    checksum = hashlib.sha256(data).hexdigest()
    client = get_s3_client()
    try:
        stored = client.head_object(Bucket=settings.S3_BUCKET, Key=IMAGE_KEY)
    except ClientError as exc:
        if exc.response["Error"]["Code"] not in {"404", "NoSuchKey", "NotFound"}:
            raise
        stored = {}
    uploaded = stored.get("Metadata", {}).get("sha256") != checksum
    if uploaded:
        client.put_object(Bucket=settings.S3_BUCKET, Key=IMAGE_KEY, Body=data,
                          ContentType="image/png", Metadata={"sha256": checksum},
                          CacheControl="public, max-age=86400")
    return uploaded


def rebind_image_urls():
    """Restauraciones en otro host: cambiar solo la URL del recurso reservado."""
    from apps.journal.models import Journal
    from apps.platforms.models import Platform

    url = build_public_url(IMAGE_KEY)
    changed = 0
    for model in (Platform, Journal):
        for field in ("url_image", "url_image_thumbnail"):
            candidates = model.all_objects.filter(**{field + "__endswith": "/" + IMAGE_KEY})
            for pk, current in candidates.values_list("pk", field):
                if current != url and urlsplit(current).path.endswith("/" + IMAGE_KEY):
                    changed += model.all_objects.filter(pk=pk, **{field: current}).update(**{field: url})
    return changed
