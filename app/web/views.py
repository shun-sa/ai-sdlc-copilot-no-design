# trace: FR-001, FR-002, FR-003, FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044
# trace: FR-045, NFR-SC-04, NFR-SC-05
"""Screen (SCR-001..SCR-103, SCR-901) views.

The screens call exactly the same business services as the Web API
(core.services); no business rule is implemented or duplicated here
(BR-01..BR-19, FR-026, FCN-09). Output is escaped by the Django template
engine and every updating form carries a CSRF token (NFR-SC-05).
"""

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core import constants, errors
from core.errors import AppError
from core.services import accounts, admin_orders, audit, carts, catalog, orders
from core.services.common import now
from web import messages as screen_messages

LOGIN_REQUIRED_MESSAGE = (
    "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。"
)


# trace: FR-002, NFR-SC-04
def safe_internal_path(value: str | None, default: str = "") -> str:
    """Accept only a path inside this site as a redirect target (CWE-601).

    A single leading slash is not enough: ``//host`` and ``https://host`` are
    absolute references to another origin. UI-16 / UI-17 only need internal
    paths, so anything with a host or a scheme is rejected.
    """
    candidate = (value or "").strip()
    if not candidate:
        return default
    if not url_has_allowed_host_and_scheme(candidate, allowed_hosts=None):
        return default
    if not candidate.startswith("/") or candidate.startswith("//"):
        return default
    return candidate


# trace: FR-002
def _login_redirect(request, target: str | None = None) -> HttpResponse:
    """UI-16, UI-17: go to SCR-004 and come back after a successful login."""
    messages.error(request, LOGIN_REQUIRED_MESSAGE)
    if target is None:
        target = request.get_full_path() if request.method == "GET" else request.path
    target = safe_internal_path(target, "/")
    return redirect(f"/login?{urlencode({'next': target})}")


# trace: FR-011
def _error_screen(request, title: str, message: str, status: int) -> HttpResponse:
    """SCR-901 エラー画面."""
    return render(
        request,
        "web/error.html",
        {"error_title": title, "error_message": message},
        status=status,
    )


# trace: FR-020, FR-033
def _handle_common_error(request, error: AppError) -> HttpResponse | None:
    """Authentication / permission / not found handling shared by all screens."""
    if error.code == errors.AUTHENTICATION_REQUIRED:
        return _login_redirect(request)
    if error.code == errors.PERMISSION_DENIED:
        # SCR-901-V02 権限なし
        title, message = screen_messages.ERROR_SCREEN_FORBIDDEN
        return _error_screen(request, title, message, 403)
    if error.code == errors.NOT_FOUND:
        # SCR-901-V01 対象なし（存在しない場合と他の購入者の注文を区別しない）
        title, message = screen_messages.ERROR_SCREEN_NOT_FOUND
        return _error_screen(request, title, message, 404)
    return None


# trace: FR-010, FR-011
@require_GET
def product_list(request):
    """SCR-001 商品一覧 (FR-010 + FR-011)."""
    categories = catalog.list_categories()
    context = {
        "categories": categories,
        "sort_choices": constants.ProductSort.choices,
        "selected_category_id": request.GET.get("category_id", ""),
        "keyword": request.GET.get("keyword", ""),
        "sort": request.GET.get("sort", constants.ProductSort.NEWEST),
        "page_obj": None,
        "field_errors": {},
        "condition_items": [],
        "search_failed": False,
    }
    try:
        context["page_obj"] = catalog.search_products(
            category_id=request.GET.get("category_id"),
            keyword=request.GET.get("keyword"),
            sort=request.GET.get("sort"),
            page=request.GET.get("page"),
        )
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        # SCR-001 5.1.2: 商品分類・並び順・ページの誤りは定型文と全項目の理由を
        # 表示し、商品一覧は表示しない。キーワードの文字数超過は SCR-001-OP01 の
        # 失敗時の表示を行う。
        failure = screen_messages.search_failure(
            error,
            sentence_fields={"category_id", "sort", "page"},
            overrides={"keyword": screen_messages.KEYWORD_LENGTH_MESSAGE},
        )
        context["field_errors"] = failure["field_errors"]
        context["condition_items"] = failure["items"]
        context["search_failed"] = True
        if failure["sentence"]:
            messages.error(request, failure["sentence"])
    return render(request, "web/product_list.html", context)


