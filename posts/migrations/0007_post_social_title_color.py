from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("posts", "0006_remove_comment_fields")]
    operations = [
        migrations.AddField(
            model_name="post",
            name="social_title_color",
            field=models.CharField("Превью ссылки", max_length=7, null=True, blank=True),
        ),
    ]
