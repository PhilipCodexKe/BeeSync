from django.contrib import admin
from apps.network.models import BandwidthProfile, IpPool, PcqPool, Router, RouterBackup

admin.site.register(Router)
admin.site.register(IpPool)
admin.site.register(BandwidthProfile)
admin.site.register(PcqPool)
admin.site.register(RouterBackup)
