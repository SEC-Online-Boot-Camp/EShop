import pytest


def add_product(client, auth_headers, make_product, price, quantity=1):
    """指定した単価の商品を作り、カートに入れる。"""
    product = make_product(price=price)
    client.post(
        "/cart/items",
        json={"product_id": product.id, "quantity": quantity},
        headers=auth_headers,
    )
    return product


class TestApplyCoupon:
    def test_apply_percentage_coupon_previews_discount(
        self, client, auth_headers, cart_with_items, sample_coupon
    ):
        """CPN-01 定率クーポンを適用すると、小計×割合の割引額がプレビューされる。"""
        response = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["coupon_code"] == "SPRING10"
        assert body["eligible_subtotal"] == 4000
        assert body["discount_amount"] == 400
        assert body["subtotal"] == 4000
        assert body["total"] == 3600

    def test_apply_fixed_coupon_previews_discount(
        self, client, auth_headers, cart_with_items, fixed_coupon
    ):
        """CPN-02 定額クーポンを適用すると、クーポンの値の割引額がプレビューされる。"""
        response = client.post(
            "/cart/coupon", json={"coupon_code": "FLAT500"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["coupon_code"] == "FLAT500"
        assert body["eligible_subtotal"] == 4000
        assert body["discount_amount"] == 500
        assert body["subtotal"] == 4000
        assert body["total"] == 3500


class TestMaxDiscountAmountBoundary:
    def test_percentage_discount_one_yen_below_max_is_applied_as_is(
        self, client, auth_headers, make_product, sample_coupon
    ):
        """CPN-04 定率の割引額が割引上限額より1円少ないときは、そのまま割引される。"""
        add_product(client, auth_headers, make_product, 9990)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 999
        assert body["subtotal"] == 9990
        assert body["total"] == 8991

    def test_percentage_discount_at_exact_max_is_applied_as_is(
        self, client, auth_headers, make_product, sample_coupon
    ):
        """CPN-05 定率の割引額が割引上限額ちょうどなら、そのまま割引される。"""
        add_product(client, auth_headers, make_product, 10000)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 1000
        assert body["subtotal"] == 10000
        assert body["total"] == 9000

    def test_percentage_discount_one_yen_above_max_is_capped(
        self, client, auth_headers, make_product, sample_coupon
    ):
        """CPN-06 定率の割引額が割引上限額を1円超えるときは、上限額で止まる。"""
        add_product(client, auth_headers, make_product, 10010)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 1000
        assert body["subtotal"] == 10010
        assert body["total"] == 9010


class TestPercentageDiscountRounding:
    def test_percentage_discount_fraction_is_truncated(
        self, client, auth_headers, make_product, sample_coupon
    ):
        """CPN-07 定率の割引額に円未満の端数が出るときは、切り捨てる。"""
        add_product(client, auth_headers, make_product, 5007)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 500
        assert body["subtotal"] == 5007
        assert body["total"] == 4507


class TestNoMaxDiscountAmount:
    def test_percentage_coupon_without_max_is_not_capped(
        self, client, auth_headers, cart_with_items, unlimited_coupon
    ):
        """CPN-08 割引上限額が設定されていない（null）定率クーポンは、上限で抑えずに割引される。"""
        response = client.post(
            "/cart/coupon", json={"coupon_code": "WELCOME5"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["eligible_subtotal"] == 4000
        assert body["discount_amount"] == 200
        assert body["subtotal"] == 4000
        assert body["total"] == 3800

    def test_checkout_with_coupon_without_max_records_discount(
        self, client, auth_headers, cart_with_items, unlimited_coupon
    ):
        """CPN-09 割引上限額が設定されていないクーポンで確定すると、上限で抑えない割引額が注文に写し取られる。"""
        applied = client.post(
            "/cart/coupon", json={"coupon_code": "WELCOME5"}, headers=auth_headers
        )
        assert applied.status_code == 200  # 前提の適用が通っていることを先に確かめる
        assert applied.json()["total"] == 3800

        response = client.post(
            "/orders", json={"expected_total": 3800}, headers=auth_headers
        )

        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == 4000
        assert body["coupon_code"] == "WELCOME5"
        assert body["discount_amount"] == 200


class TestFixedDiscountDoesNotExceedSubtotal:
    def test_fixed_discount_one_yen_above_subtotal_stops_at_subtotal(
        self, client, auth_headers, make_product, fixed_coupon
    ):
        """CPN-10 定額クーポンの値が小計を1円超えるときは、割引額は小計で止まり、合計は0円になる。"""
        add_product(client, auth_headers, make_product, 499)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "FLAT500"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 499
        assert body["subtotal"] == 499
        assert body["total"] == 0

    def test_fixed_discount_at_exact_subtotal(
        self, client, auth_headers, make_product, fixed_coupon
    ):
        """CPN-11 定額クーポンの値が小計ちょうどなら、そのまま割引され、合計は0円になる。"""
        add_product(client, auth_headers, make_product, 500)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "FLAT500"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 500
        assert body["subtotal"] == 500
        assert body["total"] == 0

    def test_fixed_discount_one_yen_below_subtotal(
        self, client, auth_headers, make_product, fixed_coupon
    ):
        """CPN-12 定額クーポンの値が小計より1円少ないときは、そのまま割引される。"""
        add_product(client, auth_headers, make_product, 501)

        response = client.post(
            "/cart/coupon", json={"coupon_code": "FLAT500"}, headers=auth_headers
        )

        assert response.status_code == 200
        body = response.json()
        assert body["discount_amount"] == 500
        assert body["subtotal"] == 501
        assert body["total"] == 1


class TestReapplyAndRemoveCoupon:
    def test_reapplying_switches_to_new_coupon(
        self, client, auth_headers, cart_with_items, sample_coupon, unlimited_coupon
    ):
        """CPN-13 適用中に別のクーポンを適用すると、新しいクーポンに切り替わる。"""
        client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )
        client.post(
            "/cart/coupon", json={"coupon_code": "WELCOME5"}, headers=auth_headers
        )

        response = client.get("/cart", headers=auth_headers)

        assert response.status_code == 200
        body = response.json()
        assert body["applied_coupon_code"] == "WELCOME5"
        assert body["discount_amount"] == 200
        assert body["subtotal"] == 4000
        assert body["total"] == 3800

    def test_removing_coupon_cancels_discount(
        self, client, auth_headers, cart_with_items, sample_coupon
    ):
        """CPN-14 適用中のクーポンを外すと、割引されなくなる。"""
        client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        response = client.delete("/cart/coupon", headers=auth_headers)

        assert response.status_code == 200
        body = response.json()
        assert body["applied_coupon_code"] is None
        assert body["discount_amount"] == 0
        assert body["subtotal"] == 4000
        assert body["total"] == 4000


class TestApplyCouponFailure:
    def test_apply_unknown_coupon_returns_404(
        self, client, auth_headers, cart_with_items
    ):
        """CPN-15 存在しないコードのクーポンは、適用できない。"""
        response = client.post(
            "/cart/coupon", json={"coupon_code": "NOSUCHCODE"}, headers=auth_headers
        )

        assert response.status_code == 404

    @pytest.mark.skip(
        reason="暫定：失敗した適用のあとのカートの状態は基本設計書に書かれていないが、7章でカートに記録するのはクーポンが見つかった場合だけなので、もとのクーポンが残るとした"
    )
    def test_failed_apply_keeps_previously_applied_coupon(
        self, client, auth_headers, cart_with_items, sample_coupon
    ):
        """CPN-17 適用中のクーポンがあるときに別のコードの適用に失敗しても、もとのクーポンは外れない。"""
        # 暫定：失敗した適用のあとのカートの状態は基本設計書に書かれていない。
        # 7章でカートに記録するのはクーポンが見つかった場合だけなので、もとのクーポンが残ることを
        # 暫定値にしている（試験観点シート CPN-17）。
        client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )
        failed = client.post(
            "/cart/coupon", json={"coupon_code": "NOSUCHCODE"}, headers=auth_headers
        )
        assert failed.status_code == 404

        response = client.get("/cart", headers=auth_headers)

        assert response.status_code == 200
        body = response.json()
        assert body["applied_coupon_code"] == "SPRING10"
        assert body["discount_amount"] == 400
        assert body["total"] == 3600

    @pytest.mark.skip(
        reason="未決：空のカートにクーポンを適用したとき、200（割引額0円）と400（カートが空）のどちらを返すかを基本設計書が定めていない"
    )
    def test_apply_coupon_to_empty_cart(self, client, auth_headers, sample_coupon):
        """CPN-18 空のカートにクーポンを適用する。"""
        response = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        # 期待ステータスが決まったら、どちらか一方に絞る
        assert response.status_code in (200, 400)


class TestCheckoutWithCoupon:
    def test_checkout_with_coupon_records_coupon_and_discount(
        self, client, auth_headers, cart_with_items, sample_coupon
    ):
        """CPN-03 クーポンを適用したカートで注文を確定すると、クーポンと割引額が注文に写し取られる。"""
        applied = client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )
        assert applied.status_code == 200  # 前提の適用が通っていることを先に確かめる

        response = client.post(
            "/orders", json={"expected_total": 3600}, headers=auth_headers
        )

        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "confirmed"
        assert body["subtotal"] == 4000
        assert body["coupon_code"] == "SPRING10"
        assert body["discount_amount"] == 400
        assert len(body["items"]) == 1
        item = body["items"][0]
        assert item["unit_price"] == 1000
        assert item["quantity"] == 4

    def test_checkout_rejected_when_expected_total_differs(
        self, client, auth_headers, cart_with_items, sample_coupon
    ):
        """CPN-16 確定のときに、expected_total が求め直した合計と違えば、確定しない。"""
        client.post(
            "/cart/coupon", json={"coupon_code": "SPRING10"}, headers=auth_headers
        )

        response = client.post(
            "/orders", json={"expected_total": 4000}, headers=auth_headers
        )

        assert response.status_code == 422
        cart = client.get("/cart", headers=auth_headers).json()
        assert cart["subtotal"] == 4000
        assert cart["applied_coupon_code"] == "SPRING10"


class TestRegression:
    def test_checkout_without_coupon_has_no_coupon_and_zero_discount(
        self, client, auth_headers, sample_product
    ):
        """ORD-01 回帰 クーポンを使わずに注文を確定すると、coupon_code は null、discount_amount は0になる。"""
        client.post(
            "/cart/items",
            json={"product_id": sample_product.id, "quantity": 2},
            headers=auth_headers,
        )

        response = client.post("/orders", headers=auth_headers)

        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == 2000
        assert body["status"] == "confirmed"
        assert body["coupon_code"] is None
        assert body["discount_amount"] == 0
