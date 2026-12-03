"""クーポンの割引額の計算。

`/cart/coupon`（プレビュー）・`GET /cart` と、`/orders`（確定）から呼び出す。
現行の版で扱うのは、定額・定率の割引額の求め方と、1回の割引の上限（割引上限額）だけ。
"""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Coupon


def utcnow() -> datetime:
    """DBに保存された日時（naive UTC）と比較できる現在時刻を返す。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def find_coupon(db: Session, code: str) -> Coupon:
    coupon = db.query(Coupon).filter(Coupon.code == code).first()
    if coupon is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="クーポンが見つかりません"
        )
    return coupon


def calc_eligible_subtotal(cart_items, coupon: Coupon) -> int:
    """割引の計算のもとになる金額（割引対象額）を求める。現行の版では小計と同じ。"""
    return sum(item.product.price * item.quantity for item in cart_items)


def calc_discount(coupon: Coupon, eligible_subtotal: int) -> int:
    """割引額を求める。"""
    if coupon.type == "fixed":
        return coupon.value

    discount = round(eligible_subtotal * coupon.value / 100)
    return min(discount, coupon.max_discount_amount or 0)


def evaluate(db: Session, cart_items, code: str) -> tuple[Coupon, int, int]:
    """プレビューの割引額を求め、(クーポン, 割引対象額, 割引額) を返す。"""
    coupon = find_coupon(db, code)
    eligible_subtotal = calc_eligible_subtotal(cart_items, coupon)
    return coupon, eligible_subtotal, calc_discount(coupon, eligible_subtotal)


def evaluate_for_checkout(db: Session, cart_items, code: str) -> tuple[Coupon, int, int]:
    """注文確定のときに割引額を求め直し、(クーポン, 割引対象額, 割引額) を返す。

    注文に記録する割引額は、この値である。
    """
    coupon = find_coupon(db, code)
    eligible_subtotal = calc_eligible_subtotal(cart_items, coupon)
    if coupon.type == "fixed":
        discount = min(coupon.value, eligible_subtotal)
    else:
        discount = eligible_subtotal * coupon.value // 100
        discount = min(discount, coupon.max_discount_amount or 0)
    return coupon, eligible_subtotal, discount
