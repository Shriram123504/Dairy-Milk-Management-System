from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import get_object_or_404, redirect, render

from core.models import UserProfile
from core.permissions import get_user_role, role_required
from milk_collection.models import MilkCollection
from payments.models import Payment

from .models import Farmer


@role_required('admin', 'staff', 'accountant')
def farmer_list(request):
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '')
    farmers = Farmer.objects.select_related('user').all()
    if q:
        farmers = farmers.filter(Q(name__icontains=q) | Q(farmer_id__icontains=q) | Q(phone__icontains=q))
    if status_filter == 'active':
        farmers = farmers.filter(is_active=True)
    elif status_filter == 'inactive':
        farmers = farmers.filter(is_active=False)
    return render(request, 'farmers/list.html', {'farmers': farmers, 'q': q, 'status_filter': status_filter})


@role_required('admin', 'staff')
def farmer_add(request):
    role = get_user_role(request.user)
    if request.method == 'POST':
        farmer_id = request.POST.get('farmer_id', '').strip()
        name = request.POST.get('name', '').strip()
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        joining_date = request.POST.get('joining_date')

        if not all([farmer_id, name, address, phone, joining_date]):
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'farmers/form.html', {'title': 'Add Farmer', 'today': date.today()})

        if Farmer.objects.filter(farmer_id=farmer_id).exists():
            messages.error(request, 'Farmer ID already exists.')
            return render(request, 'farmers/form.html', {'title': 'Add Farmer', 'today': date.today()})

        linked_user = None
        if role == 'admin' and request.POST.get('create_login') == 'on':
            username = request.POST.get('login_username', '').strip()
            password = request.POST.get('login_password', '')
            if not username or not password:
                messages.error(request, 'Login username and password are required when creating a farmer login account.')
                return render(request, 'farmers/form.html', {'title': 'Add Farmer', 'today': date.today()})
            if User.objects.filter(username=username).exists():
                messages.error(request, f'Username "{username}" already exists.')
                return render(request, 'farmers/form.html', {'title': 'Add Farmer', 'today': date.today()})
            linked_user = User.objects.create_user(
                username=username,
                email=request.POST.get('email', '').strip(),
                password=password,
                first_name=name.split()[0] if name else '',
                last_name=' '.join(name.split()[1:]) if len(name.split()) > 1 else '',
            )
            UserProfile.objects.create(user=linked_user, role='farmer', phone=phone, address=address)

        Farmer.objects.create(
            user=linked_user,
            farmer_id=farmer_id,
            name=name,
            address=address,
            phone=phone,
            email=request.POST.get('email', '').strip(),
            bank_name=request.POST.get('bank_name', '').strip(),
            account_number=request.POST.get('account_number', '').strip(),
            ifsc_code=request.POST.get('ifsc_code', '').strip(),
            joining_date=joining_date,
        )
        messages.success(request, 'Farmer added successfully!')
        return redirect('farmer_list')
    return render(request, 'farmers/form.html', {'title': 'Add Farmer', 'today': date.today()})


@role_required('admin', 'staff')
def farmer_edit(request, pk):
    farmer = get_object_or_404(Farmer, pk=pk)
    role = get_user_role(request.user)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        joining_date = request.POST.get('joining_date')

        if not all([name, address, phone, joining_date]):
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'farmers/form.html', {'farmer': farmer, 'title': 'Edit Farmer'})

        if role == 'admin' and farmer.user is None and request.POST.get('create_login') == 'on':
            username = request.POST.get('login_username', '').strip()
            password = request.POST.get('login_password', '')
            if not username or not password:
                messages.error(request, 'Login username and password are required when creating a farmer login account.')
                return render(request, 'farmers/form.html', {'farmer': farmer, 'title': 'Edit Farmer'})
            if User.objects.filter(username=username).exists():
                messages.error(request, f'Username "{username}" already exists.')
                return render(request, 'farmers/form.html', {'farmer': farmer, 'title': 'Edit Farmer'})
            linked_user = User.objects.create_user(
                username=username,
                email=request.POST.get('email', '').strip(),
                password=password,
                first_name=name.split()[0] if name else '',
                last_name=' '.join(name.split()[1:]) if len(name.split()) > 1 else '',
            )
            UserProfile.objects.create(user=linked_user, role='farmer', phone=phone, address=address)
            farmer.user = linked_user

        farmer.name = name
        farmer.address = address
        farmer.phone = phone
        farmer.email = request.POST.get('email', '').strip()
        farmer.bank_name = request.POST.get('bank_name', '').strip()
        farmer.account_number = request.POST.get('account_number', '').strip()
        farmer.ifsc_code = request.POST.get('ifsc_code', '').strip()
        farmer.joining_date = joining_date
        farmer.is_active = 'is_active' in request.POST
        if 'photo' in request.FILES:
            farmer.photo = request.FILES['photo']
        farmer.save()
        messages.success(request, 'Farmer updated successfully!')
        return redirect('farmer_detail', pk=pk)
    return render(request, 'farmers/form.html', {'farmer': farmer, 'title': 'Edit Farmer'})


@role_required('admin', 'staff', 'accountant', 'farmer')
def farmer_detail(request, pk):
    farmer = get_object_or_404(Farmer.objects.select_related('user'), pk=pk)
    role = get_user_role(request.user)
    if role == 'farmer' and farmer.user != request.user:
        return render(
            request,
            'core/403.html',
            {'user_role': role, 'allowed_roles': ('farmer (own profile)',)},
            status=403,
        )

    collections = MilkCollection.objects.filter(farmer=farmer).order_by('-date', '-created_at')[:30]
    total_supply = MilkCollection.objects.filter(farmer=farmer).aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
    total_earnings = MilkCollection.objects.filter(farmer=farmer).aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')

    payments = Payment.objects.filter(farmer=farmer).order_by('-created_at')
    total_paid = payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
    pending_balance = max(Decimal('0'), total_earnings - total_paid)

    monthly = (
        MilkCollection.objects.filter(farmer=farmer)
        .annotate(month=TruncMonth('date'))
        .values('month')
        .annotate(qty=Sum('quantity'), amt=Sum('total_amount'))
        .order_by('-month')[:6]
    )

    context = {
        'farmer': farmer,
        'collections': collections,
        'payments': payments,
        'total_supply': total_supply,
        'total_earnings': total_earnings,
        'total_paid': total_paid,
        'pending_balance': pending_balance,
        'monthly': list(reversed(list(monthly))),
    }
    return render(request, 'farmers/detail.html', context)


@role_required('admin')
def farmer_delete(request, pk):
    farmer = get_object_or_404(Farmer, pk=pk)
    if request.method == 'POST':
        farmer.delete()
        messages.success(request, 'Farmer deleted successfully!')
        return redirect('farmer_list')
    return render(request, 'farmers/confirm_delete.html', {'farmer': farmer})
