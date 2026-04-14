"""
Temp Mail Handler using Guerrilla Mail API (no auth needed, free).
"""
import requests
import time
import re


class TempMail:
    BASE_URL = "https://api.guerrillamail.com/ajax.php"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        self.sid_token = None
        self.email_address = None
        self.seq = 0

    def create_inbox(self):
        """Create a new temp email inbox."""
        try:
            resp = self.session.get(
                self.BASE_URL,
                params={"f": "get_email_address", "lang": "en"},
                timeout=15
            )
            data = resp.json()
            self.sid_token = data.get("sid_token")
            self.email_address = data.get("email_addr")
            self.seq = 0
            return self.email_address
        except Exception as e:
            raise RuntimeError(f"Failed to create temp email: {e}")

    def get_email(self):
        """Return current email address."""
        return self.email_address

    def wait_for_code(self, timeout=120, poll_interval=5):
        """
        Poll inbox for Instagram verification code.
        Returns the 6-digit code string or None on timeout.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                resp = self.session.get(
                    self.BASE_URL,
                    params={
                        "f": "check_email",
                        "seq": self.seq,
                        "sid_token": self.sid_token
                    },
                    timeout=15
                )
                data = resp.json()
                emails = data.get("list", [])
                if emails:
                    for email in emails:
                        mail_id = email.get("mail_id")
                        # Fetch full email
                        detail_resp = self.session.get(
                            self.BASE_URL,
                            params={
                                "f": "fetch_email",
                                "email_id": mail_id,
                                "sid_token": self.sid_token
                            },
                            timeout=15
                        )
                        detail = detail_resp.json()
                        body = detail.get("mail_body", "") + detail.get("mail_excerpt", "")
                        # Find 6-digit code
                        codes = re.findall(r'\b(\d{6})\b', body)
                        if codes:
                            return codes[0]
                    self.seq = data.get("seq", self.seq)
            except Exception:
                pass
            time.sleep(poll_interval)
        return None

    def delete_inbox(self):
        """Clean up."""
        try:
            self.session.get(
                self.BASE_URL,
                params={"f": "del_account", "sid_token": self.sid_token},
                timeout=10
            )
        except Exception:
            pass
