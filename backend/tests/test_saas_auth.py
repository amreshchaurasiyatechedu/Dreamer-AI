import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import _parse_cors_origins, app
from app.config import settings
from app.auth import verify_password
from app.models import (
    CaptionSegment,
    MediaFile,
    PaymentEvent,
    Subscription,
    SubscriptionPlan,
    UsageRecord,
    User,
)
from app.schemas import CaptionStyle
from app.services.usage import (
    ensure_export_allowed,
    ensure_transcription_allowed,
    record_usage,
)


class SaaSAuthApiTests(unittest.TestCase):
    def setUp(self):
        app.state.limiter.reset()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.Session() as session:
            session.add(SubscriptionPlan(
                id=str(uuid4()),
                key="free",
                name="Free",
                price_minor=0,
                currency="INR",
                interval="month",
                limits={
                    "monthly_video_minutes": 30,
                    "max_upload_mb": 250,
                    "storage_mb": 1024,
                    "max_resolution": 720,
                    "max_fps": 30,
                    "monthly_exports": 1,
                    "ai_transcriptions": 5,
                    "templates": 4,
                },
                active=True,
            ))
            session.add(SubscriptionPlan(
                id=str(uuid4()),
                key="starter",
                name="Starter",
                price_minor=999,
                currency="INR",
                interval="month",
                limits={
                    "monthly_video_minutes": 120,
                    "max_upload_mb": 1024,
                    "storage_mb": 10240,
                    "max_resolution": 1080,
                    "max_fps": 60,
                    "monthly_exports": 50,
                    "ai_transcriptions": 30,
                    "templates": 10,
                },
                active=True,
            ))
            session.commit()

        def override_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)
        response = self.client.get("/api/auth/csrf")
        self.assertEqual(response.status_code, 200)
        self.csrf = response.json()["csrf_token"]

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _register(self, email):
        response = self.client.post(
            "/api/auth/register",
            headers={"X-CSRF-Token": self.csrf},
            json={
                "email": email,
                "password": "correct horse battery staple",
                "display_name": "Studio User",
                "terms_accepted": True,
            },
        )
        if response.status_code == 201:
            self.csrf = response.json()["csrf_token"]
        return response

    def test_cors_allows_both_local_frontend_origins(self):
        response = self.client.options(
            "/api/auth/login",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-csrf-token",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "http://127.0.0.1:5173",
        )
        self.assertEqual(response.headers.get("access-control-allow-credentials"), "true")
        self.assertEqual(
            _parse_cors_origins(
                "http://localhost:5173, http://127.0.0.1:5173/, https://studio.example.com"
            ),
            ["http://localhost:5173", "http://127.0.0.1:5173", "https://studio.example.com"],
        )

    def test_cors_rejects_wildcard_with_credentialed_sessions(self):
        with self.assertRaisesRegex(RuntimeError, "wildcard origins are not allowed"):
            _parse_cors_origins("*")

    def test_registration_requires_terms_acceptance(self):
        response = self.client.post(
            "/api/auth/register",
            headers={"X-CSRF-Token": self.csrf},
            json={
                "email": "no-consent@example.com",
                "password": "correct horse battery staple",
                "display_name": "Studio User",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_registration_hashes_password_and_issues_httponly_session(self):
        response = self._register("User@Example.com")
        self.assertEqual(response.status_code, 201, response.text)
        payload = response.json()
        self.assertEqual(payload["email"], "user@example.com")
        self.assertTrue(payload["csrf_token"])
        self.assertIn("httponly", response.headers["set-cookie"].lower())

        with self.Session() as session:
            user = session.scalar(select(User).where(User.email == "user@example.com"))
            self.assertNotEqual(user.password_hash, "correct horse battery staple")
            self.assertIn("$argon2", user.password_hash)

        current = self.client.get("/api/auth/me")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.json()["id"], payload["id"])

    def test_login_rejects_bad_credentials_and_csrf(self):
        self._register("user@example.com")
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": self.csrf})
        bad_csrf = self.client.post(
            "/api/auth/login",
            json={"email": "user@example.com", "password": "wrong"},
        )
        self.assertEqual(bad_csrf.status_code, 403)
        csrf = self.client.get("/api/auth/csrf").json()["csrf_token"]
        self.csrf = csrf
        bad_password = self.client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"email": "user@example.com", "password": "wrong"},
        )
        self.assertEqual(bad_password.status_code, 401)

    def test_protected_projects_are_scoped_to_the_session_user(self):
        first = self._register("first@example.com")
        self.assertEqual(first.status_code, 201, first.text)
        project = self.client.post(
            "/api/projects",
            headers={"X-CSRF-Token": first.json()["csrf_token"]},
            json={"title": "My private cut", "language": "hi"},
        )
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]

        self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": first.json()["csrf_token"]},
        )
        csrf = self.client.get("/api/auth/csrf").json()["csrf_token"]
        self.csrf = csrf
        second = self._register("second@example.com")
        self.assertEqual(second.status_code, 201, second.text)
        self.assertEqual(
            self.client.get(f"/api/projects/{project_id}").status_code, 404
        )
        self.assertEqual(self.client.get("/api/projects").json(), [])

    def test_mutation_without_valid_csrf_is_denied(self):
        self._register("user@example.com")
        self.assertEqual(
            self.client.post("/api/projects", json={"title": "No CSRF"}).status_code,
            403,
        )

    def test_project_caption_round_trip_and_caption_style_persistence(self):
        registration = self._register("editor@example.com")
        csrf = registration.json()["csrf_token"]
        project = self.client.post(
            "/api/projects",
            headers={"X-CSRF-Token": csrf},
            json={"title": "Hindi captions", "language": "hi"},
        )
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        captions = [{
            "word": "नमस्ते",
            "start": 0.25,
            "end": 0.7,
            "estimated": False,
        }]
        saved = self.client.put(
            f"/api/projects/{project_id}/captions",
            headers={"X-CSRF-Token": csrf},
            json=captions,
        )
        self.assertEqual(saved.status_code, 204, saved.text)
        rows = self.client.get(f"/api/projects/{project_id}/captions").json()
        self.assertEqual(rows[0]["text"], "नमस्ते")
        self.assertEqual(rows[0]["start_ms"], 250)

        style = CaptionStyle.model_validate({"palette": "simple"}).model_dump()
        updated = self.client.patch(
            f"/api/projects/{project_id}",
            headers={"X-CSRF-Token": csrf},
            json={"caption_style": style},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["caption_style"]["font_size"], style["font_size"])
        self.assertEqual(updated.json()["caption_style"]["palette"], "simple")
        self.assertEqual(
            updated.json()["caption_style"]["word_colors"],
            ["FFFFFF", "D1D5DB", "9CA3AF", "64748B"],
        )
        pure_white = CaptionStyle.model_validate({
            "palette": "pure-white",
            "text_color": "FF0000",
            "highlight_color": "00FF00",
            "word_colors": ["0000FF"],
        }).model_dump()
        updated = self.client.patch(
            f"/api/projects/{project_id}",
            headers={"X-CSRF-Token": csrf},
            json={"caption_style": pure_white},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        restored = self.client.get(f"/api/projects/{project_id}")
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertEqual(restored.json()["caption_style"]["palette"], "pure-white")
        self.assertEqual(restored.json()["caption_style"]["text_color"], "FFFFFF")
        self.assertEqual(restored.json()["caption_style"]["highlight_color"], "FFFFFF")
        self.assertEqual(restored.json()["caption_style"]["word_colors"], ["FFFFFF"])

    def test_google_sign_in_start_requires_csrf_and_is_disabled_without_credentials(self):
        payload = {"terms_accepted": True}
        with patch.object(settings, "google_client_id", ""), patch.object(
            settings, "google_client_secret", ""
        ), patch.object(settings, "google_redirect_uri", ""):
            no_csrf = self.client.post("/api/auth/google/start", json=payload)
            self.assertEqual(no_csrf.status_code, 403)
            response = self.client.post(
                "/api/auth/google/start",
                headers={"X-CSRF-Token": self.csrf},
                json=payload,
            )
        self.assertEqual(response.status_code, 503)

    def test_google_callback_verifies_identity_and_creates_consented_account(self):
        client_id = "test-client.apps.googleusercontent.com"
        with patch.object(settings, "google_client_id", client_id), patch.object(
            settings, "google_client_secret", "test-secret"
        ), patch.object(
            settings,
            "google_redirect_uri",
            "http://localhost:8000/api/auth/google/callback",
        ):
            start = self.client.post(
                "/api/auth/google/start",
                headers={"X-CSRF-Token": self.csrf},
                json={"terms_accepted": True},
            )
            self.assertEqual(start.status_code, 200, start.text)
            state = parse_qs(urlparse(start.json()["authorization_url"]).query)["state"][0]
            oauth_nonce = parse_qs(urlparse(start.json()["authorization_url"]).query)["nonce"][0]

            token_response = Mock()
            token_response.json.return_value = {"id_token": "signed-token"}
            with patch("requests.post", return_value=token_response), patch(
                "google.oauth2.id_token.verify_oauth2_token",
                return_value={
                    "nonce": oauth_nonce,
                    "email_verified": True,
                    "email": "creator@example.com",
                    "sub": "google-user-123",
                    "name": "Creator",
                },
            ) as verify_token:
                callback = self.client.get(
                    "/api/auth/google/callback",
                    params={"code": "authorization-code", "state": state},
                    follow_redirects=False,
                )

        self.assertEqual(callback.status_code, 303)
        self.assertIn("auth=google_success", callback.headers["location"])
        verify_token.assert_called_once()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        with self.Session() as session:
            user = session.scalar(select(User).where(User.email == "creator@example.com"))
            self.assertEqual(user.google_subject, "google-user-123")
            self.assertIsNotNone(user.terms_accepted_at)
            self.assertIsNotNone(user.email_verified_at)

    def test_login_without_remember_me_sets_session_cookies(self):
        registration = self._register("session@example.com")
        self.assertEqual(registration.status_code, 201, registration.text)
        with self.Session() as session:
            user = session.scalar(select(User).where(User.email == "session@example.com"))
            self.assertTrue(user.is_active)
            self.assertTrue(verify_password("correct horse battery staple", user.password_hash))
        logout = self.client.post("/api/auth/logout", headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(logout.status_code, 204, logout.text)
        csrf = self.client.get("/api/auth/csrf").json()["csrf_token"]
        self.csrf = csrf
        response = self.client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={
                "email": "session@example.com",
                "password": "correct horse battery staple",
                "remember_me": False,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("max-age", response.headers["set-cookie"].lower())
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

    def test_registration_login_protected_access_and_logout_flow(self):
        registration = self._register("flow@example.com")
        self.assertEqual(registration.status_code, 201, registration.text)
        user = registration.json()
        self.assertTrue(user["csrf_token"])
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        self.assertEqual(self.client.get("/api/projects").status_code, 200)
        with self.Session() as session:
            stored = session.scalar(select(User).where(User.email == "flow@example.com"))
            self.assertIn("$argon2", stored.password_hash)
            self.assertNotEqual(stored.password_hash, "correct horse battery staple")

        logout = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": user["csrf_token"]},
        )
        self.assertEqual(logout.status_code, 204, logout.text)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

        csrf = self.client.get("/api/auth/csrf").json()["csrf_token"]
        invalid = self.client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"email": "flow@example.com", "password": "incorrect password"},
        )
        self.assertEqual(invalid.status_code, 401)
        self.assertEqual(invalid.json()["detail"], "Email or password is incorrect.")

        valid = self.client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={
                "email": "flow@example.com",
                "password": "correct horse battery staple",
            },
        )
        self.assertEqual(valid.status_code, 200, valid.text)
        self.assertEqual(valid.json()["id"], user["id"])
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        self.assertEqual(self.client.get("/api/projects").status_code, 200)

    def test_brand_kit_and_custom_template_crud_are_user_scoped(self):
        registration = self._register("brand@example.com")
        csrf = registration.json()["csrf_token"]
        kit = self.client.post(
            "/api/brand-kits",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Studio", "colors": ["#aabbcc"], "font_family": "Mukta"},
        )
        self.assertEqual(kit.status_code, 201, kit.text)
        self.assertEqual(kit.json()["colors"], ["AABBCC"])

        template = self.client.post(
            "/api/templates",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Hindi bold", "style": CaptionStyle().model_dump()},
        )
        self.assertEqual(template.status_code, 201, template.text)
        duplicate = self.client.post(
            f"/api/templates/{template.json()['id']}/duplicate",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(duplicate.status_code, 201, duplicate.text)
        for _ in range(2):
            duplicate = self.client.post(
                f"/api/templates/{template.json()['id']}/duplicate",
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(duplicate.status_code, 201, duplicate.text)
        self.assertEqual(len(self.client.get("/api/templates").json()), 4)
        over_limit = self.client.post(
            f"/api/templates/{template.json()['id']}/duplicate",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(over_limit.status_code, 402)

    def test_transcription_quota_uses_configured_monthly_limit(self):
        registration = self._register("quota@example.com")
        with self.Session() as session:
            user = session.scalar(select(User).where(User.email == "quota@example.com"))
            self.assertEqual(
                ensure_transcription_allowed(session, user.id, 61, uses_ai=False),
                2,
            )
            with self.assertRaises(HTTPException) as context:
                ensure_transcription_allowed(session, user.id, 31 * 60, uses_ai=False)
            self.assertEqual(context.exception.status_code, 402)

    def test_export_resolution_fps_and_monthly_quota_use_plan_settings(self):
        self._register("export-quota@example.com")
        with self.Session() as session:
            user = session.scalar(
                select(User).where(User.email == "export-quota@example.com")
            )
            ensure_export_allowed(session, user.id, 720, 30)

            with self.assertRaises(HTTPException) as resolution_error:
                ensure_export_allowed(session, user.id, 1080, 30)
            self.assertEqual(resolution_error.exception.status_code, 402)
            self.assertEqual(
                resolution_error.exception.detail["metric"],
                "max_resolution",
            )
            self.assertEqual(
                resolution_error.exception.detail["message"],
                "Maximum resolution limit reached on the Free plan.",
            )

            with self.assertRaises(HTTPException) as fps_error:
                ensure_export_allowed(session, user.id, 720, 60)
            self.assertEqual(fps_error.exception.detail["metric"], "max_fps")

            record_usage(session, user.id, "exports", 1)
            session.commit()
            with self.assertRaises(HTTPException) as quota_error:
                ensure_export_allowed(session, user.id, 720, 30)
            self.assertEqual(quota_error.exception.detail["metric"], "monthly_exports")

        summary = self.client.get("/api/usage").json()
        self.assertEqual(summary["monthly_exports_used"], 1)
        self.assertEqual(summary["plan"]["limits"]["max_fps"], 30)

    def test_admin_can_configure_export_limits_for_a_plan(self):
        with patch("app.routers.auth.settings.admin_emails", "plan-admin@example.com"):
            registration = self._register("plan-admin@example.com")
        self.assertEqual(registration.status_code, 201, registration.text)
        limits = {
            "monthly_video_minutes": 30,
            "max_upload_mb": 250,
            "storage_mb": 1024,
            "max_resolution": 1080,
            "max_fps": 50,
            "monthly_exports": 20,
            "ai_transcriptions": 5,
            "templates": 4,
        }
        response = self.client.patch(
            "/api/admin/plans/free",
            headers={"X-CSRF-Token": registration.json()["csrf_token"]},
            json={
                "price_minor": 0,
                "currency": "INR",
                "interval": "month",
                "limits": limits,
                "active": True,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["limits"]["max_fps"], 50)
        self.assertEqual(response.json()["limits"]["monthly_exports"], 20)

    def test_private_media_upload_url_requires_owned_project_and_storage(self):
        registration = self._register("media@example.com")
        csrf = registration.json()["csrf_token"]
        project = self.client.post(
            "/api/projects",
            headers={"X-CSRF-Token": csrf},
            json={"title": "Private source"},
        ).json()
        with patch(
            "app.routers.media.create_upload_form",
            return_value={"url": "https://storage.invalid", "fields": {"key": "opaque"}},
        ):
            response = self.client.post(
                "/api/media/upload-url",
                headers={"X-CSRF-Token": csrf},
                json={
                    "project_id": project["id"],
                    "filename": "source.mp4",
                    "content_type": "video/mp4",
                    "size_bytes": 1024,
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        media_id = response.json()["media"]["id"]
        self.assertEqual(response.json()["media"]["status"], "pending")
        with self.Session() as session:
            media = session.get(MediaFile, media_id)
            self.assertIn(registration.json()["id"], media.storage_key)

        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        new_csrf = self.client.get("/api/auth/csrf").json()["csrf_token"]
        self.csrf = new_csrf
        self._register("another@example.com")
        self.assertEqual(
            self.client.get(f"/api/media/projects/{project['id']}").status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/api/media/{media_id}/download-url").status_code,
            404,
        )

    def test_cloud_media_transcription_persists_words_and_usage(self):
        registration = self._register("cloud@example.com")
        csrf = registration.json()["csrf_token"]
        project = self.client.post(
            "/api/projects",
            headers={"X-CSRF-Token": csrf},
            json={"title": "Cloud Hindi", "language": "hi"},
        ).json()
        media_id = str(uuid4())
        with self.Session() as session:
            session.add(MediaFile(
                id=media_id,
                project_id=project["id"],
                storage_key=f"users/{registration.json()['id']}/projects/{project['id']}/media/source.mp4",
                original_name="source.mp4",
                content_type="video/mp4",
                size_bytes=1024,
                status="ready",
            ))
            session.commit()

        with tempfile.TemporaryDirectory() as temp_dir:
            audio_path = Path(temp_dir) / "audio.wav"
            audio_path.write_bytes(b"test audio")
            result = {
                "language": "hi",
                "segments": [{"start": 0.1, "end": 0.5, "text": "नमस्ते"}],
                "words": [{"word": "नमस्ते", "start": 0.1, "end": 0.5, "estimated": False}],
                "sentences": [],
                "word_timing": "actual",
                "speaker_detection": "not_requested",
            }
            with (
                patch("app.routers.media.download_object"),
                patch("app.routers.media.video_duration", return_value=61),
                patch("app.routers.media.prepare_audio", return_value=str(audio_path)),
                patch("app.routers.media.transcribe", return_value=result),
                patch("app.routers.media.detect_silence", return_value=[]),
            ):
                response = self.client.post(
                    f"/api/media/{media_id}/transcribe",
                    headers={"X-CSRF-Token": csrf},
                    json={"language": "hi", "denoise": False},
                )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertFalse(audio_path.exists())

        with self.Session() as session:
            caption = session.scalar(
                select(CaptionSegment).where(CaptionSegment.project_id == project["id"])
            )
            self.assertEqual(caption.text, "नमस्ते")
            minutes = session.scalar(
                select(UsageRecord).where(
                    UsageRecord.project_id == project["id"],
                    UsageRecord.operation == "video_minutes",
                )
            )
            self.assertEqual(minutes.units, 2)

    def test_checkout_is_unavailable_without_a_provider_plan_id(self):
        registration = self._register("billing@example.com")
        response = self.client.post(
            "/api/billing/checkout",
            headers={"X-CSRF-Token": registration.json()["csrf_token"]},
            json={"plan_key": "starter"},
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("no configured Razorpay plan ID", response.json()["detail"])

    def test_non_admin_cannot_read_admin_api(self):
        self._register("member@example.com")
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)

    def test_razorpay_webhook_verifies_signature_and_deduplicates(self):
        registration = self._register("paid@example.com")
        with self.Session() as session:
            user = session.scalar(select(User).where(User.email == "paid@example.com"))
            plan = session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == "starter"))
            session.add(Subscription(
                user_id=user.id,
                plan_id=plan.id,
                provider="razorpay",
                provider_subscription_id="sub_test_123",
                status="created",
            ))
            session.commit()

        previous_secret = settings.razorpay_webhook_secret
        settings.razorpay_webhook_secret = "test-webhook-secret"
        body = json.dumps({
            "event": "subscription.activated",
            "payload": {"subscription": {"entity": {"id": "sub_test_123"}}},
        }).encode()
        signature = hmac.new(
            b"test-webhook-secret", body, hashlib.sha256
        ).hexdigest()
        headers = {
            "X-Razorpay-Signature": signature,
            "X-Razorpay-Event-Id": "evt_test_123",
            "Content-Type": "application/json",
        }
        try:
            first = self.client.post("/api/billing/webhook", content=body, headers=headers)
            self.assertEqual(first.status_code, 200, first.text)
            second = self.client.post("/api/billing/webhook", content=body, headers=headers)
            self.assertTrue(second.json()["duplicate"])
            invalid = self.client.post(
                "/api/billing/webhook",
                content=body,
                headers={**headers, "X-Razorpay-Signature": "invalid", "X-Razorpay-Event-Id": "evt_bad"},
            )
            self.assertEqual(invalid.status_code, 400)
        finally:
            settings.razorpay_webhook_secret = previous_secret

        with self.Session() as session:
            subscription = session.scalar(
                select(Subscription).where(
                    Subscription.provider_subscription_id == "sub_test_123"
                )
            )
            self.assertEqual(subscription.status, "active")
            self.assertEqual(session.query(PaymentEvent).count(), 1)


if __name__ == "__main__":
    unittest.main()
