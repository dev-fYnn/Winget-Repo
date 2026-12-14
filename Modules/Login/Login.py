import time

from functools import wraps
from flask import Blueprint, request, render_template, session, flash, url_for, redirect

from Modules.Database.Database import SQLiteDatabase
from Modules.Login.Functions import check_Credentials, check_Rights
from Modules.Login.TwoFactor import is_2fa_enabled, verify_second_factor
from Modules.User.Functions import user_setup_finished
from main_extensions import limiter
from settings import TWOFA_PENDING_SECONDS, TWOFA_MAX_ATTEMPTS

login_bp = Blueprint('login_bp', __name__, template_folder='templates', static_folder='static')


@login_bp.route('/', methods=["GET"])
def index():
    if user_setup_finished():
        if "logged_in" in session and len(session['logged_in']) > 0:
            return redirect(url_for("ui_bp.index"))
        return render_template("index_login.html")
    else:
        return redirect(url_for("user_bp.add_user", back=False))


@login_bp.route('/login', methods=["POST"])
@limiter.limit("5 per minute")
def login():
    data = request.form

    if "username" in data and "password" in data:
        exists, user_id = check_Credentials(data['username'], data['password'])

        if exists:
            if is_2fa_enabled(user_id):
                session.clear()
                session['2fa_pending'] = True
                session['2fa_id'] = user_id
                session['2fa_started'] = int(time.time())
                session['2fa_attempts'] = 0
                return redirect(url_for("login_bp.two_factor_auth"))

            session['logged_in'] = user_id
            session['logged_in_username'] = data['username']
            flash("Login successfully!", "success")
            return redirect(url_for("ui_bp.index"))
        else:
            session.clear()
            session.modified = True
            flash("Wrong credentials!", "error")
    return redirect(url_for("login_bp.index"))


def _pending_2fa_user() -> str | None:
    user_id = session.get('2fa_id')
    if not session.get('2fa_pending') or not user_id:
        return None
    if int(time.time()) - session.get('2fa_started', 0) > TWOFA_PENDING_SECONDS:
        session.clear()
        return None
    return user_id


@login_bp.route('/2fa', methods=["GET"])
def two_factor_auth():
    if _pending_2fa_user() is None:
        flash("Please login first!", "error")
        return redirect(url_for("login_bp.index"))
    return render_template("index_2fa.html")


@login_bp.route('/2fa/verify', methods=["POST"])
@limiter.limit("5 per minute")
def verify_2fa():
    user_id = _pending_2fa_user()
    if user_id is None:
        flash("Session expired! Please login again.", "error")
        return redirect(url_for("login_bp.index"))

    result = verify_second_factor(user_id, request.form.get("code", ""))

    if result == "ok":
        with SQLiteDatabase() as db:
            _, user = db.check_Username_exists("", user_id)

        session.clear()
        session['logged_in'] = user_id
        session['logged_in_username'] = user.get('USERNAME', 'Not Found!')
        flash("Login successfully!", "success")
        return redirect(url_for("ui_bp.index"))

    if result == "locked":
        session.clear()
        flash("Too many failed attempts! Please try again in a few minutes.", "error")
        return redirect(url_for("login_bp.index"))

    if result == "disabled":
        session.clear()
        flash("Please login again!", "error")
        return redirect(url_for("login_bp.index"))

    session['2fa_attempts'] = session.get('2fa_attempts', 0) + 1
    if session['2fa_attempts'] >= TWOFA_MAX_ATTEMPTS:
        session.clear()
        flash("Too many failed attempts!", "error")
        return redirect(url_for("login_bp.index"))

    flash("Invalid code!", "error")
    return redirect(url_for("login_bp.two_factor_auth"))


@login_bp.route('/logout')
def logout():
    if 'logged_in' in session:
        flash("Logout successfully!", "success")
    session.clear()
    session.modified = True
    return redirect(url_for("login_bp.index"))


def logged_in(f):
    @wraps(f)
    def decorator(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for("login_bp.logout"))
        return f(*args, **kwargs)
    return decorator


def authenticate(f):
    @wraps(f)
    def decorator(*args, **kwargs):
        if check_Rights(session['logged_in'], request.endpoint) is False:
            flash("Missing permissions!", "error")
            return redirect(url_for("ui_bp.index"))
        return f(*args, **kwargs)
    return decorator
