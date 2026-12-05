import hashlib
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError
from django.test import SimpleTestCase, TestCase, override_settings

from apps.core.delivery_assets import IMAGE_FILE, IMAGE_KEY, install_image, rebind_image_urls
from apps.core.storage import delete_image, delete_image_by_url


@override_settings(S3_BUCKET="imagenes", S3_PUBLIC_ENDPOINT="https://images.example.org")
class DeliveryImageTests(SimpleTestCase):
    def test_installs_packaged_png_once(self):
        client = MagicMock()
        client.head_object.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")
        with patch("apps.core.delivery_assets.get_s3_client", return_value=client):
            self.assertTrue(install_image())
            data = IMAGE_FILE.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG"))
            self.assertEqual(client.put_object.call_args.kwargs["Body"], data)
            client.head_object.side_effect = None
            client.head_object.return_value = {"Metadata": {"sha256": hashlib.sha256(data).hexdigest()}}
            self.assertFalse(install_image())
        client.put_object.assert_called_once()

    def test_replacing_one_reference_never_deletes_shared_placeholder(self):
        with patch("apps.core.storage.get_s3_client") as client:
            self.assertFalse(delete_image(IMAGE_KEY))
            self.assertFalse(delete_image_by_url("https://images.example.org/imagenes/" + IMAGE_KEY))
            client.assert_not_called()
            self.assertTrue(delete_image("platforms/personal.png"))
            client.return_value.delete_object.assert_called_once()


@override_settings(S3_BUCKET="cloud-images", S3_PUBLIC_ENDPOINT="https://cloud.example.org")
class DeliveryImageRestoreTests(TestCase):
    def test_restore_rebinds_placeholder_without_changing_real_images_or_publication(self):
        from apps.platforms.models import Platform
        platform = Platform.objects.get(name="doaj")
        Platform.objects.filter(pk=platform.pk).update(
            url_image="http://old-host/imagenes/" + IMAGE_KEY,
            url_image_thumbnail="https://custom.example.org/logo.webp", status="borrador")
        rebind_image_urls()
        platform.refresh_from_db()
        self.assertEqual(platform.url_image, "https://cloud.example.org/cloud-images/" + IMAGE_KEY)
        self.assertEqual(platform.url_image_thumbnail, "https://custom.example.org/logo.webp")
        self.assertEqual(platform.status, "borrador")
        self.assertEqual(rebind_image_urls(), 0)
