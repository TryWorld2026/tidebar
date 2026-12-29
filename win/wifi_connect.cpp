// PRD-ID: D-02, X-08 (Wi-Fi password join / safe plan model)
// Pure in-memory WLAN profile XML builder (standalone C++20 TU, plain C ABI).
//
//   int32_t tb_wfc_build_profile_xml(uint64_t ssid_addr, uint64_t ssid_len,
//                                    uint64_t pass_addr, uint64_t pass_len,
//                                    uint64_t auth_addr, uint64_t auth_len,
//                                    uint64_t out_addr, uint64_t out_cap);
//
// This translation unit only validates inputs, escapes XML and formats the WLANProfile
// document in memory. It performs no network, filesystem, registry, shell or process work
// and calls no Windows API at all; the host later applies the XML through its own
// user-confirmed WLAN flow.
//
// Inputs (UTF-8 byte slices as ptr_addr + byte_len):
//   * ssid: 1..32 bytes, no ASCII control bytes (< 0x20 or 0x7F); UTF-8 names allowed.
//   * auth: exactly "WPA2PSK", "WPA3SAE" or "open" (case-sensitive). Enterprise 802.1X
//     (WPA2ENT / WPA3ENT / 802.1X) is deliberately unsupported: rejected with -2.
//   * pass: for WPA2PSK/WPA3SAE exactly 8..63 printable ASCII bytes (0x20..0x7E); for
//     `open` it must be empty (length 0).
//   * out: receives a NUL-terminated WLANProfile XML; out_cap must be >= bytes + 1.
//     On any error nothing is written to out.
// Returns the number of XML bytes written (without the trailing NUL), or:
//   -1 invalid arguments (null pointer with non-zero length, or out null / out_cap == 0)
//   -2 unsupported or malformed auth kind
//   -3 invalid SSID (empty or longer than 32 bytes)
//   -4 invalid password (bad length for auth kind, or non-printable ASCII)
//   -5 ASCII control byte in SSID or password
//   -6 output buffer too small (needs bytes + 1; out is left untouched)
//   -7 internal failure
//
// The generated profile uses connectionMode "manual" (the host starts the association
// only after the user confirms, so the profile is not applied silently). It includes
// both <hex> and escaped <name> for the SSID, and escapes & < > " ' in <name> and
// <keyMaterial>. The WLANProfile XML namespace is Microsoft's required schema URI.

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>

