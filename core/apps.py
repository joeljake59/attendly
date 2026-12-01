from django.apps import AppConfig
from django.db.models.signals import post_migrate


def create_roles(sender, **kwargs):
    # Runs automatically after "migrate": makes sure the Admin group exists.
    from django.contrib.auth.models import Group
    for name in ("Admin",):
        Group.objects.get_or_create(name=name)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        post_migrate.connect(create_roles, sender=self)
