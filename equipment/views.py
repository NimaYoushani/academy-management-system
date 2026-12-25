from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404

from accounts.decorators import admin_required
from core.middleware import log_action
from core.models import Notification
from .forms import EquipmentForm, EquipmentCategoryForm, EquipmentActionForm
from .models import Equipment, EquipmentCategory, EquipmentRequest, EquipmentLog


@admin_required
def request_list(request):
    requests_qs = EquipmentRequest.objects.select_related("equipment", "school_class", "requested_by").all()
    return render(request, "equipment/request_list.html", {"requests": requests_qs})


@admin_required
def request_review(request, pk, decision):
    equip_request = get_object_or_404(EquipmentRequest, pk=pk)
    if decision == "approve" and equip_request.status == EquipmentRequest.Status.PENDING:
        equip_request.status = EquipmentRequest.Status.APPROVED
        equip_request.save(update_fields=["status"])

        equipment = equip_request.equipment
        equipment.available_count = max(0, equipment.available_count - equip_request.quantity)
        equipment.save(update_fields=["available_count"])

        EquipmentLog.objects.create(
            equipment=equipment, school_class=equip_request.school_class,
            action=EquipmentLog.Action.CHECK_OUT, quantity=equip_request.quantity,
            performed_by=request.user,
        )
        if equip_request.requested_by:
            Notification.objects.create(
                recipient=equip_request.requested_by,
                title="درخواست تجهیزات تایید شد",
                message=f"{equipment} × {equip_request.quantity} برای کلاس {equip_request.school_class} تایید شد.",
                level="success",
            )
        log_action(request, action="status_change", section="Equipment", obj=equip_request, description="تایید درخواست")
        messages.success(request, "درخواست تایید شد و از انبار خارج شد.")

    elif decision == "reject" and equip_request.status == EquipmentRequest.Status.PENDING:
        equip_request.status = EquipmentRequest.Status.REJECTED
        equip_request.save(update_fields=["status"])
        if equip_request.requested_by:
            Notification.objects.create(
                recipient=equip_request.requested_by,
                title="درخواست تجهیزات رد شد",
                message=f"{equip_request.equipment} × {equip_request.quantity} رد شد.",
                level="warning",
            )
        log_action(request, action="status_change", section="Equipment", obj=equip_request, description="رد درخواست")
        messages.warning(request, "درخواست رد شد.")

    return redirect("equipment:request_list")


# ---------------------------------------------------------------------------
# ثبت و مدیریت تجهیزات (موجودی، تحویل/بازگشت، خرابی/تعمیر، تاریخچه)
# ---------------------------------------------------------------------------

@admin_required
def equipment_list(request):
    q = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    status = request.GET.get("status", "")

    items = Equipment.objects.select_related("category").order_by("name")
    if q:
        items = items.filter(name__icontains=q)
    if category_id:
        items = items.filter(category_id=category_id)
    if status:
        items = items.filter(status=status)

    category_form = EquipmentCategoryForm()
    if request.method == "POST" and "add_category" in request.POST:
        category_form = EquipmentCategoryForm(request.POST)
        if category_form.is_valid():
            cat = category_form.save()
            log_action(request, action="create", section="Equipment", obj=cat)
            messages.success(request, "دسته‌بندی با موفقیت اضافه شد.")
            return redirect("equipment:list")

    return render(request, "equipment/list.html", {
        "items": items, "q": q, "category_id": category_id, "status": status,
        "categories": EquipmentCategory.objects.order_by("name"),
        "status_choices": Equipment.Status.choices,
        "category_form": category_form,
    })


@admin_required
def equipment_create(request):
    if request.method == "POST":
        form = EquipmentForm(request.POST)
        if form.is_valid():
            obj = form.save()
            log_action(request, action="create", section="Equipment", obj=obj)
            messages.success(request, "تجهیز جدید با موفقیت ثبت شد.")
            return redirect("equipment:detail", pk=obj.pk)
    else:
        form = EquipmentForm(initial={"total_count": 1, "available_count": 1})
    return render(request, "equipment/form.html", {"form": form, "instance": None})