namespace {

enum : int32_t {
    kErrArgs = -1,
    kErrAuth = -2,
    kErrSsid = -3,
    kErrPass = -4,
    kErrCtrl = -5,
    kErrTooSmall = -6,
    kErrInternal = -7,
};

enum class AuthKind { Wpa2Psk, Wpa3Sae, Open, Invalid };

constexpr size_t kSsidMax = 32;
constexpr size_t kPassMin = 8;
constexpr size_t kPassMax = 63;

bool has_control_byte(const uint8_t* data, size_t len) {
    for (size_t i = 0; i < len; ++i) {
        if (data[i] < 0x20 || data[i] == 0x7F) return true;
    }
    return false;
}

AuthKind parse_auth(const uint8_t* data, size_t len) {
    if (!data || len == 0) return AuthKind::Invalid;
    if (len == 7 && std::memcmp(data, "WPA2PSK", 7) == 0) return AuthKind::Wpa2Psk;
    if (len == 7 && std::memcmp(data, "WPA3SAE", 7) == 0) return AuthKind::Wpa3Sae;
    if (len == 4 && std::memcmp(data, "open", 4) == 0) return AuthKind::Open;
    return AuthKind::Invalid;
}

void append_escaped(std::string& out, const uint8_t* data, size_t len) {
    for (size_t i = 0; i < len; ++i) {
        const unsigned char c = data[i];
        switch (c) {
            case '&': out += "&amp;"; break;
            case '<': out += "&lt;"; break;
            case '>': out += "&gt;"; break;
            case '"': out += "&quot;"; break;
            case '\'': out += "&apos;"; break;
            default: out.push_back(static_cast<char>(c)); break;
        }
    }
}

std::string uppercase_hex(const uint8_t* data, size_t len) {
    static const char kDigits[] = "0123456789ABCDEF";
    std::string out;
    out.reserve(len * 2);
    for (size_t i = 0; i < len; ++i) {
        const unsigned char c = data[i];
        out.push_back(kDigits[(c >> 4) & 0x0F]);
        out.push_back(kDigits[c & 0x0F]);
    }
    return out;
}

int32_t build_impl(const uint8_t* ssid, size_t ssid_len, const uint8_t* pass, size_t pass_len,
                   const uint8_t* auth, size_t auth_len, uint8_t* out, uint64_t out_cap) {
    if ((!ssid && ssid_len > 0) || (!pass && pass_len > 0) || (!auth && auth_len > 0)) {
        return kErrArgs;
    }
    if (!out || out_cap == 0) return kErrArgs;

    const AuthKind kind = parse_auth(auth, auth_len);
    if (kind == AuthKind::Invalid) return kErrAuth;

    if (!ssid || ssid_len == 0 || ssid_len > kSsidMax) return kErrSsid;
    if (has_control_byte(ssid, ssid_len)) return kErrCtrl;

    if (kind == AuthKind::Open) {
        if (pass_len != 0) return kErrPass;
    } else {
        if (pass_len < kPassMin || pass_len > kPassMax) return kErrPass;
        if (!pass) return kErrPass;
        for (size_t i = 0; i < pass_len; ++i) {
            const unsigned char c = pass[i];
            if (c < 0x20 || c == 0x7F) return kErrCtrl;
            if (c > 0x7E) return kErrPass;
        }
    }

    std::string xml;
    xml.reserve(1024);
    xml += "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\r\n";
    xml += "<WLANProfile xmlns=\"http://www.microsoft.com/networking/WLAN/profile/v1\">\r\n";
    xml += "  <name>";
    append_escaped(xml, ssid, ssid_len);
    xml += "</name>\r\n";
    xml += "  <SSIDConfig>\r\n    <SSID>\r\n      <hex>";
    xml += uppercase_hex(ssid, ssid_len);
    xml += "</hex>\r\n      <name>";
    append_escaped(xml, ssid, ssid_len);
    xml += "</name>\r\n    </SSID>\r\n  </SSIDConfig>\r\n";
    xml += "  <connectionType>ESS</connectionType>\r\n";
    xml += "  <connectionMode>manual</connectionMode>\r\n";
    xml += "  <MSM>\r\n    <security>\r\n      <authEncryption>\r\n";
    if (kind == AuthKind::Wpa2Psk) {
        xml += "        <authentication>WPA2PSK</authentication>\r\n";
    } else if (kind == AuthKind::Wpa3Sae) {
        xml += "        <authentication>WPA3SAE</authentication>\r\n";
    } else {
        xml += "        <authentication>open</authentication>\r\n";
    }
    if (kind == AuthKind::Open) {
        xml += "        <encryption>none</encryption>\r\n";
    } else {
        xml += "        <encryption>AES</encryption>\r\n";
    }
    xml += "        <useOneX>false</useOneX>\r\n";
    xml += "      </authEncryption>\r\n";
    if (kind != AuthKind::Open) {
        xml += "      <sharedKey>\r\n";
        xml += "        <keyType>passPhrase</keyType>\r\n";
        xml += "        <protected>false</protected>\r\n";
        xml += "        <keyMaterial>";
        append_escaped(xml, pass, pass_len);
        xml += "</keyMaterial>\r\n";
        xml += "      </sharedKey>\r\n";
    }
    xml += "    </security>\r\n  </MSM>\r\n</WLANProfile>\r\n";

    const uint64_t need = static_cast<uint64_t>(xml.size());
    if (out_cap < need + 1) return kErrTooSmall;
    std::memcpy(out, xml.data(), static_cast<size_t>(need));
    out[need] = '\0';
    return static_cast<int32_t>(need);
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_wfc_build_profile_xml(
    uint64_t ssid_addr, uint64_t ssid_len, uint64_t pass_addr, uint64_t pass_len,
    uint64_t auth_addr, uint64_t auth_len, uint64_t out_addr, uint64_t out_cap) {
    try {
        return build_impl(reinterpret_cast<const uint8_t*>(ssid_addr), static_cast<size_t>(ssid_len),
                          reinterpret_cast<const uint8_t*>(pass_addr), static_cast<size_t>(pass_len),
                          reinterpret_cast<const uint8_t*>(auth_addr), static_cast<size_t>(auth_len),
                          reinterpret_cast<uint8_t*>(out_addr), out_cap);
    } catch (...) {
        return kErrInternal;
    }
}

} // extern "C"
