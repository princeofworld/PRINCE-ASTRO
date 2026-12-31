import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


class ProfileOtpTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        main._PROFILE_OTP_EVENTS.clear()
        main._PROFILE_OTP_PENDING.clear()

    def test_indian_mobile_normalization(self):
        self.assertEqual(main._normalize_indian_mobile("98765 43210"), "919876543210")
        self.assertEqual(main._normalize_indian_mobile("+91 98765-43210"), "919876543210")
        with self.assertRaises(Exception):
            main._normalize_indian_mobile("+1 2025550100")

    def test_signed_profile_session_rejects_tampering(self):
        token = main._issue_profile_session("919876543210", "x" * 40)
        self.assertEqual(main._verify_profile_session(token, "x" * 40), "919876543210")
        self.assertIsNone(main._verify_profile_session(token + "tampered", "x" * 40))

    def test_send_verify_and_profile_rashi_requires_verified_session(self):
        env = {
            "MSG91_AUTHKEY": "test-auth-key",
            "MSG91_OTP_TEMPLATE_ID": "test-template-id",
            "PROFILE_SESSION_SECRET": "s" * 48,
        }
        with patch.dict(os.environ, env):
            with patch("main._msg91_send_otp", return_value=True) as send_mock:
                sent = self.client.post("/api/profile/otp/send", json={"phone": "9876543210"})
            self.assertEqual(sent.status_code, 200)
            self.assertEqual(sent.json()["status"], "sent")
            send_mock.assert_called_once()

            payload = {
                "birth_date": "2000-01-01",
                "birth_time": "12:00:00",
                "place": "Hyderabad, Telangana, India",
                "latitude": 17.385,
                "longitude": 78.4867,
                "timezone_name": "Asia/Kolkata",
            }
            denied = self.client.post("/api/profile/rashi", json=payload)
            self.assertEqual(denied.status_code, 401)

            with patch("main._msg91_verify_otp", return_value=True):
                verified = self.client.post(
                    "/api/profile/otp/verify",
                    json={"phone": "+91 98765 43210", "otp": "123456"},
                )
            self.assertEqual(verified.status_code, 200)
            self.assertEqual(verified.json()["status"], "verified")
            token = verified.json()["session_token"]

            with patch("main.calculate_avkahada", return_value={"janma_rashi": "मेष"}):
                allowed = self.client.post(
                    "/api/profile/rashi",
                    json=payload,
                    headers={"Authorization": "Bearer " + token},
                )
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(allowed.json()["janma_rashi"], "मेष")

    def test_send_endpoint_rejects_non_indian_number(self):
        env = {
            "MSG91_AUTHKEY": "test-auth-key",
            "MSG91_OTP_TEMPLATE_ID": "test-template-id",
            "PROFILE_SESSION_SECRET": "s" * 48,
        }
        with patch.dict(os.environ, env):
            response = self.client.post("/api/profile/otp/send", json={"phone": "+1 2025550100"})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