# trace: FR-012
@require_GET
def product_detail(request, product_id):
    """SCR-002 商品詳細."""
    try:
        detail = catalog.get_product_detail(product_id)
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise
    # SCR-002-IN01: the default 規格 is the first SKU in stock (SKU ascending);
    # SCR-002-V11 / NT02: when no SKU is in stock the controls are disabled.
    in_stock_views = [view for view in detail.skus if view.in_stock]
    return render(
        request,
        "web/product_detail.html",
        {
            "detail": detail,
            "max_quantity": constants.MAX_QUANTITY_PER_SKU,
            "all_out_of_stock": not in_stock_views,
            "default_sku_id": in_stock_views[0].sku.id if in_stock_views else None,
            "return_to": f"/products/{detail.product.id}",
        },
    )


# trace: FR-001
@require_http_methods(["GET", "POST"])
def register(request):
    """SCR-003 会員登録."""
    context = {"values": {}, "field_errors": {}}
    if request.method == "POST":
        context["values"] = {
            "email": request.POST.get("email", ""),
            "name": request.POST.get("name", ""),
        }
        try:
            accounts.register_member(
                email=request.POST.get("email"),
                password=request.POST.get("password"),
                password_confirm=request.POST.get("password_confirm"),
                name=request.POST.get("name"),
                at=now(),
            )
        except AppError as error:
            handled = _handle_common_error(request, error)
            if handled is not None:
                return handled
            context["field_errors"] = error.field_reasons()
            messages.error(request, screen_messages.register_error(error))
        else:
            messages.success(request, "会員登録が完了しました。ログインしてください。")
            return redirect("/login")
    return render(request, "web/register.html", context)


# trace: FR-002
@require_http_methods(["GET", "POST"])
def login_screen(request):
    """SCR-004 ログイン."""
    next_url = safe_internal_path(request.GET.get("next") or request.POST.get("next") or "")
    context = {"values": {"email": request.POST.get("email", "")}, "field_errors": {}, "next": next_url}
    if request.method == "POST":
        try:
            user = accounts.authenticate(
                email=request.POST.get("email"), password=request.POST.get("password"), at=now()
            )
        except AppError as error:
            context["field_errors"] = error.field_reasons()
            messages.error(request, screen_messages.login_error(error))
        else:
            django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            internal_target = safe_internal_path(next_url)
            if internal_target:
                return redirect(internal_target)
            if user.role == constants.UserRole.ADMIN:
                return redirect("/manage/orders")
            return redirect("/")
    return render(request, "web/login.html", context)


# trace: FR-003
@require_POST
def logout_screen(request):
    """SCR 共通 ログアウト (UI-20)."""
    user = request.user
    if user.is_authenticated:
        audit.record_logout(user, now())
        django_logout(request)
        messages.success(request, "ログアウトしました。")
    return redirect("/")


# trace: FR-020
@require_GET
def cart_screen(request):
    """SCR-005 カート."""
    try:
        view = carts.view_cart(request.user, now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise
    return render(
        request,
        "web/cart.html",
        {"cart": view, "max_quantity": constants.MAX_QUANTITY_PER_SKU},
    )


# trace: FR-021
@require_POST
def cart_add(request):
    """SCR-002 「カートに入れる」 (FR-021).

    A visitor is sent to SCR-004 without executing FR-021 and comes back to
    SCR-002 after a successful login (SCR-002-OP01【来訪者】, UI-17).
    """
    return_to = safe_internal_path(request.POST.get("return_to"), "/cart")
    try:
        view = carts.add_item(
            request.user,
            sku_id=request.POST.get("sku_id"),
            quantity=request.POST.get("quantity"),
            at=now(),
        )
    except AppError as error:
        if error.code == errors.AUTHENTICATION_REQUIRED:
            return _login_redirect(request, return_to)
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, screen_messages.add_to_cart_error(error))
    else:
        added = next(
            (line for line in view.lines if str(line.sku.id) == str(request.POST.get("sku_id"))),
            None,
        )
        quantity = request.POST.get("quantity", "")
        if added is not None:
            messages.success(
                request, f"カートに追加しました（{added.sku.variant_name}、{quantity}個）。"
            )
        else:  # pragma: no cover - the line always exists after a success
            messages.success(request, "カートに追加しました。")
    return redirect(return_to)


# trace: FR-022
@require_POST
def cart_change_quantity(request, cart_item_id):
    """SCR-005 数量変更 (FR-022)."""
    try:
        carts.change_quantity(
            request.user,
            cart_item_id=cart_item_id,
            quantity=request.POST.get("quantity"),
            at=now(),
        )
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, screen_messages.change_quantity_error(error))
    else:
        messages.success(request, "数量を変更しました。")
    return redirect("/cart")


