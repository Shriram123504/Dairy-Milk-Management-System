import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, Sum
from django.shortcuts import render

from core.permissions import role_required
from farmers.models import Farmer
from milk_collection.models import MilkCollection
from payments.models import Payment


@role_required('admin', 'staff', 'accountant')
def daily_report(request):
    report_date = request.GET.get('date', str(date.today()))
    collections = MilkCollection.objects.filter(date=report_date).select_related('farmer')
    morning = collections.filter(shift='morning')
    evening = collections.filter(shift='evening')
    totals = {
        'morning_qty': morning.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0'),
        'morning_amt': morning.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0'),
        'evening_qty': evening.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0'),
        'evening_amt': evening.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0'),
    }
    totals['total_qty'] = totals['morning_qty'] + totals['evening_qty']
    totals['total_amt'] = totals['morning_amt'] + totals['evening_amt']
    return render(
        request,
        'reports/daily.html',
        {'collections': collections, 'report_date': report_date, 'totals': totals},
    )


@role_required('admin', 'staff', 'accountant')
def weekly_report(request):
    today = date.today()
    from_date = request.GET.get('from_date', str(today - timedelta(days=6)))
    to_date = request.GET.get('to_date', str(today))

    qs = MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date)
    daily_breakdown = (
        qs.values('date')
        .annotate(
            total_qty=Sum('quantity'),
            total_amt=Sum('total_amount'),
            entries=Count('id'),
            avg_fat=Avg('fat'),
            avg_snf=Avg('snf'),
        )
        .order_by('date')
    )
    grand_qty = qs.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
    grand_amt = qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')

    return render(
        request,
        'reports/weekly.html',
        {
            'daily_breakdown': daily_breakdown,
            'from_date': from_date,
            'to_date': to_date,
            'grand_qty': grand_qty,
            'grand_amt': grand_amt,
        },
    )


@role_required('admin', 'staff', 'accountant')
def monthly_report(request):
    today = date.today()
    year = int(request.GET.get('year', today.year))
    month = int(request.GET.get('month', today.month))
    from_date = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    to_date = date(year, month, last_day)

    farmer_data = (
        MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date)
        .values('farmer__farmer_id', 'farmer__name')
        .annotate(
            total_qty=Sum('quantity'),
            total_amt=Sum('total_amount'),
            avg_fat=Avg('fat'),
            avg_snf=Avg('snf'),
        )
        .order_by('farmer__farmer_id')
    )

    grand_total = {
        'qty': sum((f['total_qty'] or 0) for f in farmer_data),
        'amt': sum((f['total_amt'] or 0) for f in farmer_data),
    }

    months = [(i, date(2024, i, 1).strftime('%B')) for i in range(1, 13)]
    years = list(range(today.year - 2, today.year + 1))

    return render(
        request,
        'reports/monthly.html',
        {
            'farmer_data': farmer_data,
            'grand_total': grand_total,
            'year': year,
            'month': month,
            'months': months,
            'years': years,
            'from_date': from_date,
            'to_date': to_date,
        },
    )


@role_required('admin', 'staff', 'accountant')
def farmer_report(request):
    today = date.today()
    from_date = request.GET.get('from_date', str(today - timedelta(days=30)))
    to_date = request.GET.get('to_date', str(today))
    farmer_id = request.GET.get('farmer', '')

    qs = MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date).select_related('farmer')
    if farmer_id:
        qs = qs.filter(farmer_id=farmer_id)

    summary = (
        qs.values('farmer__pk', 'farmer__farmer_id', 'farmer__name')
        .annotate(
            entries=Count('id'),
            total_qty=Sum('quantity'),
            total_amt=Sum('total_amount'),
            avg_fat=Avg('fat'),
            avg_snf=Avg('snf'),
        )
        .order_by('farmer__farmer_id')
    )
    grand_qty = qs.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
    grand_amt = qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    farmers = Farmer.objects.all()

    return render(
        request,
        'reports/farmer.html',
        {
            'summary': summary,
            'farmers': farmers,
            'farmer_id': farmer_id,
            'from_date': from_date,
            'to_date': to_date,
            'grand_qty': grand_qty,
            'grand_amt': grand_amt,
        },
    )


@role_required('admin', 'staff', 'accountant')
def shift_report(request):
    today = date.today()
    from_date = request.GET.get('from_date', str(today))
    to_date = request.GET.get('to_date', str(today))
    shift = request.GET.get('shift', '')

    qs = MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date).select_related('farmer')
    if shift in ('morning', 'evening'):
        qs = qs.filter(shift=shift)

    morning_qs = qs.filter(shift='morning')
    evening_qs = qs.filter(shift='evening')
    morning_qty = morning_qs.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
    morning_amt = morning_qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    evening_qty = evening_qs.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
    evening_amt = evening_qs.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')

    return render(
        request,
        'reports/shift.html',
        {
            'collections': qs.order_by('-date', 'shift'),
            'from_date': from_date,
            'to_date': to_date,
            'shift': shift,
            'morning_qty': morning_qty,
            'morning_amt': morning_amt,
            'evening_qty': evening_qty,
            'evening_amt': evening_amt,
            'total_qty': morning_qty + evening_qty,
            'total_amt': morning_amt + evening_amt,
        },
    )


@role_required('admin', 'accountant')
def payment_report(request):
    from_date = request.GET.get('from_date', '')
    to_date = request.GET.get('to_date', '')
    status_filter = request.GET.get('status', '')

    payments = Payment.objects.select_related('farmer').all().order_by('-created_at')
    if from_date:
        payments = payments.filter(from_date__gte=from_date)
    if to_date:
        payments = payments.filter(to_date__lte=to_date)
    if status_filter:
        payments = payments.filter(status=status_filter)

    total_due = payments.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    total_paid = payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
    return render(
        request,
        'reports/payments.html',
        {
            'payments': payments,
            'total_due': total_due,
            'total_paid': total_paid,
            'pending': max(Decimal('0'), total_due - total_paid),
            'from_date': from_date,
            'to_date': to_date,
            'status_filter': status_filter,
        },
    )


@role_required('admin', 'accountant')
def pending_payment_report(request):
    payments = (
        Payment.objects.select_related('farmer')
        .filter(status__in=['pending', 'partial'])
        .order_by('-created_at')
    )
    total_billed = payments.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    total_paid = payments.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
    total_pending = max(Decimal('0'), total_billed - total_paid)
    return render(
        request,
        'reports/pending_payments.html',
        {
            'payments': payments,
            'total_billed': total_billed,
            'total_paid': total_paid,
            'total_pending': total_pending,
        },
    )


@role_required('admin', 'staff', 'accountant')
def fat_report(request):
    today = date.today()
    from_date = request.GET.get('from_date', str(today - timedelta(days=30)))
    to_date = request.GET.get('to_date', str(today))

    data = (
        MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date)
        .values('farmer__name', 'farmer__farmer_id')
        .annotate(avg_fat=Avg('fat'), avg_snf=Avg('snf'), total_qty=Sum('quantity'))
        .order_by('-avg_fat')
    )

    overall_fat = MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date).aggregate(Avg('fat'))['fat__avg'] or 0
    overall_snf = MilkCollection.objects.filter(date__gte=from_date, date__lte=to_date).aggregate(Avg('snf'))['snf__avg'] or 0

    return render(
        request,
        'reports/fat.html',
        {
            'data': data,
            'from_date': from_date,
            'to_date': to_date,
            'overall_fat': overall_fat,
            'overall_snf': overall_snf,
        },
    )
