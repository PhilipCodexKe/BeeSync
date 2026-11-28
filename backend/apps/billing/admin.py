from django.contrib import admin
from apps.billing.models import (
    BlockedEntity,
    Customer,
    FupProfile,
    ServicePlan,
    Subscription,
    WalletLedgerEntry,
)

admin.site.register(ServicePlan)
admin.site.register(FupProfile)
admin.site.register(Customer)
admin.site.register(BlockedEntity)
admin.site.register(Subscription)
admin.site.register(WalletLedgerEntry)