# trace: FR-023
@require_POST
def cart_remove(request, cart_item_id):
    """SCR-005 明細削除 (FR-023)."""
    try:
        carts.remove_item(request.user, cart_item_id=cart_item_id, at=now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, error.message)
    else:
        messages.success(request, "カートから削除しました。")
    return redirect("/cart")


# trace: FR-024
@require_POST
def cart_apply_coupon(request):
    """SCR-005 クーポン適用 (FR-024)."""
    try:
        carts.apply_coupon(request.user, coupon_code=request.POST.get("coupon_code"), at=now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, screen_messages.coupon_error(error))
    else:
        messages.success(request, "クーポンを適用しました。")
    return redirect("/cart")


# trace: FR-025
@require_POST
def cart_clear_coupon(request):
    """SCR-005 クーポン解除 (FR-025)."""
    try:
        carts.clear_coupon(request.user, now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, error.message)
    else:
        messages.success(request, "クーポンを解除しました。")
    return redirect("/cart")


# trace: FR-030
@require_http_methods(["GET", "POST"])
def checkout(request):
    """SCR-006 注文手続き（配送先入力・確認）."""
    try:
        cart_view = carts.view_cart(request.user, now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise

    # SCR-006 表示条件: the screen is only shown while the cart has at least
    # one line; otherwise go back to SCR-005 with the 0 件 message.
    if not cart_view.lines:
        messages.error(request, screen_messages.CART_EMPTY_MESSAGE)
        return redirect("/cart")

    if request.method == "POST":
        values = {
            key: request.POST.get(key, "")
            for key in (
                "recipient_name",
                "postal_code",
                "prefecture_code",
                "address1",
                "address2",
                "phone_number",
            )
        }
    else:
        # SCR-006-IN01: 受取人氏名 starts with the signed-in buyer's name.
        values = {
            "recipient_name": request.user.name,
            "postal_code": "",
            "prefecture_code": "",
            "address1": "",
            "address2": "",
            "phone_number": "",
        }

    context = {
        "cart": cart_view,
        "prefectures": constants.PREFECTURE_CHOICES,
        "values": values,
        "field_errors": {},
        "coupon_notice": (
            screen_messages.coupon_unavailable_notice(cart_view.coupon_unavailable_reason)
            if cart_view.coupon is not None and not cart_view.coupon_applicable
            else ""
        ),
    }

    if request.method == "POST":
        try:
            order = orders.place_order(request.user, values, now())
        except AppError as error:
            handled = _handle_common_error(request, error)
            if handled is not None:
                return handled
            if error.code == errors.CART_EMPTY:
                messages.error(request, screen_messages.CART_EMPTY_MESSAGE)
                return redirect("/cart")
            context["field_errors"] = error.field_reasons()
            lines_by_sku = {
                line.sku.id: (
                    line.sku.product.product_name,
                    line.sku.variant_name,
                    line.item.quantity,
                )
                for line in cart_view.lines
            }
            messages.error(request, screen_messages.place_order_error(error, lines_by_sku))
        else:
            # 完了メッセージは SCR-007-V01（「ご注文を受け付けました。」）で表示する（MSG-02）。
            return redirect(f"/orders/{order.id}/complete")
    return render(request, "web/checkout.html", context)


# trace: FR-033
@require_GET
def order_complete(request, order_id):
    """SCR-007 注文完了."""
    try:
        order = orders.get_order(request.user, order_id=order_id)
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise
    return render(request, "web/order_complete.html", {"order": order})


# trace: FR-031
@require_http_methods(["GET", "POST"])
def payment_screen(request, order_id):
    """SCR-008 支払（模擬決済）."""
    try:
        order = orders.get_order(request.user, order_id=order_id)
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise

    # SCR-008 5.8.2: 状態が注文受付以外は本画面を表示せず SCR-010 へ遷移する。
    if not order.can_pay:
        messages.error(
            request, screen_messages.order_state_message(order.status, "支払")
        )
        return redirect(f"/orders/{order_id}")

    context = {
        "order": order,
        "instructions": constants.PaymentInstruction.choices,
        "field_errors": {},
    }
    if request.method == "POST":
        try:
            orders.pay_order(
                request.user,
                order_id=order_id,
                instruction=request.POST.get("instruction"),
                at=now(),
            )
        except AppError as error:
            handled = _handle_common_error(request, error)
            if handled is not None:
                return handled
            if error.code == errors.ORDER_STATE_INVALID:
                messages.error(request, screen_messages.order_state_error(error, "支払"))
                return redirect(f"/orders/{order_id}")
            if error.code == errors.VALIDATION_ERROR:
                # SCR-008-OP01: 模擬決済の結果の入力エラーとして表示する。
                context["field_errors"] = {
                    "instruction": [screen_messages.PAYMENT_INSTRUCTION_MESSAGE]
                }
            else:
                messages.error(request, screen_messages.payment_error(error))
            context["order"] = orders.get_order(request.user, order_id=order_id)
        else:
            messages.success(request, "支払が完了しました。")
            return redirect(f"/orders/{order_id}")

    return render(request, "web/payment.html", context)


# trace: FR-032
@require_GET
def order_history(request):
    """SCR-009 注文履歴一覧."""
    context = {"page_obj": None, "condition_items": [], "search_failed": False}
    try:
        context["page_obj"] = orders.list_orders(request.user, page=request.GET.get("page"))
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        # SCR-009 5.9.2: ページの指定誤りは定型文と項目（ページ）の理由を表示し、
        # 一覧は表示しない。
        failure = screen_messages.search_failure(error, sentence_fields={"page"})
        context["condition_items"] = failure["items"]
        context["search_failed"] = True
        messages.error(request, failure["sentence"] or error.message)
    return render(request, "web/order_history.html", context)


# trace: FR-033
@require_GET
def order_detail(request, order_id):
    """SCR-010 注文詳細."""
    try:
        order = orders.get_order(request.user, order_id=order_id)
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise
    # SCR-010-V14: 状態が支払済のとき、またはキャンセル済で支払日時があるとき。
    show_refund_notice = order.status == constants.OrderStatus.PAID or (
        order.status == constants.OrderStatus.CANCELLED and order.paid_at is not None
    )
    return render(
        request,
        "web/order_detail.html",
        {"order": order, "show_refund_notice": show_refund_notice},
    )


# trace: FR-034
@require_POST
def order_cancel(request, order_id):
    """SCR-010 「キャンセルする」 (FR-034)."""
    try:
        order = orders.cancel_order(request.user, order_id=order_id, at=now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, screen_messages.order_state_error(error, "キャンセル"))
    else:
        # SCR-010-OP02: 支払済だった注文は返金の案内を併記する。
        notice = screen_messages.REFUND_NOTICE_BUYER if order.paid_at else ""
        messages.success(request, f"注文をキャンセルしました。{notice}")
    return redirect(f"/orders/{order_id}")


# trace: FR-040
@require_GET
def admin_sku_list(request):
    """SCR-101 在庫単位一覧（管理）."""
    context = {
        "suppliers": [],
        "values": {
            "sku": request.GET.get("sku", ""),
            "product_name": request.GET.get("product_name", ""),
            "supplier_id": request.GET.get("supplier_id", ""),
            "low_stock_only": request.GET.get("low_stock_only", ""),
        },
        "page_obj": None,
        "field_errors": {},
        "condition_items": [],
        "search_failed": False,
    }
    try:
        context["suppliers"] = catalog.list_suppliers(request.user)
        context["page_obj"] = catalog.search_skus(
            request.user,
            sku=request.GET.get("sku"),
            product_name=request.GET.get("product_name"),
            supplier_id=request.GET.get("supplier_id"),
            low_stock_only=request.GET.get("low_stock_only"),
            page=request.GET.get("page"),
        )
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        # SCR-101 5.11.2: 仕入先・ページの誤りは定型文と全項目の理由を表示する。
        # その他の入力エラーは SCR-101-OP01 のとおり項目別の理由のみ。
        # いずれも一覧は表示せず、入力値は保持する。
        failure = screen_messages.search_failure(
            error, sentence_fields={"supplier_id", "page"}
        )
        context["field_errors"] = failure["field_errors"]
        context["condition_items"] = failure["items"]
        context["search_failed"] = True
        if failure["sentence"]:
            messages.error(request, failure["sentence"])
    return render(request, "web/admin_sku_list.html", context)


# trace: FR-041
@require_GET
def admin_order_list(request):
    """SCR-102 注文一覧（管理）."""
    context = {
        "statuses": constants.OrderStatus.choices,
        "values": {
            "order_number": request.GET.get("order_number", ""),
            "ordered_from": request.GET.get("ordered_from", ""),
            "ordered_to": request.GET.get("ordered_to", ""),
            "buyer_email": request.GET.get("buyer_email", ""),
            "status": request.GET.getlist("status"),
        },
        "page_obj": None,
        "field_errors": {},
        "condition_items": [],
        "search_failed": False,
    }
    try:
        context["page_obj"] = admin_orders.search_orders(
            request.user,
            order_number=request.GET.get("order_number"),
            statuses=request.GET.getlist("status"),
            ordered_from=request.GET.get("ordered_from"),
            ordered_to=request.GET.get("ordered_to"),
            buyer_email=request.GET.get("buyer_email"),
            page=request.GET.get("page"),
        )
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        # SCR-102 5.12.2: ページの指定誤りは定型文と項目（ページ）の理由を表示する。
        # 入力した検索条件の誤りは SCR-102-OP01 のとおり項目別の理由のみ。
        # いずれも一覧は表示せず、入力値は保持する。
        failure = screen_messages.search_failure(error, sentence_fields={"page"})
        context["field_errors"] = failure["field_errors"]
        context["condition_items"] = failure["items"]
        context["search_failed"] = True
        if failure["sentence"]:
            messages.error(request, failure["sentence"])
    return render(request, "web/admin_order_list.html", context)


# trace: FR-042
@require_GET
def admin_order_detail(request, order_id):
    """SCR-103 注文詳細（管理）."""
    try:
        order = admin_orders.get_order(request.user, order_id=order_id)
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        raise
    return render(request, "web/admin_order_detail.html", _admin_order_context(order))


# trace: FR-042, FR-043
def _admin_order_context(order, values=None, field_errors=None) -> dict:
    """SCR-103 の表示内容（SCR-103-V12 の返金の注意と配送伝票番号の入力値）."""
    return {
        "order": order,
        # SCR-103-V12: 状態が支払済のとき。
        "show_refund_notice": order.status == constants.OrderStatus.PAID,
        "values": values or {"tracking_number": ""},
        "field_errors": field_errors or {},
    }


# trace: FR-043
@require_POST
def admin_order_ship(request, order_id):
    """SCR-103 「出荷登録」 (FR-043)."""
    try:
        admin_orders.register_shipment(
            request.user,
            order_id=order_id,
            tracking_number=request.POST.get("tracking_number"),
            at=now(),
        )
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        if error.code == errors.VALIDATION_ERROR:
            # SCR-103-OP01: 配送伝票番号の入力エラーとして表示し、入力値を保持する。
            order = admin_orders.get_order(request.user, order_id=order_id)
            return render(
                request,
                "web/admin_order_detail.html",
                _admin_order_context(
                    order,
                    values={"tracking_number": request.POST.get("tracking_number", "")},
                    field_errors=error.field_reasons(),
                ),
            )
        messages.error(request, screen_messages.order_state_error(error, "出荷登録"))
    else:
        messages.success(request, "出荷登録しました。")
    return redirect(f"/manage/orders/{order_id}")


# trace: FR-044
@require_POST
def admin_order_deliver(request, order_id):
    """SCR-103 「配達完了登録」 (FR-044)."""
    try:
        admin_orders.register_delivery(request.user, order_id=order_id, at=now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, screen_messages.order_state_error(error, "配達完了登録"))
    else:
        messages.success(request, "配達完了を登録しました。")
    return redirect(f"/manage/orders/{order_id}")


# trace: FR-045
@require_POST
def admin_order_cancel(request, order_id):
    """SCR-103 「キャンセル」 (FR-045)."""
    try:
        admin_orders.cancel_order(request.user, order_id=order_id, at=now())
    except AppError as error:
        handled = _handle_common_error(request, error)
        if handled is not None:
            return handled
        messages.error(request, screen_messages.order_state_error(error, "キャンセル"))
    else:
        messages.success(request, "注文をキャンセルしました。在庫を戻しました。")
    return redirect(f"/manage/orders/{order_id}")


# trace: FR-012
def error_403(request, exception=None):
    """SCR-901-V02 権限なし."""
    title, message = screen_messages.ERROR_SCREEN_FORBIDDEN
    return _error_screen(request, title, message, 403)


# trace: FR-012
def error_404(request, exception=None):
    """SCR-901-V01 対象なし."""
    title, message = screen_messages.ERROR_SCREEN_NOT_FOUND
    return _error_screen(request, title, message, 404)


# trace: FR-012
def error_500(request):
    """SCR-901-V03 システムエラー."""
    title, message = screen_messages.ERROR_SCREEN_SYSTEM
    return _error_screen(request, title, message, 500)
