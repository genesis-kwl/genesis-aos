"""
Dimsum GoGo — Google Business Profile Reviews Integration (Gap 1)
=================================================================
Fetches reviews from Google Business Profile API, detects new ones,
and feeds them into the approval_workflow.py pipeline.

OAuth 2.0 flow is structured but placeholder — actual credentials
require Jackson's Google Business Profile account access.

Flow:
  1. GoogleReviewsClient authenticates via OAuth 2.0 (placeholder)
  2. Polls Google Business Profile API for new reviews
  3. Detects unseen reviews via local tracking (seen_reviews.json)
  4. Feeds new reviews into approval_workflow.submit_review_for_approval()
  5. Approved responses are posted back via the API

Dependencies:
  pip install httpx

Environment variables (placeholder until Jackson grants access):
  GOOGLE_CLIENT_ID        — OAuth 2.0 client ID
  GOOGLE_CLIENT_SECRET    — OAuth 2.0 client secret
  GOOGLE_REFRESH_TOKEN    — OAuth 2.0 refresh token (obtained after initial auth)
  GOOGLE_ACCOUNT_ID       — Google Business Profile account ID
  GOOGLE_LOCATION_ID      — Google Business Profile location ID
"""

import os
import json
import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx

from approval_workflow import (
    Review,
    ReviewPlatform,
    DraftResponse,
    ApprovalStatus,
    submit_review_for_approval,
    post_response_to_google,
    _append_log,
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
GOOGLE_ACCOUNT_ID = os.environ.get("GOOGLE_ACCOUNT_ID", "")
GOOGLE_LOCATION_ID = os.environ.get("GOOGLE_LOCATION_ID", "")

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SEEN_REVIEWS_FILE = DATA_DIR / "seen_reviews.json"
TOKEN_CACHE_FILE = DATA_DIR / "google_token_cache.json"

# Google Business Profile API base URL
GBP_API_BASE = "https://mybusiness.googleapis.com/v4"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"

# Polling interval (seconds)
DEFAULT_POLL_INTERVAL = 300  # 5 minutes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
log = logging.getLogger("dimsum.google_reviews")


# ---------------------------------------------------------------------------
# OAuth 2.0 — Token Management
# ---------------------------------------------------------------------------

class OAuthTokenManager:
    """
    Manages Google OAuth 2.0 tokens for Google Business Profile API access.

    Initial setup requires Jackson to:
    1. Go through OAuth consent flow to authorize the app
    2. Exchange the authorization code for access + refresh tokens
    3. Set GOOGLE_REFRESH_TOKEN env var

    This class handles token refresh after initial setup.
    """

    def __init__(
        self,
        client_id: str = GOOGLE_CLIENT_ID,
        client_secret: str = GOOGLE_CLIENT_SECRET,
        refresh_token: str = GOOGLE_REFRESH_TOKEN,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self._access_token: Optional[str] = None
        self._token_expiry: float = 0

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.refresh_token)

    def get_auth_url(self) -> str:
        """
        Generate the OAuth 2.0 authorization URL for Jackson to visit.
        This is the first step — Jackson clicks, authorizes, gets a code.
        """
        scopes = "https://www.googleapis.com/auth/business.manage"
        return (
            f"https://accounts.google.com/o/oauth2/v2/auth?"
            f"client_id={self.client_id}&"
            f"redirect_uri=urn:ietf:wg:oauth:2.0:oob&"
            f"response_type=code&"
            f"scope={scopes}&"
            f"access_type=offline&"
            f"prompt=consent"
        )

    async def exchange_code(self, auth_code: str) -> dict:
        """
        Exchange the authorization code for access + refresh tokens.
        Called once after Jackson completes the OAuth consent flow.

        Returns dict with access_token, refresh_token, expires_in.
        """
        async with httpx.AsyncClient() as client:
            resp = await client.post(OAUTH_TOKEN_URL, data={
                "code": auth_code,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": "urn:ietf:wg:oauth:2.0:oob",
                "grant_type": "authorization_code",
            })
            resp.raise_for_status()
            tokens = resp.json()

        self._access_token = tokens["access_token"]
        self._token_expiry = time.time() + tokens.get("expires_in", 3600) - 60
        self.refresh_token = tokens.get("refresh_token", self.refresh_token)

        # Cache tokens locally
        TOKEN_CACHE_FILE.write_text(json.dumps({
            "refresh_token": self.refresh_token,
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2))

        log.info("OAuth tokens obtained and cached")
        return tokens

    async def get_access_token(self) -> str:
        """
        Get a valid access token, refreshing if expired.
        """
        if self._access_token and time.time() < self._token_expiry:
            return self._access_token

        if not self.is_configured:
            raise RuntimeError(
                "Google OAuth not configured. Set GOOGLE_CLIENT_ID, "
                "GOOGLE_CLIENT_SECRET, and GOOGLE_REFRESH_TOKEN."
            )

        async with httpx.AsyncClient() as client:
            resp = await client.post(OAUTH_TOKEN_URL, data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            })
            resp.raise_for_status()
            data = resp.json()

        self._access_token = data["access_token"]
        self._token_expiry = time.time() + data.get("expires_in", 3600) - 60
        log.info("OAuth access token refreshed")
        return self._access_token

    def get_auth_headers(self) -> dict:
        """Synchronous helper — only valid if token was recently fetched."""
        if not self._access_token:
            raise RuntimeError("No access token available. Call get_access_token() first.")
        return {"Authorization": f"Bearer {self._access_token}"}


# ---------------------------------------------------------------------------
# Google Business Profile Reviews Client
# ---------------------------------------------------------------------------

class GoogleReviewsClient:
    """
    Client for Google Business Profile API — review fetching and response posting.

    API Reference:
      - List reviews:  GET /v4/accounts/{account}/locations/{location}/reviews
      - Get review:    GET /v4/accounts/{account}/locations/{location}/reviews/{review}
      - Reply:         PUT /v4/accounts/{account}/locations/{location}/reviews/{review}/reply
      - Delete reply:  DELETE /v4/accounts/{account}/locations/{location}/reviews/{review}/reply
    """

    def __init__(
        self,
        token_manager: OAuthTokenManager,
        account_id: str = GOOGLE_ACCOUNT_ID,
        location_id: str = GOOGLE_LOCATION_ID,
    ):
        self.token_manager = token_manager
        self.account_id = account_id
        self.location_id = location_id
        self._seen_review_ids: set[str] = set()
        self._load_seen_reviews()

    def _load_seen_reviews(self):
        if SEEN_REVIEWS_FILE.exists():
            data = json.loads(SEEN_REVIEWS_FILE.read_text())
            self._seen_review_ids = set(data.get("seen_ids", []))
            log.info("Loaded %d seen review IDs", len(self._seen_review_ids))

    def _save_seen_reviews(self):
        SEEN_REVIEWS_FILE.write_text(json.dumps({
            "seen_ids": sorted(self._seen_review_ids),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2))

    @property
    def _base_path(self) -> str:
        return f"{GBP_API_BASE}/accounts/{self.account_id}/locations/{self.location_id}"

    async def fetch_reviews(self, page_size: int = 50) -> list[dict]:
        """
        Fetch reviews from Google Business Profile API.
        Returns raw review dicts from the API response.
        """
        token = await self.token_manager.get_access_token()
        headers = {"Authorization": f"Bearer {token}"}

        reviews = []
        next_page_token = None

        async with httpx.AsyncClient() as client:
            while True:
                params = {"pageSize": page_size}
                if next_page_token:
                    params["pageToken"] = next_page_token

                resp = await client.get(
                    f"{self._base_path}/reviews",
                    headers=headers,
                    params=params,
                )
                resp.raise_for_status()
                data = resp.json()

                reviews.extend(data.get("reviews", []))
                next_page_token = data.get("nextPageToken")

                if not next_page_token:
                    break

        log.info("Fetched %d reviews from Google Business Profile", len(reviews))
        return reviews

    def parse_review(self, raw: dict) -> Review:
        """
        Convert a raw Google Business Profile API review dict into our Review model.

        Google review format:
        {
            "reviewId": "...",
            "reviewer": {"displayName": "..."},
            "starRating": "FIVE",  # ONE, TWO, THREE, FOUR, FIVE
            "comment": "...",
            "createTime": "2026-03-25T10:00:00Z",
            "reviewReply": {"comment": "...", "updateTime": "..."}  # if replied
        }
        """
        star_map = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}

        return Review(
            review_id=raw["reviewId"],
            platform=ReviewPlatform.GOOGLE,
            author=raw.get("reviewer", {}).get("displayName", "Anonymous"),
            rating=star_map.get(raw.get("starRating", "FIVE"), 5),
            text=raw.get("comment", ""),
            timestamp=raw.get("createTime", datetime.now(timezone.utc).isoformat()),
            language="en",
        )

    def filter_new_reviews(self, raw_reviews: list[dict]) -> list[dict]:
        """
        Filter out already-seen reviews and reviews that already have replies.
        Returns only new, unreplied reviews.
        """
        new = []
        for r in raw_reviews:
            review_id = r.get("reviewId", "")
            if review_id in self._seen_review_ids:
                continue
            if r.get("reviewReply"):
                # Already replied — mark as seen but don't process
                self._seen_review_ids.add(review_id)
                continue
            new.append(r)

        if new:
            log.info("Found %d new unreplied reviews", len(new))
        return new

    def mark_seen(self, review_id: str):
        """Mark a review as seen so it won't be processed again."""
        self._seen_review_ids.add(review_id)
        self._save_seen_reviews()

    async def post_reply(self, review_id: str, reply_text: str) -> bool:
        """
        Post a reply to a Google review.

        PUT /v4/accounts/{account}/locations/{location}/reviews/{review}/reply
        Body: {"comment": "reply text"}
        """
        token = await self.token_manager.get_access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient() as client:
            resp = await client.put(
                f"{self._base_path}/reviews/{review_id}/reply",
                headers=headers,
                json={"comment": reply_text},
            )

        if resp.status_code in (200, 201):
            log.info("Reply posted to review %s", review_id)
            _append_log({
                "event": "google_reply_posted",
                "review_id": review_id,
                "reply_length": len(reply_text),
            })
            return True
        else:
            log.error(
                "Failed to post reply to review %s: %s %s",
                review_id, resp.status_code, resp.text,
            )
            return False


# ---------------------------------------------------------------------------
# Review Monitor — polls for new reviews and feeds into approval workflow
# ---------------------------------------------------------------------------

class ReviewMonitor:
    """
    Continuous monitor that polls Google Business Profile for new reviews,
    generates AI draft responses, and sends them through the Telegram
    approval workflow.
    """

    def __init__(
        self,
        client: GoogleReviewsClient,
        poll_interval: int = DEFAULT_POLL_INTERVAL,
        use_mock: bool = False,
    ):
        self.client = client
        self.poll_interval = poll_interval
        self.use_mock = use_mock
        self._running = False

    async def check_once(self) -> list[DraftResponse]:
        """
        Single poll cycle: fetch reviews → filter new → submit to approval.
        Returns list of DraftResponse objects created.
        """
        if self.use_mock:
            raw_reviews = get_mock_reviews()
        else:
            raw_reviews = await self.client.fetch_reviews()

        new_reviews = self.client.filter_new_reviews(raw_reviews)
        drafts = []

        for raw in new_reviews:
            review = self.client.parse_review(raw)
            log.info(
                "Processing new review: %s by %s (%d stars)",
                review.review_id, review.author, review.rating,
            )

            try:
                draft = await submit_review_for_approval(review)
                drafts.append(draft)
                self.client.mark_seen(review.review_id)
                log.info("Draft %s created for review %s", draft.draft_id, review.review_id)
            except Exception as e:
                log.error("Failed to process review %s: %s", review.review_id, e)
                _append_log({
                    "event": "review_processing_failed",
                    "review_id": review.review_id,
                    "error": str(e),
                })

        if drafts:
            log.info("Processed %d new reviews in this cycle", len(drafts))
        return drafts

    async def run(self):
        """
        Continuous polling loop. Runs until stopped.
        """
        self._running = True
        log.info(
            "Review monitor started (interval=%ds, mock=%s)",
            self.poll_interval, self.use_mock,
        )

        while self._running:
            try:
                await self.check_once()
            except Exception as e:
                log.error("Monitor cycle failed: %s", e)

            await asyncio.sleep(self.poll_interval)

    def stop(self):
        self._running = False
        log.info("Review monitor stopping")


# ---------------------------------------------------------------------------
# Enhanced post_response_to_google — real API implementation
# ---------------------------------------------------------------------------

async def post_approved_response(
    client: GoogleReviewsClient,
    review: Review,
    response_text: str,
) -> bool:
    """
    Post an approved response to Google Business Profile.
    This replaces the placeholder in approval_workflow.py with a real API call.
    """
    if not client.token_manager.is_configured:
        log.warning(
            "Google OAuth not configured — logging response for review %s "
            "but not posting to API", review.review_id,
        )
        _append_log({
            "event": "response_logged_not_posted",
            "review_id": review.review_id,
            "reason": "oauth_not_configured",
            "response_text": response_text,
        })
        return False

    return await client.post_reply(review.review_id, response_text)


# ---------------------------------------------------------------------------
# Mock Data — for end-to-end testing without Google API access
# ---------------------------------------------------------------------------

MOCK_REVIEWS = [
    {
        "reviewId": "mock_review_001",
        "reviewer": {"displayName": "Sarah L."},
        "starRating": "FIVE",
        "comment": (
            "Best dim sum in Chinatown! The har gow was perfectly translucent "
            "and the siu mai was packed with flavor. Service was quick and friendly. "
            "We'll definitely be back!"
        ),
        "createTime": "2026-03-25T14:30:00Z",
    },
    {
        "reviewId": "mock_review_002",
        "reviewer": {"displayName": "Mike T."},
        "starRating": "FOUR",
        "comment": (
            "Really good food, especially the turnip cake and the egg tarts. "
            "Got a bit crowded around noon but that's expected for a place this popular. "
            "Prices are reasonable for the quality."
        ),
        "createTime": "2026-03-25T16:45:00Z",
    },
    {
        "reviewId": "mock_review_003",
        "reviewer": {"displayName": "Jennifer K."},
        "starRating": "THREE",
        "comment": (
            "Food was decent but the wait was long. We were told 20 minutes but ended up "
            "waiting over 40. Once seated, the shrimp dumplings and roast pork buns were good. "
            "Would come back on a less busy day."
        ),
        "createTime": "2026-03-26T11:00:00Z",
    },
    {
        "reviewId": "mock_review_004",
        "reviewer": {"displayName": "David Chen"},
        "starRating": "FIVE",
        "comment": (
            "We ordered the catering package for our company event (30 people) and it was "
            "absolutely perfect. Jackson helped us customize the menu for dietary restrictions. "
            "Everyone raved about the food. The glutinous rice in lotus leaf was the star!"
        ),
        "createTime": "2026-03-26T09:15:00Z",
    },
    {
        "reviewId": "mock_review_005",
        "reviewer": {"displayName": "Amy Rodriguez"},
        "starRating": "TWO",
        "comment": (
            "Disappointed with our visit. The chicken feet were overcooked and the congee was "
            "lukewarm. When we mentioned it to the waiter, they just shrugged. Expected more "
            "from a Michelin-recommended spot."
        ),
        "createTime": "2026-03-26T13:20:00Z",
    },
]


def get_mock_reviews() -> list[dict]:
    """Return mock review data for testing without Google API access."""
    return MOCK_REVIEWS.copy()


# ---------------------------------------------------------------------------
# End-to-end test — mock reviews through the full pipeline
# ---------------------------------------------------------------------------

async def run_e2e_test():
    """
    End-to-end test using mock reviews:
    1. Create mock Google reviews
    2. Feed through GoogleReviewsClient.parse_review()
    3. Filter new reviews
    4. Generate AI draft responses
    5. Connect to approval_workflow.py (draft generation + persistence)
    6. Verify drafts are created and saved

    Does NOT require Telegram bot or Google API credentials.
    Prints results to stdout for verification.
    """
    print("=" * 60)
    print("DIMSUM GOGO — Google Reviews E2E Test")
    print("=" * 60)

    # Step 1: Create token manager (unconfigured — placeholder mode)
    token_mgr = OAuthTokenManager(client_id="", client_secret="", refresh_token="")
    print(f"\n[1] OAuth configured: {token_mgr.is_configured}")
    print("    (Expected: False — placeholder mode)")

    # Step 2: Create client
    client = GoogleReviewsClient(
        token_manager=token_mgr,
        account_id="test_account",
        location_id="test_location",
    )
    print(f"\n[2] GoogleReviewsClient created")
    print(f"    Seen reviews loaded: {len(client._seen_review_ids)}")

    # Step 3: Get mock reviews
    mock_reviews = get_mock_reviews()
    print(f"\n[3] Mock reviews loaded: {len(mock_reviews)}")

    # Step 4: Filter new reviews
    new_reviews = client.filter_new_reviews(mock_reviews)
    print(f"\n[4] New reviews to process: {len(new_reviews)}")

    # Step 5: Parse and process each review
    print(f"\n[5] Processing reviews through approval workflow...")
    print("-" * 60)

    results = []
    for raw in new_reviews:
        review = client.parse_review(raw)
        print(f"\n  Review: {review.review_id}")
        print(f"  Author: {review.author}")
        print(f"  Rating: {'⭐' * review.rating}{'☆' * (5 - review.rating)}")
        print(f"  Text:   {review.text[:80]}...")

        # Generate draft (uses placeholder AI engine — no Telegram send)
        from approval_workflow import generate_response_draft, _load_draft, generate_draft_id

        draft = await generate_response_draft(review)
        client.mark_seen(review.review_id)

        print(f"  Draft:  {draft.draft_id}")
        print(f"  Status: {draft.status.value}")
        print(f"  Response: {draft.draft_text[:80]}...")

        # Verify draft was persisted
        loaded = _load_draft(draft.draft_id)
        persisted = loaded is not None
        print(f"  Persisted: {persisted}")

        results.append({
            "review_id": review.review_id,
            "author": review.author,
            "rating": review.rating,
            "draft_id": draft.draft_id,
            "status": draft.status.value,
            "persisted": persisted,
        })

    # Step 6: Test post_approved_response (should log but not post — no OAuth)
    print(f"\n[6] Testing response posting (OAuth not configured — should log only)...")
    test_review = client.parse_review(mock_reviews[0])
    posted = await post_approved_response(client, test_review, "Thank you, Sarah!")
    print(f"    Posted to API: {posted} (Expected: False — OAuth placeholder)")

    # Step 7: Verify seen_reviews tracking
    print(f"\n[7] Seen reviews tracking:")
    print(f"    Tracked: {len(client._seen_review_ids)} reviews")
    print(f"    File exists: {SEEN_REVIEWS_FILE.exists()}")

    # Step 8: Second run — should find zero new reviews
    new_reviews_2nd = client.filter_new_reviews(mock_reviews)
    print(f"\n[8] Second run (dedup test):")
    print(f"    New reviews: {len(new_reviews_2nd)} (Expected: 0)")

    # Summary
    print("\n" + "=" * 60)
    print("E2E TEST RESULTS")
    print("=" * 60)

    all_passed = True
    checks = [
        ("Mock reviews loaded", len(mock_reviews) == 5),
        ("All reviews processed", len(results) == 5),
        ("All drafts persisted", all(r["persisted"] for r in results)),
        ("Dedup works (0 on 2nd run)", len(new_reviews_2nd) == 0),
        ("OAuth placeholder mode", not token_mgr.is_configured),
        ("Post blocked without OAuth", not posted),
        ("Seen reviews tracked", len(client._seen_review_ids) == 5),
    ]

    for name, passed in checks:
        status = "PASS" if passed else "FAIL"
        if not passed:
            all_passed = False
        print(f"  [{status}] {name}")

    print(f"\nOVERALL: {'PASS' if all_passed else 'FAIL'}")
    print("=" * 60)

    # Write test results to file
    test_result = {
        "test": "google_reviews_e2e",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": {name: passed for name, passed in checks},
        "overall": "PASS" if all_passed else "FAIL",
        "reviews_processed": results,
    }
    result_path = DATA_DIR / "e2e_test_result.json"
    result_path.write_text(json.dumps(test_result, indent=2, ensure_ascii=False))
    print(f"\nResults written to: {result_path}")

    return all_passed


# ---------------------------------------------------------------------------
# CLI entry points
# ---------------------------------------------------------------------------

def run_monitor(mock: bool = False, interval: int = DEFAULT_POLL_INTERVAL):
    """
    Run the review monitor (continuous polling).

    Usage:
        # Mock mode (testing):
        python google_reviews.py monitor --mock

        # Production (requires OAuth setup):
        GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... GOOGLE_REFRESH_TOKEN=... \
        GOOGLE_ACCOUNT_ID=... GOOGLE_LOCATION_ID=... \
        python google_reviews.py monitor
    """
    token_mgr = OAuthTokenManager()
    client = GoogleReviewsClient(token_manager=token_mgr)
    monitor = ReviewMonitor(client, poll_interval=interval, use_mock=mock)

    asyncio.run(monitor.run())


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "monitor":
        mock = "--mock" in sys.argv
        run_monitor(mock=mock)
    else:
        # Default: run E2E test
        result = asyncio.run(run_e2e_test())
        sys.exit(0 if result else 1)
