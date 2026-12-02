import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    """US-24: learners report form problems through the change-request workflow."""

    dependencies = [
        ('instructors', '0001_instructor_profile_and_change_requests'),
    ]

    operations = [
        migrations.RenameField(
            model_name='formchangerequest',
            old_name='instructor',
            new_name='reported_by',
        ),
        migrations.AddField(
            model_name='formchangerequest',
            name='reporter_role',
            field=models.CharField(choices=[('INSTRUCTOR', 'Instructor'), ('LEARNER', 'Learner')], default='INSTRUCTOR', max_length=16),
        ),
        migrations.AddField(
            model_name='formchangerequest',
            name='updated_at',
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name='formchangerequest',
            name='status',
            field=models.CharField(choices=[('OPEN', 'Open'), ('INVESTIGATING', 'Investigating'), ('RESOLVED', 'Resolved'), ('DECLINED', 'Declined')], default='OPEN', max_length=16),
        ),
    ]
