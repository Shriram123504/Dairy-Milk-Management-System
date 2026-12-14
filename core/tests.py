from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import MilkRate, UserProfile
from farmers.models import Farmer
from milk_collection.models import MilkCollection
from payments.models import Payment


class DairySystemRBACAndFeatureTests(TestCase):
    def setUp(self):
        self.password = 'TestPass123!'
        self.admin_user = User.objects.create_user(username='admin1', password=self.password, is_superuser=True, is_staff=True)
        UserProfile.objects.create(user=self.admin_user, role='admin')

        self.staff_user = User.objects.create_user(username='staff1', password=self.password)
        UserProfile.objects.create(user=self.staff_user, role='staff')

        self.accountant_user = User.objects.create_user(username='acc1', password=self.password)
        UserProfile.objects.create(user=self.accountant_user, role='accountant')

        self.farmer1_user = User.objects.create_user(username='farmer1', password=self.password)
        UserProfile.objects.create(user=self.farmer1_user, role='farmer')

        self.farmer2_user = User.objects.create_user(username='farmer2', password=self.password)
        UserProfile.objects.create(user=self.farmer2_user, role='farmer')

        self.farmer1 = Farmer.objects.create(
            user=self.farmer1_user,
            farmer_id='F101',
            name='Ramesh',
            address='Village A',
            phone='9999999901',
            joining_date=date(2025, 1, 1),
        )
        self.farmer2 = Farmer.objects.create(
            user=self.farmer2_user,
            farmer_id='F102',
            name='Suresh',
            address='Village B',
            phone='9999999902',
            joining_date=date(2025, 1, 1),
        )

        self.collection1 = MilkCollection.objects.create(
            farmer=self.farmer1,
            date=date.today(),
            shift='morning',
            quantity=Decimal('10.00'),
            fat=Decimal('4.5'),
            snf=Decimal('8.5'),
            recorded_by=self.staff_user,
        )
        self.collection2 = MilkCollection.objects.create(
            farmer=self.farmer2,
            date=date.today(),
            shift='morning',
            quantity=Decimal('8.00'),
            fat=Decimal('4.0'),
            snf=Decimal('8.5'),
            recorded_by=self.staff_user,
        )

        self.payment1 = Payment.objects.create(
            farmer=self.farmer1,
            from_date=date.today() - timedelta(days=1),
            to_date=date.today(),
            total_quantity=Decimal('10.00'),
            total_amount=self.collection1.total_amount,
        )
        self.payment2 = Payment.objects.create(
            farmer=self.farmer2,
            from_date=date.today() - timedelta(days=1),
            to_date=date.today(),
            total_quantity=Decimal('8.00'),
            total_amount=self.collection2.total_amount,
        )

    def test_role_dashboards_render(self):
        for user, expected_text in [
            (self.admin_user, 'Active Staff'),
            (self.staff_user, "Today's Morning"),
            (self.accountant_user, 'Total Payment Bills'),
            (self.farmer1_user, 'My Farmer Profile'),
        ]:
            self.client.login(username=user.username, password=self.password)
            res = self.client.get(reverse('dashboard'))
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, expected_text)
            self.client.logout()

    def test_staff_restrictions(self):
        self.client.login(username='staff1', password=self.password)
        self.assertEqual(self.client.get(reverse('farmer_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('collection_add')).status_code, 200)
        self.assertEqual(self.client.get(reverse('user_management')).status_code, 403)
        self.assertEqual(self.client.get(reverse('milk_rates')).status_code, 403)
        self.assertEqual(self.client.get(reverse('payment_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('payment_report')).status_code, 403)
        self.assertEqual(self.client.get(reverse('pending_payment_report')).status_code, 403)
        self.assertEqual(self.client.get(reverse('farmer_delete', args=[self.farmer1.pk])).status_code, 403)

    def test_accountant_restrictions(self):
        self.client.login(username='acc1', password=self.password)
        self.assertEqual(self.client.get(reverse('payment_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('payment_report')).status_code, 200)
        self.assertEqual(self.client.get(reverse('pending_payment_report')).status_code, 200)
        self.assertEqual(self.client.get(reverse('user_management')).status_code, 403)
        self.assertEqual(self.client.get(reverse('milk_rates')).status_code, 403)
        self.assertEqual(self.client.get(reverse('farmer_add')).status_code, 403)
        self.assertEqual(self.client.get(reverse('collection_add')).status_code, 403)

    def test_farmer_isolation(self):
        self.client.login(username='farmer1', password=self.password)
        self.assertEqual(self.client.get(reverse('my_collections')).status_code, 200)
        self.assertEqual(self.client.get(reverse('my_payments')).status_code, 200)
        self.assertEqual(self.client.get(reverse('farmer_detail', args=[self.farmer1.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('payment_detail', args=[self.payment1.pk])).status_code, 200)

        # Cannot view other farmers' records or staff/admin pages
        self.assertEqual(self.client.get(reverse('farmer_detail', args=[self.farmer2.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('payment_detail', args=[self.payment2.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('farmer_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('collection_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('collection_add')).status_code, 403)
        self.assertEqual(self.client.get(reverse('payment_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('daily_report')).status_code, 403)

    def test_milk_rate_lookup_and_historical_preservation(self):
        today = date.today()
        MilkRate.objects.create(
            fat=Decimal('4.5'),
            snf=Decimal('8.5'),
            rate_per_liter=Decimal('42.00'),
            effective_from=today - timedelta(days=5),
            effective_to=today + timedelta(days=5),
            is_active=True,
        )
        coll = MilkCollection.objects.create(
            farmer=self.farmer1,
            date=today,
            shift='evening',
            quantity=Decimal('5.00'),
            fat=Decimal('4.5'),
            snf=Decimal('8.5'),
        )
        self.assertEqual(coll.rate, Decimal('42.00'))
        self.assertEqual(coll.total_amount, Decimal('210.00'))

        # Deactivate rate and re-save existing collection; historical rate must remain 42.00
        MilkRate.objects.update(is_active=False)
        coll.quantity = Decimal('6.00')
        coll.save()
        coll.refresh_from_db()
        self.assertEqual(coll.rate, Decimal('42.00'))
        self.assertEqual(coll.total_amount, Decimal('252.00'))

    def test_all_reports_accessible_to_admin(self):
        self.client.login(username='admin1', password=self.password)
        for name in [
            'daily_report',
            'weekly_report',
            'monthly_report',
            'farmer_report',
            'shift_report',
            'fat_report',
            'payment_report',
            'pending_payment_report',
        ]:
            res = self.client.get(reverse(name))
            self.assertEqual(res.status_code, 200, f'Report {name} failed')
