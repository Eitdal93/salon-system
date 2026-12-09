"""استخدام: python setup_salon.py "اسم الصالون" 4821 https://yourdomain.com"""
import sys, qrcode
from sqlmodel import Session
from main import engine, Salon

name, pin, base = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/")
with Session(engine) as s:
    salon = Salon(name=name, staff_pin=pin)
    s.add(salon); s.commit(); s.refresh(salon)
    qrcode.make(f"{base}/s/{salon.token}").save(f"qr_{salon.token}.png")
    print("QR للزبونات :", f"{base}/s/{salon.token}")
    print("لوحة الموظفة:", f"{base}/staff/{salon.token}")
