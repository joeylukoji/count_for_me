from django.contrib import admin

from .models import Cow, Farm

admin.site.register(Farm)
admin.site.register(Cow)
