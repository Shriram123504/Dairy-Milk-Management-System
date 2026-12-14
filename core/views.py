from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import F, Sum
from django.shortcuts import get_object_or_404, redirect, render

from farmers.models import Farmer
from milk_collection.models import Inventory, MilkCollection
from payments.models import Customer, Payment

from .models import MilkRate, UserProfile
from .permissions import get_linked_farmer, get_user_role, role_required


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user:
            if not user.is_active:
                messages.error(request, 'Your account is inactive. Please contact the administrator.')
            else:
                login(request, user)
                return redirect('dashboard')
        else:
            messages.error(request, 'Invalid credentials. Please try again.')
    return render(request, 'core/login.html')


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard(request):
    role = get_user_role(request.user)
    today = date.today()

    if role == 'farmer':
        farmer = get_linked_farmer(request.user)
        if not farmer:
            return render(request, 'core/dashboard_farmer.html', {'farmer': None, 'today': today})

        today_qs = MilkCollection.objects.filter(farmer=farmer, date=today)
        today_morning = today_qs.filter(shift='morning').aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
        today_evening = today_qs.filter(shift='evening').aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
        today_milk = today_morning + today_evening

        all_collections = MilkCollection.objects.filter(farmer=farmer)
        total_supplied = all_collections.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
        total_earnings = all_collections.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')

        farmer_payments = Payment.objects.filter(farmer=farmer)
        paid_amount = farmer_payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
        pending_balance = max(Decimal('0'), total_earnings - paid_amount)

        recent_collections = all_collections.order_by('-date', '-created_at')[:10]

        return render(
            request,
            'core/dashboard_farmer.html',
            {
                'farmer': farmer,
                'today': today,
                'today_milk': today_milk,
                'today_morning': today_morning,
                'today_evening': today_evening,
                'total_supplied': total_supplied,
                'total_earnings': total_earnings,
                'paid_amount': paid_amount,
                'pending_balance': pending_balance,
                'recent_collections': recent_collections,
            },
        )

    if role == 'staff':
        total_farmers = Farmer.objects.filter(is_active=True).count()
        today_qs = MilkCollection.objects.filter(date=today)
        morning_qs = today_qs.filter(shift='morning')
        evening_qs = today_qs.filter(shift='evening')
        morning_milk = morning_qs.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
        morning_amount = morning_qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
        evening_milk = evening_qs.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
        evening_amount = evening_qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
        today_milk = morning_milk + evening_milk
        today_amount = morning_amount + evening_amount
        recent_collections = MilkCollection.objects.select_related('farmer').order_by('-date', '-created_at')[:10]

        return render(
            request,
            'core/dashboard_staff.html',
            {
                'today': today,
                'total_farmers': total_farmers,
                'morning_milk': morning_milk,
                'morning_amount': morning_amount,
                'evening_milk': evening_milk,
                'evening_amount': evening_amount,
                'today_milk': today_milk,
                'today_amount': today_amount,
                'recent_collections': recent_collections,
            },
        )

    if role == 'accountant':
        this_month_start = today.replace(day=1)
        all_payments = Payment.objects.select_related('farmer').all()
        total_payments_count = all_payments.count()
        total_payable = all_payments.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
        paid_amount = all_payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
        pending_amount = max(Decimal('0'), total_payable - paid_amount)

        partial_qs = all_payments.filter(status='partial')
        partial_count = partial_qs.count()
        partial_total = partial_qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
        partial_paid = partial_qs.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
        partial_due = max(Decimal('0'), partial_total - partial_paid)

        today_paid = (
            all_payments.filter(payment_date=today).aggregate(Sum('paid_amount'))['paid_amount__sum']
            or Decimal('0')
        )
        month_paid = (
            all_payments.filter(payment_date__gte=this_month_start).aggregate(Sum('paid_amount'))['paid_amount__sum']
            or Decimal('0')
        )
        month_billed = (
            all_payments.filter(created_at__date__gte=this_month_start).aggregate(Sum('total_amount'))['total_amount__sum']
            or Decimal('0')
        )
        recent_payments = all_payments.order_by('-created_at')[:10]

        return render(
            request,
            'core/dashboard_accountant.html',
            {
                'today': today,
                'total_payments_count': total_payments_count,
                'total_payable': total_payable,
                'paid_amount': paid_amount,
                'pending_amount': pending_amount,
                'partial_count': partial_count,
                'partial_due': partial_due,
                'today_paid': today_paid,
                'month_paid': month_paid,
                'month_billed': month_billed,
                'recent_payments': recent_payments,
            },
        )

    # Admin dashboard
    this_month_start = today.replace(day=1)

    total_farmers = Farmer.objects.filter(is_active=True).count()
    total_staff = UserProfile.objects.filter(role='staff', user__is_active=True).count()
    total_accountants = UserProfile.objects.filter(role='accountant', user__is_active=True).count()

    today_collections = MilkCollection.objects.filter(date=today)
    today_milk = today_collections.aggregate(Sum('quantity'))['quantity__sum'] or 0
    today_amount = today_collections.aggregate(Sum('total_amount'))['total_amount__sum'] or 0

    month_collections = MilkCollection.objects.filter(date__gte=this_month_start)
    month_milk = month_collections.aggregate(Sum('quantity'))['quantity__sum'] or 0
    month_amount = month_collections.aggregate(Sum('total_amount'))['total_amount__sum'] or 0

    pending_payments = Payment.objects.filter(status__in=['pending', 'partial'])
    pending_total = pending_payments.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    pending_paid = pending_payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
    pending_amount = max(Decimal('0'), pending_total - pending_paid)

    total_customers = Customer.objects.filter(is_active=True).count()
    low_stock_items = Inventory.objects.filter(current_stock__lte=F('min_stock')).count()

    chart_labels = []
    chart_data = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        qty = MilkCollection.objects.filter(date=d).aggregate(Sum('quantity'))['quantity__sum'] or 0
        chart_labels.append(d.strftime('%d %b'))
        chart_data.append(float(qty))

    recent_collections = MilkCollection.objects.select_related('farmer').order_by('-date', '-created_at')[:10]

    context = {
        'total_farmers': total_farmers,
        'total_staff': total_staff,
        'total_accountants': total_accountants,
        'today_milk': today_milk,
        'today_amount': today_amount,
        'month_milk': month_milk,
        'month_amount': month_amount,
        'pending_amount': pending_amount,
        'total_customers': total_customers,
        'low_stock_items': low_stock_items,
        'chart_labels': chart_labels,
        'chart_data': chart_data,
        'recent_collections': recent_collections,
        'today': today,
    }
    return render(request, 'core/dashboard.html', context)


