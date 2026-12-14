from django.db import models
from django.contrib.auth.models import User
from farmers.models import Farmer
from core.models import MilkRate
from decimal import Decimal


class MilkCollection(models.Model):
    SHIFT_CHOICES = [('morning', 'Morning'), ('evening', 'Evening')]
    farmer = models.ForeignKey(Farmer, on_delete=models.CASCADE, related_name='collections')
    date = models.DateField()
    shift = models.CharField(max_length=10, choices=SHIFT_CHOICES)
    quantity = models.DecimalField(max_digits=8, decimal_places=2)
    fat = models.DecimalField(max_digits=4, decimal_places=1)
    snf = models.DecimalField(max_digits=4, decimal_places=1)
    rate = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    recorded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_collections',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        recalculate_rate = self.pk is None or not self.rate or Decimal(str(self.rate)) <= 0
        if not recalculate_rate and self.pk is not None:
            orig = MilkCollection.objects.filter(pk=self.pk).values('fat', 'snf', 'date').first()
            if orig and (
                Decimal(str(orig['fat'])) != Decimal(str(self.fat))
                or Decimal(str(orig['snf'])) != Decimal(str(self.snf))
                or str(orig['date']) != str(self.date)
            ):
                recalculate_rate = True

        if recalculate_rate:
            self.rate, _ = MilkRate.get_applicable_rate(self.fat, self.snf, self.date)

        self.total_amount = (Decimal(str(self.quantity)) * Decimal(str(self.rate))).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.farmer.name} - {self.date} - {self.shift}"

    class Meta:
        ordering = ['-date', '-shift']
        unique_together = ['farmer', 'date', 'shift']

class Inventory(models.Model):
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    unit = models.CharField(max_length=20)
    current_stock = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    min_stock = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    price_per_unit = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    @property
    def is_low_stock(self):
        return self.current_stock <= self.min_stock

class InventoryTransaction(models.Model):
    TYPE_CHOICES = [('in', 'Stock In'), ('out', 'Stock Out')]
    item = models.ForeignKey(Inventory, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=5, choices=TYPE_CHOICES)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.transaction_type == 'in':
            self.item.current_stock += self.quantity
        else:
            self.item.current_stock -= self.quantity
        self.item.save()
