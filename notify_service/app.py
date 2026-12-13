import os, smtplib, hmac
from email.message import EmailMessage
from flask import Flask, request

app = Flask(__name__)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/notify")
def notify():
    key = os.getenv("NOTIFY_API_KEY", "")
    if not key or not hmac.compare_digest(request.headers.get("X-API-Key", "").encode(), key.encode()):
        return {"error": "ruxsat yo'q"}, 401
    d = request.get_json(silent=True)
    if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and d[k].strip() for k in ("email","name","title")):
        return {"error": "email, name, title kerak"}, 400
    text = f"Hurmatli {d['name']}, \"{d['title']}\" maqolangiz konferensiyaga qabul qilindi."
    host = os.getenv("SMTP_HOST")
    if not host:  # sinov rejimi
        print(f"[xabarnoma] {d['email']}: {text}", flush=True)
        return {"sent": False, "logged": True}
    try:
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = "Maqola qabul qilindi", os.environ["SMTP_USER"], d["email"]
        m.set_content(text)
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as s:
            s.starttls(); s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]); s.send_message(m)
    except (OSError, smtplib.SMTPException, ValueError):
        return {"error": "email yuborilmadi"}, 502
    return {"sent": True}