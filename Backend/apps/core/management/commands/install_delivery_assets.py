from django.core.management.base import BaseCommand

from apps.core.delivery_assets import install_image, rebind_image_urls


class Command(BaseCommand):
    help = "Instalar la imagen temporal compartida y adaptar su URL al servidor actual."

    def handle(self, *args, **options):
        uploaded = install_image()
        changed = rebind_image_urls()
        self.stdout.write(f"Imagen de entrega disponible; subida={uploaded}; URLs adaptadas={changed}.")
