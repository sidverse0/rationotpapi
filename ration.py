import os
import re
import json
import base64
import requests
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, request, jsonify
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

app = Flask(__name__)

# ============================================================
# MERA RATION CONFIG
# ============================================================
MERATION_AES_KEY = bytes.fromhex("64ca098b0a8481987615e69b0f8d43ef")
MERATION_AES_IV = bytes.fromhex("6e696340696d70647323646564757030")
MERATION_API_KEY = "1a7a78f970a7a6d0a5042aebc0fbf4a67c999a87c9fde871b17017c82b477396"
MERATION_BASE_URL = "https://meraration.nic.in/onorc/v1"


def meration_encrypt_aadhar(aadhar: str) -> str:
    """Encrypt Aadhar number for Mera Ration API"""
    cipher = AES.new(MERATION_AES_KEY, AES.MODE_CBC, MERATION_AES_IV)
    ct = cipher.encrypt(pad(aadhar.encode("utf-8"), AES.block_size))
    b64_inner = base64.b64encode(ct)
    b64_outer = base64.b64encode(b64_inner)
    return b64_outer.decode("utf-8")


def get_ration_card_from_aadhar(aadhar_number: str) -> dict:
    """Get ration card number from Aadhar without OTP step"""
    try:
        aadhar = re.sub(r"\s+", "", aadhar_number)

        if not aadhar.isdigit() or len(aadhar) != 12:
            return {"success": False, "error": "Invalid Aadhar (must be 12 digits)"}

        session = requests.Session()
        session.headers.update({
            "User-Agent": "Dart/3.5 (dart:io)",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": "Bearer",
            "Language": "en",
            "Key": MERATION_API_KEY,
        })

        encrypted_aadhar = meration_encrypt_aadhar(aadhar)

        resp = session.post(
            f"{MERATION_BASE_URL}/verifyAadharNumber",
            json={"aadharNumber": encrypted_aadhar, "forceUpdate": ""},
            timeout=30,
        )

        try:
            result = resp.json()
        except ValueError:
            return {
                "success": False,
                "error": f"Non-JSON response (HTTP {resp.status_code})",
                "raw_text": resp.text[:500],
            }

        if result.get("success"):
            data = result.get("data", {}) or {}
            return {
                "success": True,
                "rationCardNumber": data.get("rationCardNumber"),
                "txnId": data.get("txnId"),
                "imeiNo": data.get("imeiNo", "N/A"),
                "message": data.get("message", "Success"),
            }
        else:
            return {
                "success": False,
                "error": result.get("message", "Unknown error"),
                "raw_response": result,
            }

    except requests.exceptions.RequestException as e:
        return {"success": False, "error": f"Network error: {str(e)}"}
    except Exception as e:
        return {"success": False, "error": f"Error: {str(e)}"}


# ============================================================
# ROUTES
# ============================================================
@app.route("/", methods=["GET"])
def index():
    """Root URL - API Info & Usage (Exactly like your screenshot)"""
    
    # Get current time in IST
    ist_time = datetime.now(ZoneInfo("Asia/Kolkata"))
    timestamp = ist_time.strftime("%d-%m-%Y %I:%M %p, [IND]")
    
    # Get the base URL dynamically (works locally and on Vercel)
    base_url = request.host_url.rstrip("/")
    
    response = {
        "success": True,
        "timestamp": timestamp,
        "credit": "sidverseapi",  # Apna naam yahan daal sakte hain
        "message": "Ration Card API is running",
        "usage": {
            "endpoint": "/api/ration/{aadhar_number}",
            "method": "GET",
            "example": "/api/ration/123456789012",
            "full_url": f"{base_url}/api/ration/123456789012"
        }
    }
    
    # Pretty-print JSON
    return app.response_class(
        response=json.dumps(response, indent=2, ensure_ascii=False),
        status=200,
        mimetype="application/json"
    )


@app.route("/api/ration/<aadhar>", methods=["GET"])
def ration_get(aadhar: str):
    """GET endpoint - Fetch Ration Card details via URL"""
    result = get_ration_card_from_aadhar(aadhar)
    
    status = 200 if result.get("success") else 400
    return app.response_class(
        response=json.dumps(result, indent=2, ensure_ascii=False),
        status=status,
        mimetype="application/json",
    )


@app.route("/api/ration", methods=["POST"])
def ration_post():
    """POST endpoint - Fetch via JSON body (For Postman/Apps)"""
    if not request.is_json:
        return jsonify({"success": False, "error": "Content-Type must be application/json"}), 400

    payload = request.get_json(silent=True) or {}
    aadhar = str(payload.get("aadhar") or payload.get("aadharNumber") or "").strip()

    if not aadhar:
        return jsonify({"success": False, "error": "Missing 'aadhar' field in request body"}), 400

    result = get_ration_card_from_aadhar(aadhar)

    status = 200 if result.get("success") else 400
    return app.response_class(
        response=json.dumps(result, indent=2, ensure_ascii=False),
        status=status,
        mimetype="application/json",
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
