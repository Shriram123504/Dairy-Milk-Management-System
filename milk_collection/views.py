from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from core.models import MilkRate
from core.permissions import get_linked_farmer, role_required
from farmers.models import Farmer

from .models import Inventory, InventoryTransaction, MilkCollection


def _validate_collection_inputs(quantity_raw, fat_raw, snf_raw):
    try:
        quantity = Decimal(str(quantity_raw))
        fat = Decimal(str(fat_raw))
        snf = Decimal(str(snf_raw))
    except (InvalidOperation, TypeError, ValueError):
        return None, 'Please enter valid numeric values for quantity, Fat, and SNF.'

    if quantity <= 0 or quantity > Decimal('10000'):
        return None, 'Quantity must be greater than 0 and up to 10,000 litres.'
    if fat <= 0 or fat > Decimal('15'):
        return None, 'Fat percentage must be between 0.1% and 15.0%.'
    if snf <= 0 or snf > Decimal('15'):
        return None, 'SNF percentage must be between 0.1% and 15.0%.'
    return (quantity, fat, snf), None


@role_required('admin', 'staff', 'accountant')
def collection_list(request):
    filter_date = request.GET.get('date', str(date.today()))
    shift = request.GET.get('shift', '')
    farmer_id = request.GET.get('farmer', '')
    collections = MilkCollection.objects.select_related('farmer', 'recorded_by').all()
    if filter_date:
        collections = collections.filter(date=filter_date)
    if shift:
        collections = collections.filter(shift=shift)
    if farmer_id:
        collections = collections.filter(farmer_id=farmer_id)
    total_qty = collections.aggregate(Sum('quantity'))['quantity__sum'] or 0
    total_amt = collections.aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    farmers = Farmer.objects.filter(is_active=True)
    context = {
        'collections': collections,
        'filter_date': filter_date,
        'shift': shift,
        'farmer_id': farmer_id,
        'farmers': farmers,
        'total_qty': total_qty,
        'total_amt': total_amt,
    }
    return render(request, 'milk/list.html', context)


@role_required('farmer')
def my_collections(request):
    farmer = get_linked_farmer(request.user)
    if not farmer:
        return render(request, 'milk/my_collections.html', {'farmer': None})

    from_date = request.GET.get('from_date', '')
    to_date = request.GET.get('to_date', '')
    shift = request.GET.get('shift', '')

    collections = MilkCollection.objects.filter(farmer=farmer).order_by('-date', '-shift')
    if from_date:
        collections = collections.filter(date__gte=from_date)
    if to_date:
        collections = collections.filter(date__lte=to_date)
    if shift:
        collections = collections.filter(shift=shift)

    total_qty = collections.aggregate(Sum('quantity'))['quantity__sum'] or Decimal('0')
    total_amt = collections.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')

    return render(
        request,
        'milk/my_collections.html',
        {
            'farmer': farmer,
            'collections': collections,
            'from_date': from_date,
            'to_date': to_date,
            'shift': shift,
            'total_qty': total_qty,
            'total_amt': total_amt,
        },
    )


@role_required('admin', 'staff')
def collection_add(request):
    farmers = Farmer.objects.filter(is_active=True)
    if request.method == 'POST':
        farmer_id = request.POST.get('farmer')
        coll_date = request.POST.get('date')
        shift = request.POST.get('shift')
        farmer = get_object_or_404(Farmer, pk=farmer_id, is_active=True)

        if shift not in ('morning', 'evening'):
            messages.error(request, 'Invalid collection session.')
            return render(request, 'milk/form.html', {'farmers': farmers, 'title': 'Record Collection', 'today': date.today()})

        parsed, err = _validate_collection_inputs(
            request.POST.get('quantity'),
            request.POST.get('fat'),
            request.POST.get('snf'),
        )
        if err:
            messages.error(request, err)
            return render(request, 'milk/form.html', {'farmers': farmers, 'title': 'Record Collection', 'today': date.today()})

        quantity, fat, snf = parsed
        if MilkCollection.objects.filter(farmer=farmer, date=coll_date, shift=shift).exists():
            messages.error(request, 'Entry already exists for this farmer, date and shift.')
        else:
            MilkCollection.objects.create(
                farmer=farmer,
                date=coll_date,
                shift=shift,
                quantity=quantity,
                fat=fat,
                snf=snf,
                recorded_by=request.user,
            )
            messages.success(request, 'Milk collection recorded!')
            return redirect('collection_list')
    return render(request, 'milk/form.html', {'farmers': farmers, 'title': 'Record Collection', 'today': date.today()})


