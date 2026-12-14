from decimal import Decimal
from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('staff', 'Staff'),
        ('accountant', 'Accountant'),
        ('farmer', 'Farmer'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='staff')
    phone = models.CharField(max_length=15, blank=True)
    address = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"

class MilkRate(models.Model):
    fat = models.DecimalField(max_digits=4, decimal_places=1)
    snf = models.DecimalField(max_digits=4, decimal_places=1)
    rate_per_liter = models.DecimalField(max_digits=8, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Fat:{self.fat} SNF:{self.snf} = ₹{self.rate_per_liter}"

    @classmethod
    def get_applicable_rate(cls, fat, snf, on_date):
        """Return (rate_per_liter, source) for given fat, snf, and collection date.

        Checks active MilkRate rows matching Fat, SNF, and effective date range first;
        falls back to the project's existing base/bonus formula if no rate row matches.
        """
        fat_dec = Decimal(str(fat)).quantize(Decimal('0.1'))
        snf_dec = Decimal(str(snf)).quantize(Decimal('0.1'))

        rate_obj = (
            cls.objects.filter(
                is_active=True,
                fat=fat_dec,
                snf=snf_dec,
                effective_from__lte=on_date,
            )
            .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=on_date))
            .order_by('-effective_from', '-created_at')
            .first()
        )
        if rate_obj:
            return rate_obj.rate_per_liter, 'rate_table'

        base_rate = Decimal('25.00')
        fat_bonus = (Decimal(str(fat)) - Decimal('3.5')) * Decimal('2.0')
        snf_bonus = (Decimal(str(snf)) - Decimal('8.5')) * Decimal('1.5')
        calculated = base_rate + fat_bonus + snf_bonus
        if calculated < Decimal('15.00'):
            calculated = Decimal('15.00')
        return calculated.quantize(Decimal('0.01')), 'formula'

    class Meta:
        ordering = ['-effective_from']
