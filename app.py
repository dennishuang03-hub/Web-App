import os, re, requests, time, hashlib, binascii, re
from functools import wraps
from urllib.parse import urlencode
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import base64
from ipfshttpclient.exceptions import Error as IpfsError
import time 

import io, json, datetime, base64, sys, pprint, subprocess, tempfile, typing
import config
from crypto import CPABSE, group            # ← crypto engine you built
from Crypto.Hash import keccak
from ipfs import add_encrypted_file, get_encrypted_file       # ← helper that pins to IPFS
from utils  import load_gp_pk, mint_sk, load_params, check_policy
from zkp_schnorr import generate_schnorr_keypair, create_schnorr_proof, verify_schnorr_proof, g, p
from web3 import Web3
from eth_account import Account
from pathlib import Path 
from flask import (
    Flask, render_template, redirect, url_for, session, send_file, Blueprint,
    request, jsonify, flash, current_app
)


w3 = Web3(Web3.HTTPProvider("http://ganache:8545"))
deployer = Account.from_key(config.DEPLOYER_PRIVKEY)
w3.eth.default_account = deployer.address
w3.eth.default_chain_id = config.CHAIN_ID

deployer = Account.from_key(config.DEPLOYER_PRIVKEY)
w3.eth.default_account = deployer.address
print(f"Deployer address: {deployer.address}")

bp = Blueprint('chain', __name__)
ROLE_MAP = {
    1: 'ADMIN',
    2: 'HOSPITAL_ADMIN',
    3: 'PATIENT',
    4: 'DOCTOR'
}

# def _load_abi(name: str):
#     abi_path = Path(__file__).with_suffix("") \
#                  .parent / "contracts" / f"{name}_abi.json"
#     with open(abi_path) as f:
#         return json.load(f)
    
def _load_abi(name: str):
    # assumes your project structure is:
    # /app.py
    # /artifacts/contracts/UserManager.sol/UserManager_abi.json
    # /artifacts/contracts/DataSharing.sol/DataSharing_abi.json
    # /artifacts/contracts/SearchLog.sol/SearchLog_abi.json
    base = Path(__file__).parent
    abi_path = (base
                / "artifacts"
                / "contracts"
                / f"{name}.sol"
                / f"{name}_abi.json")
    if not abi_path.exists():
        raise FileNotFoundError(f"Cannot find ABI for {name!r} at {abi_path}")
    return json.loads(abi_path.read_text())

# user_manager   = w3.eth.contract(
#                     address=Web3.to_checksum_address(config.USER_MGR_ADDR),
#                     abi=_load_abi("UserManager"))

um_meta       = _load_abi("UserManager")
user_manager  = w3.eth.contract(
    address=Web3.to_checksum_address(config.USER_MGR_ADDR),
    abi=um_meta["abi"]
)

# data_sharing   = w3.eth.contract(
#                     address=Web3.to_checksum_address(config.DATA_SHARE_ADDR),
#                     abi=_load_abi("DataSharing"))

meta = _load_abi("DataSharing")          # load the whole JSON
data_sharing = w3.eth.contract(
    address=Web3.to_checksum_address(config.DATA_SHARE_ADDR),
    abi=meta["abi"]                      # ← pass just the "abi" list
)


# search_log     = w3.eth.contract(
#                     address=Web3.to_checksum_address(config.SEARCH_LOG_ADDR),
#                     abi=_load_abi("SearchLog"))

sl_meta       = _load_abi("SearchLog")
search_log    = w3.eth.contract(
    address=Web3.to_checksum_address(config.SEARCH_LOG_ADDR),
    abi=sl_meta["abi"]
)

cpabse = CPABSE()

os.makedirs('logs', exist_ok=True)
for fn in ("Uploads.json", "UserLogs.json", "SearchLogs.json"):
    open(os.path.join('logs', fn), 'a').close()

def append_file_log(filename: str, event: dict):
    """
    Append a single JSON object as a new line to logs/<filename>
    """
    path = os.path.join('logs', filename)
    with open(path, "a") as f:
        f.write(json.dumps(event) + "\n")


app = Flask(__name__)
app.secret_key = config.SECRET_KEY


db = mysql.connector.connect(
    host=config.MYSQL_HOST,       
    user=config.MYSQL_USER,
    password=config.MYSQL_PASSWORD,
    database=config.MYSQL_DB
)
cursor = db.cursor(dictionary=True, buffered=True)

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))  # Redirect to login if not logged in
        return f(*args, **kwargs)
    return decorated_function

