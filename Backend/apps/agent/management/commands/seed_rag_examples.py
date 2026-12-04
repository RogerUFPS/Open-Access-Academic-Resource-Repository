from django.core.management.base import BaseCommand

from apps.agent.rag_seeds import seed_examples


class Command(BaseCommand):
    help = "Crear borradores iniciales del RAG sin sobrescribir ni aprobar ejemplos existentes."

    def add_arguments(self, parser):
        parser.add_argument("--database", default="default")

    def handle(self, *args, **options):
        result = seed_examples(using=options["database"])
        self.stdout.write(f"RAG: {result['created']} borradores creados; {result['skipped']} existentes conservados.")
