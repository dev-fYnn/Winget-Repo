from flask import Blueprint, render_template, redirect, url_for, request, flash, session, current_app, make_response

from Modules.Database.Database import SQLiteDatabase
from Modules.Login.Functions import check_Rights, check_Credentials
from Modules.Login.TwoFactor import get_2fa_status, begin_setup, get_pending_secret, cancel_setup, confirm_setup, disable_2fa, regenerate_recovery_codes, verify_second_factor, provisioning_uri, qr_svg
from Modules.User.Functions import user_setup_finished, add_User, check_User_Exists, delete_User, check_Group_Exists, change_User_Password, edit_User
from Modules.Login.Login import logged_in, authenticate
from main_extensions import limiter

user_bp = Blueprint('user_bp', __name__, template_folder='templates', static_folder='static')


@user_bp.route('/', methods=['GET'])
@logged_in
@authenticate
def index():
    with SQLiteDatabase() as db:
        user = db.get_All_User()
    can_reset_2fa = bool(check_Rights(session['logged_in'], "USER_BP.EDIT_USER"))
    return render_template("index_manage_user.html", user=user, can_reset_2fa=can_reset_2fa)


@user_bp.route('/add_user', methods=['GET', 'POST'])
def add_user():
    if 'logged_in' not in session and user_setup_finished() is False:
        flag = 0
    elif 'logged_in' in session and check_Rights(session['logged_in'], request.endpoint):
        flag = 1
    else:
        return redirect(url_for("ui_bp.index"))

    if request.method == "POST":
        data = request.form

        if "username" in data and "password" in data:
            if flag == 0:
                group = ["f4b8b5af-a414-466f-aad9-184e7e386425"]
            else:
                group = data.getlist('group')

            if len(group) == 1 and check_Group_Exists(group[0]):
                if check_User_Exists(data['username'])[0] is False:
                    if len(data['password']) >= 10 and len(data['username']) > 0:
                        status = add_User(data['username'], data['password'], group[0], flag)
                        if status:
                            flash("User has been created. Please login!", "success")
                        else:
                            flash("Error creating the user! Try again!", "error")
                    else:
                        flash("Invalid submissions!", "error")
                else:
                    flash("Username already exists!", "error")
            else:
                flash("Select only one group at a time!", "error")
        if flag == 0:
            return redirect(url_for("login_bp.logout"))
        else:
            return redirect(url_for("user_bp.index"))

    with SQLiteDatabase() as db:
        groups = db.get_All_Permission_Groups()
    return render_template("index_add_user.html", back=request.args.get("back", ""), groups=groups)


@user_bp.route('/edit_user/<user_id>', methods=['GET', 'POST'])
@logged_in
@authenticate
def edit_user(user_id):
    u_status, u_attributes = check_User_Exists("", user_id)

    if u_status is True and u_attributes.get('DELETABLE', 0) == 1:
        if request.method == 'POST':
            data = request.form
            group = data.getlist('group')
            username = data.get("username", '')

            if len(username) == 0 or u_attributes.get('USERNAME', '') == username:
                username = None

            if (len(group) == 1 and check_Group_Exists(group[0])) or len(group) == 0:
                if check_User_Exists(username)[0] is False:
                    status = edit_User(user_id, username, group)

                    if status:
                        flash("User was edited successfully!", "success")
                    else:
                        flash("User couldn't be changed!", "error")

                    if user_id == session['logged_in'] and status:
                        return redirect(url_for("login_bp.logout"))
                else:
                    flash("Username already exists!", "error")
            else:
                flash("Select only one group at a time!", "error")
        else:
            with SQLiteDatabase() as db:
                groups = db.get_All_Permission_Groups()
            return render_template("index_edit_user.html", user_id=user_id, username=u_attributes.get('USERNAME', ''), groups=groups, current_group=u_attributes.get('GROUP', ''))
    elif u_status is True and u_attributes.get('DELETABLE', 0) == 0:
        flash("User can't be changed!", "error")
    else:
        flash("User doesn't exist!", "error")
    return redirect(url_for("user_bp.index"))


@user_bp.route('/change_password/<user_id>', methods=['GET', 'POST'])
@logged_in
@authenticate
def change_password(user_id):
    if request.method == 'POST':
        data = request.form
        status = change_User_Password(user_id, data.get("password", ''), data.get('confirm_password', ''))

        if status:
            flash("Password was changed successfully!", "success")
        else:
            flash("Password can't be changed!", "error")

        if user_id == session['logged_in'] and status:
            return redirect(url_for("login_bp.logout"))
        else:
            return redirect(url_for("user_bp.index"))
    else:
        return render_template("index_change_password.html", user_id=user_id)


