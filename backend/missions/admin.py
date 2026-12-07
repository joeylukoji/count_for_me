from django.contrib import admin

from .models import Alert, Media, Mission, Observation

for model in (Mission, Media, Observation, Alert):
    admin.site.register(model)
