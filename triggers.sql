-- Attendance Management System - Triggers
-- Run after schema.sql, in the same database.

GO

-- 1. Copies punches imported into RawTransactions (for example from ZKBioTime)
--    into Attendance, for employees that exist in AMS.
CREATE TRIGGER trg_RawTransactions_ToAttendance
ON dbo.RawTransactions
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.Attendance (EmployeeID, PunchTime, ZKBioTransactionID, Source)
    SELECT
        i.emp_code,
        i.punch_time,
        i.id,
        'Device'
    FROM inserted i
    WHERE EXISTS (
        SELECT 1 FROM dbo.Employees e WHERE e.EmployeeCode = i.emp_code
    )
    AND NOT EXISTS (
        SELECT 1 FROM dbo.Attendance a WHERE a.ZKBioTransactionID = i.id
    );
END;

GO

-- 2. Recalculates the day's report (check-in, check-out, late minutes, overtime)
--    whenever a punch is added to Attendance.
CREATE TRIGGER trg_Attendance_ToReport
ON dbo.Attendance
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    ;WITH AffectedDays AS (
        SELECT DISTINCT
            e.EmployeeID,
            CAST(i.PunchTime AS DATE) AS AttendanceDate
        FROM inserted i
        JOIN dbo.Employees e ON e.EmployeeCode = i.EmployeeID
    ),
    DayPunches AS (
        SELECT
            e.EmployeeID,
            CAST(a.PunchTime AS DATE) AS AttendanceDate,
            MIN(a.PunchTime) AS FirstPunch,
            MAX(a.PunchTime) AS LastPunch
        FROM dbo.Attendance a
        JOIN dbo.Employees e ON e.EmployeeCode = a.EmployeeID
        WHERE EXISTS (
            SELECT 1 FROM AffectedDays d
            WHERE d.EmployeeID = e.EmployeeID
              AND d.AttendanceDate = CAST(a.PunchTime AS DATE)
        )
        GROUP BY e.EmployeeID, CAST(a.PunchTime AS DATE)
    ),
    Calculated AS (
        SELECT
            dp.EmployeeID,
            dp.AttendanceDate,
            emp.ShiftID,
            CAST(dp.FirstPunch AS TIME) AS CheckIn,
            CAST(dp.LastPunch AS TIME) AS CheckOut,
            CAST(DATEDIFF(MINUTE, dp.FirstPunch, dp.LastPunch) / 60.0 AS DECIMAL(4,2)) AS WorkingHours,
            CASE
                WHEN DATEDIFF(MINUTE, s.StartTime, CAST(dp.FirstPunch AS TIME)) > ISNULL(s.GracePeriod, 0)
                THEN DATEDIFF(MINUTE, s.StartTime, CAST(dp.FirstPunch AS TIME)) - ISNULL(s.GracePeriod, 0)
                ELSE 0
            END AS LateMinutes,
            CASE
                WHEN CAST(DATEDIFF(MINUTE, dp.FirstPunch, dp.LastPunch) / 60.0 AS DECIMAL(4,2)) > s.WorkingHours
                THEN CAST(DATEDIFF(MINUTE, dp.FirstPunch, dp.LastPunch) / 60.0 AS DECIMAL(4,2)) - s.WorkingHours
                ELSE 0
            END AS OvertimeHours
        FROM DayPunches dp
        JOIN dbo.Employees emp ON emp.EmployeeID = dp.EmployeeID
        JOIN dbo.Shift s ON s.ShiftID = emp.ShiftID
    )
    MERGE dbo.Report AS target
    USING (
        SELECT *,
            CASE WHEN LateMinutes > 0 THEN 'Late' ELSE 'On Time' END AS Status
        FROM Calculated
    ) AS src
    ON target.EmployeeID = src.EmployeeID AND target.AttendanceDate = src.AttendanceDate
    WHEN MATCHED THEN
        UPDATE SET
            ShiftID = src.ShiftID,
            CheckIn = src.CheckIn,
            CheckOut = src.CheckOut,
            WorkingHours = src.WorkingHours,
            LateMinutes = src.LateMinutes,
            OvertimeHours = src.OvertimeHours,
            Status = src.Status
    WHEN NOT MATCHED THEN
        INSERT (EmployeeID, AttendanceDate, ShiftID, CheckIn, CheckOut, WorkingHours, LateMinutes, OvertimeHours, Status)
        VALUES (src.EmployeeID, src.AttendanceDate, src.ShiftID, src.CheckIn, src.CheckOut, src.WorkingHours, src.LateMinutes, src.OvertimeHours, src.Status);
END;
GO
