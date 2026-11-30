from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help = "Create the initial application roles. Access checks are enforced by RolePermission."
    def handle(self, *args, **options):
        for name in ("Admin", "Manager", "Staff"):
            Group.objects.get_or_create(name=name)
        self.stdout.write(self.style.SUCCESS("Application roles are ready"))