def log_activity(user_id, username, role, action, resource=None, resource_id=None, details=None):
    ip = request.remote_addr if request else None
    try:
        cursor.execute(
            """
            INSERT INTO activity_log
              (user_id, username, role, action, resource, resource_id, details, ip_address)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (user_id, username, role, action, resource, resource_id, details, ip)
        )
        db.commit()
    except Exception as e:
        app.logger.error(f"Failed to write to activity_log: {e}")
        db.rollback()


# -- Routes --  
@app.route('/login', methods=['GET', 'POST'])  
def login():  
    if 'username' in session and 'role' in session:
        role = session['role']
        if role == 1:
            return redirect(url_for('system_admin_dashboard'))
        elif role == 2:
            return redirect(url_for('hospital_admin_dashboard'))
        elif role == 3:
            return redirect(url_for('patient_dashboard'))
        elif role == 4:
            return redirect(url_for('doctor_dashboard'))

    if request.method == 'POST':  
        username = request.form.get('username')  
        password = request.form.get('password')  

        print(f"Username: {username}, Password: {password}") 

        cursor.execute("SELECT * FROM login WHERE Username = %s AND Password = %s", (username, password))
        user = cursor.fetchone()

        if user:
            session['username'] = user['Username']
            session['role'] = user['Role']
            session['UserID'] = user['UserID']
            print(f"Session: {session['username']}, Role: {session['role']}")

            role = user['Role']
            if role == 1:
                return redirect(url_for('system_admin_dashboard'))
            elif role == 2:
                cursor.execute("SELECT HospitalName FROM hospital_admin_profile WHERE UserID=%s", (user['UserID'],))
                row = cursor.fetchone()

                if row:
                    session['hospital_name'] = row['HospitalName']
                else:
                    session['hospital_name'] = None
                return redirect(url_for('hospital_admin_dashboard'))
            elif role == 3:
                return redirect(url_for('patient_dashboard'))
            elif role == 4:
                cursor.execute("SELECT sk_json FROM user_seckey WHERE UserID=%s", (user['UserID'],))
                row = cursor.fetchone()
                if row:
                    session['sk_json'] = row['sk_json']
                else:
                    session['sk_json'] = None
                return redirect(url_for('doctor_dashboard'))
            else:
                return "Unknown role", 403
            
        else:
            return render_template('login.html', error="Invalid username or password!")

    return render_template('login.html')  

@app.route('/logout')
def logout():
    session.pop('username', None)
    session.pop('role', None)
    return redirect(url_for('login'))


@app.route('/')
@login_required  
def index():  
    username = session.get('username')
    if username:
        return jsonify(message=f"Hello, welcome {username}!")
    else:
        return jsonify(message="Hello, welcome guest!")
    
def _save_evt(fname: str, evt) -> None:
    """
    Append a single decoded event to logs/<fname>.  Each line is a JSON object.
    """
    payload = {
        "event"      : evt.event,                
        "txHash"     : evt.transactionHash.hex(),
        "block"      : evt.blockNumber,
        "timestamp"  : int(time.time()),         
        "args"       : dict(evt.args)             
    }
    append_file_log(fname, payload)              

# ---------- helpers ---------------------------------------------------------
def _onchain_register(role: int, eth_addr: str, username: str, dept: str = "", hospital_code: str = "", licence: str = "", hospital: str = "General"):
    try:
        print("it is inside the onchain register function")
        if role == 4:         # doctor
            tx = user_manager.functions.addDoctor(
                    eth_addr, username, dept, hospital_code, licence
                 ).transact()
        else:                 # patient
            tx = user_manager.functions.addPatient(
                    eth_addr, username, hospital
                 ).transact()

        receipt = w3.eth.wait_for_transaction_receipt(tx)

        evt_list = user_manager.events.UserAdded().process_receipt(receipt)
        if evt_list:
            _save_evt("UserLogs.json", evt_list[0])

        current_app.logger.info(
            "✅ UserManager tx %s mined in block %d",
            receipt.transactionHash.hex(), receipt.blockNumber)
        return receipt.transactionHash.hex()
    except Exception as e:
        current_app.logger.error("UserManager write failed: %s", e)
        raise RuntimeError("Blockchain register failed") from e


def _onchain_add_record(cid: str, policy: str, raw_kw: str):
    """
    cid    : IPFS hash (string)
    policy : CP-ABSE access-policy string
    raw_kw  – comma-separated string from the <input> (“heart, angio, 2024”)
    """
    try:
        tx_hash = data_sharing.functions.logDataEvent(cid, policy, raw_kw).transact()
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

        evt_list = data_sharing.events.DataShared().process_receipt(receipt)
        print(f"evt_list: {evt_list}")
        if evt_list:
            _save_evt("Uploads.json", evt_list[0])

        current_app.logger.info(
            "🔗 DataSharing tx %s mined in block %d",
            receipt.transactionHash.hex(), receipt.blockNumber
        )
        return receipt.transactionHash.hex()

    except Exception as e:
        current_app.logger.error("Blockchain logDataEvent failed: %s", e)
        raise RuntimeError("On-chain upload log failed") from e


def _onchain_log_search(keyword: str):
    try:
        kwhash = hashlib.sha256(keyword.encode()).hexdigest()
        tx = search_log.functions.logSearch([kwhash]).transact()
        receipt = w3.eth.wait_for_transaction_receipt(tx)

        evt_list = search_log.events.SearchPerformed().process_receipt(receipt)
        if evt_list:
            _save_evt("SearchLogs.json", evt_list[0])

        current_app.logger.info("📘 SearchLog tx mined %s", receipt.transactionHash.hex())
    except Exception as e:
        raise RuntimeError(f"Blockchain logSearch failed: {e}")



###############################################################################
#                            SYSTEM ADMIN SECTION                             #
###############################################################################
    
@app.route('/system_admin/dashboard', methods=['GET','POST'])  
@login_required  
def system_admin_dashboard():  
    if request.method == 'POST':                       # the hidden forms
        form_type = request.form.get('form_type')           # NEW
        if form_type == 'hospital_admin':                   # ← NEW branch
            # ---------- add a Hospital-Admin account ----------
            fullname  = request.form['full_name']
            username  = request.form['username']
            password  = request.form['password']

            hospital_code  = request.form.get('hospital_code')  or None
            hospital_name  = request.form.get('hospital_name')  or None
            phone          = request.form.get('phone')          or None
            email          = request.form.get('email')          or None

            try:
                cursor.execute("""
                    INSERT INTO login (Username, Password, Role)
                    VALUES (%s,%s,2)            -- 2 == HOSPITAL_ADMIN
                """, (username, password))
                uid = cursor.lastrowid

                cursor.execute("""
                    INSERT INTO hospital_admin_profile
                        (UserID, FullName, HospitalCode, HospitalName, Phone, Email)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    uid, fullname, hospital_code, hospital_name, phone, email
                ))

                # you may add a dedicated profile table later; for now we’re done
                db.commit()
                flash('Hospital-Admin created ✔', 'success')
            except Exception as e:
                db.rollback()
                flash(f'Could not create Hospital-Admin: {e}', 'danger')

            return redirect(url_for('system_admin_dashboard'))

        uid = int(request.form['user_id'])

        # fetch role to decide which profile table to look at
        cursor.execute("SELECT Role FROM login WHERE UserID=%s", (uid,))
        row = cursor.fetchone()
        if not row:
            flash("User not found", "danger")
            return redirect(url_for('system_admin_dashboard'))

        role = row['Role']
        attrs = ["role:doctor" if role == 4 else "role:patient"]

        if role == 4:                                  # doctor attributes
            cursor.execute("""SELECT Department, HospitalCode, MedicalLicence
                               FROM doctor_profile WHERE UserID=%s""", (uid,))
            d = cursor.fetchone()
            attrs += [
                f"dept:{d['Department']}",
                f"hospital:{d['HospitalCode']}",
                f"licence:{d['MedicalLicence']}"
            ]
        else:                                           # patient attributes
            attrs.append("hospital:General")            # adapt if multiple

        try:
            sk_json = mint_sk(uid, attrs)               # ----> utils helper
            cursor.execute("""INSERT INTO user_seckey (UserID, sk_json)
                               VALUES (%s,%s)""", (uid, sk_json))
            db.commit()
            # flash(f"Secret key issued for UID {uid}", "success")
        except Exception as e:
            db.rollback()
            flash(f"Could not issue SK: {e}", "danger")

        return redirect(url_for('system_admin_dashboard'))
    
    # -------- GET: display dashboard ----------------------------
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role<>1")
    total_users = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=2")
    total_admins = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=4")
    total_doctors = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=3")
    total_patients = cursor.fetchone()['n']

    # joined patient list
    cursor.execute("""
        SELECT l.UserID, l.Username, pp.FullName, pp.BirthDate, pp.Phone, pp.Email, pp.HospitalName 
        FROM login AS l JOIN patient_profile AS pp ON pp.UserID = l.UserID 
        LEFT JOIN user_seckey AS sk ON sk.UserID = l.UserID 
        WHERE l.Role = 3 AND sk.UserID IS NULL
    """)
    patients = cursor.fetchall()

    # joined doctor list  (you can adapt later)
    cursor.execute("""
        SELECT l.UserID, l.Username, dp.FullName, dp.MedicalLicence, dp.HospitalName, dp.Department, dp.Phone, 
                   dp.Email, dp.HospitalCode, dp.LicenceExpires
        FROM login AS l JOIN doctor_profile AS dp ON dp.UserID = l.UserID 
        LEFT JOIN user_seckey AS sk ON sk.UserID = l.UserID 
        WHERE l.Role = 4 AND sk.UserID IS NULL;
    """)
    doctors = cursor.fetchall()

    cursor.execute("""
        SELECT l.UserID, l.Username, ha.FullName, ha.HospitalCode, ha.HospitalName,
            ha.Phone, ha.Email
        FROM login l
        JOIN hospital_admin_profile ha ON ha.UserID = l.UserID
        WHERE l.Role = 2
    """)
    hospital_admins = cursor.fetchall()

    return render_template("system_admin_dashboard.html",
                           patients=patients, doctors=doctors,
                           total_users=total_users, total_admins=total_admins,
                           total_doctors=total_doctors, total_patients=total_patients, hospital_admins=hospital_admins)

