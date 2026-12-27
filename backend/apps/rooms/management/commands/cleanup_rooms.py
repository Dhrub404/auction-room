"""Delete rooms inactive for more than 24 hours."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.rooms.models import Room


class Command(BaseCommand):
    help = "Delete auction rooms that have been inactive for more than 24 hours."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=24)

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(hours=options["hours"])
        deleted_count, _ = Room.objects.filter(last_activity_at__lt=cutoff).delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {deleted_count} expired room objects."))
