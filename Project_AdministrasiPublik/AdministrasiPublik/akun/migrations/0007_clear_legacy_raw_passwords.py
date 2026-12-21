from django.db import migrations


def clear_plaintext_passwords(apps, schema_editor):
    UserProfile = apps.get_model("akun", "UserProfile")
    UserProfile.objects.exclude(raw_password="").update(raw_password="")
    UserProfile.objects.filter(raw_password__isnull=False).update(raw_password="")


class Migration(migrations.Migration):

    dependencies = [
        ("akun", "0006_alter_userprofile_raw_password_securityevent_and_more"),
    ]

    operations = [
        migrations.RunPython(clear_plaintext_passwords, migrations.RunPython.noop),
    ]
