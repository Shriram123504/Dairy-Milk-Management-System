from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render

from core.permissions import get_linked_farmer, get_user_role, role_required
from farmers.models import Farmer
from milk_collection.models import MilkCollection

from .models import Customer, CustomerPayment, Payment


@role_required('admin', 'accountant')
def payment_list(request):
    status_filter = request.GET.get('status', '')
    farmer_id = request.GET.get('farmer', '')
    payments = Payment.objects.select_related('farmer', 'recorded_by').all()
    if status_filter:
        payments = payments.filter(status=status_filter)
    if farmer_id:
        payments = payments.filter(farmer_id=farmer_id)
    farmers = Farmer.objects.filter(is_active=True)
    return render(
        request,
        'payments/list.html',
        {
            'payments': payments,
            'status_filter': status_filter,
            'farmer_id': farmer_id,
            'farmers': farmers,
        },
    )


@role_required('farmer')
def my_payments(request):
    farmer = get_linked_farmer(request.user)
    if not farmer:
        return render(request, 'payments/my_payments.html', {'farmer': None})

    payments = Payment.objects.filter(farmer=farmer).order_by('-created_at')
    total_billed = payments.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    total_paid = payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
    total_earnings = MilkCollection.objects.filter(farmer=farmer).aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    pending_balance = max(Decimal('0'), total_earnings - total_paid)

    return render(
        request,
        'payments/my_payments.html',
        {
            'farmer': farmer,
            'payments': payments,
            'total_billed': total_billed,
            'total_paid': total_paid,
            'total_earnings': total_earnings,
            'pending_balance': pending_balance,
        },
    )


@role_required('admin', 'accountant')
def generate_bill(request):
    farmers = Farmer.objects.filter(is_active=True)
    if request.method == 'POST':
        farmer_id = request.POST.get('farmer')
        from_date = request.POST.get('from_date')
        to_date = request.POST.get('to_date')
        period_type = request.POST.get('period_type', 'monthly')
        farmer = get_object_or_404(Farmer, pk=farmer_id)

        if not from_date or not to_date or from_date > to_date:
            messages.error(request, 'Please select a valid date range (From Date must be <= To Date).')
            return render(request, 'payments/generate.html', {'farmers': farmers, 'today': date.today()})

        collections = MilkCollection.objects.filter(farmer=farmer, date__gte=from_date, date__lte=to_date)
        if not collections.exists():
            messages.error(request, f'No milk collections found for {farmer.name} in the selected date range.')
            return render(request, 'payments/generate.html', {'farmers': farmers, 'today': date.today()})

        existing_exact = Payment.objects.filter(farmer=farmer, from_date=from_date, to_date=to_date).first()
        if existing_exact and existing_exact.status == 'paid':
            messages.error(request, f'A paid bill already exists for {farmer.name} for {from_date} to {to_date}.')
            return redirect('payment_detail', pk=existing_exact.pk)

        overlapping = (
            Payment.objects.filter(farmer=farmer, from_date__lte=to_date, to_date__gte=from_date)
            .exclude(pk=existing_exact.pk if existing_exact else None)
            .exists()
        )
        if overlapping:
            messages.error(request, f'An overlapping bill already exists for {farmer.name} in this date range.')
            return render(request, 'payments/generate.html', {'farmers': farmers, 'today': date.today()})

        total_qty = collections.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
        total_amt = collections.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')

        if existing_exact:
            existing_exact.total_quantity = total_qty
            existing_exact.total_amount = total_amt
            existing_exact.period_type = period_type
            existing_exact.recorded_by = request.user
            existing_exact.save()
            payment = existing_exact
        else:
            payment = Payment.objects.create(
                farmer=farmer,
                from_date=from_date,
                to_date=to_date,
                period_type=period_type,
                total_quantity=total_qty,
                total_amount=total_amt,
                recorded_by=request.user,
            )

        messages.success(request, f'Bill generated for {farmer.name}!')
        return redirect('payment_detail', pk=payment.pk)
    return render(request, 'payments/generate.html', {'farmers': farmers, 'today': date.today()})


@role_required('admin', 'accountant', 'farmer')
def payment_detail(request, pk):
    payment = get_object_or_404(Payment.objects.select_related('farmer', 'recorded_by'), pk=pk)
    role = get_user_role(request.user)
    if role == 'farmer' and payment.farmer.user != request.user:
        return render(
            request,
            'core/403.html',
            {'user_role': role, 'allowed_roles': ('farmer (own payments)',)},
            status=403,
        )
    collections = MilkCollection.objects.filter(
        farmer=payment.farmer, date__gte=payment.from_date, date__lte=payment.to_date
    ).order_by('date', 'shift')
    return render(request, 'payments/detail.html', {'payment': payment, 'collections': collections})


@role_required('admin', 'accountant')
def mark_paid(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    if request.method == 'POST':
        if payment.status == 'paid':
            messages.warning(request, 'This bill is already marked as Paid.')
            return redirect('payment_list')
        try:
            paid = Decimal(str(request.POST.get('paid_amount', '0')))
        except (InvalidOperation, TypeError, ValueError):
            messages.error(request, 'Invalid payment amount.')
            return redirect('payment_list')

        if paid <= 0:
            messages.error(request, 'Payment amount must be greater than zero.')
            return redirect('payment_list')

        if paid > payment.total_amount:
            messages.error(request, f'Paid amount cannot exceed total bill amount (₹{payment.total_amount}).')
            return redirect('payment_list')

        method = request.POST.get('payment_method', 'cash')
        if method not in dict(Payment.METHOD_CHOICES):
            method = 'cash'

        payment.paid_amount = paid
        payment.payment_method = method
        payment.payment_date = request.POST.get('payment_date') or date.today()
        payment.recorded_by = request.user
        if paid >= payment.total_amount:
            payment.status = 'paid'
        elif paid > 0:
            payment.status = 'partial'
        else:
            payment.status = 'pending'
        payment.save()
        messages.success(request, 'Payment updated!')
    return redirect('payment_list')


@role_required('admin', 'accountant')
def customer_list(request):
    customers = Customer.objects.all()
    return render(request, 'payments/customers.html', {'customers': customers})


@role_required('admin', 'accountant')
def customer_add(request):
    if request.method == 'POST':
        Customer.objects.create(
            name=request.POST.get('name'),
            phone=request.POST.get('phone'),
            address=request.POST.get('address'),
            milk_per_day=request.POST.get('milk_per_day'),
            rate_per_liter=request.POST.get('rate_per_liter'),
            joining_date=request.POST.get('joining_date'),
        )
        messages.success(request, 'Customer added!')
        return redirect('customer_list')
    return render(request, 'payments/customer_form.html', {'today': date.today()})
