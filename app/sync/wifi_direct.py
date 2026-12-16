import logging
import threading
import time

from kivy.utils import platform


logger = logging.getLogger(__name__)


class WifiDirectLocationDisabledError(RuntimeError):
    """Raised when Android location services block Wi-Fi peer discovery."""


def _location_services_enabled(location_manager, api_level, location_manager_class):
    if api_level >= 28:
        return bool(location_manager.isLocationEnabled())
    return bool(
        location_manager.isProviderEnabled(location_manager_class.GPS_PROVIDER)
        or location_manager.isProviderEnabled(
            location_manager_class.NETWORK_PROVIDER
        )
    )


def _android_bridge():
    if platform != "android":
        raise RuntimeError("Wi-Fi Direct est disponible uniquement sur Android.")
    try:
        from jnius import PythonJavaClass, autoclass, java_method
    except ImportError as exc:
        raise RuntimeError("Le pont Android Pyjnius n'est pas disponible.") from exc
    return PythonJavaClass, autoclass, java_method


def _make_action_listener(PythonJavaClass, java_method, event, result):
    class ActionListener(PythonJavaClass):
        __javainterfaces__ = ["android/net/wifi/p2p/WifiP2pManager$ActionListener"]
        __javacontext__ = "app"

        @java_method("()V")
        def onSuccess(self):
            result["ok"] = True
            event.set()

        @java_method("(I)V")
        def onFailure(self, reason):
            result["error"] = int(reason)
            event.set()

    return ActionListener()


def _make_peer_listener(PythonJavaClass, java_method, event, result):
    class PeerListListener(PythonJavaClass):
        __javainterfaces__ = ["android/net/wifi/p2p/WifiP2pManager$PeerListListener"]
        __javacontext__ = "app"

        @java_method("(Landroid/net/wifi/p2p/WifiP2pDeviceList;)V")
        def onPeersAvailable(self, peer_list):
            peers = []
            iterator = peer_list.getDeviceList().iterator()
            while iterator.hasNext():
                device = iterator.next()
                peers.append({
                    "name": str(device.deviceName or "Téléphone Android"),
                    "address": str(device.deviceAddress)
                })
            result["peers"] = peers
            event.set()

    return PeerListListener()


def _make_connection_listener(PythonJavaClass, java_method, event, result):
    class ConnectionInfoListener(PythonJavaClass):
        __javainterfaces__ = ["android/net/wifi/p2p/WifiP2pManager$ConnectionInfoListener"]
        __javacontext__ = "app"

        @java_method("(Landroid/net/wifi/p2p/WifiP2pInfo;)V")
        def onConnectionInfoAvailable(self, info):
            address = info.groupOwnerAddress
            result["info"] = {
                "formed": bool(info.groupFormed),
                "owner": bool(info.isGroupOwner),
                "owner_ip": str(address.getHostAddress()) if address else None
            }
            event.set()

    return ConnectionInfoListener()


class WifiDirectManager:
    """Blocking worker-thread wrapper around Android's Wi-Fi P2P manager."""

    ACTION_TIMEOUT_SECONDS = 20
    CONNECTION_TIMEOUT_SECONDS = 45

    def __init__(self):
        PythonJavaClass, autoclass, java_method = _android_bridge()
        self._PythonJavaClass = PythonJavaClass
        self._java_method = java_method
        self._activity = autoclass("org.kivy.android.PythonActivity").mActivity
        context = autoclass("android.content.Context")
        self._manager = self._activity.getSystemService(context.WIFI_P2P_SERVICE)
        if self._manager is None:
            raise RuntimeError("Cet appareil ne prend pas en charge Wi-Fi Direct.")
        self._channel = self._manager.initialize(
            self._activity, self._activity.getMainLooper(), None
        )
        if self._channel is None:
            raise RuntimeError("Impossible d'initialiser Wi-Fi Direct.")
        self._wifi_config_class = autoclass("android.net.wifi.p2p.WifiP2pConfig")

    def _run_action(self, invoke, timeout=None):
        event = threading.Event()
        result = {}
        listener = _make_action_listener(
            self._PythonJavaClass, self._java_method, event, result
        )
        invoke(listener)
        if not event.wait(timeout or self.ACTION_TIMEOUT_SECONDS):
            raise TimeoutError("Le téléphone n'a pas répondu à la demande Wi-Fi Direct.")
        if "error" in result:
            raise RuntimeError(
                f"Échec de l'opération Wi-Fi Direct (code Android {result['error']})."
            )
        return listener

    def _request_peers(self, timeout=5):
        event = threading.Event()
        result = {}
        listener = _make_peer_listener(
            self._PythonJavaClass, self._java_method, event, result
        )
        self._manager.requestPeers(self._channel, listener)
        if not event.wait(timeout):
            raise TimeoutError("La recherche des téléphones Wi-Fi Direct a expiré.")
        return result.get("peers", [])

    def _ensure_location_services_enabled(self):
        _, autoclass, _ = _android_bridge()
        api_level = int(autoclass("android.os.Build$VERSION").SDK_INT)
        context = autoclass("android.content.Context")
        location_manager_class = autoclass("android.location.LocationManager")
        location_manager = self._activity.getSystemService(
            context.LOCATION_SERVICE
        )
        if location_manager is None:
            raise RuntimeError(
                "Impossible de vérifier l'état du service de localisation Android."
            )
        if not _location_services_enabled(
            location_manager, api_level, location_manager_class
        ):
            raise WifiDirectLocationDisabledError(
                "Activez la localisation du téléphone dans les réglages Android "
                "pour découvrir les appareils Wi-Fi Direct, puis réessayez."
            )

    def _request_connection_info(self, timeout=5):
        event = threading.Event()
        result = {}
        listener = _make_connection_listener(
            self._PythonJavaClass, self._java_method, event, result
        )
        self._manager.requestConnectionInfo(self._channel, listener)
        if not event.wait(timeout):
            raise TimeoutError("La connexion Wi-Fi Direct ne répond pas.")
        return result.get("info", {})

    def _wait_for_group(self, expect_owner):
        deadline = time.monotonic() + self.CONNECTION_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            info = self._request_connection_info()
            if (
                info.get("formed")
                and info.get("owner") is expect_owner
                and info.get("owner_ip")
            ):
                return info["owner_ip"]
            time.sleep(0.5)
        raise TimeoutError("Le groupe Wi-Fi Direct ne s'est pas établi à temps.")

    def create_group(self):
        self._run_action(
            lambda listener: self._manager.createGroup(self._channel, listener)
        )
        return self._wait_for_group(expect_owner=True)

    def discover_peers(self, timeout=35):
        self._ensure_location_services_enabled()
        self._run_action(
            lambda listener: self._manager.discoverPeers(self._channel, listener)
        )
        deadline = time.monotonic() + timeout
        latest_peers = []
        while time.monotonic() < deadline:
            latest_peers = self._request_peers()
            if latest_peers:
                return latest_peers
            time.sleep(1)
        return latest_peers

    def connect(self, device_address):
        config = self._wifi_config_class()
        config.deviceAddress = device_address
        config.groupOwnerIntent = 0
        self._run_action(
            lambda listener: self._manager.connect(self._channel, config, listener)
        )
        return self._wait_for_group(expect_owner=False)

    def close(self):
        try:
            self._run_action(
                lambda listener: self._manager.removeGroup(self._channel, listener),
                timeout=5
            )
        except Exception:
            logger.warning("Unable to remove the Wi-Fi Direct group.", exc_info=True)
