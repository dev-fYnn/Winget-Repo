import re
import sqlite3

from datetime import datetime, timedelta
from itertools import groupby
from Modules.Functions import all_to_dict, row_to_dict, parse_version, split_sql_data
from settings import PATH_DATABASE


class SQLiteDatabase:
    def __init__(self, db_file=PATH_DATABASE):
        self.__db_file = db_file

    def __enter__(self):
        self.__conn = sqlite3.connect(self.__db_file, timeout=10)
        self.__cursor = self.__conn.cursor()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self.__conn.commit()
            else:
                self.__conn.rollback()
        finally:
            self.__conn.close()

    def commit(self):
        self.__conn.commit()

    #----------------Settings--------------------
    ##############Fields##################
    def get_Fields_by_Section(self, section: str, lang: str) -> dict:
        self.__cursor.execute("SELECT FIELD_ID, TEXT FROM tbl_FIELDS WHERE SECTION = ? AND LANGUAGE = ?", (section, lang))
        data = self.__cursor.fetchall()
        return {d[0]: d[1] for d in data}

    ##############Settings##################
    def get_winget_Settings(self) -> dict:
        self.__cursor.execute("""SELECT SETTING_NAME, VALUE FROM tbl_SETTINGS""")
        data = self.__cursor.fetchall()

        if len(data) > 0:
            data = dict(data)

            if 'INDEXED_DB_VERSION' not in data.keys():
                data["INDEXED_DB_VERSION"] = "2026.4.2.1"
                self.add_wingetrepo_Setting("INDEXED_DB_VERSION", data["INDEXED_DB_VERSION"], "TEXT", False)

            #TEMP
            if 'CLIENT_VERSIONS' in data.keys() and data["CLIENT_VERSIONS"] != "1.9.0,1.10.0,1.12.0":
                data["CLIENT_VERSIONS"] = "1.9.0,1.10.0,1.12.0"
                self.add_wingetrepo_Setting("CLIENT_VERSIONS", data["CLIENT_VERSIONS"], "TEXT", False)
            return data
        return {}

    def get_Settings_for_View(self) -> dict:
        self.__cursor.execute("""SELECT SETTING_NAME, VALUE, TYPE, MAX_LENGTH, INTERNET, TOOLTIP FROM tbl_SETTINGS WHERE SHOW = 1""")
        data = self.__cursor.fetchall()
        return {d[0]: {"VALUE": d[1], "TYPE": d[2], "MAX_LENGTH": d[3], "INTERNET": d[4], "TOOLTIP": d[5]} for d in data}

    def add_wingetrepo_Setting(self, name: str, value: str, settings_type: str, show: bool) -> bool:
        self.__cursor.execute("""INSERT OR IGNORE INTO tbl_SETTINGS (SETTING_NAME, VALUE, TYPE, SHOW) 
                                    VALUES (?, ?, ?, ?)""",
                              (name, value, settings_type, int(show)))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    def update_wingetrepo_Setting(self, name: str, value: str):
        self.__cursor.execute("""UPDATE tbl_SETTINGS SET VALUE = ? WHERE SETTING_NAME = ?""", (value, name))

    def remove_wingetrepo_Setting(self, name: str):
        self.__cursor.execute("""DELETE FROM tbl_SETTINGS WHERE SETTING_NAME = ?""", (name,))

    ##############Texts##################
    def get_Text_by_Typ(self, text_id: str) -> dict:
        self.__cursor.execute("SELECT IFNULL(TEXT, '') AS TEXT FROM tbl_TEXTS WHERE ID = ?", (text_id,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def update_Text_by_Typ(self, text_id: str, text: str) -> str:
        self.__cursor.execute("UPDATE tbl_TEXTS SET TEXT = ? WHERE ID = ?", (text, text_id))
        self.__conn.commit()


    #-----------------Clients-------------------
    ##############Clients##################
    def authenticate_client(self, token: str) -> dict:
        self.__cursor.execute("""SELECT * FROM tbl_CLIENTS WHERE TOKEN = ?""", (token,))
        client = self.__cursor.fetchone()
        return row_to_dict(client, self.__cursor.description)

    def get_All_Clients(self) -> list:
        self.__cursor.execute("""SELECT C.*, 
                                    (SELECT GROUP_CONCAT(NAME, ', ')
                                        FROM (
                                            SELECT DISTINCT BG.NAME
                                            FROM tbl_BLACKLIST_GROUPS_CLIENTS AS BGC2
                                            LEFT JOIN tbl_BLACKLIST_GROUPS AS BG ON BGC2.GROUP_ID = BG.UID
                                            WHERE BGC2.CLIENT_AUTH_TOKEN = C.TOKEN
                                        )) AS B_GROUPS
                                FROM tbl_CLIENTS AS C
                                ORDER BY C.NAME;""")
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def get_Client_by_IP(self, ip: str) -> dict:
        self.__cursor.execute("SELECT * FROM tbl_CLIENTS WHERE IP = ?", (ip,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def get_Client_by_ID(self, uid: str) -> dict:
        self.__cursor.execute("SELECT * FROM tbl_CLIENTS WHERE UID = ?", (uid,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def add_New_Client(self, uid: str, client_name: str, ip: str, token: str) -> bool:
        self.__cursor.execute("""SELECT * FROM tbl_CLIENTS WHERE NAME = ?""", (client_name,))
        data = self.__cursor.fetchone()

        if data is None:
            self.__cursor.execute("""INSERT INTO tbl_CLIENTS (UID, NAME, IP, TOKEN) VALUES (?, ?, ?, ?)""", (uid, client_name, ip, token))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    def update_Client_Enable_Status(self, client_id: str, status: int):
        self.__cursor.execute("""UPDATE tbl_CLIENTS SET ENABLED = ? WHERE UID = ?""", (status, client_id,))

    def update_Client_Informations(self, ip: str, last_seen: str, uid: str, client: int = 0):
        self.__cursor.execute("""UPDATE tbl_CLIENTS SET IP = ?, LASTSEEN = ?, CLIENT = ? WHERE UID = ?""", (ip, last_seen, client, uid))

    def delete_Client(self, client_id: str, auth_token: str):
        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_GROUPS_CLIENTS WHERE CLIENT_AUTH_TOKEN = ?""", (auth_token,))
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS_PACKAGES_BLACKLIST WHERE CLIENT_AUTH_TOKEN = ?""", (auth_token,))
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS_LOGS WHERE CLIENT_ID = ?""", (client_id,))
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS WHERE UID = ?""", (client_id,))

    ##############Blacklist##################
    def get_Blacklist_for_client(self, auth_token: str, groups: bool=True) -> list:
        self.__cursor.execute("""SELECT PACKAGE_ID FROM tbl_CLIENTS_PACKAGES_BLACKLIST WHERE CLIENT_AUTH_TOKEN = ?""", (auth_token,))
        data = self.__cursor.fetchall()
        dummy = [d[0] for d in data]

        if groups:
            self.__cursor.execute("""SELECT DISTINCT BP.PACKAGE_ID FROM tbl_BLACKLIST_GROUPS_CLIENTS AS BGC
                                            INNER JOIN tbl_BLACKLIST_PACKAGES AS BP ON BGC.GROUP_ID = BP.GROUP_ID
                                        WHERE BGC.CLIENT_AUTH_TOKEN = ?""", (auth_token,))
            data = self.__cursor.fetchall()
            dummy.extend([d[0] for d in data])
        return list(set(dummy))

    def update_Blacklist_Package(self, auth_token: str, packages: list):
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS_PACKAGES_BLACKLIST WHERE CLIENT_AUTH_TOKEN = ?""", (auth_token,))

        for p in packages:
            self.__cursor.execute("""INSERT INTO tbl_CLIENTS_PACKAGES_BLACKLIST (CLIENT_AUTH_TOKEN, PACKAGE_ID) VALUES (?, ?)""", (auth_token, p))

    ##############Blacklist-Groups################
    def get_All_Blacklist_Groups(self) -> list:
        self.__cursor.execute("""SELECT TBG.UID, TBG.NAME, COUNT(TBP.PACKAGE_ID) AS PACKAGE_COUNT FROM tbl_BLACKLIST_GROUPS AS TBG
                                    LEFT JOIN tbl_BLACKLIST_PACKAGES AS TBP ON TBG.UID = TBP.GROUP_ID
                                GROUP BY TBG.UID, TBG.NAME""")
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def get_Blacklist_Group(self, group_id: str) -> dict:
        self.__cursor.execute("""SELECT * FROM tbl_BLACKLIST_GROUPS WHERE UID = ?""", (group_id,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def get_Blacklist_Groups_for_Client(self, client_auth_token: str) -> list:
        self.__cursor.execute("""SELECT GROUP_ID FROM tbl_BLACKLIST_GROUPS_CLIENTS WHERE CLIENT_AUTH_TOKEN = ?""", (client_auth_token,))
        data = self.__cursor.fetchall()
        return [d[0] for d in data]

    def get_Packages_from_Blacklist_Group(self, group_id: str) -> list:
        self.__cursor.execute("""SELECT PACKAGE_ID FROM tbl_BLACKLIST_PACKAGES WHERE GROUP_ID = ?""", (group_id,))
        data = self.__cursor.fetchall()
        return [d[0] for d in data]

    def update_Blacklist_Groups_Clients(self, auth_token: str, groups: list):
        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_GROUPS_CLIENTS WHERE CLIENT_AUTH_TOKEN = ?""", (auth_token,))

        for g in groups:
            self.__cursor.execute("""INSERT INTO tbl_BLACKLIST_GROUPS_CLIENTS (GROUP_ID, CLIENT_AUTH_TOKEN) VALUES (?, ?)""", (g, auth_token))

    def insert_update_Blacklist_Group(self, uid: str, name: str, packages: list):
        self.__cursor.execute("""INSERT OR REPLACE INTO tbl_BLACKLIST_GROUPS (UID, NAME) VALUES (?, ?)""", (uid, name))

        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_PACKAGES WHERE GROUP_ID = ?""", (uid,))
        for p in packages:
            self.__cursor.execute("""INSERT INTO tbl_BLACKLIST_PACKAGES (GROUP_ID, PACKAGE_ID) VALUES (?, ?)""", (uid, p))

    def remove_Blacklist_Group(self, group_id: str):
        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_PACKAGES WHERE GROUP_ID = ?""", (group_id,))
        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_GROUPS_CLIENTS WHERE GROUP_ID = ?""", (group_id,))
        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_GROUPS WHERE UID = ?""", (group_id,))

    ##############Logs##################
    def get_all_Logs(self) -> list:
        self.__cursor.execute("SELECT * FROM tbl_CLIENTS_LOGS ORDER BY TIMESTAMP DESC")
        data = self.__cursor.fetchall()
        data = all_to_dict(data, self.__cursor.description)
        if data:
            data.sort(key=lambda d: datetime.strptime(d["TIMESTAMP"], "%d.%m.%Y %H:%M:%S"), reverse=True)
        return data

    def get_Logs_for_Client(self, client_id: str) -> list:
        self.__cursor.execute("SELECT * FROM tbl_CLIENTS_LOGS WHERE CLIENT_ID = ? ORDER BY TIMESTAMP DESC", (client_id,))
        data = self.__cursor.fetchall()
        data = all_to_dict(data, self.__cursor.description)
        if data:
            data.sort(key=lambda d: datetime.strptime(d["TIMESTAMP"], "%d.%m.%Y %H:%M:%S"), reverse=True)
        return data

    def insert_Log(self, client_id: str, log_type: str, log_message: str, timestamp: str):
        self.__cursor.execute("""INSERT INTO tbl_CLIENTS_LOGS (CLIENT_ID, LOG_TYPE, LOG_MESSAGE, TIMESTAMP) VALUES (?, ?, ?, ?)""", (client_id, log_type, log_message, timestamp))

    def remove_logs(self, client_id: str):
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS_LOGS WHERE CLIENT_ID = ?""", (client_id,))

    def remove_all_logs(self):
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS_LOGS""")

    #-------------------Packages--------------------
    def check_Package_exists(self, package_id: str) -> bool:
        self.__cursor.execute("""SELECT PACKAGE_ID FROM tbl_PACKAGES WHERE PACKAGE_ID = ?""", (package_id,))
        data = self.__cursor.fetchone()
        if data is not None and len(data) > 0:
            return True
        return False

    def search_packages(self, search_text: str, search_type: str, search_field: str):
        text = (search_text or "").strip()
        match_type = (search_type or "").replace("_", "").replace(" ", "").lower()

        self.__conn.create_function("NORM", 1, lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower()), deterministic=True)

        query = "SELECT DISTINCT P.* FROM tbl_PACKAGES AS P WHERE P.PACKAGE_ACTIVE = 1 AND "
        if search_field in ("ProductCode", "PackageFamilyName"):
            column = "PRODUCTCODE" if search_field == "ProductCode" else "PACKAGE_FAMILY_NAME"
            query += f"""EXISTS (SELECT 1 FROM tbl_PACKAGES_VERSIONS AS PV
                                 WHERE PV.PACKAGE_ID = P.PACKAGE_ID
                                   AND PV.ACTIVE = 1
                                   AND TRIM(CASE WHEN INSTR(PV.{column}, ',') > 0
                                                 THEN SUBSTR(PV.{column}, 1, INSTR(PV.{column}, ',') - 1)
                                                 ELSE PV.{column} END) = ? COLLATE NOCASE)"""
            params = (text,)
        elif search_field == "NormalizedPackageNameAndPublisher":
            query += """(NORM(P.PACKAGE_NAME) = NORM(?)
                             OR NORM(P.PACKAGE_NAME) || NORM(P.PACKAGE_PUBLISHER) = NORM(?))"""
            params = (text, text)
        else:
            column = "P.PACKAGE_NAME" if search_field == "PackageName" else "P.PACKAGE_ID"
            escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

            if match_type == "exact":
                query += f"{column} = ?"
                params = (text,)
            elif match_type == "caseinsensitive":
                query += f"{column} = ? COLLATE NOCASE"
                params = (text,)
            elif match_type == "startswith":
                query += f"{column} LIKE ? ESCAPE '\\'"
                params = (f"{escaped}%",)
            else:
                query += f"{column} LIKE ? ESCAPE '\\'"
                params = (f"%{escaped}%",)

        self.__cursor.execute(query, params)
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def get_All_Packages(self, disabled: bool = True) -> list:
        if disabled:
            self.__cursor.execute("""SELECT * FROM tbl_PACKAGES ORDER BY PACKAGE_NAME COLLATE NOCASE""")
        else:
            self.__cursor.execute("""SELECT * FROM tbl_PACKAGES WHERE PACKAGE_ACTIVE = 1 ORDER BY PACKAGE_NAME COLLATE NOCASE""")
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def get_Package_by_ID(self, package_id: str) -> dict:
        self.__cursor.execute("""SELECT * FROM tbl_PACKAGES WHERE PACKAGE_ID = ?""", (package_id,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def get_specific_Package(self, package_id: str, version: str, channel: str) -> dict:
        self.__cursor.execute("""SELECT P.PACKAGE_ID, P.PACKAGE_NAME, P.PACKAGE_PUBLISHER, P.PACKAGE_DESCRIPTION, P.PACKAGE_LOGO
                                        FROM tbl_PACKAGES AS P
                                    WHERE P.PACKAGE_ID = ? 
                                        AND P.PACKAGE_ACTIVE = 1""", (package_id,))
        data = self.__cursor.fetchone()
        package = row_to_dict(data, self.__cursor.description)

        if package:
            sql_versions = """SELECT PL.LOCALE, PV.VERSION, PV.ARCHITECTURE, PV.INSTALLER_TYPE, PV.INSTALLER_URL, PV.INSTALLER_SHA256, PV.INSTALLER_SCOPE, PV.UID, PV.INSTALLER_NESTED_TYPE, PV.PRODUCTCODE, PV.UPGRADECODE, PV.PACKAGE_FAMILY_NAME, PV.CHANNEL, PV.UPGRADEBEHAVIOR
                                    FROM tbl_PACKAGES_VERSIONS AS PV
                                    INNER JOIN tbl_PACKAGES_LOCALE AS PL ON PV.LOCALE_ID = PL.LOCALE_ID
                                WHERE PV.PACKAGE_ID = ?
                                    AND PV.ACTIVE = 1"""

            params = [package_id]
            if version is not None:
                sql_versions += " AND PV.VERSION = ?"
                params.append(version)

            if channel is not None:
                sql_versions += " AND PV.CHANNEL = ?"
                params.append(channel)

            sql_versions += " ORDER BY PV.VERSION DESC"

            self.__cursor.execute(sql_versions, tuple(params))
            data_versions = self.__cursor.fetchall()
            versions = all_to_dict(data_versions, self.__cursor.description)
            versions = split_sql_data(versions)

            if versions:
                if version is None:
                    sorted_versions = sorted(versions, key=lambda x: parse_version(x.get('VERSION', '0.0.0')), reverse=True)

                    grouped_versions = []
                    for version_number, installers in groupby(sorted_versions, key=lambda x: x.get('VERSION')):
                        grouped_versions.append(list(installers))
                    package['VERSIONS'] = grouped_versions
                else:
                    package['VERSIONS'] = [versions]
            else:
                package['VERSIONS'] = []
        return package

    def add_Package(self, package_id: str, package_name: str, package_publisher: str, package_description: str, package_logo: str, package_active: int = 1, package_installation_option: str = "UPDATE") -> bool:
        self.__cursor.execute("""INSERT OR REPLACE INTO tbl_PACKAGES (PACKAGE_ID, PACKAGE_NAME, PACKAGE_PUBLISHER, PACKAGE_DESCRIPTION, PACKAGE_LOGO, PACKAGE_ACTIVE, PACKAGE_INSTALLATION_OPTION) 
                                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                              (package_id, package_name, package_publisher, package_description, package_logo, package_active, package_installation_option))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    def delete_Package(self, package_id: str):
        self.__cursor.execute("""DELETE FROM tbl_BLACKLIST_PACKAGES WHERE PACKAGE_ID = ?""", (package_id,))
        self.__cursor.execute("""DELETE FROM tbl_CLIENTS_PACKAGES_BLACKLIST WHERE PACKAGE_ID = ?""", (package_id,))
        self.__cursor.execute("""DELETE FROM tbl_PACKAGES WHERE PACKAGE_ID = ?""", (package_id,))


    #----------------Package-Version----------------
    def check_Package_Version_not_exists(self, package_id: str, package_version: str, package_local: int, file_architecture: str, file_type: str, file_scope: str) -> bool:
        self.__cursor.execute("""SELECT * FROM tbl_PACKAGES_VERSIONS WHERE PACKAGE_ID = ? AND VERSION = ? AND LOCALE_ID = ? AND ARCHITECTURE = ? AND INSTALLER_TYPE = ? AND INSTALLER_SCOPE = ?""", (package_id, package_version, package_local, file_architecture, file_type, file_scope))
        data = self.__cursor.fetchone()

        if data is None:
            return True
        return False

    def get_All_Versions_from_Package(self, package_id: str, only_active: bool = False) -> list:
        only_active_str = ""
        if only_active:
            only_active_str = "AND PV.ACTIVE = 1 "

        self.__cursor.execute(f"""SELECT PV.PACKAGE_ID, PV.VERSION, PL.LOCALE AS LOCALE, PV.ARCHITECTURE, PV.INSTALLER_TYPE, PV.INSTALLER_URL, PV.INSTALLER_SHA256, PV.INSTALLER_SCOPE, PV.UID, IFNULL(PV.INSTALLER_NESTED_TYPE, '') AS INSTALLER_NESTED_TYPE, IFNULL(PV.PRODUCTCODE, '') AS PRODUCTCODE, IFNULL(PV.UPGRADECODE, '') AS UPGRADECODE, IFNULL(PV.PACKAGE_FAMILY_NAME, '') AS PACKAGE_FAMILY_NAME, IFNULL(PV.CHANNEL, 'stable') AS CHANNEL, IFNULL(PV.UPGRADEBEHAVIOR, 'install') AS UPGRADEBEHAVIOR, PV.ACTIVE FROM tbl_PACKAGES_VERSIONS AS PV
                                    INNER JOIN tbl_PACKAGES_LOCALE AS PL ON PV.LOCALE_ID = PL.LOCALE_ID
                                WHERE PV.PACKAGE_ID = ? {only_active_str}
                                ORDER BY PV.VERSION DESC""", (package_id,))
        data = self.__cursor.fetchall()
        data = all_to_dict(data, self.__cursor.description)
        return split_sql_data(data)

    def get_specfic_Versions_from_Package(self, uid: str) -> dict:
        self.__cursor.execute("""SELECT * FROM tbl_PACKAGES_VERSIONS WHERE UID = ?""", (uid,))
        data = self.__cursor.fetchone()
        data = row_to_dict(data, self.__cursor.description)
        return split_sql_data(data)

    def add_Package_Version(self, package_id: str, package_version: str, package_local: int, file_architecture: str, file_type: str, file_download: str, file_sha: str, file_scope: str, uid: str, nested_type: str = "", productcode: str = "", upgradecode: str = "", package_family_name: str = "", channel: str = "stable", upgrades: str = "install") -> bool:
        self.__cursor.execute("""INSERT OR IGNORE INTO tbl_PACKAGES_VERSIONS (PACKAGE_ID, VERSION, LOCALE_ID, ARCHITECTURE, INSTALLER_TYPE, INSTALLER_NESTED_TYPE, INSTALLER_URL, INSTALLER_SHA256, INSTALLER_SCOPE, UID, PRODUCTCODE, UPGRADECODE, PACKAGE_FAMILY_NAME, CHANNEL, UPGRADEBEHAVIOR)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                              (package_id, package_version, package_local, file_architecture, file_type, nested_type, file_download, file_sha, file_scope, uid, productcode, upgradecode, package_family_name, channel, upgrades))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    def toggle_Package_Version(self, version_uid: str, active: bool):
        self.__cursor.execute("""UPDATE tbl_PACKAGES_VERSIONS SET ACTIVE = ? WHERE UID = ?""", (int(active), version_uid))

    def delete_Package_Version(self, version_uid: str):
        self.__cursor.execute("SELECT PACKAGE_ID, VERSION FROM tbl_PACKAGES_VERSIONS WHERE UID = ?", (version_uid,))
        row = self.__cursor.fetchone()

        self.__cursor.execute("DELETE FROM tbl_PACKAGES_VERSIONS WHERE UID = ?", (version_uid,))
        self.__cursor.execute("DELETE FROM tbl_PACKAGES_SWITCHES WHERE PACKAGE_VERSION_UID = ?", (version_uid,))
        self.__cursor.execute("DELETE FROM tbl_PACKAGES_NESTED WHERE PACKAGE_VERSION_UID = ?", (version_uid,))
        self.__cursor.execute("DELETE FROM tbl_PACKAGES_DEPENDENCIES WHERE PACKAGE_VERSION_UID = ?", (version_uid,))

        if row:
            package_id, version = row[0], row[1]
            self.__cursor.execute("SELECT 1 FROM tbl_PACKAGES_VERSIONS WHERE PACKAGE_ID = ? AND VERSION = ? LIMIT 1", (package_id, version))
            if self.__cursor.fetchone() is None:
                self.__cursor.execute("DELETE FROM tbl_PACKAGES_CONFIGS WHERE PACKAGE_ID = ? AND VERSION = ?", (package_id, version))

    ####################Nested Installer######################
    def get_Nested_Installer(self, package_version_uid: str) -> list[dict]:
        self.__cursor.execute("""SELECT NAME, PATH FROM tbl_PACKAGES_NESTED
                                    WHERE PACKAGE_VERSION_UID = ?""", (package_version_uid,))
        data = self.__cursor.fetchall()
        return [{d[0]: d[1]} for d in data]

    def add_Nested_Installer(self, version_uid: str, name: str, path: str) -> bool:
        self.__cursor.execute("""INSERT OR REPLACE INTO tbl_PACKAGES_NESTED (PACKAGE_VERSION_UID, NAME, PATH)
                                    VALUES (?, ?, ?)""",
                              (version_uid, name, path))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    ####################Switch######################
    def get_Package_Switche(self, package_version_uid: str) -> dict:
        self.__cursor.execute("""SELECT SWITCH_TYPE, SWITCH_TEXT FROM tbl_PACKAGES_SWITCHES 
                                    WHERE PACKAGE_VERSION_UID = ?""", (package_version_uid,))
        data = self.__cursor.fetchall()
        return {d[0]: d[1] for d in data}

    def add_Package_Version_Switch(self, package_version_uid: str, switch_type: str, switch_text: str) -> bool:
        self.__cursor.execute("""INSERT OR REPLACE INTO tbl_PACKAGES_SWITCHES (PACKAGE_VERSION_UID, SWITCH_TYPE, SWITCH_TEXT) VALUES (?, ?, ?)""",
                              (package_version_uid, switch_type, switch_text))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    #################DEPENDENCIES####################
    def get_Package_Version_Dependencies(self, package_version_uid: str, dependencie_type: str) -> list:
        self.__cursor.execute("""SELECT VALUE, MIN_VERSION FROM tbl_PACKAGES_DEPENDENCIES WHERE PACKAGE_VERSION_UID = ? AND DEPENDENCIE_TYPE = ?""", (package_version_uid, dependencie_type))
        data = self.__cursor.fetchall()

        entries = []
        for d in data:
            if dependencie_type == "PackageDependencies":
                entries.append({
                    "PackageIdentifier": d[0],
                    "MinimumVersion": d[1]
                })
            else:
                entries.append(d[0])
        return entries

    def add_Package_Version_Dependency(self, package_version_uid: str, dependencie_type: str, value: str, min_os: str = None) -> bool:
        self.__cursor.execute("""INSERT OR REPLACE INTO tbl_PACKAGES_DEPENDENCIES (PACKAGE_VERSION_UID, DEPENDENCIE_TYPE, VALUE, MIN_VERSION) VALUES (?, ?, ?, ?)""",
                              (package_version_uid, dependencie_type, value, min_os))
        if self.__cursor.lastrowid > 0:
            return True
        return False

    ####################Locales######################
    def get_All_Locales(self) -> list:
        self.__cursor.execute("""SELECT * FROM tbl_PACKAGES_LOCALE""")
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def get_Locale_ID_by_Value(self, locale: str) -> int:
        self.__cursor.execute("""SELECT IFNULL(LOCALE_ID, 1) FROM tbl_PACKAGES_LOCALE WHERE LOCALE = ?""", (locale,))
        data = self.__cursor.fetchone()
        if data is None:
            return 1
        return data[0]

    ####################Configs######################
    def get_Package_Version_Config(self, version_uid: str) -> str:
        package_version = self.get_specfic_Versions_from_Package(version_uid)
        if not package_version:
            return ""

        self.__cursor.execute("SELECT YAML FROM tbl_PACKAGES_CONFIGS WHERE PACKAGE_ID = ? AND VERSION = ?", (package_version['PACKAGE_ID'], package_version['VERSION']))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description).get("YAML", "")

    def add_Package_Version_Config(self, package_id: str, version: str, yaml: str) -> int:
        self.__cursor.execute("""INSERT OR REPLACE INTO tbl_PACKAGES_CONFIGS (PACKAGE_ID, VERSION, YAML) VALUES (?, ?, ?)""", (package_id, version, yaml))
        if self.__cursor.lastrowid > 0:
            return True
        return False


    #------------------Permissions-------------------
    def check_Group_exists(self, group_id: str) -> bool:
        self.__cursor.execute("""SELECT * FROM tbl_USER_RIGHTS WHERE ID = ?""", (group_id,))
        data = self.__cursor.fetchone()
        data = row_to_dict(data, self.__cursor.description)

        if data:
            return True
        return False

    def get_All_Permission_Groups(self) -> list:
        self.__cursor.execute("SELECT * FROM tbl_USER_RIGHTS")
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def add_New_Group(self, group_name: str, id: str) -> bool:
        self.__cursor.execute("""INSERT INTO tbl_USER_RIGHTS (ID, NAME) VALUES (?, ?)""", (id, group_name))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    def update_Permission(self, group_id: str, permission_name: str, state: int):
        self.__cursor.execute("PRAGMA table_info(tbl_USER_RIGHTS)")
        allowed = {r[1] for r in self.__cursor.fetchall()} - {"ID", "NAME"}
        if permission_name not in allowed:
            return
        self.__cursor.execute(f"""UPDATE tbl_USER_RIGHTS SET "{permission_name}" = ? WHERE ID = ?""", (state, group_id))

    def delete_Group(self, group_id: str):
        self.__cursor.execute("""DELETE FROM tbl_USER_RIGHTS WHERE ID = ?""", (group_id,))


    #-------------------User----------------------
    def check_Username_exists(self, username: str, user_id="") -> tuple[bool, dict]:
        if len(user_id) > 0:
            self.__cursor.execute("""SELECT ID, DELETABLE, USERNAME, "GROUP" FROM tbl_USER WHERE ID = ?""", (user_id,))
        else:
            self.__cursor.execute("""SELECT ID, USERNAME, DELETABLE, "GROUP" FROM tbl_USER WHERE USERNAME = ?""", (username,))
        data = self.__cursor.fetchone()
        data = row_to_dict(data, self.__cursor.description)

        if data:
            return True, data
        return False, data

    def get_User_by_ID(self, user_id: str) -> dict:
        self.__cursor.execute("""SELECT ID, USERNAME, DELETABLE, "GROUP" FROM tbl_USER WHERE ID = ?""", (user_id,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def get_All_User(self):
        self.__cursor.execute("""SELECT TU.ID, TU.USERNAME, TU.DELETABLE, TU."GROUP", TU.TOTP_ENABLED, TUR.NAME FROM tbl_USER AS TU
                                    LEFT JOIN tbl_USER_RIGHTS AS TUR ON TU."GROUP" = TUR.ID""")
        data = self.__cursor.fetchall()
        return all_to_dict(data, self.__cursor.description)

    def add_User(self, uid: str, username: str, password: str, group: str, deletable: int = 1) -> bool:
        self.__cursor.execute("""INSERT OR IGNORE INTO tbl_USER (ID, USERNAME, PW, DELETABLE, "GROUP") VALUES (?, ?, ?, ?, ?)""", (uid, username, password, deletable, group))

        if self.__cursor.lastrowid > 0:
            return True
        return False

    def update_User(self, uid: str, username: str = None, group: list = None) -> bool:
        if username is not None:
            self.__cursor.execute("""UPDATE tbl_USER SET USERNAME = ? WHERE ID = ?""", (username, uid))
        if len(group) == 1:
            self.__cursor.execute("""UPDATE tbl_USER SET "GROUP" = ? WHERE ID = ?""", (group[0], uid))
        return True

    def delete_User(self, user_id: str):
        self.__cursor.execute("""DELETE FROM tbl_USER WHERE ID = ? AND DELETABLE = 1""", (user_id,))

    #-------------------User-Authentication----------------------
    def check_User_Credentials(self, username: str) -> dict:
        self.__cursor.execute("""SELECT ID, PW FROM tbl_USER WHERE USERNAME = ?""", (username,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def check_User_Authentication(self, username: str) -> dict:
        self.__cursor.execute("""SELECT TUR.* FROM tbl_USER_RIGHTS AS TUR 
                                            LEFT JOIN tbl_USER AS TU ON TUR.ID = TU."GROUP"
                                        WHERE TU.ID = ?""", (username,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def update_User_Password(self, user_id: str, password: str):
        self.__cursor.execute(f"""UPDATE tbl_USER SET PW = ? WHERE ID = ?""", (password, user_id))

    #-------------------User-2FA (TOTP)----------------------
    def get_User_TOTP(self, user_id: str) -> dict:
        self.__cursor.execute("""SELECT TOTP_SECRET, TOTP_ENABLED, TOTP_LAST_STEP, TOTP_FAILS, TOTP_LOCKED_UNTIL, TOTP_RECOVERY 
                                    FROM tbl_USER WHERE ID = ?""", (user_id,))
        data = self.__cursor.fetchone()
        return row_to_dict(data, self.__cursor.description)

    def set_User_TOTP_Secret(self, user_id: str, encrypted_secret: str):
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_SECRET = ?, TOTP_ENABLED = 0, TOTP_LAST_STEP = 0, TOTP_FAILS = 0, 
                                    TOTP_LOCKED_UNTIL = NULL, TOTP_RECOVERY = NULL WHERE ID = ?""", (encrypted_secret, user_id))

    def enable_User_TOTP(self, user_id: str, last_step: int, recovery_json: str):
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_ENABLED = 1, TOTP_LAST_STEP = ?, TOTP_FAILS = 0, TOTP_LOCKED_UNTIL = NULL, 
                                    TOTP_RECOVERY = ? WHERE ID = ?""", (last_step, recovery_json, user_id))

    def clear_User_TOTP(self, user_id: str):
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_SECRET = NULL, TOTP_ENABLED = 0, TOTP_LAST_STEP = 0, TOTP_FAILS = 0, 
                                    TOTP_LOCKED_UNTIL = NULL, TOTP_RECOVERY = NULL WHERE ID = ?""", (user_id,))

    def update_User_TOTP_Recovery(self, user_id: str, recovery_json: str):
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_RECOVERY = ? WHERE ID = ?""", (recovery_json, user_id))

    def consume_User_TOTP_Step(self, user_id: str, step: int) -> bool:
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_LAST_STEP = ? WHERE ID = ? AND TOTP_LAST_STEP < ?""", (step, user_id, step))
        return self.__cursor.rowcount == 1

    def reset_User_TOTP_Fails(self, user_id: str):
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_FAILS = 0, TOTP_LOCKED_UNTIL = NULL WHERE ID = ?""", (user_id,))

    def register_User_TOTP_Fail(self, user_id: str, max_fails: int, locked_until: datetime):
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_FAILS = TOTP_FAILS + 1 WHERE ID = ?""", (user_id,))
        self.__cursor.execute("""UPDATE tbl_USER SET TOTP_FAILS = 0, TOTP_LOCKED_UNTIL = ? WHERE ID = ? AND TOTP_FAILS >= ?""", (locked_until.isoformat(), user_id, max_fails))

    #-------------------API----------------------
    def get_Session_Token(self, token: str) -> str:
        self.__cursor.execute("""SELECT TOKEN, TIMESTAMP
                                      FROM tbl_USER_API
                                     WHERE TOKEN = ?""", (token,))
        data = self.__cursor.fetchone()
        if not data:
            return ""
        token, timestamp_str = data

        try:
            token_time = datetime.fromisoformat(timestamp_str)
        except:
            return ""

        if datetime.now() - token_time > timedelta(hours=1):
            self.delete_Session_Token(token=token)
            return ""
        return token

    def get_Session_User(self, token: str) -> str:
        self.__cursor.execute("""SELECT UID FROM tbl_USER_API WHERE TOKEN = ?""", (token,))
        data = self.__cursor.fetchone()
        return data[0] if data else ""

    def create_Session_Token(self, user_id: str, token: str) -> str:
        expire_time = datetime.now() - timedelta(hours=1)
        self.__cursor.execute("""DELETE FROM tbl_USER_API WHERE TIMESTAMP < ?""", (expire_time,))
        self.__cursor.execute("""INSERT INTO tbl_USER_API (UID, TOKEN, TIMESTAMP) VALUES (?, ?, ?)""", (user_id, token, datetime.now()))
        return token

    def update_Session_Timestamp(self, token: str) -> bool:
        new_timestamp = datetime.now() + timedelta(hours=1)
        self.__cursor.execute("""UPDATE tbl_USER_API
                                       SET TIMESTAMP = ?
                                     WHERE TOKEN = ?""", (new_timestamp, token))
        return True

    def delete_Session_Token(self, user_id: str = "", token: str = "") -> bool:
        self.__cursor.execute("""DELETE FROM tbl_USER_API 
                                     WHERE UID = ? OR TOKEN = ?""", (user_id, token))
        return True
