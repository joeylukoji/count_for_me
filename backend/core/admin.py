from django.contrib import admin
from . import models as m
for x in [m.Farm, m.Cow, m.Mission, m.Media, m.Observation, m.Alert]:
    admin.site.register(x)