@login_required
def profile(request):
    if request.method == 'POST':
        user = request.user
        user.first_name = request.POST.get('first_name', '')
        user.last_name = request.POST.get('last_name', '')
        user.email = request.POST.get('email', '')
        user.save()
        user_profile, _ = UserProfile.objects.get_or_create(user=user)
        user_profile.phone = request.POST.get('phone', '')
        user_profile.address = request.POST.get('address', '')
        user_profile.save()
        messages.success(request, 'Profile updated successfully!')
        return redirect('profile')
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, 'core/profile.html', {'profile': user_profile})


@login_required
def change_password(request):
    if request.method == 'POST':
        old_password = request.POST.get('old_password')
        new_password = request.POST.get('new_password')
        user = authenticate(request, username=request.user.username, password=old_password)
        if user:
            user.set_password(new_password)
            user.save()
            messages.success(request, 'Password changed successfully! Please login again.')
            return redirect('login')
        else:
            messages.error(request, 'Old password is incorrect.')
    return render(request, 'core/change_password.html')


@role_required('admin')
def milk_rates(request):
    rates = MilkRate.objects.all()
    if request.method == 'POST':
        try:
            fat = Decimal(request.POST.get('fat', '0'))
            snf = Decimal(request.POST.get('snf', '0'))
            rate = Decimal(request.POST.get('rate', '0'))
            effective_from = request.POST.get('effective_from')
            effective_to = request.POST.get('effective_to') or None
            if fat <= 0 or fat > 15 or snf <= 0 or snf > 15 or rate <= 0:
                messages.error(request, 'Please enter valid Fat (0-15%), SNF (0-15%), and Rate (> 0).')
                return redirect('milk_rates')
            if effective_to and effective_to < effective_from:
                messages.error(request, 'Effective To date cannot be earlier than Effective From date.')
                return redirect('milk_rates')
            MilkRate.objects.create(
                fat=fat,
                snf=snf,
                rate_per_liter=rate,
                effective_from=effective_from,
                effective_to=effective_to,
                is_active=True,
            )
            messages.success(request, 'Rate added successfully!')
        except Exception:
            messages.error(request, 'Invalid rate input. Please check your values.')
        return redirect('milk_rates')
    return render(request, 'core/milk_rates.html', {'rates': rates})