@user_bp.route('/delete_user/<user_id>', methods=['POST'])
@logged_in
@authenticate
def delete_user(user_id):
    if user_id != session['logged_in']:
        status = delete_User(user_id)

        if status:
            flash("User was deleted successfully!", "success")
        else:
            flash("User can't be deleted!", "error")
    else:
        flash("You can't delete yourself!", "error")
    return redirect(url_for("user_bp.index"))


def _render_2fa_page(recovery_codes: list = None):
    user_id = session['logged_in']
    status = get_2fa_status(user_id)

    secret = qr = None
    if status['pending']:
        secret = get_pending_secret(user_id)
        if secret:
            uri = provisioning_uri(secret, session.get('logged_in_username', 'user'), current_app.config.get('SERVERNAME', 'Winget-Repo'))
            qr = qr_svg(uri)

    response = make_response(render_template("index_2fa_settings.html", status=status, secret=secret, qr=qr, recovery_codes=recovery_codes))
    response.headers['Cache-Control'] = 'no-store'
    return response


def _confirm_password_and_code(password: str, code: str) -> bool:
    user_id = session['logged_in']
    valid, found_id = check_Credentials(session.get('logged_in_username', ''), password)
    if not valid or found_id != user_id:
        return False
    return verify_second_factor(user_id, code) == "ok"


@user_bp.route('/2fa', methods=['GET'])
@logged_in
def twofa():
    return _render_2fa_page()


@user_bp.route('/2fa/setup', methods=['POST'])
@logged_in
@limiter.limit("10 per minute")
def twofa_setup():
    if get_2fa_status(session['logged_in'])['enabled']:
        flash("Two-factor authentication is already active!", "error")
    else:
        begin_setup(session['logged_in'])
    return redirect(url_for("user_bp.twofa"))


@user_bp.route('/2fa/cancel', methods=['POST'])
@logged_in
def twofa_cancel():
    cancel_setup(session['logged_in'])
    return redirect(url_for("user_bp.twofa"))


@user_bp.route('/2fa/enable', methods=['POST'])
@logged_in
@limiter.limit("10 per minute")
def twofa_enable():
    codes = confirm_setup(session['logged_in'], request.form.get("code", ""))

    if codes is None:
        flash("Invalid code! Please try again.", "error")
        return redirect(url_for("user_bp.twofa"))

    flash("Two-factor authentication has been activated!", "success")
    return _render_2fa_page(recovery_codes=codes)


@user_bp.route('/2fa/disable', methods=['POST'])
@logged_in
@limiter.limit("5 per minute")
def twofa_disable():
    if not get_2fa_status(session['logged_in'])['enabled']:
        return redirect(url_for("user_bp.twofa"))

    if _confirm_password_and_code(request.form.get("password", ""), request.form.get("code", "")):
        disable_2fa(session['logged_in'])
        flash("Two-factor authentication has been deactivated!", "success")
    else:
        flash("Wrong password or code!", "error")
    return redirect(url_for("user_bp.twofa"))


@user_bp.route('/2fa/recovery', methods=['POST'])
@logged_in
@limiter.limit("5 per minute")
def twofa_recovery():
    if not get_2fa_status(session['logged_in'])['enabled']:
        return redirect(url_for("user_bp.twofa"))

    if _confirm_password_and_code(request.form.get("password", ""), request.form.get("code", "")):
        codes = regenerate_recovery_codes(session['logged_in'])
        flash("New recovery codes have been generated. The old ones are no longer valid!", "success")
        return _render_2fa_page(recovery_codes=codes)

    flash("Wrong password or code!", "error")
    return redirect(url_for("user_bp.twofa"))


@user_bp.route('/2fa/reset/<user_id>', methods=['POST'])
@logged_in
@limiter.limit("5 per minute")
def twofa_reset(user_id):
    if not check_Rights(session['logged_in'], "USER_BP.EDIT_USER"):
        flash("Missing permissions!", "error")
        return redirect(url_for("ui_bp.index"))

    if user_id == session['logged_in']:
        flash("Use your own 2FA settings to change your own two-factor authentication!", "error")
        return redirect(url_for("user_bp.index"))

    status, _ = check_User_Exists("", user_id)
    if status:
        disable_2fa(user_id)
        flash("Two-factor authentication was reset for this user!", "success")
    else:
        flash("User doesn't exist!", "error")
    return redirect(url_for("user_bp.index"))
