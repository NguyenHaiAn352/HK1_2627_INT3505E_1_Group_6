from locust import HttpUser, task, between
import random
import time
import uuid


PLATFORM_ID = "3751e23e-d004-40c9-b8af-f0923b91a945"
VOUCHER_ID = "ba564078-5590-469a-add3-13f6ca56a2ae"


class DealHunterUser(HttpUser):
    wait_time = between(2, 5)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.access_token = None
        self.refresh_token = None
        self.email = None
        self.password = None

    def auth_headers(self):
        if not self.access_token:
            return {}
        return {
            "Authorization": f"Bearer {self.access_token}"
        }

    def register(self) -> bool:
        self.email = f"loadtest-{uuid.uuid4()}@example.com"
        self.password = "LoadTestPassword123!"

        payload = {
            "email": self.email,
            "display_name": "Load Test User",
            "password": self.password,
        }

        with self.client.post(
            "/api/v1/auth/register",
            json=payload,
            name="POST /auth/register",
            catch_response=True,
        ) as response:
            if response.status_code in (200, 201):
                response.success()
                return True
            elif response.status_code == 429:
                # Rate-limited: stop here so login() doesn't fail with 401
                response.failure("Rate limited (429) during register")
                return False
            else:
                response.failure(f"Register failed: {response.status_code}")
                return False

    def login(self):
        with self.client.post(
            "/api/v1/auth/login",
            json={
                "email": self.email,
                "password": self.password,
            },
            name="POST /auth/login",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                data = response.json()
                self.access_token = data["access_token"]
                self.refresh_token = data["refresh_token"]
                response.success()
            elif response.status_code == 429:
                response.failure("Rate limited (429) during login")
            else:
                response.failure(f"Login failed: {response.status_code}")

    def on_start(self):
        # Small random delay to reduce simultaneous burst on the 10 req/min auth limit
        time.sleep(random.uniform(0, 3))

        # Only attempt login if registration actually created the user
        if self.register():
            time.sleep(random.uniform(0.5, 1.5))
            self.login()

    def on_stop(self):
        if not self.refresh_token:
            return

        self.client.post(
            "/api/v1/auth/logout",
            headers=self.auth_headers(),
            json={
                "refresh_token": self.refresh_token
            },
            name="POST /auth/logout",
        )

    # ========================
    # AUTH (10 req/min limit)
    # ========================

    @task(1)
    def refresh_token_task(self):
        if not self.refresh_token:
            return

        response = self.client.post(
            "/api/v1/auth/refresh",
            json={
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
            },
            name="POST /auth/refresh",
        )

        if response.status_code == 200:
            data = response.json()
            self.access_token = data["access_token"]
            self.refresh_token = data["refresh_token"]

    # ========================
    # VOUCHERS (30 req/min limit)
    # ========================

    @task(2)
    def list_vouchers(self):
        params = {
            "status": "ACTIVE",
            "page": random.randint(1, 5),
            "page_size": 20,
            "sort_by": random.choice([
                "created_at",
                "expiry_date",
                "discount_value",
            ]),
            "sort_order": "desc",
        }

        self.client.get(
            "/api/v1/vouchers",
            params=params,
            name="GET /vouchers",
        )

    @task(2)
    def get_voucher(self):
        self.client.get(
            f"/api/v1/vouchers/{VOUCHER_ID}",
            name="GET /vouchers/{id}",
        )

    # ========================
    # PLATFORMS
    # ========================

    @task(10)
    def list_platforms(self):
        self.client.get(
            "/api/v1/platforms",
            params={"status": "ACTIVE"},
            name="GET /platforms",
        )

    @task(10)
    def get_platform(self):
        self.client.get(
            f"/api/v1/platforms/{PLATFORM_ID}",
            name="GET /platforms/{id}",
        )

    # ========================
    # RECOMMENDATION
    # ========================

    @task(8)
    def recommend(self):
        payload = {
            "product_title": "iPhone 15 Pro Max",
            "shop_name": "Apple Official Store",
            "query": "dien thoai",
            "page_type": "PRODUCT",
            "platform_slug": "shopee",
            "cart_total": 15000000,
            "limit": 10,
            "offset": 0,
        }

        self.client.post(
            "/api/v1/recommend",
            json=payload,
            name="POST /recommend",
        )

    @task(8)
    def extension_match(self):
        payload = {
            "url": "https://shopee.vn/product/123",
            "page_type": "PRODUCT",
            "product_title": "Tai nghe Bluetooth",
            "shop_name": "Shopee Mall",
            "cart_total": 500000,
        }

        self.client.post(
            "/api/v1/extension/match-vouchers",
            json=payload,
            name="POST /extension/match-vouchers",
        )

    # ========================
    # INTERACTION
    # ========================

    @task(5)
    def create_interaction(self):
        payload = {
            "session_id": str(uuid.uuid4()),
            "voucher_id": VOUCHER_ID,
            "cart_total": 500000,
            "action_type": random.choice(
                [
                    "VIEW",
                    "COPY_CODE",
                    "CLICK_LINK",
                ]
            ),
        }

        self.client.post(
            "/api/v1/interactions",
            json=payload,
            name="POST /interactions",
        )
