from dataclasses import field
from email.policy import default
from tokenize import blank_re
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import uuid

# Create your models here.
class Meeting(models.Model):

    #status choicess
    STATUS_CHOICES = [
        ('uploaded', 'Uploaded'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    # Language choices (common Indian languages)
    LANGUAGE_CHOICES = [
        ('hi-IN', 'Hindi'),
        ('en-IN', 'English (Indian)'),
        ('ta-IN', 'Tamil'),
        ('te-IN', 'Telugu'),
        ('gu-IN', 'Gujarati'),
        ('kn-IN', 'Kannada'),
        ('ml-IN', 'Malayalam'),
        ('mr-IN', 'Marathi'),
        ('pa-IN', 'Punjabi'),
        ('bn-IN', 'Bengali'),
        ('or-IN', 'Odia'),
        ('unknown', 'Auto-detect'),
    ]

    #core fields
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='meetings')
    title = models.CharField(max_length=255, blank=True)
    #audio file
    audio_file = models.FileField(upload_to='/audios/')
    file_size = models.IntegerField(help_text='File size in bytes', null=True, blank=True)
    duration_seconds = models.IntegerField(help_text='Duration in seconds', null=True, blank=True)
    #meeting metadata
    language = models.CharField(max_length=10, choices=LANGUAGE_CHOICES, default='unknown')
    num_speakers = models.IntegerField(default=2, help_text='Expected numbers of speakers')
    #processing status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='uploaded')
    sarvam_job_id = models.CharField(max_length=255, blank=True, help_text='Sarvam Batch API job ID')
    #error handling
    error_message = models.TextField(blank=True)
    retry_count = models.IntegerField(default=0)
    #timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Meeting'
        verbose_name_plural = 'Meetings'
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status']),
            models.Index(fields=['sarvam_job_id']),
        ]

    def __str__(self):
        return f"{self.title or 'Untitled'} - {self.user.email} ({self.status})"

     