@role_required('admin')
def toggle_milk_rate(request, pk):
    if request.method == 'POST':
        rate = get_object_or_404(MilkRate, pk=pk)
        rate.is_active = not rate.is_active
        rate.save()
        status_label = 'activated' if rate.is_active else 'deactivated'
        messages.success(request, f'Rate {rate} {status_label}.')
    return redirect('milk_rates')


@role_required('admin')
def user_management(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        role = request.POST.get('role', 'staff')
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        phone = request.POST.get('phone', '').strip()
        farmer_pk = request.POST.get('farmer_id', '').strip()

        if not username or not password:
            messages.error(request, 'Username and password are required.')
            return redirect('user_management')

        if role not in dict(UserProfile.ROLE_CHOICES):
            messages.error(request, 'Invalid role selected.')
            return redirect('user_management')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists.')
            return redirect('user_management')

        farmer_to_link = None
        if role == 'farmer' and farmer_pk:
            farmer_to_link = get_object_or_404(Farmer, pk=farmer_pk)
            if farmer_to_link.user is not None:
                messages.error(request, f'Farmer {farmer_to_link.name} already has a linked login account.')
                return redirect('user_management')

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        if role == 'admin':
            user.is_staff = True
            user.save()
        UserProfile.objects.create(user=user, role=role, phone=phone)
        if farmer_to_link:
            farmer_to_link.user = user
            farmer_to_link.save()
        messages.success(request, f'User {username} ({role.title()}) created!')
        return redirect('user_management')

    users = User.objects.select_related('profile', 'farmer_profile').all().order_by('username')
    unlinked_farmers = Farmer.objects.filter(user__isnull=True, is_active=True)
    return render(
        request,
        'core/user_management.html',
        {'users': users, 'unlinked_farmers': unlinked_farmers},
    )


@role_required('admin')
def user_edit(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    user_profile, _ = UserProfile.objects.get_or_create(user=target_user)
    if request.method == 'POST':
        target_user.first_name = request.POST.get('first_name', '').strip()
        target_user.last_name = request.POST.get('last_name', '').strip()
        target_user.email = request.POST.get('email', '').strip()
        new_password = request.POST.get('new_password', '').strip()
        if new_password:
            target_user.set_password(new_password)

        new_role = request.POST.get('role', user_profile.role)
        if new_role in dict(UserProfile.ROLE_CHOICES):
            user_profile.role = new_role
        user_profile.phone = request.POST.get('phone', '').strip()
        user_profile.address = request.POST.get('address', '').strip()

        if target_user != request.user:
            target_user.is_active = 'is_active' in request.POST

        target_user.save()
        user_profile.save()

        farmer_pk = request.POST.get('farmer_id', '').strip()
        if user_profile.role == 'farmer' and farmer_pk:
            farmer_to_link = get_object_or_404(Farmer, pk=farmer_pk)
            if farmer_to_link.user and farmer_to_link.user != target_user:
                messages.error(request, f'Farmer {farmer_to_link.name} is already linked to another account.')
                return redirect('user_edit', pk=pk)
            # Unlink any previous farmer linked to this user
            Farmer.objects.filter(user=target_user).exclude(pk=farmer_to_link.pk).update(user=None)
            farmer_to_link.user = target_user
            farmer_to_link.save()

        messages.success(request, f'User {target_user.username} updated!')
        return redirect('user_management')

    unlinked_farmers = Farmer.objects.filter(user__isnull=True)
    current_farmer = get_linked_farmer(target_user)
    return render(
        request,
        'core/user_edit.html',
        {
            'target_user': target_user,
            'target_profile': user_profile,
            'unlinked_farmers': unlinked_farmers,
            'current_farmer': current_farmer,
        },
    )


@role_required('admin')
def toggle_user_status(request, pk):
    if request.method == 'POST':
        target_user = get_object_or_404(User, pk=pk)
        if target_user == request.user:
            messages.error(request, 'You cannot deactivate your own account.')
            return redirect('user_management')
        target_user.is_active = not target_user.is_active
        target_user.save()
        state = 'activated' if target_user.is_active else 'deactivated'
        messages.success(request, f'User {target_user.username} {state}.')
    return redirect('user_management')