@admin_required
def equipment_edit(request, pk):
    instance = get_object_or_404(Equipment, pk=pk)
    if request.method == "POST":
        form = EquipmentForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            log_action(request, action="update", section="Equipment", obj=instance)
            messages.success(request, "اطلاعات تجهیز به‌روزرسانی شد.")
            return redirect("equipment:detail", pk=instance.pk)
    else:
        form = EquipmentForm(instance=instance)
    return render(request, "equipment/form.html", {"form": form, "instance": instance})


@admin_required
def equipment_detail(request, pk):
    item = get_object_or_404(Equipment, pk=pk)
    logs = item.logs.select_related("school_class", "performed_by").all()[:30]
    requests_qs = item.requests.select_related("school_class", "requested_by").all()[:20]
    action_form = EquipmentActionForm()
    return render(request, "equipment/detail.html", {
        "item": item, "logs": logs, "requests": requests_qs, "action_form": action_form,
    })


def _apply_equipment_action(request, pk, action):
    item = get_object_or_404(Equipment, pk=pk)
    form = EquipmentActionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "مقادیر واردشده معتبر نیست.")
        return redirect("equipment:detail", pk=pk)

    qty = form.cleaned_data["quantity"]
    school_class = form.cleaned_data.get("school_class")
    note = form.cleaned_data.get("note", "")

    if action == "check_out":
        if qty > item.available_count:
            messages.error(request, f"فقط {item.available_count} عدد موجود است.")
            return redirect("equipment:detail", pk=pk)
        item.available_count -= qty
        item.status = Equipment.Status.OUT if item.available_count == 0 else Equipment.Status.AVAILABLE
        msg = f"{qty} عدد «{item.name}» ثبت خروج شد."
    elif action == "return":
        item.available_count = min(item.total_count, item.available_count + qty)
        item.status = Equipment.Status.AVAILABLE if item.available_count > 0 else item.status
        msg = f"{qty} عدد «{item.name}» بازگشت داده شد."
    elif action == "broken":
        item.available_count = max(0, item.available_count - qty)
        if item.available_count == 0:
            item.status = Equipment.Status.BROKEN
        msg = f"خرابی {qty} عدد «{item.name}» ثبت شد."
    elif action == "repaired":
        item.available_count = min(item.total_count, item.available_count + qty)
        item.status = Equipment.Status.AVAILABLE if item.available_count > 0 else item.status
        msg = f"تعمیر {qty} عدد «{item.name}» ثبت شد."
    else:
        return redirect("equipment:detail", pk=pk)

    item.save(update_fields=["available_count", "status"])
    EquipmentLog.objects.create(
        equipment=item, school_class=school_class, action=action, quantity=qty,
        condition_note=note, performed_by=request.user,
    )
    log_action(request, action="update", section="Equipment", obj=item, description=msg)
    messages.success(request, msg)
    return redirect("equipment:detail", pk=pk)


@admin_required
def equipment_check_out(request, pk):
    if request.method == "POST":
        return _apply_equipment_action(request, pk, "check_out")
    return redirect("equipment:detail", pk=pk)


@admin_required
def equipment_return(request, pk):
    if request.method == "POST":
        return _apply_equipment_action(request, pk, "return")
    return redirect("equipment:detail", pk=pk)


@admin_required
def equipment_mark_broken(request, pk):
    if request.method == "POST":
        return _apply_equipment_action(request, pk, "broken")
    return redirect("equipment:detail", pk=pk)


@admin_required
def equipment_mark_repaired(request, pk):
    if request.method == "POST":
        return _apply_equipment_action(request, pk, "repaired")
    return redirect("equipment:detail", pk=pk)