# -------- System-Admin: delete a Hospital-Admin user ------------------------
@app.post('/system_admin/delete_hadmin/<int:uid>')
@login_required
def delete_hadmin(uid):
    if session.get('role') != 1:            # role 1 == system admin
        return "Forbidden", 403

    try:
        # 1) remove the profile row
        cursor.execute("DELETE FROM hospital_admin_profile WHERE UserID=%s", (uid,))
        # 2) remove the login row (CASCADE is safer if you have FK)
        cursor.execute("DELETE FROM login WHERE UserID=%s AND Role=2", (uid,))
        db.commit()
        flash("Hospital-admin deleted ✔", "success")
    except Exception as e:
        db.rollback()
        flash(f"Could not delete user: {e}", "danger")

    return redirect(url_for('system_admin_dashboard'))


###############################################################################
#                            HOSPITAL ADMIN SECTION                           #
###############################################################################
@app.route('/hospital_admin/dashboard', methods=['GET','POST'])  
@login_required  
def hospital_admin_dashboard():  
    hospital = session.get('hospital_name') 
    print(f"Hospital: {hospital}")
    if request.method == 'POST':
        form_type = request.form.get('form_type')
        print(f"Form type: {form_type}")
        full_name   = request.form['full_name']
        username    = request.form['username']
        password    = request.form['password']         

        try:
            cursor.execute("""
                INSERT INTO login (Username, Password, Role)
                VALUES (%s, %s, %s)
            """, (
                username,
                password,
                3 if form_type == 'patient' else 4
            ))
            uid = cursor.lastrowid

            print("hello i havent executing patient profile insert")
            if form_type == 'patient':
                birth_date = request.form.get('birth_date') or None
                phone      = request.form.get('phone')      or None
                email      = request.form.get('email')      or None

                cursor.execute("""
                  INSERT INTO patient_profile
                    (UserID, FullName, BirthDate, Phone, Email, HospitalName)
                  VALUES (%s,%s,%s,%s,%s,%s)
                """, (uid, full_name, birth_date, phone, email, hospital))

                print("hello i am done executing patient profile insert")

            else:  # doctor
                hospital_code = request.form.get('hospital_code') or None
                licence_expires = request.form.get('licence_expires') or None
                email           = request.form.get('email')           or None
                medical_license = request.form.get('medical_license') or None
                department      = request.form.get('department')      or None
                phone           = request.form.get('phone')           or None

                print(f"Doctor data: {full_name}, {medical_license}, {department}, {hospital_code}, {licence_expires}, {phone}, {email}")

                cursor.execute("""
                  INSERT INTO doctor_profile
                    (UserID, FullName, MedicalLicence, HospitalName, Department, HospitalCode, LicenceExpires, Phone, Email)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (uid, full_name, medical_license, hospital, department, hospital_code, licence_expires,  phone, email))

            acct   = w3.eth.account.create()
            wallet = acct.address
            priv_key = acct.key.hex()
            print(f"New wallet created: {wallet}, privkey={priv_key}")
    
            cursor.execute("""INSERT INTO eth_keys (user_id, privkey) VALUES (%s, %s)""", (uid, priv_key))
            print("here")

            if form_type == 'doctor':
                x, Y = generate_schnorr_keypair()
                cursor.execute("""
                    UPDATE eth_keys
                        SET schnorr_priv = %s,
                            schnorr_pub  = %s
                        WHERE user_id = %s
                """, (hex(x), hex(Y), uid))

            role_int = 3 if form_type == 'patient' else 4

            if role_int == 4:       # doctor
                print("the user is a doctor")
                _onchain_register(
                    role_int, wallet, username,
                    dept=request.form.get('department', ''),
                    hospital_code=request.form.get('hospital_code', ''),
                    licence=request.form.get('medical_license', '')
                )
            else:                   # patient
                print("the user is a patient")
                _onchain_register(
                    role_int, wallet, username,
                    hospital=request.form.get('hospital', 'General')
                )

            # finally commit
            db.commit()
            flash(f"{form_type.title()} created successfully!", "success")
            flash("✅ User added & recorded on blockchain", "success")

        except Exception as e:
            db.rollback()
            flash(f"Could not create {form_type}: {e}", "danger")

        return redirect(url_for('hospital_admin_dashboard'))

    # -------- GET: display dashboard ----------------------------
    # quick counters
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role<>1")
    total_users = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=2")
    total_admins = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=4")
    total_doctors = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=3")
    total_patients = cursor.fetchone()['n']

    # joined patient list
    cursor.execute("""
        SELECT l.UserID, l.Username, p.FullName, p.BirthDate, p.Phone, p.Email, p.HospitalName,
               CASE WHEN sk.UserID IS NOT NULL THEN 1 ELSE 0 END AS sk_minted
        FROM login l
        LEFT JOIN patient_profile p ON l.UserID = p.UserID
        LEFT JOIN user_seckey sk ON sk.UserID = l.UserID
        WHERE l.Role = 3 AND p.HospitalName = %s
    """, (hospital,))
    patients = cursor.fetchall()

    # Doctors with SK minted status
    cursor.execute("""
        SELECT l.UserID, l.Username, d.FullName, d.MedicalLicence, d.HospitalName,
               d.Department, d.HospitalCode, d.LicenceExpires,
               d.Phone, d.Email,
               CASE WHEN sk.UserID IS NOT NULL THEN 1 ELSE 0 END AS sk_minted
        FROM login l
        LEFT JOIN doctor_profile d ON l.UserID = d.UserID
        LEFT JOIN user_seckey sk ON sk.UserID = l.UserID
        WHERE l.Role = 4 AND d.HospitalName = %s
    """, (hospital,))
    doctors = cursor.fetchall()
    
    return render_template("hospital_admin_dashboard.html",
                           patients=patients, doctors=doctors,
                           total_users=total_users, total_admins=total_admins,
                           total_doctors=total_doctors, total_patients=total_patients)



# -------- Hospital-Admin: delete a Patient/Doctor ---------------------------
@app.post('/hospital_admin/delete_user/<int:uid>')
@login_required
def ha_delete_user(uid):
    if session.get('role') != 2:        # 2 == HOSPITAL_ADMIN
        return "Forbidden", 403

    try:
        # 1) drop profile row first (no-op if the table isn’t relevant)
        cursor.execute("DELETE FROM patient_profile WHERE UserID=%s", (uid,))
        cursor.execute("DELETE FROM doctor_profile  WHERE UserID=%s", (uid,))

        # 2) then remove the login row (role 3 = patient, 4 = doctor)
        cursor.execute(
            "DELETE FROM login WHERE UserID=%s AND Role IN (3,4)",
            (uid,)
        )

        db.commit()
        flash("User deleted ✔", "success")
    except Exception as e:
        db.rollback()
        flash(f"Could not delete user: {e}", "danger")

    return redirect(url_for('hospital_admin_dashboard'))
    
###############################################################################
#                            PATIENT  SECTION                                 #
###############################################################################
@app.route('/patient/dashboard', methods=['GET', 'POST'])
@login_required
def patient_dashboard():

    # ------------------------------------------------------------------ POST
    if request.method == 'POST':
        # -------- 1) validate inputs ----------------------------------------
        file_obj = request.files.get('file')
        policy   = request.form.get('policy', '').strip()        # ABE policy
        # raw_keywords = request.form.get('keywords', '').strip()  # e.g. "heart, angio, 2024"
        # keywords = [w.strip() for w in raw_keywords.split(',') if w.strip()]
        raw_keywords = request.form.get('keywords', '').strip().lower()
        tokens       = re.split(r'[\s,]+', raw_keywords)      # space OR comma
        keywords     = [t for t in dict.fromkeys(tokens) if t]  # dedup + keep order
        print(f"[DEBUG] File: raw_keywords: {raw_keywords}, Keywords: {keywords}")

        if not file_obj or not policy or not keywords:
            flash('File, Policy and Keyword(s) are all required.', 'warning')
            return redirect(url_for('patient_dashboard'))

        # -------- 2) encrypt with CP-ABSE -----------------------------------
        raw = file_obj.read()
        gp, pk = load_gp_pk()      
        start_ns = time.perf_counter_ns()              
        ct = cpabse.encrypt_multi(pk, raw, keywords)
        enc_ms = (time.perf_counter_ns() - start_ns) / 1_000_000
        app.logger.info(f"⏱️  Encryption time = {enc_ms:.2f} ms")

        # print(f"[DEBUG] CT: {ct}")  # debug output

        # -------- 3) build JSON blob to store --------------------------------
        ct_json = json.dumps({
            "iw_hashes":  ct["iw_hashes"],                   
            "policy":   policy,                          
            "keywords": keywords,                        
            "c0":       group.serialize(ct["c0"]).hex(),
            "c1":       group.serialize(ct["c1"]).hex(),
            "cipher_aes": ct["cipher_aes"]
        }, separators=(",", ":"))

        # print(f"[DEBUG] CT JSON: {ct_json}")  # debug output

        # -------- 4) pin ciphertext (AES blob) to IPFS -----------------------
        aes_bytes = base64.b64decode(ct["cipher_aes"])
        try:
            t0 = time.perf_counter_ns()
            cid = add_encrypted_file(aes_bytes)
            upload_ms = (time.perf_counter_ns() - t0) / 1e6
            app.logger.info(f"⏱️  IPFS upload time = {upload_ms:.2f} ms")          
        except Exception as e:
            app.logger.error("IPFS error: %s", e)
            flash('Could not upload to IPFS', 'danger')
            return redirect(url_for('patient_dashboard'))

        # -------- 5) store metadata in MySQL ---------------------------------
        try:
            db.ping(reconnect=True)                      
            cursor.execute("""
                INSERT INTO medicalrecord(owner_id, filename, cid, ct_json)
                VALUES (%s, %s, %s, %s)
            """, (session['UserID'], file_obj.filename, cid, ct_json))

            cursor.execute("SELECT privkey FROM eth_keys WHERE user_id = %s", (session['UserID'],))
            row = cursor.fetchone()
            if not row:
                raise Exception("Missing Ethereum key for user")

            _onchain_add_record(cid, policy, raw_keywords)


            db.commit()
            log_activity(
                session['UserID'],
                session.get('username'),
                session.get('role'),
                action='upload',
                resource='medicalrecord',
                resource_id=cursor.lastrowid,
                details=f"filename={file_obj.filename}, cid={cid}"
            )
            flash('File encrypted & uploaded ✔', 'success')
        except Exception as e:
            db.rollback()
            app.logger.error("DB insert error: %s", e)
            flash('DB error — upload aborted', 'danger')

        return redirect(url_for('patient_dashboard'))

    cursor.execute("""
        SELECT id, filename, cid, uploaded_at
        FROM medicalrecord
        WHERE owner_id = %s
        ORDER BY uploaded_at DESC
    """, (session['UserID'],))
    records = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE UserID=%s AND role=3", (session['UserID'],))
    total_patient = cursor.fetchone()['n']

    cursor.execute("SELECT COUNT(*) AS n FROM medicalrecord WHERE owner_id=%s", (session['UserID'],))
    num_uploads = cursor.fetchone()['n']

    cursor.execute("SELECT IFNULL(SUM( OCTET_LENGTH(ct_json)/1e6 ),0) AS mb FROM medicalrecord WHERE owner_id=%s", (session['UserID'],))
    megabytes = cursor.fetchone()['mb']

    cursor.execute("SELECT DATEDIFF(CURDATE(), MAX(uploaded_at)) AS days FROM medicalrecord WHERE owner_id=%s", (session['UserID'],))
    days_since = cursor.fetchone()['days'] or 0

    stats = dict(num_uploads=num_uploads, megabytes=megabytes,
             total_patient=total_patient, days_since=days_since)

    return render_template('patient_dashboard.html', stats=stats,records=records)


@app.get('/patient/download/<int:rid>')
@login_required
def patient_download(rid):
    if session.get('role') != 3:
        return redirect(url_for('logout'))

    # Only allow patient to access their own records!
    cursor.execute(
        "SELECT ct_json, filename, cid, owner_id FROM medicalrecord WHERE id=%s", (rid,))
    row = cursor.fetchone()
    if not row or row['owner_id'] != session['UserID']:
        return "Not authorized", 403

    ct_js = json.loads(row['ct_json'])
    c0 = group.deserialize(bytes.fromhex(ct_js['c0']))

    try:
        aes_bytes = get_encrypted_file(row['cid'])
    except Exception as exc:
        return f'Failed to fetch from IPFS: {exc}', 500

    ct = {
        'c0': c0,
        'cipher_aes': base64.b64encode(aes_bytes).decode()
    }

    # For patient, decrypt with their own key (optional, depending on your CP-ABSE setup)
    # If patient files are not encrypted for self-access, you can just serve the encrypted file

    try:
        # If you have patient SK, do decryption
        sk_raw = session.get('sk_json')
        if sk_raw:
            sk_wire = json.loads(sk_raw)
            sk = {
                'gid': sk_wire['gid'],
                'attrs': sk_wire['attrs'],
                'd': group.deserialize(bytes.fromhex(sk_wire['d'])),
                'dk': {attr: group.deserialize(bytes.fromhex(v)) for attr, v in sk_wire['dk'].items()}
            }
            plaintext = cpabse.decrypt(sk, ct)
            data = io.BytesIO(plaintext)
        else:
            # If no SK, just provide the encrypted file as-is
            data = io.BytesIO(aes_bytes)
    except Exception as exc:
        return f'Decryption failed: {exc}', 400

    return send_file(
        data,
        as_attachment=True,
        download_name=row['filename']
    )


###############################################################################
#                            DOCTOR SECTION                                   #
###############################################################################
def _dehex(elem_hex: str):
    return group.deserialize(bytes.fromhex(elem_hex))

@app.post("/doctor/search")
@login_required
def doctor_search():
    print("[DEBUG] Doctor search request received")
    if session.get("role") != 4:         
        return jsonify(error="forbidden"), 403
    
    data = request.get_json(silent=True) or {}
    proof_raw = data.get("proof")
    pub_hex   = data.get("pub")
    try:
        Y = int(pub_hex, 16)
        R = int(proof_raw["R"], 16)
        s = int(proof_raw["s"], 16)
        c = int(proof_raw["c"], 16)
    except Exception as e:
        current_app.logger.error("ZKP parse error: %s proof=%s pub=%s",
                                 e, proof_raw, pub_hex)
        return jsonify(error="Invalid ZKP format"), 400

    current_app.logger.debug(
      "[ZKP verify] g=%d\np=%d\nY=%d\nR=%d\ns=%d\nc=%d",
      g, p, Y, R, s, c
    )
    lhs = pow(g, s, p)
    rhs = (R * pow(Y, c, p)) % p
    current_app.logger.debug(
      "[ZKP verify] g^s mod p = %d\nR·Y^c mod p = %d", lhs, rhs
    )
    if lhs != rhs:
        return jsonify(error="ZKP failed"), 403
    
    print("✅ ZKP verification approved for doctor search.")
    
    sk_raw = session.get('sk_json')
    if not sk_raw:
        return jsonify(error="Secret key missing"), 400
    
    try:
        sk_wire = json.loads(sk_raw)
    except json.JSONDecodeError:
        return jsonify(error="Bad SK format"), 500
    
    attrs = sk_wire.get('attrs', [])

    print("I AM HERE!")

    data = request.get_json(silent=True) or {}
    kw_hashes = data.get("kw_hashes")
    Tw_hexes  = data.get("Tws")
    # print(f"[DEBUG] Search request data: {data}")
    # print(f"[DEBUG] Search request kw_hashes: {kw_hashes}, Tw_hexes: {Tw_hexes}")

    if not isinstance(kw_hashes, list) or not isinstance(Tw_hexes, list):
        return jsonify(error="kw_hashes and Tws must be arrays"), 400
    if len(kw_hashes) == 0 or len(kw_hashes) != len(Tw_hexes):
        return jsonify(error="kw_hashes and Tws arrays must be nonempty and of equal length"), 400

    Tw_list = []
    for idx, tw_hex in enumerate(Tw_hexes):
        try:
            Tw = group.deserialize(bytes.fromhex(tw_hex))
            Tw_list.append(Tw)
        except Exception:
            return jsonify(error=f"bad Tw encoding at index {idx}"), 400

    cursor.execute("""
        SELECT id, filename, cid, uploaded_at, ct_json
          FROM medicalrecord
    """)
    all_rows = cursor.fetchall()
    # print(f"[DEBUG] Total records fetched: {len(all_rows)}", file=sys.stderr)

    matched = []
    for row in all_rows:
        rec_id = row["id"]
        ct_js = json.loads(row["ct_json"])
        # print(f"ct_js for record {rec_id}: {ct_js}", file=sys.stderr)

        policy = ct_js.get("policy", "")
        if not check_policy(policy, attrs):
            print(f"[DEBUG] Policy check failed for {row['id']}: {policy} vs {attrs}", file=sys.stderr)
            continue

        stored_hashes = ct_js.get("iw_hashes", [])
        if not isinstance(stored_hashes, list):
            stored_hashes = [ct_js.get("iw_hashes")]

        print(f"[DEBUG] Record {rec_id} stored_hashes (patient): {stored_hashes}", file=sys.stderr)
        print(f"[DEBUG] Record {rec_id} doctor kw_hashes:      {kw_hashes}",   file=sys.stderr)

        if not all(h in stored_hashes for h in kw_hashes):
            continue

        ok = True
        for i, kw_h in enumerate(kw_hashes):
            try:
                c0_elem = group.deserialize(bytes.fromhex(ct_js["c0"]))
                c1_elem = group.deserialize(bytes.fromhex(ct_js["c1"]))
            except Exception as e:
                print(f"[DEBUG] Record {rec_id}: failed to deserialize c0/c1: {e}", file=sys.stderr)
                ok = False
                break

            idx_elem = {
                "c0":      c0_elem,
                "c1":      c1_elem,
                "iw_hash": kw_h    
            }

            token = {"Tw": Tw_list[i], "kw_hash": kw_h}
            print(f"[DEBUG] I AM HERE {rec_id} idx_elem: {idx_elem}, token: {token}", file=sys.stderr)
            if not cpabse.search(idx_elem, token):
                ok = False
                break

        if not ok:
            continue
        
        matched.append({
            "id":          row["id"],
            "filename":    row["filename"],
            "cid":         row["cid"],
            "uploaded_at": row["uploaded_at"].isoformat(),
        })  

    print("[DEBUG] matched ->", matched, file=sys.stderr)

    try:
        for kw_h in kw_hashes:
            _onchain_log_search(kw_h)        
    except Exception as e:
        current_app.logger.error("⚠ search-log tx failed: %s", e)

    return jsonify(results=matched)


@app.post('/api/trapdoor')
def api_trapdoor():
    print("[DEBUG] Trapdoor request received")
    data = request.get_json(silent=True) or {}
    kw   = (data.get('keyword') or '').strip().lower()
    sk_raw = data.get('sk')

    if not kw or sk_raw is None:
        return jsonify(error='missing input'), 400

    # ── normalize sk_raw
    try:
        while isinstance(sk_raw, str):
            sk_raw = json.loads(sk_raw)
    except json.JSONDecodeError:
        return jsonify(error='SK not valid JSON'), 400

    sk_wire = sk_raw         # now definitely a dict

    print(f"[DEBUG] Trapdoor request: keyword='{kw}', sk={sk_wire}")

    # deserialize group elements
    sk = {
        "gid":   sk_wire["gid"],
        "attrs": sk_wire["attrs"],
        "d":     group.deserialize(bytes.fromhex(sk_wire["d"])),
        "dk":    {a: group.deserialize(bytes.fromhex(v))
                  for a, v in sk_wire["dk"].items()}
    }
    print(f"[DEBUG] SK deserialized: {sk}")

    token = cpabse.trapdoor(sk, kw)
    token["Tw"] = group.serialize(token["Tw"]).hex()   # Element → hex str
    if isinstance(token.get("kw_hash"), bytes):        # bytes → hex str
        token["kw_hash"] = token["kw_hash"].hex()

    token.pop("t", None)   

    print(f"[DEBUG] Trapdoor token: {token}")

    # debug_json(token, "trapdoor token")
    return jsonify(token) 


def find_bad_json(obj, path="$"):
    """Recursively locate the first value that json.dumps can't handle."""
    try:
        json.dumps(obj); return None                # Already safe
    except TypeError:
        # Walk dicts, lists, tuples
        if isinstance(obj, dict):
            for k, v in obj.items():
                bad = find_bad_json(v, f"{path}.{k}")
                if bad: return bad
        elif isinstance(obj, (list, tuple)):
            for i, v in enumerate(obj):
                bad = find_bad_json(v, f"{path}[{i}]")
                if bad: return bad
        # Leaf is the culprit
        return (path, obj)

@app.route('/doctor/dashboard')  
@login_required  
def doctor_dashboard():  
    # app.py  (add just after successful login for Role 4)
    cursor.execute("SELECT sk_json FROM user_seckey WHERE UserID=%s", (session['UserID'],))
    row = cursor.fetchone()
    session['sk_json'] = row['sk_json'] if row else None
    print(f"Doctor SK JSON: {session['sk_json']}")

    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role<>1")
    total_users = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=2")
    total_admins = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=4")
    total_doctors = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM login WHERE Role=3")
    total_patients = cursor.fetchone()['n']

    # joined patient list
    cursor.execute("""
        SELECT l.UserID, l.Username, pp.FullName, pp.BirthDate, pp.Phone, pp.Email 
        FROM login AS l JOIN patient_profile AS pp ON pp.UserID = l.UserID 
        LEFT JOIN user_seckey AS sk ON sk.UserID = l.UserID 
        WHERE l.Role = 3 AND sk.UserID IS NULL
    """)
    patients = cursor.fetchall()

    # joined doctor list  (you can adapt later)
    cursor.execute("""
        SELECT l.UserID, l.Username, dp.FullName, dp.MedicalLicence, dp.Department, dp.Phone, 
                   dp.Email, dp.HospitalCode, dp.LicenceExpires
        FROM login AS l JOIN doctor_profile AS dp ON dp.UserID = l.UserID 
        LEFT JOIN user_seckey AS sk ON sk.UserID = l.UserID 
        WHERE l.Role = 4 AND sk.UserID IS NULL;
    """)
    doctors = cursor.fetchall()


    cursor.execute("""
      SELECT id, action, resource, resource_id, details, ip_address, created_at
        FROM activity_log
       WHERE user_id = %s
       ORDER BY created_at DESC
    """, (session['UserID'],))
    activity_logs = cursor.fetchall()


    return render_template('doctor_dashboard.html', sk_json=session.get('sk_json'), patients=patients, doctors=doctors, total_users=total_users,
                           total_admins=total_admins, total_doctors=total_doctors, total_patients=total_patients, activity_logs=activity_logs)


@app.get('/doctor/download/<int:rid>')
@login_required
def doctor_download(rid):
    if session.get('role') != 4:
        return redirect(url_for('logout'))

    sk_raw = session.get('sk_json')
    if not sk_raw:
        return 'Secret key missing', 400

    sk_wire = json.loads(sk_raw)
    sk = {
        'gid':   sk_wire['gid'],
        'attrs': sk_wire['attrs'],
        'd':     _dehex(sk_wire['d']),
        'dk':    {attr: _dehex(v) for attr, v in sk_wire['dk'].items()}
    }

    cursor.execute(
        "SELECT ct_json, filename, cid FROM medicalrecord WHERE id=%s", (rid,))
    row = cursor.fetchone()
    if not row:
        return 'Record not found', 404

    ct_js = json.loads(row['ct_json'])
    c0 = _dehex(ct_js['c0'])

     # 5) Pull the raw AES‐ciphertext bytes from IPFS
    try:
        t0 = time.perf_counter_ns()
        aes_bytes = get_encrypted_file(row['cid'])
        download_ms = (time.perf_counter_ns() - t0) / 1e6
        app.logger.info(f"⏱️  IPFS download time = {download_ms:.2f} ms")
    except Exception as exc:
        return f'Failed to fetch from IPFS: {exc}', 500

    ct = {
        'c0':         c0,
        'cipher_aes': base64.b64encode(aes_bytes).decode()  
    }

    try:
        start_ns = time.perf_counter_ns()
        plaintext = cpabse.decrypt(sk, ct)
        dec_ms   = (time.perf_counter_ns() - start_ns) / 1_000_000
        app.logger.info(f"⏱️  Decryption time = {dec_ms:.2f} ms")
    except Exception as exc:
        return f'Decryption failed: {exc}', 400

    log_activity(
        session['UserID'],
        session.get('username'),
        session.get('role'),
        action='download',
        resource='medicalrecord',
        resource_id=rid,
        details=f"filename={row['filename']}, cid={row['cid']}"
    )

    # cursor.execute("""
    #     INSERT INTO activity_log
    #         (user_id, username, role, action, resource, resource_id, details, ip_address)
    #      VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    # """, (
    #     session['UserID'],
    #     session.get('username'),
    #     session.get('role'),
    #     'download',                # action
    #     'medicalrecord',           # resource
    #     rid,                       # resource_id
    #     f"filename={row['filename']}, cid={row['cid']}",  # details
    #     request.remote_addr        # ip_address
    # ))
    # db.commit()

    # pull original filename for Content-Disposition
    return send_file(
        io.BytesIO(plaintext),
        as_attachment=True,
        download_name=row['filename']
    )


@app.post('/api/schnorr/proof')
@login_required
def schnorr_proof():
    if session.get('role') != 4:
        return jsonify(error="forbidden"), 403

    uid = session['UserID']
    cursor.execute("SELECT schnorr_priv, schnorr_pub FROM eth_keys WHERE user_id=%s", (uid,))
    row = cursor.fetchone()
    if not row or not row['schnorr_priv']:
        return jsonify(error="no schnorr key"), 400

    x = int(row['schnorr_priv'], 16)
    raw_proof = create_schnorr_proof(x)
    current_app.logger.debug(
      "[ZKP create] g=%d\np=%d\nY=%s\nR=%s\ns=%s\nc=%s",
      g, p, row['schnorr_pub'],
      raw_proof['R'], raw_proof['s'], raw_proof['c']
    )
    proof = {
      "R": hex(raw_proof["R"]),
      "s": hex(raw_proof["s"]),
      "c": hex(raw_proof["c"])
    }
    return jsonify(zkp_proof=proof, zkp_pub=row['schnorr_pub'])


@app.post('/api/schnorr/verify')
@login_required
def schnorr_verify():
    data = request.get_json()
    proof = data.get('proof')
    pub   = data.get('pub')
    if not proof or not pub:
        return jsonify(error="missing proof/pub"), 400

    Y = int(pub, 16)
    valid = verify_schnorr_proof(Y, proof)
    return jsonify(valid=valid)

















@app.get('/ipfs/raw/<cid>')
@login_required
def ipfs_raw(cid: str):
    """
    Return the exact AES-GCM blob that is pinned on ipfs-node-1.
    • Works for any role ≥ Hospital-Admin (2). 
    • Sends the data as an attachment named <cid>.enc.
    • Does NOT decrypt or inspect the content.
    """
    # ---- (A) minimal access-control ---------------------------------------
    if session.get('role', 0) < 2:            # allow only Sys-Admin / Hosp-Admin
        return "Forbidden", 403

    # ---- (B) attempt to pull the block from the local IPFS node ----------
    try:
        aes_bytes = get_encrypted_file(cid)   # ipfs.py helper
    except Exception as exc:
        current_app.logger.error("IPFS fetch failed: %s", exc)
        return f"CID not found or IPFS offline: {exc}", 404

    # ---- (C) stream it out to the caller ----------------------------------
    return send_file(
        io.BytesIO(aes_bytes),
        as_attachment=True,
        download_name=f"{cid}.enc",
        mimetype="application/octet-stream"
    )

@app.route("/admin/view_sk/<int:uid>")
@login_required
def view_sk(uid):
    cursor.execute("SELECT sk_json FROM user_seckey WHERE UserID=%s", (uid,))
    row = cursor.fetchone()
    if not row:
        return "SK not found", 404
    json_pretty = json.dumps(json.loads(row["sk_json"]), indent=2)
    return f"<pre>{json_pretty}</pre>"

@app.route("/admin/view_hash/<int:uid>")
@login_required
def view_hash(uid):
    cursor.execute("SELECT ct_json FROM medicalrecord WHERE owner_id=%s", (uid,))
    row = cursor.fetchone()
    if not row:
        return "hash not found", 404
    json_pretty = json.dumps(json.loads(row["ct_json"]), indent=2)
    return f"<pre>{json_pretty}</pre>"

def verify_proof(proof: dict, pubsig: list[str]) -> bool:
    """
    proof   = dict sent by the browser (snarkjs format)
    pubsig  = list of public signals (all strings)
    Returns True / False
    """
    vk_path = config.ZKP_VK_PATH
    if not os.path.exists(vk_path):
        raise RuntimeError("VK file missing – compile circuit first")

    with tempfile.NamedTemporaryFile("w", delete=False) as f_proof, \
         tempfile.NamedTemporaryFile("w", delete=False) as f_pub:
        json.dump(proof, f_proof);   f_proof.flush()
        json.dump(pubsig, f_pub);    f_pub.flush()

        # Use snarkjs verifier (install inside your Docker image)
        cmd = ["snarkjs", "groth16", "verify", vk_path,
               f_pub.name, f_proof.name]
        ok  = subprocess.run(cmd, capture_output=True, text=True)
        return ok.returncode == 0

@app.route('/admin/login-table')
def show_login_table():
    cursor.execute("SELECT * FROM login")
    rows = cursor.fetchall()
    return {"rows": rows}   





def get_all_users() -> list[dict]:
    # 1. pull all UserAdded events
    if hasattr(user_manager.events.UserAdded, "createFilter"):
        ev_filter = user_manager.events.UserAdded.createFilter(fromBlock=0, toBlock="latest")
    else:
        ev_filter = user_manager.events.UserAdded().create_filter(from_block=0, to_block="latest")
    logs = ev_filter.get_all_entries()

    role_map = {
        0: "UNSET", 1: "ADMIN", 2: "HOSPITAL_ADMIN",
        3: "PATIENT", 4: "DOCTOR"
    }
    users = []

    for log in logs:
        addr = log["args"]["user"]
        # call the single users() getter
        username, role_int, dept, hosp_code, licence, hospital = \
            user_manager.functions.users(addr).call()

        users.append({
            "address":      addr,
            "username":     username,
            "role":         role_map.get(role_int, f"#{role_int}"),
            "department":   dept,
            "hospitalCode": hosp_code,
            "medicalLicense": licence,
            "hospital":     hospital,
            "block":        log["blockNumber"],
            "txHash":       log["transactionHash"].hex()
        })

    current_app.logger.info("📜 Returning %d users", len(users))
    return users

def get_all_uploads() -> list[dict]:
    """
    Fetch every DataShared event (patient upload) from the chain.
    Works with Web3.py 5.x and 6.x.
    """
    # pick correct filter builder
    if hasattr(data_sharing.events.DataShared, "createFilter"):
        event_filter = data_sharing.events.DataShared.createFilter(
            fromBlock=0,
            toBlock="latest"
        )
    else:
        event_filter = data_sharing.events.DataShared().create_filter(
            from_block=0,
            to_block="latest"
        )

    raw_logs = event_filter.get_all_entries()
    uploads = []

    for log in raw_logs:
        args = log["args"]
        uploads.append({
            "owner":       args["owner"],            # patient wallet
            "cid":         args["cid"],              # IPFS CID
            "policy":      args["policy"],           # ABSE policy string
            "timestamp":   args["timestamp"],        # on-chain timestamp
            "blockNumber": log["blockNumber"],
            "txHash":      log["transactionHash"].hex()
        })

    current_app.logger.info("📜 Returning %d uploads", len(uploads))
    return uploads

def get_all_searches() -> list[dict]:
    """
    Return every SearchPerformed event (doctor keyword search) from the chain.
    Works on Web3.py v5.x (createFilter) and v6.x (create_filter).
    """
    # build the filter
    if hasattr(search_log.events.SearchPerformed, "createFilter"):
        ev_filter = search_log.events.SearchPerformed.createFilter(
            fromBlock=0,
            toBlock="latest"
        )
    else:
        ev_filter = search_log.events.SearchPerformed().create_filter(
            from_block=0,
            to_block="latest"
        )

    raw_logs = ev_filter.get_all_entries()
    searches = []

    for log in raw_logs:
        args = log["args"]
        searches.append({
            "doctor":     args["doctor"],         # doctor's wallet address
            "keywords":   args["keywords"],       # list of keywords searched
            "timestamp":  args["timestamp"],      # on-chain timestamp
            "blockNumber": log["blockNumber"],
            "txHash":     log["transactionHash"].hex()
        })

    current_app.logger.info("📘 Returning %d search logs", len(searches))
    return searches



@app.get("/blockchain/uploads")
@login_required
def blockchain_uploads():
    try:
        return jsonify(get_all_uploads())
    except Exception as e:
        current_app.logger.exception("Failed to fetch uploads")
        return jsonify({"error": str(e)}), 500
    
@app.get("/blockchain/users")
@login_required
def blockchain_users():
    try:
        return jsonify(get_all_users())
    except Exception as e:
        return {"error": str(e)}, 500

@app.get("/blockchain/searches")
@login_required
def blockchain_searches():
    try:
        return jsonify(get_all_searches())
    except Exception as e:
        current_app.logger.exception("Failed to fetch search logs")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)