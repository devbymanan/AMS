"""
device_sync.py -- Pulls attendance punches from a ZKTeco TM F650 terminal via
the SBXPC SDK (SBXPCDLL.dll / SBXPCDLL64.dll) and writes them into AttendanceMS's
`Attendance` table.

REQUIREMENTS
  - Must run on Windows. The SDK is a native Win32/x64 DLL, not portable.
  - Copy SBXPCDLL64.dll (for 64-bit Python) next to this file, or point
    SBXPC_DLL_PATH at it. It's in the SDK zip at:
      Sample_M50/Java_SBXPCSample/SBXPCSample/SBXPCDLL64.dll
    Use SBXPCDLL.dll instead if you're running 32-bit Python.
  - Same .env this project's main.py already uses (AMS_DB_DRIVER/SERVER/NAME/
    USER/PASSWORD), plus these additional keys (all optional, shown with
    their defaults):
      SBXPC_DLL_PATH=SBXPCDLL64.dll
      DEVICE_IP=192.168.1.100
      DEVICE_PORT=4370
      DEVICE_PASSWORD=0          # comm key set on the device; 0 if none
      DEVICE_MACHINE_NUMBER=1

HOW IT MAPS PUNCHES TO EMPLOYEES
  The device only knows an EnrollNumber (the ID it was enrolled with). This
  script matches that against employees.EmployeeCode -- so whatever code the
  employee was enrolled with on the terminal must match what's stored in
  their AMS record. Unmapped punches are reported, not silently dropped.

USAGE
  python device_sync.py

  Run it by hand first to confirm it connects and maps correctly, then wire
  it up to Windows Task Scheduler to run every few minutes.
"""

import os
import sys
import ctypes
from datetime import datetime

import pyodbc
from dotenv import load_dotenv

load_dotenv()

if sys.platform != "win32":
    sys.exit(
        "device_sync.py must run on Windows -- the SBXPC SDK is a native Win32/x64 DLL."
    )

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SBXPC_DLL_PATH = os.getenv(
    "SBXPC_DLL_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "SBXPCDLL64.dll"),
)
DEVICE_IP = os.getenv("DEVICE_IP", "192.168.1.100")
DEVICE_PORT = int(os.getenv("DEVICE_PORT", "4370"))
DEVICE_PASSWORD = int(os.getenv("DEVICE_PASSWORD", "0"))
MACHINE_NUMBER = int(os.getenv("DEVICE_MACHINE_NUMBER", "1"))

AMS_DB_DRIVER = os.getenv("AMS_DB_DRIVER")
AMS_DB_SERVER = os.getenv("AMS_DB_SERVER")
AMS_DB_NAME = os.getenv("AMS_DB_NAME")
AMS_DB_USER = os.getenv("AMS_DB_USER")
AMS_DB_PASSWORD = os.getenv("AMS_DB_PASSWORD")


def db_connect():
    return pyodbc.connect(
        f"DRIVER={AMS_DB_DRIVER};"
        f"SERVER={AMS_DB_SERVER};"
        f"DATABASE={AMS_DB_NAME};"
        f"UID={AMS_DB_USER};"
        f"PWD={AMS_DB_PASSWORD}"
    )


