"""
python manage.py db_summary

Prints every table of the database with its columns and number of rows.
Handy for the evaluation: it shows the same information you will see in DB Browser for SQLite.
"""
from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import connection

SHOW = {"core", "auth"}           # our own tables + users/groups


class Command(BaseCommand):
    help = "List the tables, their columns and the number of records."

    def handle(self, *args, **options):
        self.stdout.write(f"Database file: {connection.settings_dict['NAME']}\n")
        total = 0
        for model in apps.get_models():
            if model._meta.app_label not in SHOW:
                continue
            count = model.objects.count()
            total += count
            columns = ", ".join(field.column for field in model._meta.concrete_fields)
            self.stdout.write(self.style.SUCCESS(f"{model._meta.db_table}  ({count} rows)"))
            self.stdout.write(f"    columns: {columns}")
        self.stdout.write(f"\nTotal rows in these tables: {total}")
