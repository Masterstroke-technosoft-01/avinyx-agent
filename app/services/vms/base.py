import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, List, Dict, Any

@dataclass
class VMSConnectionResult:
    success: bool
    latency_ms: int
    message: str
    discovered_cameras: int = 0
    raw_response: Optional[Dict[str, Any]] = None

@dataclass
class VMSSnapshotResult:
    success: bool
    image_bytes: Optional[bytes] = None
    image_url: Optional[str] = None
    content_type: str = "image/jpeg"
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

class BaseVMSConnector(ABC):
    """
    Abstract VMS Provider Connector.
    Each supported third-party system (Milestone, Genetec, HikCentral, Generic REST)
    implements this unified interface.
    """
    def __init__(self, platform):
        self.platform = platform
        self.base_url = platform.base_url.rstrip("/")
        self.auth_type = platform.auth_type
        self.api_key_or_token = platform.api_key_or_token
        self.username = platform.username
        self.password_or_secret = platform.password_or_secret

    def get_auth_headers(self) -> Dict[str, str]:
        """Generate provider-specific authorization headers based on configured auth_type."""
        headers = {
            "User-Agent": "CivicCare-SmartCity-VMS-Connector/2.0",
            "Accept": "application/json, image/jpeg, image/png, */*"
        }
        if self.auth_type == "bearer_token" and self.api_key_or_token:
            headers["Authorization"] = f"Bearer {self.api_key_or_token}"
        elif self.auth_type == "api_key" and self.api_key_or_token:
            headers["X-API-Key"] = self.api_key_or_token
            headers["ApiKey"] = self.api_key_or_token
        return headers

    @abstractmethod
    async def test_connection(self) -> VMSConnectionResult:
        """Ping provider API endpoint, test credentials, and measure latency."""
        pass

    @abstractmethod
    async def discover_cameras(self) -> List[Dict[str, Any]]:
        """Query platform API for list of registered surveillance cameras."""
        pass

    @abstractmethod
    async def fetch_snapshot(self, camera_external_id: str) -> VMSSnapshotResult:
        """Retrieve real-time camera still image/frame snapshot."""
        pass
