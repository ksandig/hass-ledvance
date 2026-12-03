# Configuration and operating modes

After installation and restart, add **Ledvance / Tuya** in Settings → Devices & services → Add integration. Enter your LEDVANCE account email, password and region (EU, US, China or India). Initial authentication and device metadata retrieval require internet access. No separate Tuya developer account is required.

Open the integration's **Configure** menu to select **Operating mode** or **Synchronize devices**.

| Mode | Local network | Cloud |
| --- | --- | --- |
| Hybrid (default) | Preferred control and status | Periodic refresh and fallback after confirmed LAN connection failures |
| LAN only | Control and status | No automatic cloud requests after initialization |
| Cloud only | No LAN discovery, polling or commands | HTTPS control and polling |

Hybrid is not an offline mode. An uncertain local write is not blindly repeated through the cloud. LAN-only requires initialized device metadata including local keys and schemas. Before switching, the integration checks and saves the cache; if this fails, remain in Hybrid and resolve the problem. Cached availability is not assumed to be current.

Cloud-only offers polling intervals of 1, 2, 5, 10 or 15 seconds (default 5). Rate limiting can increase the effective interval. Choose a longer interval where practical.

## Synchronize devices

Use Configure → Synchronize devices and confirm the form. This explicitly accesses the cloud even in LAN-only mode. It is intended for new devices, changed local keys or refreshed schemas. It adds and refreshes reported devices, retains devices absent from the response, and preserves known LAN metadata. Incomplete responses and failed cache saves do not replace the active inventory. Successful synchronization saves metadata and reloads the integration without changing operating mode. If saving succeeds but reload fails, manually reload the entry. This action does not delete devices or change HA areas.

Assign rooms and areas in Home Assistant. For LAN problems, check network reachability between the HA host and devices. Do not publish credentials, keys, tokens, configuration entries or device caches; redact identifying information in logs.

See [compatibility](compatibility.md) and [scene engine](scene-engine.md).