@role_required('admin', 'staff')
def collection_edit(request, pk):
    collection = get_object_or_404(MilkCollection, pk=pk)
    farmers = Farmer.objects.filter(is_active=True)
    if request.method == 'POST':
        parsed, err = _validate_collection_inputs(
            request.POST.get('quantity'),
            request.POST.get('fat'),
            request.POST.get('snf'),
        )
        if err:
            messages.error(request, err)
            return render(request, 'milk/form.html', {'collection': collection, 'farmers': farmers, 'title': 'Edit Collection'})
        quantity, fat, snf = parsed
        collection.quantity = quantity
        collection.fat = fat
        collection.snf = snf
        collection.save()
        messages.success(request, 'Collection updated!')
        return redirect('collection_list')
    return render(request, 'milk/form.html', {'collection': collection, 'farmers': farmers, 'title': 'Edit Collection'})


@role_required('admin')
def collection_delete(request, pk):
    collection = get_object_or_404(MilkCollection, pk=pk)
    if request.method == 'POST':
        collection.delete()
        messages.success(request, 'Entry deleted.')
        return redirect('collection_list')
    return render(request, 'milk/confirm_delete.html', {'collection': collection})


@role_required('admin', 'staff')
def rate_preview(request):
    try:
        fat = Decimal(request.GET.get('fat', '0'))
        snf = Decimal(request.GET.get('snf', '0'))
        coll_date = request.GET.get('date') or str(date.today())
        rate, source = MilkRate.get_applicable_rate(fat, snf, coll_date)
        return JsonResponse({'rate': float(rate), 'source': source})
    except Exception:
        return JsonResponse({'rate': 0, 'source': 'error'}, status=400)


@role_required('admin', 'staff')
def inventory_list(request):
    items = Inventory.objects.all()
    return render(request, 'milk/inventory.html', {'items': items})


@role_required('admin', 'staff')
def inventory_add(request):
    if request.method == 'POST':
        Inventory.objects.create(
            name=request.POST.get('name'),
            category=request.POST.get('category'),
            unit=request.POST.get('unit'),
            min_stock=request.POST.get('min_stock'),
            price_per_unit=request.POST.get('price_per_unit'),
        )
        messages.success(request, 'Item added!')
        return redirect('inventory_list')
    return render(request, 'milk/inventory_form.html')


@role_required('admin', 'staff')
def stock_transaction(request, pk):
    item = get_object_or_404(Inventory, pk=pk)
    if request.method == 'POST':
        try:
            qty = Decimal(request.POST.get('quantity', '0'))
        except (InvalidOperation, TypeError):
            messages.error(request, 'Invalid quantity.')
            return render(request, 'milk/stock_form.html', {'item': item})
        t_type = request.POST.get('transaction_type')
        if qty <= 0 or t_type not in ('in', 'out'):
            messages.error(request, 'Invalid transaction.')
            return render(request, 'milk/stock_form.html', {'item': item})
        InventoryTransaction.objects.create(
            item=item,
            transaction_type=t_type,
            quantity=qty,
            date=date.today(),
            notes=request.POST.get('notes', ''),
        )
        messages.success(request, 'Stock updated!')
        return redirect('inventory_list')
    return render(request, 'milk/stock_form.html', {'item': item})