# ---------------------------------------------------------------------------
# SBXPC SDK wrapper
#
# Signatures below are taken from the SDK's own C# sample
# (SBXPCDLLSampleCSharp/sbxpc/SBXPCDLL.cs), translated to ctypes:
#   - ConnectTcpip takes the IP as a BSTR passed by reference, so it's
#     allocated with SysAllocString/freed with SysFreeString, same as the
#     C# wrapper does with Marshal.StringToBSTR/FreeBSTR.
#   - GetGeneralLogData's ten "IntPtr" out-params are just int-sized output
#     values -- ctypes handles these natively as POINTER(c_int32) + byref(),
#     no manual allocation needed like the C#/Delphi samples require.
# ---------------------------------------------------------------------------
class SBXPCDevice:
    def __init__(self, dll_path):
        if not os.path.exists(dll_path):
            raise FileNotFoundError(
                f"Can't find {dll_path}. Copy SBXPCDLL64.dll (from the SDK's "
                f"Java_SBXPCSample/SBXPCSample folder) next to this script, "
                f"or set SBXPC_DLL_PATH in your .env."
            )
        self.dll = ctypes.WinDLL(dll_path)
        self.oleaut32 = ctypes.windll.oleaut32
        self.oleaut32.SysAllocString.restype = ctypes.c_void_p
        self.oleaut32.SysAllocString.argtypes = [ctypes.c_wchar_p]
        self.oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]

        # NOTE: the DLL exports these with a leading underscore (confirmed via
        # objdump on the export table) -- the C# sample's public wrapper
        # methods (ConnectTcpip, ReadGeneralLogData, etc.) are just thin
        # renamed calls around these actual exports.
        self.dll._ConnectTcpip.argtypes = [
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_int32,
            ctypes.c_int32,
        ]
        self.dll._ConnectTcpip.restype = ctypes.c_ubyte

        self.dll._ReadGeneralLogData.argtypes = [ctypes.c_int32, ctypes.c_ubyte]
        self.dll._ReadGeneralLogData.restype = ctypes.c_ubyte

        self.dll._GetGeneralLogData.argtypes = [ctypes.c_int32] + [
            ctypes.POINTER(ctypes.c_int32)
        ] * 10
        self.dll._GetGeneralLogData.restype = ctypes.c_ubyte

        # "All" variants ignore the device's internal read-mark, unlike
        # ReadGeneralLogData/GetGeneralLogData above -- needed here because
        # another client (the Yunatt cloud agent) is already pulling and
        # marking records as read, so the marked-aware call comes back empty.
        self.dll._ReadAllGLogData.argtypes = [ctypes.c_int32]
        self.dll._ReadAllGLogData.restype = ctypes.c_ubyte

        self.dll._GetAllGLogData.argtypes = [ctypes.c_int32] + [
            ctypes.POINTER(ctypes.c_int32)
        ] * 10
        self.dll._GetAllGLogData.restype = ctypes.c_ubyte

        self.dll._Disconnect.argtypes = [ctypes.c_int32]
        self.dll._Disconnect.restype = None

        # Diagnostics -- used to confirm the connection is genuinely live and
        # can see local device data at all, independent of the log itself.
        self.dll._GetSerialNumber.argtypes = [
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self.dll._GetSerialNumber.restype = ctypes.c_ubyte

        self.dll._ReadAllUserID.argtypes = [ctypes.c_int32]
        self.dll._ReadAllUserID.restype = ctypes.c_ubyte

        self.dll._GetAllUserID.argtypes = [ctypes.c_int32] + [
            ctypes.POINTER(ctypes.c_int32)
        ] * 5
        self.dll._GetAllUserID.restype = ctypes.c_ubyte

        self.connected = False

    def connect(self, ip, port, password, machine_number):
        bstr = self.oleaut32.SysAllocString(ip)
        bstr_ptr = ctypes.c_void_p(bstr)
        try:
            ok = self.dll._ConnectTcpip(
                machine_number, ctypes.byref(bstr_ptr), port, password
            )
        finally:
            self.oleaut32.SysFreeString(bstr)
        self.connected = bool(ok)
        return self.connected

    def disconnect(self, machine_number):
        if self.connected:
            self.dll._Disconnect(machine_number)
            self.connected = False

    def get_serial_number(self, machine_number):
        bstr = self.oleaut32.SysAllocString("")
        bstr_ptr = ctypes.c_void_p(bstr)
        try:
            ok = self.dll._GetSerialNumber(machine_number, ctypes.byref(bstr_ptr))
            if not ok or not bstr_ptr.value:
                return None
            return ctypes.wstring_at(bstr_ptr.value)
        finally:
            self.oleaut32.SysFreeString(bstr_ptr)

    def get_all_user_ids(self, machine_number):
        """Returns enrolled user IDs the SDK can see on the device -- separate
        from attendance log data, useful to confirm the connection can see
        ANY local data before worrying about why the log specifically is empty."""
        if not self.dll._ReadAllUserID(machine_number):
            return []
        user_ids = []
        enroll_no, e_machine, backup_no, privilege, enable = (
            ctypes.c_int32() for _ in range(5)
        )
        while self.dll._GetAllUserID(
            machine_number,
            ctypes.byref(enroll_no),
            ctypes.byref(e_machine),
            ctypes.byref(backup_no),
            ctypes.byref(privilege),
            ctypes.byref(enable),
        ):
            user_ids.append(enroll_no.value)
        return user_ids

    def get_general_log(self, machine_number):
        """Reads all attendance ("general") log records off the device.
        Returns a list of dicts: user_id, verify_mode, punch_time."""
        read_ok = self.dll._ReadAllGLogData(machine_number)
        print(f"[debug] _ReadAllGLogData returned: {read_ok}")
        if not read_ok:
            return []

        records = []
        raw_count = 0
        (
            t_machine,
            enroll_no,
            e_machine,
            verify_mode,
            year,
            month,
            day,
            hour,
            minute,
            second,
        ) = (ctypes.c_int32() for _ in range(10))

        while self.dll._GetAllGLogData(
            machine_number,
            ctypes.byref(t_machine),
            ctypes.byref(enroll_no),
            ctypes.byref(e_machine),
            ctypes.byref(verify_mode),
            ctypes.byref(year),
            ctypes.byref(month),
            ctypes.byref(day),
            ctypes.byref(hour),
            ctypes.byref(minute),
            ctypes.byref(second),
        ):
            raw_count += 1
            # Print every raw record exactly as it comes off the device,
            # before any parsing/filtering, so even a record that fails to
            # parse below still shows up here.
            print(
                f"[debug] raw record #{raw_count}: t_machine={t_machine.value} "
                f"enroll_no={enroll_no.value} e_machine={e_machine.value} "
                f"verify_mode={verify_mode.value} "
                f"date={year.value:04d}-{month.value:02d}-{day.value:02d} "
                f"time={hour.value:02d}:{minute.value:02d}:{second.value:02d}"
            )

            try:
                ts = datetime(
                    year.value,
                    month.value,
                    day.value,
                    hour.value,
                    minute.value,
                    second.value,
                )
            except ValueError:
                print("[debug]   -> skipped, invalid date/time in this record")
                continue  # skip a malformed record instead of aborting the whole sync
            records.append(
                {
                    "user_id": str(enroll_no.value),
                    "verify_mode": verify_mode.value,
                    "punch_time": ts,
                }
            )

        print(
            f"[debug] total raw records from device: {raw_count}, "
            f"parsed successfully: {len(records)}"
        )
        return records


# ---------------------------------------------------------------------------
# Sync logic
# ---------------------------------------------------------------------------
def sync():
    device = SBXPCDevice(SBXPC_DLL_PATH)

    print(f"Connecting to {DEVICE_IP}:{DEVICE_PORT} ...")
    if not device.connect(DEVICE_IP, DEVICE_PORT, DEVICE_PASSWORD, MACHINE_NUMBER):
        print(
            "Failed to connect. Check the IP/port/comm key and that the device is on the network."
        )
        return

    try:
        serial = device.get_serial_number(MACHINE_NUMBER)
        print(f"Device serial number (via SDK): {serial or '(none returned)'}")

        user_ids = device.get_all_user_ids(MACHINE_NUMBER)
        print(
            f"Enrolled user IDs visible via SDK: {user_ids if user_ids else '(none)'}"
        )

        print("Reading attendance log ...")
        records = device.get_general_log(MACHINE_NUMBER)
        print(f"Device returned {len(records)} punch record(s).")
    finally:
        device.disconnect(MACHINE_NUMBER)
        # Note: we deliberately do NOT call EmptyGeneralLogData here, so the
        # device keeps holding its own copy as a safety net while you verify
        # the pipeline. Clear it manually later once you trust this script.

    if not records:
        print("[debug] No records to send -- nothing will be written to the DB.")
        return

    # ------------------------------------------------------------------
    # Debug: show exactly what's about to be sent onward (to the DB /
    # Flask app) before anything touches the database. This is the
    # "is the device actually giving me anything real" checkpoint.
    # ------------------------------------------------------------------
    print(f"[debug] {len(records)} record(s) about to be processed for insert:")
    for i, rec in enumerate(records, start=1):
        print(
            f"[debug]   #{i}: user_id={rec['user_id']} "
            f"verify_mode={rec['verify_mode']} "
            f"punch_time={rec['punch_time'].isoformat()}"
        )

    conn = db_connect()
    cursor = conn.cursor()

    # The device's user_id (EnrollNumber) must match an EmployeeCode.
    # Attendance.EmployeeID stores that code, not Employees.EmployeeID: the
    # web pages and the report trigger both match on it.
    cursor.execute("SELECT EmployeeCode FROM Employees")
    known_codes = {str(row.EmployeeCode) for row in cursor.fetchall()}

    inserted, skipped_dupe, skipped_unmapped = 0, 0, 0

    for rec in records:
        employee_code = rec["user_id"]
        if employee_code not in known_codes:
            skipped_unmapped += 1
            continue

        cursor.execute(
            "SELECT 1 FROM Attendance WHERE EmployeeID = ? AND PunchTime = ?",
            (employee_code, rec["punch_time"]),
        )
        if cursor.fetchone():
            skipped_dupe += 1
            continue

        cursor.execute(
            "INSERT INTO Attendance (EmployeeID, PunchTime, Source) "
            "VALUES (?, ?, 'Device')",
            (employee_code, rec["punch_time"]),
        )
        inserted += 1

    conn.commit()
    conn.close()

    print(
        f"Done. Inserted {inserted}, skipped {skipped_dupe} duplicate(s), "
        f"skipped {skipped_unmapped} unmapped device user(s)."
    )
    if skipped_unmapped:
        print(
            "Unmapped punches mean the device's enrolled user ID doesn't match any "
            "employees.EmployeeCode -- double check employees were enrolled on the "
            "terminal with the same code stored in AMS."
        )


if __name__ == "__main__":
    sync()
